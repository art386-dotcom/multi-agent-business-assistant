from business_assistant.catalog import get_scenario
from business_assistant.providers.mock import FAULTS
from business_assistant.schemas import Request
from business_assistant.storage.checkpoints import SQLiteLabSaver
from business_assistant.workflows.graph import build_graph


def start(store, request: Request, *, staged=False):
    get_scenario(request.scenario_id)
    if request.fault not in FAULTS:
        raise ValueError("유효하지 않은 오류 모드")
    id_ = store.create(request)
    run(store, id_, request.owner, staged=staged)
    return id_


def run(store, id_, owner, *, staged=False):
    """Resume committed LangGraph state; each step is bounded and local."""
    with store.execution_guard():
        _run_locked(store, id_, owner, staged=staged)


def _run_locked(store, id_, owner, *, staged):
    store.claim(id_, owner)
    req = Request.model_validate_json(store.get(id_, owner)["request"])
    try:
        saver = SQLiteLabSaver(store.path.with_suffix(".checkpoints.sqlite"))
        graph = build_graph(saver, staged=True)
        config = {"configurable": {"thread_id": id_}, "recursion_limit": 30}
        existing = saver.get_tuple(config)
        if existing is None:
            payload = {
                "scenario_id": req.scenario_id,
                "fault": req.fault,
                "max_calls": req.max_calls,
                "events": [],
                "results": [],
            }
        else:
            snap = graph.get_state(config)
            payload = None
            if not snap.next:
                store.save(id_, owner, snap.values)
                return
        for _ in range(5):
            # Cancellation is cooperative at stage boundaries.
            if store.get(id_, owner)["status"] != "RUNNING":
                return
            result = graph.invoke(payload, config, durability="sync")
            payload = None
            if not graph.get_state(config).next:
                store.save(id_, owner, result)
                return
            if staged:
                store.pause(id_, owner, result["events"])
                return
        store.fail(id_, owner, "stage_limit")
    except PermissionError:
        # Cancellation may race with commit; terminal state must not be overwritten.
        if store.get(id_, owner)["status"] != "CANCELLED":
            store.fail(id_, owner, "state_conflict")
        return
    except Exception:
        # Do not expose potentially sensitive exception contents.
        store.fail(id_, owner, "checkpoint_or_execution_error")
