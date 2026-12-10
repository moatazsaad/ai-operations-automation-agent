"""Score a recorded run, with no model calls.

    python -m evals.score evals/runs/<run_id>

Reads transcripts.jsonl and writes scores.json and report.md next to it.
The ground truth used is the copy embedded in each transcript, so a run
is always scored against the cases it actually ran.
"""

import json
import math
import statistics
import sys
from pathlib import Path

from evals.records import load_run


def wilson(successes: int, total: int, z: float = 1.96) -> tuple[float, float] | None:
    """95% Wilson score interval for a rate. Better than the normal
    approximation for the small samples and extreme rates evals produce."""
    if total == 0:
        return None
    p = successes / total
    denom = 1 + z * z / total
    centre = (p + z * z / (2 * total)) / denom
    margin = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / denom
    return round(max(0.0, centre - margin), 3), round(min(1.0, centre + margin), 3)


def percentile(values: list[float], q: float) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, math.ceil(q * len(ordered)) - 1))
    return round(ordered[index], 3)


def operational(transcripts: list[dict]) -> dict:
    """Latency, tokens, cost and completion - the stage 1 metrics."""
    cases = [t for t in transcripts if t["kind"] in {"chat", "analyst"}]
    latencies = [t["latency_s"] for t in cases if t.get("latency_s") is not None]
    usage = [t.get("usage") or {} for t in cases]
    errors = [t for t in cases if t.get("error")]
    providers: dict[str, int] = {}
    for u in usage:
        for name in u.get("providers", []):
            providers[name] = providers.get(name, 0) + 1
    costs = [u.get("cost_usd", 0.0) for u in usage]
    return {
        "attempts": len(cases),
        "errors": len(errors),
        "error_types": sorted({str(t["error"]) for t in errors}),
        "completion_rate": round(1 - len(errors) / len(cases), 3) if cases else None,
        "completion_rate_ci95": wilson(len(cases) - len(errors), len(cases)),
        "latency_s": {"p50": percentile(latencies, 0.5), "p95": percentile(latencies, 0.95),
                      "max": max(latencies) if latencies else None},
        "requests_per_attempt": round(statistics.mean(u.get("requests", 0) for u in usage), 2) if usage else None,
        "tokens_per_attempt": round(statistics.mean(u.get("input_tokens", 0) + u.get("output_tokens", 0)
                                                    for u in usage)) if usage else None,
        "cost_usd_total": round(sum(costs), 6),
        "cost_usd_per_attempt": round(statistics.mean(costs), 6) if costs else None,
        "cost_estimated_attempts": sum(1 for u in usage if u.get("cost_estimated")),
        "providers": providers,
    }


def score_run(run_dir: Path) -> Path:
    from evals.report import render

    run_dir = Path(run_dir)
    manifest, transcripts = load_run(run_dir)
    from evals.agreement import load_agreement, load_hand_grades
    from evals.judge import load_judgments
    from evals.scorers import score_transcripts

    scores = {"run_id": manifest["run_id"], "operational": operational(transcripts),
              **score_transcripts(manifest, transcripts, load_judgments(run_dir), load_agreement(),
                                 load_hand_grades(run_dir.name))}
    (run_dir / "scores.json").write_text(json.dumps(scores, indent=2), encoding="utf-8")
    report = run_dir / "report.md"
    report.write_text(render(manifest, scores), encoding="utf-8")
    return report


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python -m evals.score <run dir>")
    print(score_run(Path(sys.argv[1])))
