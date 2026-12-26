from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

Role = Literal["Research", "Data Analyst", "Finance", "Audit", "Planning", "Education", "Document", "Communication"]
Status = Literal["PENDING", "PAUSED", "RUNNING", "FAILED", "CANCELLED", "AWAITING_APPROVAL", "REJECTED", "COMPLETED"]


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Evidence(Strict):
    id: str
    text: str
    source: str
    revision: str = "synthetic-v1"


class TaskResult(Strict):
    role: Role
    title: str
    lines: list[str]
    evidence: list[str]
    metrics: dict[str, int | float | str] = Field(default_factory=dict)


class Scenario(Strict):
    id: str
    title: str
    description: str
    roles: list[Role]
    evidence: list[Evidence]
    rows: list[dict[str, str | int]] = Field(default_factory=list)
    kind: str


class Request(Strict):
    scenario_id: str
    fault: str = "none"
    max_calls: int = Field(default=16, ge=1, le=30)
    owner: str = Field(min_length=1, max_length=100)


class Report(Strict):
    scenario_id: str
    title: str
    facts: list[TaskResult]
    qa: list[str]
    evidence: list[Evidence]
    provider: str = "Offline / deterministic"
