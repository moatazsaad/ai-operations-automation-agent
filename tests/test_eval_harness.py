"""The eval harness's own machinery: spending limits, the held-out limit,
run records and re-scoring. No model calls and no eval database.

These modules must not import evals.environment, which repoints
DATABASE_URL at ai_ops_eval; the last test checks that.
"""

import asyncio
import json
import os
from types import SimpleNamespace

import pytest
from agents.extensions.models.litellm_model import LitellmModel

from evals import budget, datasets
from evals.budget import BudgetedModel, BudgetExceeded, BudgetGuard
from evals.score import percentile, score_run, wilson


def _response(cost=0.0002, prompt=1000, completion=200, provider="novita"):
    usage = SimpleNamespace(prompt_tokens=prompt, completion_tokens=completion, cost=cost)
    return SimpleNamespace(usage=usage, _hidden_params={
        "additional_headers": {"llm_provider-x-inference-provider": provider}})


def test_guard_records_billed_cost_and_appends_ledger(tmp_path):
    ledger = tmp_path / "ledger.jsonl"
    guard = BudgetGuard("r1", ledger_path=ledger)
    record = guard.record("m", _response(cost=0.0003), 1.5)
    assert (record.cost_usd, record.estimated, record.provider) == (0.0003, False, "novita")
    line = json.loads(ledger.read_text().strip())
    assert line["run_id"] == "r1" and line["cost_usd"] == 0.0003
    # A second guard sees the first run's spend as prior phase spend.
    assert BudgetGuard("r2", ledger_path=ledger).prior_spend == pytest.approx(0.0003)


def test_missing_cost_is_priced_pessimistically_and_marked(tmp_path):
    guard = BudgetGuard("r", ledger_path=tmp_path / "l.jsonl")
    record = guard.record("m", _response(cost=None, prompt=1_000_000, completion=0), 0.1)
    assert record.estimated
    assert record.cost_usd == budget.FALLBACK_USD_PER_MILLION["input"]


def test_run_limit_refuses_before_crossing(tmp_path):
    guard = BudgetGuard("r", ledger_path=tmp_path / "l.jsonl", run_limit=0.05, reserve=0.01)
    guard.record("m", _response(cost=0.039), 0.1)
    guard.check()  # 0.039 + 0.01 still fits
    guard.record("m", _response(cost=0.002), 0.1)
    with pytest.raises(BudgetExceeded, match="run limit"):
        guard.check()  # 0.041 + 0.01 would not
    assert guard.exceeded


def test_phase_limit_counts_earlier_runs(tmp_path):
    ledger = tmp_path / "l.jsonl"
    ledger.write_text(json.dumps({"run_id": "old", "cost_usd": 1.995}) + "\n")
    guard = BudgetGuard("r", ledger_path=ledger, phase_limit=2.0, reserve=0.01)
    with pytest.raises(BudgetExceeded, match="phase limit"):
        guard.check()


def test_budgeted_model_checks_before_every_request(tmp_path, monkeypatch):
    calls = []

    async def fake_fetch(self, *args, **kwargs):
        calls.append(kwargs.get("stream"))
        return _response(cost=0.004)

    # The override must sit on the real request path: patch the parent's
    # method, which is the one that calls litellm.acompletion.
    monkeypatch.setattr(LitellmModel, "_fetch_response", fake_fetch)
    guard = BudgetGuard("r", ledger_path=tmp_path / "l.jsonl", run_limit=0.02, reserve=0.01)
    model = BudgetedModel("huggingface/openai/gpt-oss-20b", guard)

    async def go():
        for _ in range(5):
            await model._fetch_response(None, [], None, [], None, [], None, None, stream=False)

    with pytest.raises(BudgetExceeded):
        asyncio.run(go())
    # 0.004 per request, 0.01 reserve, 0.02 limit: the 3rd request would
    # need 0.008 + 0.01 <= 0.02 (ok), the 4th 0.012 + 0.01 (refused).
    assert len(calls) == 3
    assert guard.run_spend == pytest.approx(0.012)


def test_budgeted_model_counts_failed_requests_as_free(tmp_path, monkeypatch):
    async def failing(self, *args, **kwargs):
        raise RuntimeError("upstream 429")

    monkeypatch.setattr(LitellmModel, "_fetch_response", failing)
    guard = BudgetGuard("r", ledger_path=tmp_path / "l.jsonl")
    with pytest.raises(RuntimeError):
        asyncio.run(BudgetedModel("m", guard)._fetch_response(None, [], None, [], None, [], None, None))
    assert guard.failed_requests == 1 and guard.run_spend == 0


def test_budgeted_model_overrides_the_method_get_response_calls():
    # Guards against an SDK upgrade renaming the private method, which
    # would silently route requests around the guard.
    import inspect

    assert "_fetch_response" in inspect.getsource(LitellmModel.get_response)
    assert "litellm.acompletion" in inspect.getsource(LitellmModel._fetch_response)


def test_limits_are_the_agreed_ones():
    assert (budget.RUN_LIMIT_USD, budget.PHASE_LIMIT_USD) == (0.50, 2.00)


def test_heldout_split_allows_two_uses_then_refuses(tmp_path, monkeypatch):
    monkeypatch.setattr(datasets, "HELDOUT_LOG", tmp_path / "uses.jsonl")
    datasets.claim_heldout_use("a", "chat", "baseline")
    datasets.claim_heldout_use("b", "chat", "final")
    datasets.claim_heldout_use("c", "analyst", "baseline")  # counted per suite
    with pytest.raises(datasets.HeldOutExhausted):
        datasets.claim_heldout_use("d", "chat", "final")


def test_wilson_interval_and_percentile():
    assert wilson(0, 0) is None
    low, high = wilson(9, 10)
    assert 0.55 < low < 0.6 and 0.98 < high <= 1.0
    assert wilson(10, 10)[1] == 1.0
    assert percentile([1.0, 2.0, 3.0, 4.0], 0.5) == 2.0
    assert percentile([1.0, 2.0, 3.0, 4.0], 0.95) == 4.0


def test_recorded_run_rescores_without_model_calls(tmp_path):
    run = tmp_path / "run"
    run.mkdir()
    (run / "manifest.json").write_text(json.dumps({
        "run_id": "x", "status": "completed", "suite": "chat", "split": "smoke", "repeats": 1,
        "case_ids": ["a", "b"], "model": "m", "git": {}, "dataset_hash": "d", "prompt_hash": "p",
        "limits": {"run_usd": 0.5, "phase_usd": 2.0}, "spend": {"run_usd": 0.0003}}))
    lines = [
        {"kind": "chat", "case_id": "a", "case": {"id": "a", "scenario": "baseline"}, "latency_s": 2.0, "error": None,
         "usage": {"requests": 2, "input_tokens": 900, "output_tokens": 100, "cost_usd": 0.0002,
                   "providers": ["novita"]}},
        {"kind": "chat", "case_id": "b", "case": {"id": "b", "scenario": "baseline"}, "latency_s": 4.0, "error": "MaxTurnsExceeded",
         "usage": {"requests": 1, "input_tokens": 500, "output_tokens": 0, "cost_usd": 0.0001,
                   "providers": ["novita"]}},
    ]
    (run / "transcripts.jsonl").write_text("\n".join(json.dumps(line) for line in lines))
    report = score_run(run)
    scores = json.loads((run / "scores.json").read_text())
    assert scores["operational"]["attempts"] == 2
    assert scores["operational"]["completion_rate"] == 0.5
    assert scores["operational"]["providers"] == {"novita": 2}
    assert "MaxTurnsExceeded" in report.read_text()


def test_harness_modules_leave_database_url_alone():
    # conftest points DATABASE_URL at ai_ops_test; importing the modules
    # above must not have repointed it at the eval database.
    from tests.conftest import _test_url

    assert os.environ["DATABASE_URL"] == _test_url


def test_a_candidate_models_runs_are_tagged_with_its_name():
    from evals.records import new_run_id

    assert new_run_id("chat", "dev").endswith("-chat-dev")
    tagged = new_run_id("chat", "dev", model_tag="huggingface/deepseek-ai/DeepSeek-V4-Flash-0731")
    assert tagged.endswith("-chat-dev-deepseek-v4-flash-0731")
