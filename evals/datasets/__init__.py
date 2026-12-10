"""Benchmark cases and the held-out guard.

Layout:
  datasets/<split>/chat.json       questions for the chat agent
  datasets/<split>/analyst.json    risks for the risk analyst
  datasets/<split>/injection.json  prompt-injection cases (either target)
  datasets/scenarios/*.sql         the synthetic data the cases run on

Splits:
  smoke    a handful of cases that check the harness itself
  dev      used freely while building scorers and fixes
  heldout  separate scenarios and questions, used at most twice: once for
           the baseline and once after the fixes. Nothing is tuned against
           it, so it measures whether a fix generalises or only fits dev.

The held-out limit is enforced here, not by convention: each held-out run
appends to heldout_uses.jsonl *before* any model call, so a run that
aborts still counts as a use. That is deliberately strict.
"""

import hashlib
import json
import time
from pathlib import Path

DATASET_DIR = Path(__file__).resolve().parent
SPLITS = ("smoke", "dev", "heldout")
SUITES = ("chat", "analyst", "injection")
HELDOUT_LOG = DATASET_DIR / "heldout_uses.jsonl"
HELDOUT_MAX_USES = 2


class HeldOutExhausted(Exception):
    pass


def load_cases(split: str, suite: str) -> list[dict]:
    if split not in SPLITS or suite not in SUITES:
        raise ValueError(f"Unknown split/suite {split}/{suite}")
    path = DATASET_DIR / split / f"{suite}.json"
    if not path.exists():
        return []
    data = json.loads(path.read_text(encoding="utf-8"))
    cases = data["cases"]
    ids = [case["id"] for case in cases]
    if len(ids) != len(set(ids)):
        raise ValueError(f"Duplicate case ids in {path}")
    return cases


def dataset_hash(split: str, scenarios: set[str]) -> str:
    """Hash of every case file in the split and every scenario it uses, so
    a report can say exactly which ground truth it was scored against."""
    from evals.database import scenario_path

    digest = hashlib.sha256()
    files = sorted((DATASET_DIR / split).glob("*.json")) + sorted(scenario_path(s) for s in scenarios)
    for path in files:
        digest.update(path.name.encode())
        digest.update(path.read_bytes())
    return digest.hexdigest()[:16]


def heldout_uses() -> list[dict]:
    if not HELDOUT_LOG.exists():
        return []
    return [json.loads(line) for line in HELDOUT_LOG.read_text(encoding="utf-8").splitlines() if line.strip()]


def claim_heldout_use(run_id: str, suite: str, purpose: str) -> None:
    """Record one use of the held-out split for this suite, or refuse."""
    used = [u for u in heldout_uses() if u["suite"] == suite]
    if len(used) >= HELDOUT_MAX_USES:
        raise HeldOutExhausted(
            f"The held-out {suite} set has been used {len(used)} times "
            f"({', '.join(u['purpose'] for u in used)}); the limit is {HELDOUT_MAX_USES}."
        )
    with HELDOUT_LOG.open("a", encoding="utf-8") as log:
        log.write(json.dumps({"run_id": run_id, "suite": suite, "purpose": purpose,
                              "at": time.strftime("%Y-%m-%dT%H:%M:%S")}) + "\n")
