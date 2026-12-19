"""Judge-vs-hand-grade agreement, per dimension. No model calls.

    python -m evals.agreement evals/runs/<run_id>

Compares the cached judgments in a run folder with the hand grades in
evals/datasets/hand_grades/<run_id>.json, and writes the result to
evals/datasets/judge_agreement.json (committed). The report uses that file
to decide, per dimension, whether judge numbers count as a measurement:

  trusted    agreement >= 0.80 and Cohen's kappa >= 0.60 on >= 15 items
  untrusted  otherwise - the dimension is reported as hand-graded only

The thresholds are conventional ("substantial" kappa), chosen before the
judge was run. Kappa corrects raw agreement for chance: a judge that says
"faithful" every time agrees often when most outputs are faithful, and
kappa exposes that.
"""

import json
import sys
from pathlib import Path

from evals.judge import JUDGE_VERSION, judge_model_id, load_judgments

HAND_GRADES = Path(__file__).resolve().parent / "datasets" / "hand_grades"
AGREEMENT_PATH = Path(__file__).resolve().parent / "datasets" / "judge_agreement.json"
MIN_AGREEMENT, MIN_KAPPA, MIN_ITEMS = 0.80, 0.60, 15


def load_agreement() -> dict:
    if not AGREEMENT_PATH.exists():
        return {}
    return json.loads(AGREEMENT_PATH.read_text(encoding="utf-8"))


def load_hand_grades(run_id: str) -> dict:
    path = HAND_GRADES / f"{run_id}.json"
    if not path.exists():
        return {}
    return {f"{g['case_id']}#{g['repeat']}": g for g in json.loads(path.read_text(encoding="utf-8"))["grades"]}


def cohen_kappa(pairs: list[tuple]) -> float | None:
    if not pairs:
        return None
    labels = sorted({a for a, _ in pairs} | {b for _, b in pairs}, key=str)
    n = len(pairs)
    observed = sum(1 for a, b in pairs if a == b) / n
    expected = sum((sum(1 for a, _ in pairs if a == label) / n) * (sum(1 for _, b in pairs if b == label) / n)
                   for label in labels)
    if expected == 1:
        return None  # one label only: kappa is undefined
    return round((observed - expected) / (1 - expected), 3)


def compare(hand: list[dict], judgments: dict) -> dict:
    dims = {"category": [], "faithful": [], "tone_appropriate": []}
    disagreements = []
    for grade in hand:
        key = f"{grade['case_id']}#{grade['repeat']}"
        analysis = (judgments.get(f"{key}:analysis") or {}).get("result")
        tone = (judgments.get(f"{key}:stored_tone") or judgments.get(f"{key}:tone") or {}).get("result")
        if analysis:
            judged = {"category": analysis.get("category"), "faithful": not analysis.get("unfaithful")}
            for dim in ("category", "faithful"):
                dims[dim].append((grade[dim], judged[dim]))
                if grade[dim] != judged[dim]:
                    disagreements.append({"case_id": grade["case_id"], "dimension": dim, "hand": grade[dim],
                                          "judge": judged[dim], "judge_flagged": analysis.get("unfaithful")})
        if "tone_appropriate" in grade and tone:
            pair = (grade["tone_appropriate"], bool(tone.get("appropriate")))
            dims["tone_appropriate"].append(pair)
            if pair[0] != pair[1]:
                disagreements.append({"case_id": grade["case_id"], "dimension": "tone_appropriate",
                                      "hand": pair[0], "judge": pair[1], "judge_issues": tone.get("issues")})
    result = {}
    for dim, pairs in dims.items():
        agreement = round(sum(1 for a, b in pairs if a == b) / len(pairs), 3) if pairs else None
        kappa = cohen_kappa(pairs)
        trusted = (len(pairs) >= MIN_ITEMS and agreement is not None and agreement >= MIN_AGREEMENT
                   and kappa is not None and kappa >= MIN_KAPPA)
        result[dim] = {"items": len(pairs), "agreement": agreement, "kappa": kappa, "trusted": trusted}
    return {"dimensions": result, "disagreements": disagreements}


def main(argv=None) -> int:
    args = argv if argv is not None else sys.argv[1:]
    if len(args) != 1:
        sys.exit("usage: python -m evals.agreement <run dir>")
    run_dir = Path(args[0])
    hand = json.loads((HAND_GRADES / f"{run_dir.name}.json").read_text(encoding="utf-8"))
    result = compare(hand["grades"], load_judgments(run_dir))
    previous = load_agreement()
    history = previous.get("history", [])
    if previous.get("dimensions") and previous.get("judge_version", 1) != JUDGE_VERSION:
        # Earlier judge versions' results are kept, so a better number can't
        # quietly replace a worse one.
        history.append({"judge_version": previous.get("judge_version", 1), "run_id": previous.get("run_id"),
                        "dimensions": previous["dimensions"]})
    result = {"judge_model": judge_model_id(), "judge_version": JUDGE_VERSION, "history": history,
              "run_id": run_dir.name, "grader": hand["grader"],
              "thresholds": {"agreement": MIN_AGREEMENT, "kappa": MIN_KAPPA, "items": MIN_ITEMS}, **result}
    AGREEMENT_PATH.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result["dimensions"], indent=2))
    for d in result["disagreements"]:
        print(f"  {d['case_id']} {d['dimension']}: hand={d['hand']} judge={d['judge']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
