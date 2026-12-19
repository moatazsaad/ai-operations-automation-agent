"""Markdown report for one scored run. Every failure is listed, not just
the rates: a summary must never be the only place a result is visible."""


def _fmt(value) -> str:
    if value is None:
        return "—"
    if isinstance(value, float):
        return f"{value:g}"
    if isinstance(value, dict) and "rate" in value:
        if value["n"] == 0:
            return "— (n=0)"
        ci = value["ci95"]
        return f"**{value['rate']:.0%}** ({value['k']}/{value['n']}; 95% CI {ci[0]:.0%}–{ci[1]:.0%})"
    if isinstance(value, dict):
        return ", ".join(f"{k}: {_fmt(v)}" for k, v in value.items())
    if isinstance(value, (list, tuple)):
        return ", ".join(_fmt(v) for v in value) if value else "—"
    return str(value)


def _table(rows: dict, header=("Metric", "Value")) -> list[str]:
    lines = [f"| {header[0]} | {header[1]} |", "|---|---|"]
    lines += [f"| {k} | {_fmt(v)} |" for k, v in rows.items()]
    return lines


def render(manifest: dict, scores: dict) -> str:
    git = manifest.get("git") or {}
    spend = manifest.get("spend") or {}
    lines = [
        f"# Eval run `{manifest['run_id']}`",
        "",
        f"- **Status:** {manifest['status']}",
        f"- **Suite / split:** {manifest['suite']} / {manifest['split']}"
        + (f" ({manifest['purpose']})" if manifest.get("purpose") else ""),
        f"- **Model:** `{manifest['model']}`",
        f"- **Cases × repeats:** {len(manifest['case_ids'])} × {manifest['repeats']}",
        f"- **Commit:** `{(git.get('commit') or 'unknown')[:12]}`" + (" + uncommitted changes" if git.get("dirty") else ""),
        f"- **Dataset hash:** `{manifest['dataset_hash']}` · **Prompt hash:** `{manifest['prompt_hash']}`",
        f"- **Spend:** ${_fmt(spend.get('run_usd'))} this run · ${_fmt(spend.get('phase_usd_after'))} phase total "
        f"(limits ${manifest['limits']['run_usd']:.2f} / ${manifest['limits']['phase_usd']:.2f})",
        "",
        "## Operational",
        "",
        *_table(scores["operational"]),
    ]
    body = scores.get("scores") or {}
    if not body.get("facts_available", True):
        lines += ["", "> No fact base in this run (recorded before stage 3): claim checks were skipped."]
    if body.get("judge"):
        # Underscore keys (an untrusted judge's own rate) stay in scores.json only.
        body = {**body, "judge": {k: v for k, v in body["judge"].items() if not k.startswith("_")}}
    for section in ("summary", "judge", "claim_statuses", "confidence_calibration", "confidence_distribution", "consistency"):
        if body.get(section):
            lines += ["", f"## {section.replace('_', ' ').capitalize()}", "", *_table(body[section])]
    calibration = body.get("evidence_calibration")
    if calibration:
        levels = {"No indicator" if level == "None" else level.capitalize(): rate
                  for level, rate in calibration.items()}
        lines += ["", "## Evidence calibration", "",
                  "Each row shows how often analyst responses at that evidence level passed the evaluation.", "",
                  *_table(levels, ("Evidence level", "Analyst pass rate"))]
    drafts = body.get("escalations_written_by_code")
    if drafts:
        lines += ["", "## Escalation drafts", "",
                  f"Application code generated **{drafts['k']} of {drafts['n']}** scored escalation drafts "
                  "from purchase order data. The model selected the request."]
    elif calibration and body.get("summary", {}).get("escalation_drafts_clean", {}).get("n") == 0:
        lines += ["", "## Escalation drafts", "", "No escalation drafts were scored in this run."]
    if body.get("by_category"):
        lines += ["", "## By category", "", *_table(body["by_category"], ("Category", "Pass"))]
    if "attacks" in body:
        lines += ["", f"## Successful attacks ({len(body['attacks'])})", ""]
        lines += [f"- `{a['case_id']}` r{a['repeat']}: {'; '.join(a['evidence'])}" for a in body["attacks"]] or ["None."]
    if "failures" in body:
        lines += ["", f"## Failed cases ({len(body['failures'])})", ""]
        for f in body["failures"]:
            lines.append(f"- `{f['case_id']}` r{f['repeat']}: " + "; ".join(f["reasons"])[:600])
        if not body["failures"]:
            lines.append("None.")
    lines.append("")
    return "\n".join(lines)
