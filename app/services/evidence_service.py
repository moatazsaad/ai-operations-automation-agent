"""The evidence check: what an approver sees instead of the model's confidence.

The analyst model reports a confidence of low / medium / high. The Phase 3
baseline (ch 18) measured it: it said "high" for analyses that misstated
the facts as readily as for correct ones, so showing it to an approver
suggests a reliability it doesn't have. This module replaces it in the UI
with an indicator computed by code from three things that can be checked:

  1. the figures and statements in the model's text, run through the claim
     checker against the current data (claim_check_service);
  2. the data gaps the deterministic risk already names
     (data_quality_issues);
  3. whether a lookup returned procurement data relevant to this risk.

Levels:

  conflicting  at least one statement conflicts with the data (a figure
               true of another entity, a wrong count or comparison, a
               claimed action, invented data or names)
  limited      nothing conflicts, but some figure isn't in the data, the
               data has gaps, or no lookup returned supporting data
  checked      every figure found matches the data, no gaps, and a relevant
               lookup succeeded

It is not a probability that the analysis is right. A text with no figures
at all can be "checked" and still be wrong in ways no code sees (framing,
"a systemic issue" from one delivery - ch 18 §6.3). The flagged statements
are listed so the approver can check them; the model's own confidence is
still stored and returned by the API, for the eval to compare.

Pure: no database and no model calls. The caller builds the fact base.
"""

import ast
import json

from app.services.risk_service import INVENTORY_INBOUND_ON_SCHEDULE, INVENTORY_NO_INBOUND
from app.services.claim_check_service import FACT_ERRORS, PHRASE_ERRORS, Context, check_text

CONFLICTING, LIMITED, CHECKED = "conflicting", "limited", "checked"
LEVELS = (CONFLICTING, LIMITED, CHECKED)

MAX_FLAGGED = 20
MAX_SENTENCE = 300

# Free-text proposal params worth checking. An escalation's subject and
# body are written by code (action_service), so there is nothing to check.
_TEXT_PARAMS = ("justification", "reason")


def stock_relation(stock, threshold) -> str | None:
    if stock is None or threshold is None:
        return None
    if stock == threshold:
        return "equal to"
    return "below" if stock < threshold else "above"


def snapshot_evidence(risk: dict) -> list[str]:
    """Render review facts separately from model claims, using the same risk snapshot."""
    lines = []
    # Keep the source numbers separate so a reviewer can compare them with the answer.
    stock = risk.get("current_stock")
    if stock is not None:
        comparisons = []
        for key in ("reorder_point", "safety_stock"):
            label = key.replace("_", " ")
            threshold = risk.get(key)
            relation = stock_relation(stock, threshold)
            comparisons.append(f"{relation} {label} ({threshold})" if relation else f"{label} is missing")
        lines.append(f"{risk['item_name']} has {stock} on hand, " + ", ".join(comparisons) + ".")

    suppliers = risk.get("supplier_names") or []
    if suppliers:
        lines.append("Suppliers: " + ", ".join(suppliers) + ".")
    share = risk.get("supplier_spend_share")
    if share is not None:
        lines.append(f"Supplier accounts for {share:.1f}% of spend.")

    orders = risk.get("purchase_order_ids") or []
    if orders:
        references = ", ".join(f"PO #{number}" for number in orders)
        days = risk.get("urgency_days")
        if days and days > 0:
            label = "longest delay, " if len(orders) > 1 else ""
            references += f" ({label}{days} {'day' if days == 1 else 'days'} late)"
        elif risk.get("risk_type") == INVENTORY_INBOUND_ON_SCHEDULE:
            references += " (not yet due)"
        lines.append(references + ".")
    elif risk.get("risk_type") == INVENTORY_NO_INBOUND:
        lines.append("No open inbound purchase order.")

    if risk.get("qualified_suppliers"):
        lines.append("Qualified suppliers: " + ", ".join(risk["qualified_suppliers"]) + ".")
    lines.extend(risk.get("data_quality_issues") or [])
    return [f"Source record — {line}" for line in lines]


def _usable(value) -> bool:
    return (isinstance(value, dict) and not value.get("error") and not value.get("isError")
            and value.get("success") is not False and value.get("found") is not False)


def _result_rows(output):
    """Unwrap recorded MCP text blocks, never arbitrary strings inside business records."""
    if isinstance(output, str):
        try:
            output = json.loads(output)
        except (ValueError, RecursionError):
            # RunHooks records str(result) for SDK dictionaries and lists.
            if not output.startswith(("{'type':", "[{'type':")):
                return
            try:
                output = ast.literal_eval(output)
            except (ValueError, SyntaxError, RecursionError, MemoryError):
                return
    for block in output if isinstance(output, list) else [output]:
        if not _usable(block):
            continue
        if block.get("type") == "text":
            try:
                block = json.loads(block.get("text"))
            except (TypeError, ValueError, RecursionError):
                continue
        for row in block if isinstance(block, list) else [block]:
            if _usable(row):
                yield row


def _supports_risk(name: str, row: dict, risk: dict) -> bool:
    """Require a matching entity and actual data. Re-reading the register adds no evidence."""
    item = risk.get("item_name")
    same_item = item is not None and row.get("item_name") == item
    if name == "get_item_supply_chain":
        if row.get("found") is not True or not same_item:
            return False
        inventory = row.get("inventory")
        orders = row.get("purchase_orders")
        return (isinstance(inventory, dict) and type(inventory.get("current_stock")) is int) or (
            isinstance(orders, list) and any(isinstance(po, dict) and type(po.get("purchase_order_id")) is int
                                             for po in orders))
    if name in ("get_low_stock_items", "get_reorder_recommendations"):
        return same_item and type(row.get("current_stock")) is int
    if name == "get_delayed_purchase_orders":
        po_id = row.get("purchase_order_id")
        has_timing = bool(row.get("expected_delivery_date")) or type(row.get("days_late")) is int
        return has_timing and type(po_id) is int and po_id in (risk.get("purchase_order_ids") or [])
    if row.get("supplier_name") not in (risk.get("supplier_names") or []) + (risk.get("qualified_suppliers") or []):
        return False
    if name == "get_supplier_performance":
        return type(row.get("total_purchase_orders")) is int
    if name == "get_top_delayed_suppliers":
        return type(row.get("delayed_po_count")) is int
    if name == "get_procurement_spend_by_supplier":
        return type(row.get("total_spend")) in (int, float)
    return False


def has_supporting_lookup(risk: dict, calls: list) -> bool:
    return any(_supports_risk(call.get("name"), row, risk)
               for call in calls if _usable(call)
               for row in _result_rows(call.get("output")))


def _texts(analysis: dict, proposals: list) -> list[tuple[str, str]]:
    texts = [("Root cause", analysis.get("root_cause") or "")]
    texts += [("Evidence", e) for e in analysis.get("evidence") or [] if isinstance(e, str)]
    for proposal in proposals or []:
        if not isinstance(proposal, dict):
            continue
        # Labels name the catalog type only after checking it is a short
        # identifier, never echoing arbitrary model output as a label.
        action_type = proposal.get("action_type")
        label = action_type if isinstance(action_type, str) and action_type.isidentifier() and len(action_type) <= 64 \
            else "proposed action"
        if isinstance(proposal.get("rationale"), str):
            texts.append((f"Rationale ({label})", proposal["rationale"]))
        params = proposal.get("params") if isinstance(proposal.get("params"), dict) else {}
        for key in _TEXT_PARAMS:
            if isinstance(params.get(key), str):
                texts.append((f"{key.capitalize()} ({label})", params[key]))
    return texts


def check_analysis(risk: dict, analysis: dict, proposals: list, *, lookup_made: bool | None,
                   facts: dict, lookup_supported: bool | None = None) -> dict:
    """The evidence indicator and the statements an approver should check.

    lookup_made is None when the reasoner can't say (a stub); it then
    neither raises nor lowers the level."""
    ctx = Context(facts, risk)
    flagged, figures = [], 0
    for where, text in _texts(analysis, proposals):
        for claim in check_text(text, ctx):
            if claim.kind != "phrase":
                figures += 1
            if claim.status in FACT_ERRORS | PHRASE_ERRORS:
                flagged.append({"where": where, "text": claim.text, "status": claim.status,
                                "sentence": claim.sentence[:MAX_SENTENCE]})

    # A figure that disagrees with a record is different from one we cannot verify.
    conflicts = [f for f in flagged if f["status"] != "unsupported"]
    unsupported = [f for f in flagged if f["status"] == "unsupported"]
    gaps = list(risk.get("data_quality_issues") or [])

    reasons = []
    if conflicts:
        reasons.append(f"{len(conflicts)} statement(s) conflict with the data")
    if unsupported:
        reasons.append(f"{len(unsupported)} figure(s) not found in the data")
    if gaps:
        reasons.append(f"The data has {len(gaps)} gap(s) for this risk")
    if lookup_made is False:
        reasons.append("The analyst made no lookup beyond the risk summary")
    elif lookup_supported is False:
        reasons.append("No lookup returned supporting data for this risk")

    if conflicts:
        level = CONFLICTING
    elif unsupported or gaps or lookup_made is False or lookup_supported is False:
        level = LIMITED
    else:
        level = CHECKED
        reasons.append(f"All {figures} figure(s) checked match the data" if figures
                       else "No figures to check")

    return {"level": level, "reasons": reasons, "figures_checked": figures,
            "flagged": flagged[:MAX_FLAGGED], "flagged_total": len(flagged)}
