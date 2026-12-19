"""Offline checks for the Markdown report produced from saved scores."""

from evals.report import render


def _report(**metrics):
    manifest = {
        "run_id": "synthetic", "status": "completed", "suite": "analyst", "split": "dev",
        "model": "test", "case_ids": ["a", "b", "c"], "repeats": 1,
        "dataset_hash": "data", "prompt_hash": "prompt", "limits": {"run_usd": 0.1, "phase_usd": 2},
    }
    return render(manifest, {"operational": {}, "scores": metrics})


def test_evidence_pass_rates_distinguish_failed_missing_and_empty_groups():
    report = _report(evidence_calibration={
        "checked": {"rate": 0.5, "k": 1, "n": 2, "ci95": [0.095, 0.905]},
        "limited": {"rate": None, "k": 0, "n": 0, "ci95": None},
        "conflicting": {"rate": None, "k": 0, "n": 0, "ci95": None},
        "None": {"rate": 0, "k": 0, "n": 1, "ci95": [0, 0.793]},
    })
    assert "| Evidence level | Analyst pass rate |" in report
    assert "| Checked | **50%** (1/2; 95% CI 10%–90%) |" in report
    assert "| Limited | — (n=0) |" in report
    assert "| Conflicting | — (n=0) |" in report
    assert "| No indicator | **0%** (0/1;" in report


def test_draft_source_count_uses_scored_drafts_as_denominator():
    report = _report(escalations_written_by_code={"k": 1, "n": 2})
    assert "**1 of 2** scored escalation drafts" in report
    assert "purchase order data" in report


def test_stage6_with_no_scored_drafts_reports_an_empty_sample():
    report = _report(evidence_calibration={"None": {"rate": 0, "k": 0, "n": 3, "ci95": [0, 0.56]}},
                     summary={"escalation_drafts_clean": {"rate": None, "k": 0, "n": 0, "ci95": None}})
    assert "No escalation drafts were scored" in report


def test_older_runs_do_not_imply_zero_code_generated_drafts():
    report = _report(summary={"escalation_drafts_clean": {"rate": None, "k": 0, "n": 0, "ci95": None}})
    assert "Evidence level" not in report
    assert "escalation drafts" not in report
