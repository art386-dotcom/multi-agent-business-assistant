import pytest

from business_assistant.agents.registry import perform, quality
from business_assistant.catalog import all_scenarios
from business_assistant.schemas import TaskResult
from business_assistant.tools.analysis import percent, totals
from business_assistant.workflows.graph import execute

IDS = [s.id for s in all_scenarios()]


@pytest.mark.parametrize("id", IDS)
def test_normal(id):
    r = execute(id)
    assert not r.get("error")
    assert r["report"]["scenario_id"] == id
    assert len(r["report"]["qa"]) == 4
    assert all(x["evidence"] for x in r["report"]["facts"])


@pytest.mark.parametrize("id", IDS)
def test_budget_limit(id):
    r = execute(id, max_calls=1)
    assert r["error"] == "budget_limit"
    assert "report" not in r


@pytest.mark.parametrize("id", IDS)
def test_auth_failure(id):
    r = execute(id, "api_401")
    assert r["error"] == "api_401"
    assert all(e["attempts"] <= 1 for e in r["events"])


@pytest.mark.parametrize("id", IDS)
def test_retry_success(id):
    r = execute(id, "api_429")
    assert not r.get("error")
    assert any(e["attempts"] == 2 for e in r["events"])


@pytest.mark.parametrize("id", IDS)
def test_missing_evidence(id):
    r = execute(id, "evidence")
    assert r["error"] == "qa_failed"
    assert "report" not in r


@pytest.mark.parametrize(
    "fault,expected",
    [("timeout", None), ("mcp_timeout", None), ("schema", "schema"), ("loop", "loop"), ("persistent", "persistent")],
)
def test_other_faults(fault, expected):
    r = execute("BUS-01", fault)
    assert r.get("error") == expected


@pytest.mark.parametrize(
    "id,role,expected",
    [
        ("BUS-01", "Data Analyst", {"plan": 1000, "actual": 920, "variance": 80, "rate": "92.00"}),
        ("BUS-03", "Data Analyst", {"plan": 1440, "actual": 1395, "variance": 45, "rate": "96.88"}),
        ("BUS-04", "Education", {"days": 10, "hours": 80}),
        ("BUS-06", "Data Analyst", {"교육 수료(명)": "92.00", "점검(건)": "96.00"}),
        ("BUS-08", "Finance", {"plan": 500, "actual": 450, "variance": 50, "rate": "90.00"}),
        ("BUS-11", "Data Analyst", {"접속 오류": 3, "설치 문의": 2, "기능 개선": 1, "total": 6}),
        ("BUS-12", "Finance", {"plan": 1000, "actual": 920, "variance": 80, "rate": "92.00"}),
    ],
)
def test_independent_golden(id, role, expected):
    from business_assistant.catalog import get_scenario

    assert perform(role, get_scenario(id)).metrics == expected


@pytest.mark.parametrize(
    "num,den,expected", [(0, 0, "미확인(분모 0)"), (1, 3, "33.33"), (0, 5, "0.00"), (5, 4, "125.00")]
)
def test_percent(num, den, expected):
    assert percent(num, den) == expected


@pytest.mark.parametrize(
    "rows",
    [[], [{"plan": 1}], [{"plan": -1, "actual": 1}], [{"plan": True, "actual": 1}], [{"plan": "1", "actual": 1}]],
)
def test_bad_numeric(rows):
    with pytest.raises(ValueError):
        totals(rows)


def test_qa_reject_fabricated():
    from business_assistant.catalog import get_scenario

    sc = get_scenario("BUS-01")
    r = execute(sc.id)["report"]["facts"]
    r[0]["metrics"]["actual"] = 1
    with pytest.raises(ValueError):
        quality(sc, [TaskResult.model_validate(x) for x in r])


def test_unknown_scenario():
    with pytest.raises(ValueError):
        execute("BAD")


def test_unknown_fault():
    with pytest.raises(ValueError):
        execute("BUS-01", "BAD")
