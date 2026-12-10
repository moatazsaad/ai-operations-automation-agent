# Response models for the risk register and the risk review API. Each one
# mirrors, field for field, the dict built by the matching service function
# (risk_service, review_run_service, action_service, audit_service), and is
# mirrored by hand in frontend/src/lib/types.ts - change all three together.
from typing import Literal

from pydantic import BaseModel, Field


class Risk(BaseModel):
    risk_key: str
    risk_type: str
    severity: Literal["critical", "high", "medium", "low"]
    title: str
    summary: str
    item_name: str | None
    inventory_status: Literal["stockout", "low_stock"] | None
    current_stock: int | None
    reorder_point: int | None
    safety_stock: int | None
    recommended_order_quantity: int | None
    supplier_names: list[str]
    purchase_order_ids: list[int]
    qualified_suppliers: list[str]
    value_at_risk: float
    value_at_risk_basis: str
    urgency_days: int
    supplier_on_time_rate: float | None
    supplier_spend_share: float | None
    # Defaults to empty: runs stored before this field existed don't have it.
    data_quality_issues: list[str] = Field(default_factory=list)


class Analysis(BaseModel):
    root_cause: str
    evidence: list[str]
    confidence: Literal["low", "medium", "high"]


class FlaggedStatement(BaseModel):
    where: str
    text: str
    status: str
    sentence: str


class EvidenceCheck(BaseModel):
    level: Literal["conflicting", "limited", "checked"]
    reasons: list[str]
    figures_checked: int
    flagged: list[FlaggedStatement]
    flagged_total: int


class Finding(BaseModel):
    rank: int
    risk: Risk
    analysis_status: Literal["analyzed", "failed", "skipped", "not_selected"]
    analysis: Analysis | None
    analysis_error: str | None
    proposed_action_ids: list[int]
    # None for runs stored before Phase 3 stage 6 (and for unanalysed risks).
    evidence_check: EvidenceCheck | None = None


class RunSummary(BaseModel):
    id: int
    status: Literal["running", "completed", "failed"]
    reasoning_status: Literal["pending", "complete", "partial", "unavailable"]
    triggered_by: str
    started_at: str
    finished_at: str | None
    risk_count: int
    analyzed_count: int
    llm_calls: int
    error_code: str | None


class Action(BaseModel):
    id: int
    run_id: int
    risk_key: str
    action_type: str
    title: str
    rationale: str
    params: dict
    status: Literal["proposed", "approved", "executed", "failed", "rejected"]
    created_at: str
    decided_by: str | None
    decided_role: str | None
    decided_at: str | None
    decision_note: str | None
    executed_at: str | None
    outcome: dict | None
    error_message: str | None


class RunDetail(RunSummary):
    findings: list[Finding]
    actions: list[Action]


class AuditEvent(BaseModel):
    id: int
    occurred_at: str
    run_id: int | None
    action_id: int | None
    event_type: str
    actor: str
    actor_role: str
    detail: dict


class DecisionRequest(BaseModel):
    note: str | None = Field(default=None, max_length=500)
