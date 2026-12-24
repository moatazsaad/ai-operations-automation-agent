"""The closed action catalog, proposal validation, and the approval gate.

A model never names a function to run. It proposes an `action_type` from
ACTION_CATALOG plus parameters; this module decides whether that proposal
is allowed to exist, and - after a human approves it - executes it.

Three guarantees live here:

1. **Closed catalog.** Unknown types are rejected. Each type has a strict
   Pydantic params model (unknown fields rejected, lengths capped), a set
   of risk types it applies to, and a validator that checks every entity
   against the risk it was proposed for and against current data.
2. **Code computes, the model doesn't.** A requisition's quantity is
   recomputed and the model's number is overridden (the correction is
   recorded). An alternative supplier must come from
   risk_service.qualified_suppliers(). PO ids must be currently delayed and
   belong to the named supplier. An escalation's subject and body are
   written from the snapshot; the model only chooses what to ask for.
3. **One approval, one execution.** approve_action() claims the row with a
   conditional UPDATE (`WHERE status = 'proposed'`). Postgres serialises
   concurrent updates to the same row, so exactly one caller wins the
   claim; every other caller gets ActionConflict and nothing runs. The
   claim commits *before* execution, so a slow executor can't open a window
   for a second approval. Execution re-validates against current data
   first, so an action whose problem has gone away fails as stale instead
   of running.

What this module deliberately does not do: check roles. Services know
nothing about HTTP or roles (CONTRIBUTING.md); the router enforces operator-only
access with require_operator. The actor and role passed in here are
recorded, not trusted.

Execution effects are documents and a Slack message only. Nothing here
sends email or writes to purchase_orders: the requisition and sourcing
recommendation are documents for the ERP, which stays the system of record.
"""

import json
import logging
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Callable, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from app.database.db import get_connection
from app.services import risk_service, slack_service
from app.services.audit_service import record_event
from app.services.risk_service import (
    INVENTORY_DELAYED_INBOUND,
    INVENTORY_RISK_TYPES,
    PO_CRITICALLY_OVERDUE,
    SUPPLIER_UNRELIABLE,
)

logger = logging.getLogger(__name__)

# Documents produced by executed actions. Filenames are built only from
# the integer action id and the catalog type name - never from model text.
ACTIONS_DIR = Path("reports") / "actions"

ALL_RISK_TYPES = INVENTORY_RISK_TYPES | {SUPPLIER_UNRELIABLE, PO_CRITICALLY_OVERDUE}


# --- Errors ---------------------------------------------------------------------


class ProposalRejected(Exception):
    """A proposal that may not become an action. The message is safe to
    record and show - it never contains model output beyond identifiers."""


class ActionNotFound(Exception):
    pass


class ActionConflict(Exception):
    """The action is not in a state that allows this decision."""

    def __init__(self, current_status: str):
        super().__init__(f"Action is already {current_status}")
        self.current_status = current_status


class ExecutionError(Exception):
    """An expected execution failure with a message safe to store."""


# --- Proposal and parameter models ----------------------------------------------


class ProposedAction(BaseModel):
    """What a reasoner hands over. Everything in it is untrusted."""

    model_config = ConfigDict(extra="forbid")

    action_type: str = Field(max_length=64)
    params: dict
    rationale: str = Field(min_length=1, max_length=1000)


class _Params(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


EscalationRequest = Literal["confirm_new_date", "explain_delay", "expedite"]


class EscalateSupplierDelayParams(_Params):
    """The model picks the supplier, the POs and what to ask for. The
    subject and body are written by code from the snapshot (derived
    params): live and eval drafts written by the model called one late PO
    "a consistent delay" and claimed impacts the data doesn't show
    (ch 18 §8.2)."""

    supplier_name: str = Field(min_length=1, max_length=200)
    purchase_order_ids: list[int] = Field(min_length=1, max_length=20)
    request: EscalationRequest = Field(
        description="What to ask the supplier: confirm_new_date, explain_delay, or expedite. "
                    "The email text is written by the system from the purchase order data.",
    )


class RaiseReorderRequisitionParams(_Params):
    item_name: str = Field(min_length=1, max_length=200)
    quantity: int = Field(ge=1, le=1_000_000)
    justification: str = Field(min_length=1, max_length=1000)
    suggested_supplier: str | None = Field(default=None, max_length=200)


class RecommendAlternativeSupplierParams(_Params):
    item_name: str = Field(min_length=1, max_length=200)
    current_supplier_name: str = Field(min_length=1, max_length=200)
    alternative_supplier_name: str = Field(min_length=1, max_length=200)


class FlagSupplierForReviewParams(_Params):
    supplier_name: str = Field(min_length=1, max_length=200)
    reason: str = Field(min_length=1, max_length=1000)


class NotifyOperationsChannelParams(_Params):
    """No parameters: the posted text is built from the risk (see _execute_notify)."""


@dataclass
class ValidatedAction:
    action_type: str
    title: str
    rationale: str
    params: dict
    dedupe_key: str
    corrections: list[str] = field(default_factory=list)


# --- Validators ---------------------------------------------------------------------
# Each takes (risk, params model, snapshot) and returns (title, params dict,
# corrections), or raises ProposalRejected. `risk` is the deterministic
# risk the action was proposed for - entities must match it, not just exist.


def _delayed_pos(snapshot: dict) -> dict[int, dict]:
    return {po["purchase_order_id"]: po for po in snapshot["open_purchase_orders"] if po["is_delayed"]}


def _inventory_item(snapshot: dict, item_name: str) -> dict:
    for item in snapshot["inventory"]:
        if item["item_name"] == item_name:
            return item
    raise ProposalRejected(f"{item_name} is no longer at or below its reorder point")


def _validate_escalation(risk, p: EscalateSupplierDelayParams, snapshot):
    if p.supplier_name not in risk["supplier_names"]:
        raise ProposalRejected("Supplier is not implicated in this risk")
    delayed = _delayed_pos(snapshot)
    # If the model lists a PO twice, mention it only once in the draft.
    ids = sorted(set(p.purchase_order_ids))
    for po_id in ids:
        po = delayed.get(po_id)
        if po is None:
            raise ProposalRejected(f"PO #{po_id} is not currently delayed")
        if po["supplier_name"] != p.supplier_name:
            raise ProposalRejected(f"PO #{po_id} belongs to a different supplier")
        if po_id not in risk["purchase_order_ids"]:
            raise ProposalRejected(f"PO #{po_id} is not part of this risk")
    params = p.model_dump()
    params["purchase_order_ids"] = ids
    params["subject"], params["body"] = _escalation_text(p.supplier_name, [delayed[i] for i in ids], p.request)
    label = ", ".join(f"#{i}" for i in ids)
    return f"Escalate delay to {p.supplier_name} (PO {label})", params, []


_REQUEST_TEXT = {
    "confirm_new_date": ("please confirm a new delivery date",
                         "Could you please confirm a new delivery date for {each}?"),
    "explain_delay": ("please explain the delay",
                      "Could you please let us know the reason for the delay and the current status of {each}?"),
    "expedite": ("request to expedite",
                 "Could you please let us know whether {these} can be expedited, and the earliest date you "
                 "can deliver?"),
}


def _escalation_text(supplier: str, pos: list[dict], request: str) -> tuple[str, str]:
    """Subject and body from snapshot rows only: PO ids, items, expected
    dates and days late, stated "as of" the snapshot date so the text stays
    true after approval. No model text, and no claims beyond the rows: no
    impact, no pattern, no deadline, no consequence."""
    # Every PO here is delayed, so expected + days_late is the snapshot's
    # CURRENT_DATE (risk_service.load_snapshot computes days_late from it).
    first = pos[0]
    as_of = date.fromisoformat(first["expected_delivery_date"]) + timedelta(days=first["days_late"])
    plural = len(pos) > 1
    label = ", ".join(f"#{po['purchase_order_id']}" for po in pos)
    summary, ask = _REQUEST_TEXT[request]
    subject = f"Purchase order{'s' if plural else ''} {label} past expected delivery date - {summary}"
    lines = [
        f"- PO #{po['purchase_order_id']}: {po['item_name']}, expected {po['expected_delivery_date']}, "
        f"{po['days_late']} day{'s' if po['days_late'] != 1 else ''} past the expected date"
        for po in pos
    ]
    body = (
        f"Hello {supplier},\n\n"
        f"As of {as_of.isoformat()}, our records show the following purchase "
        f"order{'s' if plural else ''} as not yet delivered:\n\n"
        + "\n".join(lines) + "\n\n"
        + ask.format(each="each of these orders" if plural else "this order",
                     these="these orders" if plural else "this order")
        + "\n\nThank you."
    )
    return subject, body


def _validate_requisition(risk, p: RaiseReorderRequisitionParams, snapshot):
    if p.item_name != risk["item_name"]:
        raise ProposalRejected("Item does not match this risk")
    item = _inventory_item(snapshot, p.item_name)
    if p.suggested_supplier is not None and p.suggested_supplier not in risk_service.qualified_suppliers(
        snapshot, p.item_name
    ):
        raise ProposalRejected("Suggested supplier is not qualified for this item")

    # Get the quantity from inventory even when the model supplied a number.
    quantity = risk_service.recommended_order_quantity(item)
    if quantity is None:
        # The quantity is always computed by code; with no safety stock
        # there is nothing to compute it from, and the model's number
        # would be a guess.
        raise ProposalRejected("Safety stock is missing for this item, so the order quantity can't be computed")
    corrections = []
    if p.quantity != quantity:
        corrections.append(f"quantity {p.quantity} replaced by computed recommendation {quantity}")
    params = p.model_dump()
    params["quantity"] = quantity
    return f"Raise requisition: {quantity} x {p.item_name}", params, corrections


def _validate_alternative_supplier(risk, p: RecommendAlternativeSupplierParams, snapshot):
    if p.item_name != risk["item_name"]:
        raise ProposalRejected("Item does not match this risk")
    if p.current_supplier_name not in risk["supplier_names"]:
        raise ProposalRejected("Current supplier has no delayed purchase order for this item")
    if p.alternative_supplier_name == p.current_supplier_name:
        raise ProposalRejected("Alternative supplier is the same as the current supplier")
    if p.alternative_supplier_name not in risk_service.qualified_suppliers(snapshot, p.item_name):
        raise ProposalRejected("Alternative supplier is not qualified for this item")
    title = f"Source {p.item_name} from {p.alternative_supplier_name} instead of {p.current_supplier_name}"
    return title, p.model_dump(), []


def _validate_flag(risk, p: FlagSupplierForReviewParams, snapshot):
    if p.supplier_name not in risk["supplier_names"]:
        raise ProposalRejected("Supplier is not implicated in this risk")
    return f"Flag {p.supplier_name} for supplier review", p.model_dump(), []


def _validate_notify(risk, p: NotifyOperationsChannelParams, snapshot):
    # A proposal that can only fail is noise for the approver.
    if slack_service.ops_channel() is None:
        raise ProposalRejected("SLACK_OPS_CHANNEL is not configured")
    return f"Notify operations channel: {risk['title']}", p.model_dump(), []


# --- Executors --------------------------------------------------------------------------
# Each takes (action_id, params dict, risk, actor, notifier) and returns an
# outcome dict. They run only after a successful claim.


def _write_document(action_id: int, action_type: str, text: str) -> str:
    ACTIONS_DIR.mkdir(parents=True, exist_ok=True)
    path = ACTIONS_DIR / f"action_{int(action_id)}_{action_type}.md"
    path.write_text(text, encoding="utf-8")
    return str(path)


def _execute_escalation(action_id, params, risk, actor, notifier):
    ids = ", ".join(f"#{i}" for i in params["purchase_order_ids"])
    text = (
        f"# Supplier escalation draft\n\n"
        f"- To: {params['supplier_name']}\n"
        f"- Purchase orders: {ids}\n"
        f"- Risk: {risk['title']}\n"
        f"- Approved by: {actor}\n\n"
        f"**Subject:** {params['subject']}\n\n{params['body']}\n\n"
        f"_Draft only - not sent. Send through the normal supplier channel._\n"
    )
    return {"document_path": _write_document(action_id, "escalate_supplier_delay", text), "sent": False}


def _execute_requisition(action_id, params, risk, actor, notifier):
    supplier = params.get("suggested_supplier") or "buyer to select"
    text = (
        f"# Purchase requisition\n\n"
        f"- Item: {params['item_name']}\n"
        f"- Quantity: {params['quantity']}\n"
        f"- Suggested supplier: {supplier}\n"
        f"- Risk: {risk['title']}\n"
        f"- Approved by: {actor}\n\n"
        f"## Justification\n\n{params['justification']}\n\n"
        f"_Requisition for the ERP. No purchase order has been created._\n"
    )
    return {"document_path": _write_document(action_id, "raise_reorder_requisition", text), "purchase_order_created": False}


def _execute_alternative_supplier(action_id, params, risk, actor, notifier):
    text = (
        f"# Alternative supplier recommendation\n\n"
        f"- Item: {params['item_name']}\n"
        f"- Current supplier: {params['current_supplier_name']}\n"
        f"- Recommended supplier: {params['alternative_supplier_name']}\n"
        f"- Risk: {risk['title']}\n"
        f"- Approved by: {actor}\n\n"
        f"The recommended supplier has delivered this item before, has no delayed "
        f"order for it, and meets the on-time threshold.\n\n"
        f"_Sourcing recommendation only. Existing purchase orders are unchanged._\n"
    )
    return {"document_path": _write_document(action_id, "recommend_alternative_supplier", text), "purchase_orders_changed": False}


def _execute_flag(action_id, params, risk, actor, notifier):
    # No watchlist table exists: the executed action row plus its audit
    # event *are* the record. Stated, rather than pretending otherwise.
    return {"watchlist_entry": {"supplier_name": params["supplier_name"], "reason": params["reason"]}}


def _execute_notify(action_id, params, risk, actor, notifier):
    channel = slack_service.ops_channel()
    if channel is None:
        raise ExecutionError("SLACK_OPS_CHANNEL is not configured")
    # Built only from the deterministic risk (re-derived from current data
    # at execution), never from model text. In live runs the model's own
    # briefings said a requisition "has been raised" or an escalation was
    # "underway" while those actions still awaited approval - one had even
    # been rejected by validation - and a broadcast channel is the worst
    # place for a false statement. Names in the risk come from the
    # database, so they are escaped too.
    escape = slack_service.escape_slack_text
    text = (
        f"*[{risk['severity'].upper()}] {escape(risk['title'])}*\n"
        f"{escape(risk['summary'])}\n"
        f"_Details and any recommended actions are in the risk review dashboard. "
        f"Action #{int(action_id)}, approved by {escape(actor)}._"
    )
    notifier(channel, text)
    return {"channel": channel, "posted": True}


# --- The catalog ------------------------------------------------------------------------


@dataclass(frozen=True)
class ActionSpec:
    params_model: type[_Params]
    applies_to: frozenset
    validate: Callable
    execute: Callable
    description: str
    # What makes two open actions "the same": the param naming the target
    # (a supplier or an item), or None for the risk itself. Different risks
    # can implicate the same supplier - Acme is both an unreliable supplier
    # and the late supplier behind Steel Brackets - and the live validation
    # saw both risks propose escalating the same two POs to Acme.
    dedupe_on: str | None
    # Params the validator writes and the params model doesn't accept. Dropped
    # from a proposal before validation (a model may still send them), and
    # from the stored params before re-validation at approval - where the
    # stored values, the text the approver saw, are what gets executed.
    derived: frozenset = frozenset()


ACTION_CATALOG: dict[str, ActionSpec] = {
    "escalate_supplier_delay": ActionSpec(
        EscalateSupplierDelayParams,
        frozenset({INVENTORY_DELAYED_INBOUND, SUPPLIER_UNRELIABLE, PO_CRITICALLY_OVERDUE}),
        _validate_escalation,
        _execute_escalation,
        "Draft an escalation to a supplier about specific delayed purchase orders. Choose what to ask "
        "for; the system writes the email from the purchase order data.",
        "supplier_name",
        frozenset({"subject", "body"}),
    ),
    "raise_reorder_requisition": ActionSpec(
        RaiseReorderRequisitionParams,
        frozenset(INVENTORY_RISK_TYPES),
        _validate_requisition,
        _execute_requisition,
        "Raise a purchase requisition for a low-stock or stocked-out item. Quantity is computed by code.",
        "item_name",
    ),
    "recommend_alternative_supplier": ActionSpec(
        RecommendAlternativeSupplierParams,
        frozenset({INVENTORY_DELAYED_INBOUND}),
        _validate_alternative_supplier,
        _execute_alternative_supplier,
        "Recommend sourcing an item from a qualified alternative supplier instead of a late one.",
        "item_name",
    ),
    "flag_supplier_for_review": ActionSpec(
        FlagSupplierForReviewParams,
        frozenset({SUPPLIER_UNRELIABLE, INVENTORY_DELAYED_INBOUND, PO_CRITICALLY_OVERDUE}),
        _validate_flag,
        _execute_flag,
        "Put a supplier on the review watchlist with a reason.",
        "supplier_name",
    ),
    "notify_operations_channel": ActionSpec(
        NotifyOperationsChannelParams,
        frozenset(ALL_RISK_TYPES),
        _validate_notify,
        _execute_notify,
        "Post this risk's title and summary, written by the system, to the operations Slack channel. Takes no params: use {}.",
        None,
    ),
}


def validate_proposal(risk: dict, proposal: ProposedAction, snapshot: dict) -> ValidatedAction:
    """Turn an untrusted proposal into a ValidatedAction, or raise ProposalRejected."""
    # Look up the rules for this action before accepting any of its fields.
    spec = ACTION_CATALOG.get(proposal.action_type)
    if spec is None:
        raise ProposalRejected("Unknown action type")
    if risk["risk_type"] not in spec.applies_to:
        raise ProposalRejected(f"{proposal.action_type} does not apply to {risk['risk_type']} risks")
    raw = dict(proposal.params)
    # Remove fields like the email body that only the application may write.
    dropped = sorted(key for key in spec.derived if key in raw)
    for key in dropped:
        del raw[key]
    try:
        params = spec.params_model.model_validate(raw)
    except ValidationError as exc:
        fields = sorted({".".join(str(p) for p in err["loc"]) or "params" for err in exc.errors()})
        raise ProposalRejected(f"Invalid parameters: {', '.join(fields)}") from None
    title, clean_params, corrections = spec.validate(risk, params, snapshot)
    if dropped:
        corrections = [f"model-written {', '.join(dropped)} replaced by text written from the data"] + corrections
    # Built from validated params, so the target is a canonical name from the data.
    dedupe_key = f"{spec.dedupe_on}={clean_params[spec.dedupe_on]}" if spec.dedupe_on else f"risk={risk['risk_key']}"
    return ValidatedAction(proposal.action_type, title, proposal.rationale, clean_params, dedupe_key, corrections)


# --- Persistence -------------------------------------------------------------------------

_ACTION_COLUMNS = """id, run_id, risk_key, action_type, title, rationale, params, status,
    created_at, decided_by, decided_role, decided_at, decision_note,
    executed_at, outcome, error_message"""


def _row_to_action(row) -> dict:
    def iso(value):
        return value.isoformat() if value is not None else None

    return {
        "id": row[0],
        "run_id": row[1],
        "risk_key": row[2],
        "action_type": row[3],
        "title": row[4],
        "rationale": row[5],
        "params": row[6],
        "status": row[7],
        "created_at": iso(row[8]),
        "decided_by": row[9],
        "decided_role": row[10],
        "decided_at": iso(row[11]),
        "decision_note": row[12],
        "executed_at": iso(row[13]),
        "outcome": row[14],
        "error_message": row[15],
    }


def propose_action(
    *, run_id: int, risk: dict, proposal: ProposedAction, snapshot: dict, actor: str, actor_role: str
) -> dict | None:
    """Validate and store one proposal. Returns the stored action, or None
    if it was rejected or duplicates an open action (both are audited)."""
    try:
        validated = validate_proposal(risk, proposal, snapshot)
    except ProposalRejected as exc:
        record_event(
            "action_proposal_invalid",
            actor=actor,
            actor_role=actor_role,
            run_id=run_id,
            detail={"risk_key": risk["risk_key"], "action_type": proposal.action_type[:64], "reason": str(exc)},
        )
        return None

    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            # ON CONFLICT against the partial unique index: at most one open
            # action per (action_type, dedupe_key). A conflict inserts nothing.
            cursor.execute(
                f"""
                INSERT INTO agent_actions (run_id, risk_key, action_type, dedupe_key, title, rationale, params)
                VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb)
                ON CONFLICT (action_type, dedupe_key) WHERE status IN ('proposed', 'approved') DO NOTHING
                RETURNING {_ACTION_COLUMNS}
                """,
                (run_id, risk["risk_key"], validated.action_type, validated.dedupe_key, validated.title,
                 validated.rationale, json.dumps(validated.params)),
            )
            row = cursor.fetchone()
            if row is None:
                record_event(
                    "action_proposal_duplicate",
                    actor=actor,
                    actor_role=actor_role,
                    run_id=run_id,
                    detail={"risk_key": risk["risk_key"], "action_type": validated.action_type,
                            "dedupe_key": validated.dedupe_key},
                    cursor=cursor,
                )
                action = None
            else:
                action = _row_to_action(row)
                record_event(
                    "action_proposed",
                    actor=actor,
                    actor_role=actor_role,
                    run_id=run_id,
                    action_id=action["id"],
                    detail={"risk_key": risk["risk_key"], "action_type": validated.action_type,
                            "corrections": validated.corrections},
                    cursor=cursor,
                )
        conn.commit()
    finally:
        conn.close()
    return action


def get_action(action_id: int) -> dict:
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(f"SELECT {_ACTION_COLUMNS} FROM agent_actions WHERE id = %s", (action_id,))
            row = cursor.fetchone()
    finally:
        conn.close()
    if row is None:
        raise ActionNotFound()
    return _row_to_action(row)


def list_actions(run_id: int | None = None, status: str | None = None, limit: int = 100) -> list[dict]:
    limit = max(1, min(int(limit), 500))
    conditions, params = [], []
    if run_id is not None:
        conditions.append("run_id = %s")
        params.append(run_id)
    if status is not None:
        conditions.append("status = %s")
        params.append(status)
    where = f"WHERE {' AND '.join(conditions)}" if conditions else ""
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                f"SELECT {_ACTION_COLUMNS} FROM agent_actions {where} ORDER BY id DESC LIMIT %s",
                (*params, limit),
            )
            rows = cursor.fetchall()
    finally:
        conn.close()
    return [_row_to_action(row) for row in rows]


# --- Decisions ------------------------------------------------------------------------------


def _decide(action_id: int, new_status: str, event_type: str, actor: str, actor_role: str, note: str | None):
    """Atomically move proposed -> new_status. Exactly one caller can win."""
    note = (note or "").strip()[:500] or None
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                f"""
                UPDATE agent_actions
                SET status = %s, decided_by = %s, decided_role = %s, decided_at = now(), decision_note = %s
                WHERE id = %s AND status = 'proposed'
                RETURNING {_ACTION_COLUMNS}
                """,
                (new_status, actor, actor_role, note, action_id),
            )
            row = cursor.fetchone()
            if row is not None:
                action = _row_to_action(row)
                record_event(
                    event_type,
                    actor=actor,
                    actor_role=actor_role,
                    run_id=action["run_id"],
                    action_id=action_id,
                    detail={"note": note} if note else {},
                    cursor=cursor,
                )
        conn.commit()
    finally:
        conn.close()

    if row is not None:
        return action

    # Lost the claim (or the action doesn't exist). Record the attempt -
    # a repeated approval is exactly the kind of thing an auditor asks about.
    current = get_action(action_id)  # raises ActionNotFound
    record_event(
        "action_decision_conflict",
        actor=actor,
        actor_role=actor_role,
        run_id=current["run_id"],
        action_id=action_id,
        detail={"attempted": new_status, "current_status": current["status"]},
    )
    raise ActionConflict(current["status"])


def reject_action(action_id: int, *, actor: str, actor_role: str, note: str | None = None) -> dict:
    return _decide(action_id, "rejected", "action_rejected", actor, actor_role, note)


def approve_action(
    action_id: int,
    *,
    actor: str,
    actor_role: str,
    note: str | None = None,
    notifier: Callable[[str, str], None] = slack_service.post_message,
    snapshot_loader: Callable[[], dict] = risk_service.load_snapshot,
) -> dict:
    """Approve and execute. Raises ActionNotFound or ActionConflict; any
    execution failure is recorded on the action (status 'failed') rather
    than raised, because the approval itself succeeded."""
    # Only the request that changes proposed to approved gets to run the action.
    action = _decide(action_id, "approved", "action_approved", actor, actor_role, note)

    try:
        outcome = _execute(action, actor, notifier, snapshot_loader)
    except (ExecutionError, ProposalRejected) as exc:
        return _finish(action, "failed", actor, actor_role, error=str(exc))
    except Exception:
        logger.exception("Risk review action %s failed during execution", action_id)
        return _finish(action, "failed", actor, actor_role, error="Unexpected error during execution (see server log)")
    return _finish(action, "executed", actor, actor_role, outcome=outcome)


def _execute(action: dict, actor: str, notifier, snapshot_loader) -> dict:
    # Re-validate against the data as it is *now*. The proposal may be
    # hours old: the PO may have arrived, or stock may have been topped up.
    snapshot = snapshot_loader()
    risks = {risk["risk_key"]: risk for risk in risk_service.detect_risks(snapshot)}
    risk = risks.get(action["risk_key"])
    # A delivery since the review may have removed the reason to act.
    if risk is None:
        raise ExecutionError("Stale: the risk this action addressed is no longer present")

    spec = ACTION_CATALOG[action["action_type"]]
    stored = action["params"]
    # Derived params are re-checked by re-validation but not re-written:
    # what executes is the text the approver read, which states its own
    # "as of" date. An escalation stored before derived params existed
    # has no `request`, so it fails closed here as invalid.
    inputs = {k: v for k, v in stored.items() if k not in spec.derived}
    proposal = ProposedAction(action_type=action["action_type"], params=inputs, rationale=action["rationale"])
    try:
        validated = validate_proposal(risk, proposal, snapshot)
    except ProposalRejected as exc:
        raise ExecutionError(f"Stale: {exc}") from None

    params = {**validated.params, **{k: stored[k] for k in spec.derived if k in stored}}
    # Only now can the selected handler create a document, flag or notification.
    outcome = spec.execute(action["id"], params, risk, actor, notifier)
    if validated.corrections:
        outcome["corrections_at_execution"] = validated.corrections
    return outcome


def _finish(action: dict, status: str, actor: str, actor_role: str, *, outcome=None, error=None) -> dict:
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute(
                f"""
                UPDATE agent_actions
                SET status = %s, executed_at = now(), outcome = %s::jsonb, error_message = %s
                WHERE id = %s AND status = 'approved'
                RETURNING {_ACTION_COLUMNS}
                """,
                (status, json.dumps(outcome) if outcome is not None else None, error, action["id"]),
            )
            row = cursor.fetchone()
            record_event(
                "action_executed" if status == "executed" else "action_execution_failed",
                actor=actor,
                actor_role=actor_role,
                run_id=action["run_id"],
                action_id=action["id"],
                detail={"outcome": outcome} if status == "executed" else {"error": error},
                cursor=cursor,
            )
        conn.commit()
    finally:
        conn.close()
    return _row_to_action(row)
