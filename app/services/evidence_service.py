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
  3. whether the analyst looked anything up, or worked only from the risk
     summary it was given.

Levels:

  conflicting  at least one statement conflicts with the data (a figure
               true of another entity, a wrong count or comparison, a
               claimed action, invented data or names)
  limited      nothing conflicts, but some figure isn't in the data, the
               data has gaps, or no lookup was made
  checked      every figure found matches the data, no gaps, and a lookup
               was made

It is not a probability that the analysis is right. A text with no figures
at all can be "checked" and still be wrong in ways no code sees (framing,
"a systemic issue" from one delivery - ch 18 §6.3). The flagged statements
are listed so the approver can check them; the model's own confidence is
still stored and returned by the API, for the eval to compare.

Pure: no database and no model calls. The caller builds the fact base.
"""

from app.services.claim_check_service import FACT_ERRORS, PHRASE_ERRORS, Context, check_text

CONFLICTING, LIMITED, CHECKED = "conflicting", "limited", "checked"
LEVELS = (CONFLICTING, LIMITED, CHECKED)

MAX_FLAGGED = 20
MAX_SENTENCE = 300

# Free-text proposal params worth checking. An escalation's subject and
# body are written by code (action_service), so there is nothing to check.
_TEXT_PARAMS = ("justification", "reason")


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
                   facts: dict) -> dict:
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

    if conflicts:
        level = CONFLICTING
    elif unsupported or gaps or lookup_made is False:
        level = LIMITED
    else:
        level = CHECKED
        reasons.append(f"All {figures} figure(s) checked match the data" if figures
                       else "No figures to check")

    return {"level": level, "reasons": reasons, "figures_checked": figures,
            "flagged": flagged[:MAX_FLAGGED], "flagged_total": len(flagged)}
