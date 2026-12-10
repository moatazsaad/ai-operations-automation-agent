"""Pass rates with only hand-confirmed claim errors counted. No model calls.

    python -m evals.hand_corrected

The claim checker's precision depends on the writing style it was fixed
against (ch 18 §9.2): on GPT-OSS-20B's dev output 39 of 43 counted flags
were real errors, on DeepSeek-V4-Flash's 8 of 38. Comparing raw pass rates
would compare the scorer's fit to each model. This re-derives each case's
pass from scores.json, ignoring the flags graded false positive or
borderline in evals/datasets/hand_grades/model_comparison_flags.json.
"""

import json
import sys
from pathlib import Path

from evals.compare import newcombe
from evals.score import wilson

ROOT = Path(__file__).resolve().parent
GRADES = ROOT / "datasets" / "hand_grades" / "model_comparison_flags.json"


def _ignored(grades: dict, model: str) -> set:
    out = set()
    for entry in grades["false_positive"] + grades["borderline"]:
        if len(entry) == 3 or entry[3] == model:
            out.add(tuple(entry[:3]))
    return out


def corrected(run_dir: Path, ignored: set) -> dict:
    scores = json.loads((run_dir / "scores.json").read_text(encoding="utf-8"))
    passed = confirmed_error = 0
    cases = scores["cases"]
    for c in cases:
        flags = {f"{f['status']}: {f['text']!r}": (c["case_id"], f["status"], f["text"])
                 for f in (c.get("claims") or {}).get("flagged", [])}
        real = [r for r in c["reasons"] if r not in flags or flags[r] not in ignored]
        claim_errors = [r for r in c["reasons"] if r in flags and flags[r] not in ignored]
        passed += not real
        confirmed_error += bool(claim_errors)
    n = len(cases)
    return {"pass": (passed, n), "confirmed_claim_error": (confirmed_error, n)}


def main() -> int:
    grades = json.loads(GRADES.read_text(encoding="utf-8"))
    results = {}
    for model, runs in grades["runs"].items():
        ignored = _ignored(grades, model)
        for run in runs:
            suite = "chat" if "-chat-" in run else "analyst"
            results[(model, suite)] = corrected(ROOT / "runs" / run, ignored)
    a, b = list(grades["runs"])
    for suite in ("chat", "analyst"):
        for metric in ("pass", "confirmed_claim_error"):
            (ka, na), (kb, nb) = results[(a, suite)][metric], results[(b, suite)][metric]
            ci = newcombe(ka, na, kb, nb)
            print(f"{suite:8} {metric:22} {a}: {ka}/{na} {wilson(ka, na)}  {b}: {kb}/{nb} {wilson(kb, nb)}  "
                  f"A-B {ka / na - kb / nb:+.3f} CI {ci}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
