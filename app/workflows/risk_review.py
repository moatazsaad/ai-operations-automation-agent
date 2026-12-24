"""The risk review orchestrator: detect -> prioritize -> analyze -> propose.

The *sequence* is fixed here in code; the model only does the analysis
step, one risk at a time, through the Reasoner protocol. That is what
makes the workflow reproducible, cost-bounded, and testable without a
model:

1. A run row is written as 'running' (audited) before anything else.
2. The deterministic register is built from one snapshot. Every risk is
   recorded in the run's findings - not only the ones analysed.
3. The top N risks are analysed sequentially, inside one overall time
   budget. A failure or timeout on one risk is recorded and the review
   moves on.
4. Each proposed action goes through action_service.propose_action(),
   which validates it against the risk and the same snapshot, and stores
   it as 'proposed' or audits why not.
5. The run is finished with a reasoning status:
     complete    - every selected risk was analysed
     partial     - some were
     unavailable - none were (e.g. the model provider is down)
   A review with reasoning unavailable still completes: the deterministic
   register is useful on its own, and no action is proposed without
   analysis.
   Each analysed finding also gets an evidence check (evidence_service):
   its analysis and stored actions run through the claim checker against
   a fact base read once per review. Approvers see that indicator, not
   the model's own confidence, which didn't track correctness (ch 18).

6. If any action was proposed and SLACK_OPS_CHANNEL is set, one Slack
   message says how many await approval - counts only, no names or model
   text. Sent once per review, after the run is stored; a Slack failure is
   audited and never fails the review.

Nothing here executes an action. Execution happens only on approval
(action_service.approve_action).
"""

import asyncio
import logging
import os
import time

from pydantic import ValidationError

from app.services import review_run_service, slack_service
from app.services.action_service import ProposedAction, propose_action
from app.services.audit_service import record_event
from app.services.evidence_service import check_analysis, has_supporting_lookup, snapshot_evidence
from app.services.fact_base_service import build_fact_base
from app.services.risk_service import detect_risks, load_snapshot, prioritize
from app.workflows.reasoners import Reasoner, ReasonerError

logger = logging.getLogger(__name__)

# Proposals beyond this per risk are ignored, so one verbose analysis
# can't flood the approval queue.
MAX_ACTIONS_PER_RISK = 3


def max_risks_default() -> int:
    return max(1, int(os.getenv("RISK_REVIEW_MAX_RISKS", "5")))


def timeout_seconds_default() -> float:
    # Kept under Nginx's proxy_read_timeout (120 s in deploy/nginx.conf.example),
    # because the review runs inside one HTTP request.
    return max(1.0, float(os.getenv("RISK_REVIEW_TIMEOUT_SECONDS", "90")))


async def run_risk_review(
    reasoner: Reasoner,
    *,
    actor: str,
    actor_role: str,
    max_risks: int | None = None,
    timeout_seconds: float | None = None,
    notifier=None,
) -> dict:
    """Run one review and return the stored run, including its findings."""
    max_risks = max_risks if max_risks is not None else max_risks_default()
    timeout_seconds = timeout_seconds if timeout_seconds is not None else timeout_seconds_default()

    # The service functions use blocking psycopg2; keep them off the event loop.
    run_id = await asyncio.to_thread(review_run_service.create_run, actor=actor, actor_role=actor_role)

    try:
        snapshot = await asyncio.to_thread(load_snapshot)
        # Build the whole ranked list before asking the model a single question.
        register = prioritize(detect_risks(snapshot))
    except Exception:
        logger.exception("Risk review %s failed while loading data", run_id)
        await asyncio.to_thread(
            review_run_service.finish_run, run_id, actor=actor, actor_role=actor_role, status="failed",
            reasoning_status="unavailable", findings=[], risk_count=0, analyzed_count=0,
            llm_calls=0, proposed_action_ids=[], error_code="data_unavailable",
        )
        return await asyncio.to_thread(review_run_service.get_run, run_id)

    # Read right after the snapshot. They are separate queries, so a write
    # landing in between can make them differ. Losing it costs only the
    # evidence indicator, never the review.
    try:
        facts = await asyncio.to_thread(build_fact_base)
    except Exception:
        logger.exception("Risk review %s: fact base unavailable; findings get no evidence check", run_id)
        facts = None

    # Keep a place for every risk, including those the model will never see.
    findings = [
        {"rank": rank, "risk": risk, "analysis_status": "not_selected", "analysis": None,
         "analysis_error": None, "proposed_action_ids": [], "evidence_check": None}
        for rank, risk in enumerate(register, start=1)
    ]
    # Spend the analysis budget on the highest priorities first.
    selected = findings[:max_risks]
    deadline = time.monotonic() + timeout_seconds
    proposed_ids: list[int] = []

    for finding in selected:
        risk = finding["risk"]
        # Each analysis gets only the time left from the shared budget.
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            finding["analysis_status"] = "skipped"
            finding["analysis_error"] = "Review time budget exhausted before this risk"
            continue

        try:
            analysis = await asyncio.wait_for(reasoner.analyze(risk), timeout=remaining)
        except asyncio.TimeoutError:
            error = "Analysis timed out"
        except ReasonerError as exc:
            error = str(exc)
        except Exception:
            logger.exception("Risk review %s: unexpected reasoner error on %s", run_id, risk["risk_key"])
            error = "Unexpected analysis error (see server log)"
        else:
            error = None

        if error is not None:
            finding["analysis_status"] = "failed"
            finding["analysis_error"] = error
            await asyncio.to_thread(
                record_event, "risk_analysis_failed", actor=actor, actor_role=actor_role, run_id=run_id,
                detail={"risk_key": risk["risk_key"], "error": error},
            )
            continue

        finding["analysis_status"] = "analyzed"
        finding["analysis"] = {
            "root_cause": analysis.root_cause,
            "evidence": analysis.evidence,
            "confidence": analysis.confidence,
        }
        await asyncio.to_thread(
            record_event, "risk_analyzed", actor=actor, actor_role=actor_role, run_id=run_id,
            detail={"risk_key": risk["risk_key"], "confidence": analysis.confidence,
                    "proposals_received": len(analysis.proposed_actions)},
        )

        stored: list[dict] = []
        for raw in analysis.proposed_actions[:MAX_ACTIONS_PER_RISK]:
            try:
                proposal = ProposedAction.model_validate(raw)
            except ValidationError:
                await asyncio.to_thread(
                    record_event, "action_proposal_invalid", actor=actor, actor_role=actor_role, run_id=run_id,
                    detail={"risk_key": risk["risk_key"], "reason": "Proposal was not a valid action object"},
                )
                continue
            # Validated against the same snapshot the risk came from, so
            # the proposal and the facts it was based on agree.
            action = await asyncio.to_thread(
                propose_action, run_id=run_id, risk=risk, proposal=proposal, snapshot=snapshot,
                actor=actor, actor_role=actor_role,
            )
            if action is not None:
                finding["proposed_action_ids"].append(action["id"])
                proposed_ids.append(action["id"])
                stored.append(action)

        finding["evidence_check"] = _evidence_check(run_id, risk, finding["analysis"], stored, reasoner, facts)

        # Add source records after checking the model. They must never count
        # toward the model's verified figures or overwrite the raw eval output.
        finding["analysis"]["evidence"] = snapshot_evidence(risk) + analysis.evidence

    # Count successful analyses separately from the number of risks we found.
    analyzed = sum(1 for f in selected if f["analysis_status"] == "analyzed")
    if not selected or analyzed == len(selected):
        reasoning_status = "complete"
    elif analyzed:
        reasoning_status = "partial"
    else:
        reasoning_status = "unavailable"

    await asyncio.to_thread(
        review_run_service.finish_run, run_id, actor=actor, actor_role=actor_role, status="completed",
        reasoning_status=reasoning_status, findings=findings, risk_count=len(register),
        analyzed_count=analyzed, llm_calls=getattr(reasoner, "llm_calls", 0),
        proposed_action_ids=proposed_ids,
    )

    if proposed_ids:
        critical = sum(1 for f in findings if f["risk"]["severity"] == "critical")
        await asyncio.to_thread(
            _notify_review, run_id, actor, actor_role, len(register), critical, len(proposed_ids),
            notifier or slack_service.post_message,
        )
    return await asyncio.to_thread(review_run_service.get_run, run_id)


def _evidence_check(run_id, risk, analysis, actions, reasoner, facts) -> dict | None:
    """The evidence indicator for one analysed finding, or None if it can't
    be computed. Only stored actions are checked: a rejected or duplicate
    proposal is never shown to an approver, so flags on it would point at
    text nobody sees."""
    if facts is None:
        return None
    # A reasoner that doesn't record tool calls (a test stub) can't say
    # whether it looked anything up; None leaves the level unaffected.
    calls = getattr(reasoner, "last_tool_calls", None)
    lookup_made = bool(calls) if isinstance(calls, list) else None
    try:
        supported = has_supporting_lookup(risk, calls) if lookup_made else None
        return check_analysis(risk, analysis, actions, lookup_made=lookup_made,
                              lookup_supported=supported, facts=facts)
    except Exception:
        # The checker is regex over model text; a bug in it must not cost
        # the review. The finding then shows no indicator.
        logger.exception("Risk review %s: evidence check failed on %s", run_id, risk["risk_key"])
        return None


def _notify_review(run_id, actor, actor_role, risk_count, critical_count, proposed_count, notifier) -> None:
    channel = slack_service.ops_channel()
    if channel is None:
        return
    text = slack_service.build_review_notification(run_id, risk_count, critical_count, proposed_count)
    try:
        notifier(channel, text)
    except Exception:
        logger.exception("Risk review %s: Slack notification failed", run_id)
        record_event("run_notification_failed", actor=actor, actor_role=actor_role, run_id=run_id,
                     detail={"channel": channel})
        return
    record_event("run_notified", actor=actor, actor_role=actor_role, run_id=run_id,
                 detail={"channel": channel, "proposed_count": proposed_count})
