"""Controlled failure injection, never an external API."""


class LabFault(RuntimeError):
    def __init__(self, code):
        self.code = code
        super().__init__(code)


RETRYABLE = {"api_429", "timeout", "mcp_timeout"}
FAULTS = {
    "none": "정상",
    "api_401": "인증 오류 (모의)",
    "api_429": "첫 호출 제한 (모의)",
    "timeout": "첫 호출 타임아웃 (모의)",
    "mcp_timeout": "MCP 타임아웃 (모의)",
    "schema": "응답 구조 오류 (모의)",
    "loop": "반복 한도 (모의)",
    "evidence": "근거 누락 (모의)",
    "persistent": "반복 실패 (모의)",
}


def check_fault(fault, attempt):
    if fault in RETRYABLE and attempt == 0:
        raise LabFault(fault)
    if fault in {"api_401", "schema", "loop", "persistent"}:
        raise LabFault(fault)
