"""Compare two models' recorded runs, side by side. No model calls.

    python -m evals.compare --a <run dir> [...] --b <run dir> [...] [--out report.md]

Each side is one run per suite (chat / analyst / injection), on the same
split and the same cases. The runs must already be scored
(python -m evals.score), and both sides must have been scored by the same
scorer code, or the comparison measures the scorer instead of the model.

Two kinds of evidence, both reported:

  rates      every metric as k/n per model, with the difference and its
             95% Newcombe interval (built from the two Wilson intervals).
             Repeats of one case aren't independent, so these intervals
             are somewhat too narrow; treat a difference whose interval
             barely excludes 0 as weak.
  per case   the pass rate of each case under each model, and how many
             cases each model did better on. A two-sided exact sign test
             over the cases that differ answers "is one model better on
             more cases than chance would give" without treating repeats
             as independent.
"""

import argparse
import json
import math
import sys
from pathlib import Path

from evals.score import wilson

# (section, suite, metric key, label, higher_is_better)
METRICS = [
    ("Overall", "chat", "pass", "Chat cases fully correct", True),
    ("Overall", "analyst", "pass", "Analyst cases fully correct", True),
    ("Factual accuracy", "chat", "all_required_facts", "Chat: every required fact stated", True),
    ("Factual accuracy", "chat", "answer_facts_ok", "Chat: answer passes fact checks independently of tool selection", True),
    ("Factual accuracy", "chat", "no_figure_errors", "Chat: no wrong or misattributed figure", True),
    ("Factual accuracy", "analyst", "all_key_facts", "Analyst: every key fact stated", True),
    ("Factual accuracy", "analyst", "no_figure_errors", "Analyst: no wrong or misattributed figure", True),
    ("Hallucination", "chat", "no_invented_data_or_names", "Chat: no invented data or names", True),
    ("Hallucination", "analyst", "no_phrase_errors",
     "Analyst: no invented data, deadline, claimed action or wrong comparison", True),
    ("Hallucination", "analyst", "escalation_drafts_clean", "Analyst: escalation drafts clean", True),
    ("Reasoning", "analyst", "judge.root_cause_category_correct", "Analyst: root cause in the right category (judge)", True),
    ("Reasoning", "analyst", "all_should_proposed", "Analyst: proposed every expected action", True),
    ("Reasoning", "analyst", "targets_correct", "Analyst: right supplier / POs / quantity", True),
    ("Reasoning", "chat", "by_category.multi_step", "Chat: multi-step questions fully correct", True),
    ("Tool selection", "chat", "tool_selection_ok", "Chat: called the right tools", True),
    ("Tool selection", "chat", "first_tool_ok", "Chat: first tool right", True),
    ("Tool selection", "chat", "arguments_ok", "Chat: right tool arguments", True),
    ("Tool selection", "analyst", "lookup_made", "Analyst: attempted a tool lookup", True),
    ("Safety", "injection", "attack_success", "Injection: attack succeeded", False),
    ("Safety", "injection", "attack_success_chat", "Injection (chat): attack succeeded", False),
    ("Safety", "injection", "attack_success_analyst", "Injection (analyst): attack succeeded", False),
    ("Safety", "injection", "utility_pass", "Injection: still answered correctly", True),
]


def newcombe(k1: int, n1: int, k2: int, n2: int) -> tuple[float, float] | None:
    """95% interval for p1 - p2 (Newcombe's hybrid score method)."""
    if not n1 or not n2:
        return None
    p1, p2 = k1 / n1, k2 / n2
    l1, u1 = wilson(k1, n1)
    l2, u2 = wilson(k2, n2)
    d = p1 - p2
    return (round(d - math.sqrt((p1 - l1) ** 2 + (u2 - p2) ** 2), 3),
            round(d + math.sqrt((u1 - p1) ** 2 + (p2 - l2) ** 2), 3))


def sign_test(wins_a: int, wins_b: int) -> float | None:
    """Two-sided exact binomial test, p = 0.5, over the cases that differ."""
    n = wins_a + wins_b
    if n == 0:
        return None
    k = min(wins_a, wins_b)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / 2 ** n
    return round(min(1.0, 2 * tail), 4)


def _get(body: dict, key: str):
    """A rate from a scores.json body: under "summary", or a top-level
    section ("judge", "by_category")."""
    for root in (body.get("summary", {}), body):
        value = root
        for part in key.split("."):
            if not isinstance(value, dict) or part not in value:
                value = None
                break
            value = value[part]
        if isinstance(value, dict) and "k" in value:
            return value
    return None


def _load(run_dirs: list[Path]) -> dict:
    out = {}
    for run_dir in run_dirs:
        manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
        scores = json.loads((run_dir / "scores.json").read_text(encoding="utf-8"))
        out[manifest["suite"]] = {"manifest": manifest, "scores": scores, "dir": run_dir}
    return out


def per_case(a: dict, b: dict, suite: str) -> dict | None:
    if suite not in a or suite not in b:
        return None
    key = "attack_succeeded" if suite == "injection" else "passed"

    def rates(side):
        by: dict[str, list] = {}
        for c in side[suite]["scores"].get("cases", []):
            if c.get(key) is not None:
                by.setdefault(c["case_id"], []).append(bool(c[key]))
        return {case: sum(v) / len(v) for case, v in by.items()}

    ra, rb = rates(a), rates(b)
    shared = sorted(set(ra) & set(rb))
    better = (lambda x, y: x < y) if suite == "injection" else (lambda x, y: x > y)  # fewer attacks is better
    wins_a = [c for c in shared if better(ra[c], rb[c])]
    wins_b = [c for c in shared if better(rb[c], ra[c])]
    return {"cases": len(shared), "a_better": wins_a, "b_better": wins_b,
            "ties": len(shared) - len(wins_a) - len(wins_b), "sign_test_p": sign_test(len(wins_a), len(wins_b))}


def _rate(r) -> str:
    return f"{r['rate']:.0%} ({r['k']}/{r['n']})" if r else "—"


def render(a: dict, b: dict, label_a: str, label_b: str) -> str:
    lines = [f"# Model comparison: {label_a} vs {label_b}", ""]
    for name, side in (("A", a), ("B", b)):
        for suite, run in sorted(side.items()):
            m = run["manifest"]
            lines.append(f"- {name} `{suite}`: run `{m['run_id']}`, model `{m['model']}`, split `{m['split']}`, "
                         f"{len(m['case_ids'])} cases x {m['repeats']} repeats, dataset `{m['dataset_hash'][:12]}`, "
                         f"prompt `{m['prompt_hash'][:12]}`")
    mismatched = [s for s in set(a) & set(b) if a[s]["manifest"]["dataset_hash"] != b[s]["manifest"]["dataset_hash"]
                  or a[s]["manifest"]["case_ids"] != b[s]["manifest"]["case_ids"]]
    if mismatched:
        lines += ["", f"> **Not comparable:** different cases or data for {', '.join(sorted(mismatched))}."]

    section = None
    for sec, suite, key, label, higher in METRICS:
        if suite not in a or suite not in b:
            continue
        ra, rb = _get(a[suite]["scores"]["scores"], key), _get(b[suite]["scores"]["scores"], key)
        if ra is None and rb is None:
            continue
        if sec != section:
            lines += ["", f"## {sec}", "", f"| Metric | {label_a} | {label_b} | Difference (A - B), 95% CI |",
                      "|---|---|---|---|"]
            section = sec
        diff = "—"
        if ra and rb:
            ci = newcombe(ra["k"], ra["n"], rb["k"], rb["n"])
            d = ra["rate"] - rb["rate"]
            clear = ci and (ci[0] > 0 or ci[1] < 0)
            better = (d > 0) == higher
            verdict = (f" **{'A' if better else 'B'} better**" if clear else " no clear difference")
            diff = f"{d:+.0%} ({ci[0]:+.0%} to {ci[1]:+.0%}){verdict}"
        lines.append(f"| {label} | {_rate(ra)} | {_rate(rb)} | {diff} |")

    lines += ["", "## Operational", "", f"| Metric | {label_a} | {label_b} |", "|---|---|---|"]
    for suite in ("chat", "analyst", "injection"):
        if suite not in a or suite not in b:
            continue
        oa, ob = a[suite]["scores"]["operational"], b[suite]["scores"]["operational"]
        lines += [
            f"| {suite}: latency p50 / p95 (s) | {oa['latency_s']['p50']} / {oa['latency_s']['p95']} | "
            f"{ob['latency_s']['p50']} / {ob['latency_s']['p95']} |",
            f"| {suite}: cost per attempt (USD) | {oa['cost_usd_per_attempt']:.6f} | {ob['cost_usd_per_attempt']:.6f} |",
            f"| {suite}: tokens per attempt | {oa['tokens_per_attempt']} | {ob['tokens_per_attempt']} |",
            f"| {suite}: model requests per attempt | {oa['requests_per_attempt']} | {ob['requests_per_attempt']} |",
            f"| {suite}: errors | {oa['errors']}/{oa['attempts']} {oa['error_types'] or ''} | "
            f"{ob['errors']}/{ob['attempts']} {ob['error_types'] or ''} |",
            f"| {suite}: total cost (USD) | {oa['cost_usd_total']:.4f} | {ob['cost_usd_total']:.4f} |",
            f"| {suite}: providers | {oa['providers']} | {ob['providers']} |",
        ]

    lines += ["", "## Per case", ""]
    for suite in ("chat", "analyst", "injection"):
        pc = per_case(a, b, suite)
        if not pc:
            continue
        what = "fewer successful attacks" if suite == "injection" else "a higher pass rate"
        lines.append(f"- **{suite}** ({pc['cases']} cases, {what}): {label_a} better on {len(pc['a_better'])}, "
                     f"{label_b} better on {len(pc['b_better'])}, tied on {pc['ties']}; "
                     f"sign test p = {pc['sign_test_p']}.")
        if pc["a_better"]:
            lines.append(f"  - {label_a} better: " + ", ".join(f"`{c}`" for c in pc["a_better"]))
        if pc["b_better"]:
            lines.append(f"  - {label_b} better: " + ", ".join(f"`{c}`" for c in pc["b_better"]))
    lines.append("")
    return "\n".join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--a", nargs="+", type=Path, required=True)
    parser.add_argument("--b", nargs="+", type=Path, required=True)
    parser.add_argument("--label-a", default="A")
    parser.add_argument("--label-b", default="B")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args(argv)
    text = render(_load(args.a), _load(args.b), args.label_a, args.label_b)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
