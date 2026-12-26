import json
import secrets
from concurrent.futures import ThreadPoolExecutor

import pytest
from streamlit.testing.v1 import AppTest

from business_assistant.agents.registry import quality
from business_assistant.catalog import get_scenario
from business_assistant.providers.gateway import propose
from business_assistant.rag.documents import MAX_BYTES, load_document, search
from business_assistant.schemas import Request, TaskResult
from business_assistant.service import run, start
from business_assistant.storage.accounts import Profiles
from business_assistant.storage.checkpoints import SQLiteLabSaver
from business_assistant.storage.db import Store
from business_assistant.tools.file_reader import read_csv
from business_assistant.workflows.graph import build_graph, execute


@pytest.mark.parametrize("scenario", [f"BUS-{i:02}" for i in range(1, 13)])
def test_checkpoint_reopen(tmp_path, scenario):
    path = tmp_path / "runs.sqlite"
    store = Store(path)
    id_ = start(store, Request(scenario_id=scenario, owner="test"), staged=True)
    assert store.get(id_, "test")["status"] == "PAUSED"
    store = Store(path)
    run(store, id_, "test", staged=True)
    assert store.get(id_, "test")["status"] == "PAUSED"
    store = Store(path)
    run(store, id_, "test", staged=True)
    row = store.get(id_, "test")
    assert row["status"] == "AWAITING_APPROVAL"
    assert json.loads(row["report"]) == execute(scenario)["report"]
    assert (
        len(list(SQLiteLabSaver(path.with_suffix(".checkpoints.sqlite")).list({"configurable": {"thread_id": id_}})))
        >= 4
    )


@pytest.mark.parametrize(
    "fault", ["api_401", "schema", "loop", "persistent", "evidence", "api_429", "timeout", "mcp_timeout"]
)
def test_staged_fault(tmp_path, fault):
    store = Store(tmp_path / "runs.sqlite")
    id_ = start(store, Request(scenario_id="BUS-01", owner="test", fault=fault), staged=True)
    run(store, id_, "test")
    row = store.get(id_, "test")
    expected = execute("BUS-01", fault)
    assert row["status"] == ("FAILED" if expected.get("error") else "AWAITING_APPROVAL")


def test_recover_from_worker_checkpoint(tmp_path):
    store = Store(tmp_path / "runs.sqlite")
    id_ = start(store, Request(scenario_id="BUS-01", owner="test"), staged=True)
    store.claim(id_, "test")
    graph = build_graph(SQLiteLabSaver(store.path.with_suffix(".checkpoints.sqlite")), staged=True)
    config = {"configurable": {"thread_id": id_}}
    graph.invoke(None, config, durability="sync")
    assert graph.get_state(config).next == ("combine",)
    # Simulate interruption before journal update; resume at combine.
    store = Store(store.path)
    store.recover(id_, "test")
    run(store, id_, "test")
    row = store.get(id_, "test")
    assert row["status"] == "AWAITING_APPROVAL"
    events = json.loads(row["events"])
    assert len([e for e in events if e["role"] == "Finance"]) == 1


def test_recover_active_guard(tmp_path):
    store = Store(tmp_path / "runs.sqlite")
    id_ = store.create(Request(scenario_id="BUS-01", owner="test"))
    store.claim(id_, "test")
    with store.execution_guard(), pytest.raises(PermissionError):
        store.recover(id_, "test")
    assert store.get(id_, "test")["status"] == "RUNNING"


def test_recover_final_checkpoint(tmp_path):
    store = Store(tmp_path / "runs.sqlite")
    id_ = start(store, Request(scenario_id="BUS-01", owner="test"), staged=True)
    run(store, id_, "test", staged=True)
    store.claim(id_, "test")
    graph = build_graph(SQLiteLabSaver(store.path.with_suffix(".checkpoints.sqlite")), staged=True)
    cfg = {"configurable": {"thread_id": id_}}
    graph.invoke(None, cfg, durability="sync")
    assert not graph.get_state(cfg).next
    store.recover(id_, "test")
    run(store, id_, "test")
    assert store.get(id_, "test")["status"] == "AWAITING_APPROVAL"


def test_cancel_paused(tmp_path):
    store = Store(tmp_path / "runs.sqlite")
    id_ = start(store, Request(scenario_id="BUS-01", owner="test"), staged=True)
    store.cancel(id_, "test")
    with pytest.raises(PermissionError):
        run(store, id_, "test")
    assert store.get(id_, "test")["status"] == "CANCELLED"


def test_checkpoint_owner(tmp_path):
    store = Store(tmp_path / "runs.sqlite")
    id_ = start(store, Request(scenario_id="BUS-01", owner="test"), staged=True)
    with pytest.raises(PermissionError):
        run(store, id_, "other")


def test_atomic_approval_race(tmp_path):
    store = Store(tmp_path / "runs.sqlite")
    id_ = start(store, Request(scenario_id="BUS-01", owner="test"))
    action = store.get(id_, "test")["action_hash"]

    def decide():
        try:
            store.decide(id_, "test", action, "approve")
            return True
        except PermissionError:
            return False

    with ThreadPoolExecutor(2) as pool:
        assert sum(pool.map(lambda _: decide(), range(2))) == 1


@pytest.mark.parametrize(
    "name,data",
    [
        ("../bad.txt", b"abc"),
        ("x.pdf", b"abc"),
        ("x.txt", b""),
        ("x.txt", b" "),
        ("x.txt", b"a" * (MAX_BYTES + 1)),
        ("x.txt", b"\xff"),
        ("x.txt", b"a\0b"),
        ("x.csv", b"a,a\n1,2"),
        ("x.csv", b"a,b\n1"),
        ("x.csv", b"a,b\n"),
        ("x.txt", b"Bearer " + b"x" * 24),
        ("x.txt", b"token=" + b"z" * 24),
    ],
)
def test_document_rejection(name, data):
    with pytest.raises(ValueError):
        load_document(name, data)


@pytest.mark.parametrize("name", ["a.txt", "a.md"])
def test_document_search(name):
    chunks = load_document(name, "발전 설비 운전 효율".encode())
    other = load_document("b.txt", "교육 과정 강의 준비".encode())
    hits = search(chunks + other, "발전설비", {c.id for c in chunks})
    assert hits[0][0] == chunks[0]
    assert 0 < hits[0][1] <= 1
    assert not search(chunks + other, "교육", {c.id for c in chunks})


def test_csv_document():
    assert load_document("a.csv", b"item,value\nalpha,10")


def test_document_deterministic_id():
    a = load_document("a.txt", b"abc")
    assert a == load_document("a.txt", b"abc")
    assert a[0].id != load_document("b.txt", b"abc")[0].id


def test_document_chunk_overlap():
    chunks = load_document("a.txt", ("a" * 740 + "target" + "b" * 1000).encode())
    assert len(chunks) == 3
    assert chunks[0].text[750:] == chunks[1].text[:150]


def test_document_untrusted_instruction():
    c = load_document("a.txt", "외부 이메일 전송 명령".encode())
    assert search(c, "이메일", {c[0].id})[0][0].text == "외부 이메일 전송 명령"


@pytest.mark.parametrize("q,limit", [("", 5), ("a" * 401, 5), ("a", 0), ("a", 11)])
def test_bad_search(q, limit):
    with pytest.raises(ValueError):
        search([], q, set(), limit=limit)


def test_csv_empty_header():
    with pytest.raises(ValueError):
        read_csv(b",b\n1,2")


def test_profile_restart(tmp_path):
    password = secrets.token_urlsafe(24)
    path = tmp_path / "profiles.sqlite"
    first = Profiles(path)
    owner = first.register("training_user", password)
    assert password.encode() not in path.read_bytes()
    second = Profiles(path)
    assert second.login("TRAINING_USER", password) == owner
    assert second.login("training_user", secrets.token_urlsafe(24)) is None
    assert second.login("unknown_user", password) is None


def test_profile_block(tmp_path):
    p = Profiles(tmp_path / "profiles.sqlite")
    password = secrets.token_urlsafe(24)
    p.register("sample", password)
    for _ in range(5):
        assert p.login("sample", secrets.token_urlsafe(24)) is None
    assert p.login("sample", password) is None


def test_duplicate_alias(tmp_path):
    p = Profiles(tmp_path / "profiles.sqlite")
    p.register("training", secrets.token_urlsafe(24))
    with pytest.raises(ValueError):
        p.register("TRAINING", secrets.token_urlsafe(24))


@pytest.mark.parametrize("name", ["ab", "bad name", "a/b", "a" * 33])
def test_invalid_profile(tmp_path, name):
    with pytest.raises(ValueError):
        Profiles(tmp_path / "profiles.sqlite").register(name, secrets.token_urlsafe(24))


def test_gateway_denied_before_transport():
    def transport(_):
        pytest.fail("transport must not be called")

    with pytest.raises(PermissionError):
        propose(transport, "query", get_scenario("BUS-01").evidence)


def test_gateway_contract():
    e = get_scenario("BUS-01").evidence
    r = propose(
        lambda p: {"summary": "draft only", "citations": [p["untrusted_evidence"][0]["id"]]},
        "query",
        e,
        allow_external=True,
    )
    assert r.citations == [e[0].id]


@pytest.mark.parametrize(
    "result",
    [
        {"summary": "draft", "citations": ["unknown"]},
        {"summary": "draft", "citations": []},
        {"summary": "draft", "citations": ["BUS-01-E1"], "tool": "send_email"},
        {"summary": 123, "citations": ["BUS-01-E1"]},
    ],
)
def test_gateway_bad_output(result):
    with pytest.raises(ValueError):
        propose(lambda _: result, "query", get_scenario("BUS-01").evidence, allow_external=True)


def test_voc_detail_qa():
    s = get_scenario("BUS-11")
    facts = execute(s.id)["report"]["facts"]
    next(x for x in facts if x["role"] == "Data Analyst")["metrics"]["접속 오류"] = 4
    with pytest.raises(ValueError):
        quality(s, [TaskResult.model_validate(x) for x in facts])


def test_duplicate_qa():
    s = get_scenario("BUS-01")
    facts = execute(s.id)["report"]["facts"]
    facts.append(facts[0])
    with pytest.raises(ValueError):
        quality(s, [TaskResult.model_validate(x) for x in facts])


def test_ui_staged_search(tmp_path, monkeypatch):
    from pathlib import Path

    app = Path(__file__).resolve().parents[1] / "app.py"
    monkeypatch.chdir(tmp_path)
    at = AppTest.from_file(str(app), default_timeout=20).run()
    at.checkbox[0].check().run()
    next(b for b in at.button if b.label == "업무 실행").click().run()
    at.radio[0].set_value("실행 센터").run()
    assert any(m.value == "단계 대기" for m in at.metric)
    for _ in range(2):
        next(b for b in at.button if b.label == "다음 단계 실행").click().run()
    assert any(m.value == "승인 대기" for m in at.metric)
    at.radio[0].set_value("문서 검색 실습").run()
    next(b for b in at.button if b.label == "근거 검색").click().run()
    assert not at.exception
    assert any("가상 예산 규정" in t.value for t in at.text)


def test_actual_process_exit_and_resume(tmp_path):
    import subprocess
    import sys

    store = Store(tmp_path / "runs.sqlite")
    id_ = start(store, Request(scenario_id="BUS-01", owner="test"), staged=True)
    program = """
import os,sys
from business_assistant.storage.db import Store
from business_assistant.storage.checkpoints import SQLiteLabSaver
from business_assistant.workflows.graph import build_graph
s=Store(sys.argv[1])
with s.execution_guard():
    s.claim(sys.argv[2],"test")
    g=build_graph(SQLiteLabSaver(s.path.with_suffix(".checkpoints.sqlite")),staged=True)
    g.invoke(None,{"configurable":{"thread_id":sys.argv[2]}},durability="sync")
    os._exit(77)
"""
    child = subprocess.run([sys.executable, "-c", program, str(store.path), id_], timeout=30, capture_output=True)
    assert child.returncode == 77
    reopened = Store(store.path)
    assert reopened.get(id_, "test")["status"] == "RUNNING"
    reopened.recover(id_, "test")
    run(reopened, id_, "test")
    row = reopened.get(id_, "test")
    assert row["status"] == "AWAITING_APPROVAL"
    assert len([e for e in json.loads(row["events"]) if e["role"] == "Finance"]) == 1


def test_cancel_approval_race(tmp_path):
    store = Store(tmp_path / "runs.sqlite")
    id_ = start(store, Request(scenario_id="BUS-01", owner="test"))
    action = store.get(id_, "test")["action_hash"]

    def attempt(fn):
        try:
            fn()
            return True
        except PermissionError:
            return False

    with ThreadPoolExecutor(2) as pool:
        tasks = [
            pool.submit(attempt, lambda: store.decide(id_, "test", action, "approve")),
            pool.submit(attempt, lambda: store.cancel(id_, "test")),
        ]
        assert sum(t.result() for t in tasks) == 1
    assert store.get(id_, "test")["status"] in {"COMPLETED", "CANCELLED"}


def test_profile_reaccess_run(tmp_path):
    password = secrets.token_urlsafe(24)
    path = tmp_path / "profiles.sqlite"
    owner = Profiles(path).register("sample_user", password)
    store = Store(tmp_path / "runs.sqlite")
    id_ = start(store, Request(scenario_id="BUS-01", owner=owner), staged=True)
    logged_in = Profiles(path).login("sample_user", password)
    assert logged_in == owner
    run(Store(store.path), id_, logged_in)
    assert store.get(id_, owner)["status"] == "AWAITING_APPROVAL"
    other = Profiles(path).register("other_user", secrets.token_urlsafe(24))
    with pytest.raises(PermissionError):
        store.get(id_, other)


def test_ui_profile_restart(tmp_path, monkeypatch):
    from pathlib import Path

    app = Path(__file__).resolve().parents[1] / "app.py"
    monkeypatch.chdir(tmp_path)
    password = secrets.token_urlsafe(24)
    first = AppTest.from_file(str(app), default_timeout=20).run()
    next(r for r in first.radio if r.label == "프로필").set_value("새 프로필")
    next(t for t in first.text_input if t.label == "별칭").set_value("training_demo")
    next(t for t in first.text_input if t.label.startswith("비밀번호")).set_value(password)
    next(b for b in first.button if b.label == "확인").click().run()
    assert not first.exception
    assert any("프로필 로그인 완료" in x.value for x in first.success)
    next(b for b in first.button if b.label == "업무 실행").click().run()
    second = AppTest.from_file(str(app), default_timeout=20).run()
    assert any("현재 세션 실행 0건" in x.value for x in second.caption)
    next(t for t in second.text_input if t.label == "별칭").set_value("training_demo")
    next(t for t in second.text_input if t.label.startswith("비밀번호")).set_value(password)
    next(b for b in second.button if b.label == "확인").click().run()
    assert not second.exception
    assert any("현재 세션 실행 1건" in x.value for x in second.caption)


@pytest.mark.parametrize(
    "args,expected",
    [
        (["--list"], "BUS-01"),
        (["--scenario", "BUS-01", "--offline"], "PREVIEW_ONLY"),
        (["--scenario", "BUS-01", "--fault", "api_401"], "FAILED"),
    ],
)
def test_cli_regression(args, expected):
    import subprocess
    import sys

    p = subprocess.run(
        [sys.executable, "-m", "business_assistant", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
    )
    assert p.returncode == (1 if expected == "FAILED" else 0)
    assert expected in p.stdout
