import operator
from typing import Annotated, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from business_assistant.agents.registry import document, perform, quality
from business_assistant.catalog import get_scenario
from business_assistant.providers.mock import LabFault, check_fault
from business_assistant.schemas import Report, TaskResult


class State(TypedDict, total=False):
    scenario_id: str
    fault: str
    max_calls: int
    role: str
    results: Annotated[list, operator.add]
    events: Annotated[list, operator.add]
    report: dict
    error: str


def supervisor(s):
    sc = get_scenario(s["scenario_id"])
    # Worst-case one retry per specialist; bounded before execution.
    required = len(sc.roles) * (2 if s["fault"] in {"api_429", "timeout", "mcp_timeout"} else 1) + 2
    if s["max_calls"] < required:
        return {"error": "budget_limit", "events": [{"role": "Supervisor", "status": "blocked", "attempts": 0}]}
    return {"events": [{"role": "Supervisor", "status": "planned", "attempts": 0}]}


def route(s):
    if s.get("error"):
        return "finish"
    return [
        Send("worker", {"scenario_id": s["scenario_id"], "fault": s["fault"], "role": r})
        for r in get_scenario(s["scenario_id"]).roles
    ]


def worker(s):
    role = s["role"]
    for attempt in range(2):
        try:
            check_fault(s["fault"], attempt)
            r = perform(role, get_scenario(s["scenario_id"]))
            if s["fault"] == "evidence":
                r.evidence = []
            return {"results": [r.model_dump()], "events": [{"role": role, "status": "done", "attempts": attempt + 1}]}
        except LabFault as exc:
            if attempt == 0 and exc.code in {"api_429", "timeout", "mcp_timeout"}:
                continue
            return {"events": [{"role": role, "status": "failed", "error": exc.code, "attempts": attempt + 1}]}
        except (ValueError, KeyError, PermissionError):
            return {"events": [{"role": role, "status": "failed", "error": "invalid_data", "attempts": attempt + 1}]}
    raise AssertionError("unreachable")


def combine(s):
    sc = get_scenario(s["scenario_id"])
    if any(e["status"] == "failed" for e in s["events"]):
        return {"error": next(e["error"] for e in s["events"] if e["status"] == "failed")}
    by_role = {x["role"]: TaskResult.model_validate(x) for x in s["results"]}
    rs = [by_role[role] for role in sc.roles]
    doc = document(sc, rs)
    rs.append(doc)
    try:
        checks = quality(sc, rs)
    except ValueError:
        return {"error": "qa_failed", "events": [{"role": "Quality Assurance", "status": "failed", "attempts": 1}]}
    report = Report(scenario_id=sc.id, title=sc.title, facts=rs, qa=checks, evidence=sc.evidence)
    return {
        "report": report.model_dump(),
        "events": [
            {"role": "Document", "status": "done", "attempts": 1},
            {"role": "Quality Assurance", "status": "done", "attempts": 1},
        ],
    }


def finish(s):
    return {}


def build_graph(checkpointer=None, *, staged=False):
    b = StateGraph(State)
    b.add_node("supervisor", supervisor)
    b.add_node("worker", worker)
    b.add_node("combine", combine)
    b.add_node("finish", finish)
    b.add_edge(START, "supervisor")
    b.add_conditional_edges("supervisor", route, ["worker", "finish"])
    b.add_edge("worker", "combine")
    b.add_edge("combine", "finish")
    b.add_edge("finish", END)
    return b.compile(checkpointer=checkpointer, interrupt_before=["worker", "combine"] if staged else None)


def execute(scenario_id, fault="none", max_calls=16):
    from business_assistant.providers.mock import FAULTS

    get_scenario(scenario_id)
    if fault not in FAULTS:
        raise ValueError("알 수 없는 오류 모드")
    return build_graph().invoke(
        {"scenario_id": scenario_id, "fault": fault, "max_calls": max_calls, "events": [], "results": []},
        config={"recursion_limit": 30},
    )
