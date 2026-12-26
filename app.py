import json
import secrets
from pathlib import Path

import streamlit as st

from business_assistant.agents.registry import ROLES
from business_assistant.catalog import all_scenarios, get_scenario
from business_assistant.providers.mock import FAULTS
from business_assistant.rag.documents import load_document, search
from business_assistant.schemas import Request
from business_assistant.service import run, start
from business_assistant.storage.accounts import Profiles
from business_assistant.storage.db import Store
from business_assistant.tools.exporters import export, markdown

st.set_page_config(page_title="Business Agent Control Center", page_icon="◈", layout="wide")
st.markdown(
    """<style>
[data-testid="stAppViewContainer"] {background:#f8fafc}
[data-testid="stSidebar"] {background:#e8eff1}
.block-container {padding-top:2rem;max-width:1260px}
h1,h2,h3 {letter-spacing:-.035em}
[data-testid="stMetric"] {background:white;border:1px solid #dbe4e8;border-radius:12px;padding:14px}
</style>""",
    unsafe_allow_html=True,
)
if "owner" not in st.session_state:
    st.session_state.owner = secrets.token_hex(24)
store = Store(Path(".local") / "runs.sqlite")
profiles = Profiles(Path(".local") / "profiles.sqlite")
scenarios = all_scenarios()
with st.sidebar:
    st.markdown("### ◈ Business Agent")
    st.caption("Enterprise Agent Control Center")
    menu = st.radio(
        "메뉴", ["업무 시작", "실행 센터", "근거 및 승인", "실습 오류 분석", "시스템 안내", "문서 검색 실습"]
    )
    st.caption("v0.3.0 · 로컬 교육용")
    with st.expander("로컬 프로필 (선택)"):
        if st.session_state.get("profile_active"):
            st.success("프로필 로그인 완료")
            if st.button("로그아웃"):
                st.session_state.owner = secrets.token_hex(24)
                st.session_state.profile_active = False
                st.rerun()
        else:
            st.caption("별칭과 비밀번호로 재시작 후 기존 실행 기록에 접근합니다. 실제 회사 계정 사용 금지.")
            with st.form("profile", clear_on_submit=True):
                mode = st.radio("프로필", ["로그인", "새 프로필"])
                alias = st.text_input("별칭")
                password = st.text_input("비밀번호 (12자 이상)", type="password")
                if st.form_submit_button("확인"):
                    try:
                        identity = (
                            profiles.register(alias, password)
                            if mode == "새 프로필"
                            else profiles.login(alias, password)
                        )
                        if identity:
                            st.session_state.owner = identity
                            st.session_state.profile_active = True
                            st.rerun()
                        else:
                            st.error("로그인 실패 또는 잠시 차단")
                    except ValueError as e:
                        st.error(str(e))
    owner = st.session_state.owner
    st.divider()
    st.success("Offline · 외부 API 미사용")
    st.caption("가상 데이터 전용 · 로컬 단일 사용자")
    history = store.list(owner)
    st.caption(f"현재 세션 실행 {len(history)}건")
    if history:
        ids = [r["id"] for r in history]
        selected = st.selectbox(
            "실행 선택",
            ids,
            format_func=lambda x: next(f"{r['scenario']} · {r['status']}" for r in history if r["id"] == x),
        )
    else:
        selected = None
row = store.get(selected, owner) if selected else None
if menu == "업무 시작":
    st.title("기업 업무 자동화")
    st.write("전문 역할을 선택적으로 실행하고, 근거와 수치를 검증한 뒤 결과물을 승인합니다.")
    a, b, c = st.columns(3)
    a.metric("전문 역할", "10")
    b.metric("업무 시나리오", "12")
    c.metric("실제 외부 호출", "0")
    left, right = st.columns([1.15, 1])
    with left:
        st.subheader("새 업무")
        scenario_id = st.selectbox(
            "업무 시나리오", [s.id for s in scenarios], format_func=lambda x: f"{x} · {get_scenario(x).title}"
        )
        sc = get_scenario(scenario_id)
        st.write(sc.description)
        fault = st.selectbox("오류 재현 모드", list(FAULTS), format_func=lambda x: FAULTS[x])
        budget = st.slider("최대 작업 호출 수", 1, 30, 16)
        st.caption("입력은 등록된 합성 시나리오만 지원합니다.")
        staged = st.checkbox("단계별 실행 (체크포인트 실습)")
        if st.button("업무 실행", type="primary", width="stretch"):
            try:
                with st.spinner("LangGraph 실행 및 품질 검증 중"):
                    id = start(
                        store,
                        Request(scenario_id=scenario_id, fault=fault, max_calls=budget, owner=owner),
                        staged=staged,
                    )
                st.session_state.last_run = id
                st.rerun()
            except PermissionError as e:
                st.error(str(e))
    with right:
        st.subheader("예정 실행 흐름")
        st.markdown("**Supervisor** → " + " · ".join(sc.roles))
        st.markdown("→ **Document → QA → 승인**")
        st.write("전문 역할은 독립적으로 병렬 실행됩니다.")
        st.subheader("입력 자료")
        for e in sc.evidence:
            with st.expander(e.source):
                st.write(e.text)
                st.caption(e.id)
        if sc.rows:
            st.dataframe(sc.rows, hide_index=True, width="stretch")
    if row:
        st.info(f"최근 선택 실행: {row['scenario']} · {row['status']} — 왼쪽 메뉴에서 결과 확인")
elif menu == "실행 센터":
    st.title("실행 센터")
    if not row:
        st.info("업무 시작에서 시나리오를 실행하세요.")
    else:
        events = json.loads(row["events"])
        a, b, c = st.columns(3)
        a.metric(
            "상태",
            {
                "PENDING": "대기",
                "PAUSED": "단계 대기",
                "RUNNING": "실행 중",
                "AWAITING_APPROVAL": "승인 대기",
                "COMPLETED": "완료",
                "FAILED": "실패",
                "REJECTED": "거절",
                "CANCELLED": "취소",
            }.get(row["status"], row["status"]),
        )
        b.metric("작업 이벤트", len(events))
        c.metric("모의 작업 호출", sum(e.get("attempts", 0) for e in events))
        st.subheader("실행 기록")
        st.dataframe(events, hide_index=True, width="stretch")
        if row["decision"]:
            st.write("결정/오류:", row["decision"])
        st.caption("외부 호출 0. 단계별 체크포인트에 이벤트 저장.")
        if row["status"] in {"PENDING", "PAUSED", "RUNNING", "AWAITING_APPROVAL"}:
            if st.button("선택 실행 취소"):
                try:
                    store.cancel(selected, owner)
                    st.rerun()
                except PermissionError as e:
                    st.error(str(e))
        if row["status"] in {"PENDING", "PAUSED"}:
            if st.button("다음 단계 실행", type="primary"):
                try:
                    run(store, selected, owner, staged=True)
                    st.rerun()
                except PermissionError as e:
                    st.error(str(e))
            if st.button("남은 단계 모두 실행"):
                try:
                    run(store, selected, owner)
                    st.rerun()
                except PermissionError as e:
                    st.error(str(e))
        if row["status"] == "RUNNING":
            st.warning("이전 프로세스 중단으로 실행이 멈췄음을 확인한 경우에만 복구하세요.")
            if st.button("중단된 작업 복구 (체크포인트부터)"):
                try:
                    store.recover(selected, owner)
                    run(store, selected, owner)
                    st.rerun()
                except PermissionError as e:
                    st.error(str(e))
elif menu == "근거 및 승인":
    st.title("근거 및 승인 센터")
    if not row or not row["report"]:
        st.info("검증된 보고서가 있는 실행을 선택하세요.")
    else:
        report = json.loads(row["report"])
        col1, col2 = st.columns([1.4, 1])
        with col1:
            st.markdown(markdown(report))
        with col2:
            st.subheader("독립 검증")
            for q in report["qa"]:
                st.success(q)
            st.write("승인 대상: 로컬 파일 다운로드 허용")
            st.code((row["action_hash"] or "")[:24] + "…")
            st.caption("실제 외부 발송·게시·결제 기능 없음.")
            if row["status"] == "AWAITING_APPROVAL":
                a, b = st.columns(2)
                if a.button("승인", type="primary", width="stretch"):
                    try:
                        store.decide(selected, owner, row["action_hash"], "approve")
                        st.rerun()
                    except PermissionError as e:
                        st.error(str(e))
                if b.button("거절", width="stretch"):
                    try:
                        store.decide(selected, owner, row["action_hash"], "reject")
                        st.rerun()
                    except PermissionError as e:
                        st.error(str(e))
            elif row["status"] == "COMPLETED":
                st.success("승인 완료 · 다운로드 가능")
                try:
                    approved = store.approved_report(selected, owner)
                except PermissionError as e:
                    st.error(str(e))
                    st.stop()
                kind = st.selectbox("결과물 형식", ["md", "xlsx", "docx", "csv", "json", "pptx", "pdf"])
                if kind == "pdf":
                    st.caption("PDF 한글 표시에는 뷰어 CID 폰트 지원이 필요합니다.")
                st.download_button(
                    "결과물 다운로드", data=export(approved, kind), file_name=f"{report['scenario_id']}.{kind}"
                )
            else:
                st.warning(f"다운로드 불가: {row['status']}")
elif menu == "실습 오류 분석":
    st.title("실습 오류 분석")
    st.write("오류 모드를 선택해 구조화된 실패 보고와 복구 흐름을 비교합니다.")
    show = [
        {"code": k, "현상": v, "코칭": "시나리오를 다시 확인 후 정상 모드로 비교" if k != "none" else "정상 경로 확인"}
        for k, v in FAULTS.items()
    ]
    st.dataframe(show, hide_index=True, width="stretch")
    if row:
        st.subheader("선택 실행의 진단 자료")
        diagnostic = {
            "project": "Multi-Agent Business Assistant",
            "scenario": row["scenario"],
            "status": row["status"],
            "error": row["decision"] if row["status"] == "FAILED" else None,
            "decision": row["decision"] if row["status"] in {"COMPLETED", "REJECTED"} else None,
            "events": json.loads(row["events"]),
            "synthetic": True,
        }
        st.json(diagnostic)
        st.download_button(
            "코칭용 진단 JSON", data=json.dumps(diagnostic, ensure_ascii=False, indent=2), file_name="diagnostic.json"
        )
        st.caption("AI Agent Lab Coach로 자동 연계하지 않습니다. 독립 검토용 JSON입니다.")
elif menu == "문서 검색 실습":
    st.title("로컬 문서 검색 실습")
    st.write("합성 UTF-8 TXT, MD, CSV 파일 또는 내장 샘플에서 근거를 검색합니다.")
    st.caption("파일 1개 · 최대 256 KiB · TF-IDF 희소 벡터 코사인 검색 · 외부 호출 없음")
    st.warning("개인정보·기업 기밀·인증키가 포함된 자료는 업로드하지 마세요. 범용 비밀 식별기는 아닙니다.")
    upload = st.file_uploader("합성 실습 문서", type=["txt", "md", "csv"], key="document-" + owner)
    try:
        chunks = (
            load_document(upload.name, upload.getvalue())
            if upload
            else load_document(
                "sample-budget.txt",
                "가상 예산 규정: 집행률은 실적을 계획으로 나누어 계산한다.\n미집행액은 절감액으로 확정하지 않는다. 외부 전송에는 사전 승인이 필요하다.".encode(),
            )
        )
        st.caption(f"검색 가능한 청크: {len(chunks)}개 · 현재 문서만 검색")
        query = st.text_input("검색어", "집행률")
        if st.button("근거 검색", type="primary"):
            hits = search(chunks, query, {c.id for c in chunks})
            if not hits:
                st.info("일치 근거 없음")
            for chunk, score in hits:
                st.subheader(chunk.source)
                st.caption(f"근거 ID {chunk.id} | 문자 위치 {chunk.offset} | 유사도 {score:.3f}")
                st.text(chunk.text)
    except ValueError as e:
        st.error(str(e))
    st.caption("검색 내용은 실행 지시가 아니며 보고서에 자동 합성되지 않습니다. 파일은 별도 저장하지 않습니다.")
else:
    st.title("시스템 안내")
    st.write("LangGraph · Python · Streamlit · SQLite")
    st.subheader("전문 역할")
    st.dataframe([{"Agent": r} for r in ROLES], hide_index=True, width="stretch")
    st.warning(
        "로컬 단일 사용자 교육 도구입니다. 기업 RBAC·SSO, 암호화 저장, 다중 테넌트, 실제 외부 MCP·LLM은 후속 개발 대상입니다. 취소는 단계 경계에서 확인합니다."
    )
    st.write(
        "로컬 프로필 로그인 시 기존 실행 기록과 체크포인트를 다시 조회할 수 있습니다. 게스트는 현재 세션에만 접근 가능합니다."
    )
