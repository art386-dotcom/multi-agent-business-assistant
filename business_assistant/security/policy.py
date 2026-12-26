"""No network or arbitrary execution tools exist in this release."""

import hashlib
import json
import re

POLICY_VERSION = "local-v1"
ALLOWED = frozenset({"read_synthetic", "calculate", "retrieve_local", "draft", "export_local"})


def digest(value):
    return hashlib.sha256(
        json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def authorize(tool):
    if tool not in ALLOWED:
        raise PermissionError("허용되지 않은 도구")


def redact(text):
    # Limited sentinel masking; not a comprehensive DLP solution.
    text = re.sub(r"(?i)\bBearer\s+[a-z0-9._~-]+", "[MASKED]", text)
    text = re.sub(r"(?i)\b(?:sk-(?:proj-)?[a-z0-9_-]{12,}|gh[pousr]_[a-z0-9]{12,})\b", "[MASKED]", text)
    return re.sub(r"(?i)(?:api[_-]?key|authorization|token)\s*[:=]\s*[^\s,;]+", "[MASKED]", text)


def safe_cell(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + value
    return value
