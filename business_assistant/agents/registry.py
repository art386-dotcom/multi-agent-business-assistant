from business_assistant.rag.retrieve import retrieve
from business_assistant.schemas import TaskResult
from business_assistant.security.policy import authorize
from business_assistant.tools.analysis import percent, totals

ROLES = (
    "Supervisor",
    "Research",
    "Data Analyst",
    "Finance",
    "Audit",
    "Planning",
    "Education",
    "Document",
    "Communication",
    "Quality Assurance",
)


def perform(role, scenario):
    ids = [e.id for e in scenario.evidence]
    authorize("read_synthetic")
    lines, metrics = [], {}
    kind = scenario.kind
    if role == "Research":
        # Search is local and scoped to the selected synthetic scenario.
        found = retrieve(scenario.evidence, " ".join(e.text for e in scenario.evidence), set(ids), 10)
        lines = [f"{e.source}: {e.text}" for e in found]
        ids = [e.id for e in found]
    elif role == "Data Analyst":
        authorize("calculate")
        if kind == "voc":
            metrics = {r["name"]: r["count"] for r in scenario.rows}
            metrics["total"] = sum(metrics.values())
            lines = [f"{k}: {v}건" for k, v in metrics.items()]
        elif kind == "kpi":
            metrics = {r["name"]: percent(r["actual"], r["plan"]) for r in scenario.rows}
            lines = [f"{k}: {v}%" for k, v in metrics.items()]
        else:
            metrics = totals(scenario.rows)
            unit = "시간" if kind == "operations" else "백만원"
            lines = [
                f"계획 {metrics['plan']} / 실적 {metrics['actual']} ({unit})",
                f"차이 {metrics['variance']} ({unit}), 달성률 {metrics['rate']}%",
            ]
    elif role == "Finance":
        if kind == "kpi":
            lines = ["상이한 단위의 지표는 합산하지 않음", "비용 절감액은 별도 증빙 필요"]
        else:
            metrics = totals(scenario.rows)
            unit = "만원" if kind == "proposal" else "백만원"
            lines = [
                f"계획 대비 실적 차이: {metrics['variance']}{unit}, 집행률 {metrics['rate']}%",
                "미집행액을 절감액으로 확정하지 않음",
            ]
            lines += [
                f"{r['name']}: 계획 초과 {r['actual'] - r['plan']}{unit}"
                for r in scenario.rows
                if r["actual"] > r["plan"]
            ]
    elif role == "Audit":
        lines = {
            "audit": ["계약 A: 검수 기록 보완 필요(위반 확정 아님)", "계약 B: 제시된 두 기록 존재"],
            "policy": ["제3조: 외부 이메일 사전 승인", "제4조: 승인 없는 개인정보 외부 전송 금지"],
            "budget": ["정비부서: 예산 초과 승인 증빙 확인 필요", "미집행액은 절감액 미확인"],
            "brief": ["예산 실적과 절감액 구분", "외부 전송 승인 필요"],
        }[kind]
    elif role == "Planning":
        lines = {
            "operations": ["가동시간 차이의 원인과 데이터 누락 여부를 담당자에게 확인", "실제 운전 지시 없음"],
            "education": ["10일 × 8시간 = 80시간; 실습 환경 점검 후 진행", "평가: 코드 실행, 오류 분석, 승인, 발표"],
            "meeting": ["교육 담당: 교안 2027-01-05", "운영 담당: 환경 점검 2027-01-06", "API 사용: 승인 미확정"],
            "proposal": ["2주, 20명 시범교육: 환경 점검 → 실습 → 평가", "검토용 초안; 계약·결제 없음"],
            "market": ["A: 로컬 실행 및 승인 지원", "B: 클라우드, 승인 미확인", "가격 양쪽 미확인"],
            "brief": ["운영 점검 48/50건: 미완료 2건 확인", "교육 수료율 92%: 기준/표본 확인"],
        }[kind]
    elif role == "Education":
        topics = [
            "환경/Python",
            "LLM 구조화 출력",
            "도구 호출",
            "LangGraph 상태",
            "병렬 협업",
            "RAG 근거",
            "MCP 읽기",
            "오류 복구",
            "승인 및 보안",
            "프로젝트 평가",
        ]
        lines = [f"{i + 1}일차 (8시간): {topic}" for i, topic in enumerate(topics)]
        metrics = {"days": 10, "hours": 80}
    elif role == "Communication":
        lines = {
            "news": ["[초안] 가상 기술 공지 A/B 비교 검토 요청", "실제 최신 동향이 아니며 외부 발송하지 않음"],
            "meeting": ["[초안] 교육/운영 담당 후속 일정 확인 요청", "외부 API는 승인 전 사용하지 않음"],
            "voc": [
                "[초안] 접속/설치 문제 불편에 사과드립니다. 오류 유형과 환경 확인 후 안내하겠습니다.",
                "개인정보나 인증키를 요청하지 않음",
            ],
        }[kind]
    else:
        raise ValueError("등록되지 않은 역할")
    return TaskResult(role=role, title=role, lines=lines, evidence=ids, metrics=metrics)


def document(scenario, results):
    # Compose only observed task outputs, no model hallucinations.
    return TaskResult(
        role="Document",
        title=scenario.title,
        lines=["합성 자료 기반 검토용 보고서", f"전문 역할 {len(results)}개 결과 포함"],
        evidence=[e.id for e in scenario.evidence],
    )


def quality(scenario, results):
    valid = {e.id for e in scenario.evidence}
    if len(results) != len(scenario.roles) + 1 or set(r.role for r in results) != set(scenario.roles) | {"Document"}:
        raise ValueError("역할 결과 누락")
    for r in results:
        if not r.lines or not r.evidence or not set(r.evidence) <= valid:
            raise ValueError("근거 누락")
        if r.metrics.get("plan") is not None:
            p, a = r.metrics["plan"], r.metrics["actual"]
            if p != sum(x["plan"] for x in scenario.rows) or a != sum(x["actual"] for x in scenario.rows):
                raise ValueError("수치 불일치")
            if r.metrics["variance"] != p - a or r.metrics["rate"] != percent(a, p):
                raise ValueError("검산 실패")
        if scenario.kind == "kpi" and r.role == "Data Analyst":
            if r.metrics != {x["name"]: percent(x["actual"], x["plan"]) for x in scenario.rows}:
                raise ValueError("KPI 검산 실패")
        if scenario.kind == "voc" and r.role == "Data Analyst":
            if r.metrics != {
                **{x["name"]: x["count"] for x in scenario.rows},
                "total": sum(x["count"] for x in scenario.rows),
            }:
                raise ValueError("VOC 검산 실패")
    return ["필수 역할 결과 확인", "근거 ID 검증", "수치 재계산 및 출력 계약 확인", "외부 행동 없음"]
