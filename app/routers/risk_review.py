# The risk review API under /api/risk-review/... Mounted in app/main.py with a
# blanket require_authenticated dependency, so every route needs a session
# (or the service key). Reads are open to every authenticated role,
# including the read-only demo account. Anything that spends model calls or
# changes state - starting a review, approving, rejecting - additionally
# requires the operator role.
#
# No business logic lives here: routes call app.workflows.risk_review and
# the services, and translate their exceptions into HTTP status codes.
import asyncio

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from app.routers.risk_models import Action, AuditEvent, DecisionRequest, RunDetail, RunSummary
from app.security import (
    ACTION_DECISION_LIMIT,
    METRICS_READ_LIMIT,
    RISK_REVIEW_LIMIT,
    Principal,
    limiter,
    require_operator,
)
from app.services import action_service, audit_service, review_run_service
from app.services.action_service import ActionConflict, ActionNotFound
from app.services.review_run_service import RunNotFound
from app.workflows.reasoners import LlmReasoner, Reasoner
from app.workflows.risk_review import run_risk_review

router = APIRouter(prefix="/api/risk-review", tags=["risk-review"])

ACTION_STATUSES = {"proposed", "approved", "executed", "failed", "rejected"}


def get_reasoner(request: Request) -> Reasoner:
    """The model-backed reasoner, always on the READ-ONLY MCP connection.

    A dependency rather than a direct construction so tests can swap in a
    stub with app.dependency_overrides.
    """
    # Even an operator starts the analyst with read-only tools.
    server = getattr(request.app.state, "mcp_server_read_only", None)
    if server is None:
        raise HTTPException(status_code=503, detail="The agent is not available")
    return LlmReasoner(server)


def _run_detail(run_id: int) -> dict:
    run = review_run_service.get_run(run_id)
    run["actions"] = sorted(action_service.list_actions(run_id=run_id), key=lambda a: a["id"])
    return run


# --- Starting a review -----------------------------------------------------
# async: it awaits the model. The orchestrator keeps its blocking database
# calls off the event loop with asyncio.to_thread.
#
# Parameter order matters: require_operator is resolved before
# get_reasoner, so a demo caller gets 403, not a 503 about the agent.


@router.post("/runs", response_model=RunDetail)
@limiter.limit(RISK_REVIEW_LIMIT)
async def start_review(
    request: Request,
    principal: Principal = Depends(require_operator),
    reasoner: Reasoner = Depends(get_reasoner),
):
    # Use the signed-in identity for the audit trail.
    run = await run_risk_review(reasoner, actor=principal.subject, actor_role=principal.role)
    # Read the actions in a thread for the same reason the orchestrator does.
    return await asyncio.to_thread(_run_detail, run["id"])


# --- Reads -----------------------------------------------------------------------
# Plain def: blocking psycopg2 calls run in FastAPI's threadpool.


@router.get("/runs", response_model=list[RunSummary])
@limiter.limit(METRICS_READ_LIMIT)
def list_reviews(request: Request, limit: int = Query(20, ge=1, le=100)):
    return review_run_service.list_runs(limit=limit)


@router.get("/runs/{run_id}", response_model=RunDetail)
@limiter.limit(METRICS_READ_LIMIT)
def get_review(request: Request, run_id: int):
    try:
        return _run_detail(run_id)
    except RunNotFound:
        raise HTTPException(status_code=404, detail="Risk review not found") from None


@router.get("/actions", response_model=list[Action])
@limiter.limit(METRICS_READ_LIMIT)
def list_proposed_actions(
    request: Request,
    status: str | None = Query(None),
    limit: int = Query(100, ge=1, le=500),
):
    if status is not None and status not in ACTION_STATUSES:
        raise HTTPException(status_code=422, detail="Unknown action status")
    return action_service.list_actions(status=status, limit=limit)


@router.get("/audit", response_model=list[AuditEvent])
@limiter.limit(METRICS_READ_LIMIT)
def list_audit_events(
    request: Request,
    run_id: int | None = Query(None),
    action_id: int | None = Query(None),
    limit: int = Query(100, ge=1, le=500),
):
    return audit_service.list_events(run_id=run_id, action_id=action_id, limit=limit)


# --- Decisions ------------------------------------------------------------------------
# Operator only. 409 when the action has already been decided: that is
# what a double-click, a second tab, or a replayed request gets, and
# nothing is executed twice (see action_service.approve_action).


def _decide(decision, action_id: int, principal: Principal, body: DecisionRequest | None):
    try:
        return decision(action_id, actor=principal.subject, actor_role=principal.role,
                        note=body.note if body else None)
    except ActionNotFound:
        raise HTTPException(status_code=404, detail="Action not found") from None
    except ActionConflict as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from None


@router.post("/actions/{action_id}/approve", response_model=Action)
@limiter.limit(ACTION_DECISION_LIMIT)
def approve(
    request: Request,
    action_id: int,
    body: DecisionRequest | None = None,
    principal: Principal = Depends(require_operator),
):
    return _decide(action_service.approve_action, action_id, principal, body)


@router.post("/actions/{action_id}/reject", response_model=Action)
@limiter.limit(ACTION_DECISION_LIMIT)
def reject(
    request: Request,
    action_id: int,
    body: DecisionRequest | None = None,
    principal: Principal = Depends(require_operator),
):
    return _decide(action_service.reject_action, action_id, principal, body)
