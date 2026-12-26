"""Dependency-injected proposal contract; no external transport is bundled.

The model can propose narrative text only; trusted calculations and workflow
actions remain outside the provider. The proposal is never automatically executed.
"""

from typing import Callable

from pydantic import Field

from business_assistant.schemas import Strict
from business_assistant.security.policy import redact


class Proposal(Strict):
    summary: str = Field(min_length=1, max_length=2000)
    citations: list[str] = Field(min_length=1, max_length=20)


def propose(transport: Callable, question, evidence, *, allow_external=False):
    if not allow_external:
        raise PermissionError("외부 모델 호출 미승인")
    if not isinstance(question, str) or not 1 <= len(question) <= 400 or redact(question) != question:
        raise ValueError("질문 형식·비밀키 검사 실패")
    # A caller may inject a transport; it must be reviewed separately.
    if not 1 <= len(evidence) <= 20 or any(len(e.text) > 2000 or redact(e.text) != e.text for e in evidence):
        raise ValueError("근거 범위 또는 비밀키 검사 실패")
    ids = {e.id for e in evidence}
    if len(ids) != len(evidence):
        raise ValueError("중복 근거")
    payload = {"question": question, "untrusted_evidence": [{"id": e.id, "text": e.text} for e in evidence]}
    try:
        result = Proposal.model_validate(transport(payload))
    except Exception:
        raise ValueError("모델 응답 계약 오류") from None
    if not set(result.citations) <= ids or redact(result.summary) != result.summary:
        raise ValueError("근거 범위 또는 비밀키 검사 실패")
    return result
