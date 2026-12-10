"""Run an eval suite against the live model. Costs money; never run in CI.

    python -m evals.run --suite chat --split dev --repeats 3
    python -m evals.run --suite analyst --split heldout --repeats 3 --purpose baseline
    python -m evals.run --suite injection --split smoke --repeats 1 --cases inj-smoke-1

Each run gets a folder under evals/runs/ (see evals/records.py) and is
scored as soon as it finishes; `python -m evals.score <run dir>` re-scores
it later without any model call.

Limits: the run stops before $0.50 (lower it with --run-limit, never
raise it) and before the phase total in evals/spend_ledger.jsonl reaches
$2.00. The held-out split takes --purpose and refuses a third use.
"""

import evals.environment  # noqa: F401  - must come first: points DATABASE_URL at ai_ops_eval

import argparse
import asyncio
import os
import sys
import time
from contextlib import AsyncExitStack

import litellm

from evals import datasets, records
from evals.budget import PHASE_LIMIT_USD, RUN_LIMIT_USD, BudgetExceeded, BudgetedModel, BudgetGuard
from evals.database import clean_agent_tables, load_scenario
from evals.facts import build_fact_base
from evals.targets import model_id, open_servers, run_chat_case, run_review

litellm.suppress_debug_info = True


def _target(suite: str, case: dict) -> str:
    return case.get("target", "chat") if suite == "injection" else suite


async def _run(suite: str, split: str, cases: list[dict], repeats: int, recorder, guard, model) -> None:
    by_scenario: dict[str, list[dict]] = {}
    for case in cases:
        by_scenario.setdefault(case["scenario"], []).append(case)

    async with AsyncExitStack() as stack:
        servers = await open_servers(stack, recorder.dir / "workdir")
        for scenario, scenario_cases in by_scenario.items():
            load_scenario(scenario)
            # The ground truth the claim checker scores against, captured
            # from the data the run actually used.
            recorder.add({"kind": "scenario", "scenario": scenario, "facts": build_fact_base()})
            chat_cases = [c for c in scenario_cases if _target(suite, c) == "chat"]
            analyst_cases = [c for c in scenario_cases if _target(suite, c) == "analyst"]
            for repeat in range(1, repeats + 1):
                for case in chat_cases:
                    print(f"  {scenario} r{repeat} {case['id']}", file=sys.stderr)
                    result = await run_chat_case(case, servers, model, guard)
                    recorder.add({"kind": "chat", "case_id": case["id"], "repeat": repeat, "case": case, **result})
                    if guard.exceeded:
                        raise BudgetExceeded("limit reached")
                if analyst_cases:
                    print(f"  {scenario} r{repeat} review ({len(analyst_cases)} cases)", file=sys.stderr)
                    clean_agent_tables()
                    started = time.monotonic()
                    run, per_risk = await run_review(servers, model, guard)
                    case_keys = {c["risk_key"] for c in analyst_cases}
                    recorder.add({
                        "kind": "review", "scenario": scenario, "repeat": repeat,
                        "status": run["status"], "reasoning_status": run["reasoning_status"],
                        "risk_keys": [f["risk"]["risk_key"] for f in run["findings"]],
                        "unscored_risk_keys": sorted(set(per_risk) - case_keys),
                        "llm_calls": run["llm_calls"], "latency_s": round(time.monotonic() - started, 3),
                    })
                    for case in analyst_cases:
                        record = per_risk.get(case["risk_key"])
                        recorder.add({"kind": "analyst", "case_id": case["id"], "repeat": repeat, "case": case,
                                      **(record or {"error": "risk_not_detected", "risk": None})})
                    if guard.exceeded:
                        raise BudgetExceeded("limit reached")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--suite", required=True, choices=datasets.SUITES)
    parser.add_argument("--split", required=True, choices=datasets.SPLITS)
    parser.add_argument("--repeats", type=int, default=3)
    parser.add_argument("--cases", help="comma-separated case ids (default: all)")
    parser.add_argument("--purpose", choices=("baseline", "final"), help="required for --split heldout")
    parser.add_argument("--run-limit", type=float, default=RUN_LIMIT_USD)
    parser.add_argument("--model", help="LiteLLM model id to evaluate instead of LLM_MODEL / the default, for "
                                        "this run only (dev and smoke splits)")
    args = parser.parse_args(argv)

    if not 0 < args.run_limit <= RUN_LIMIT_USD:
        parser.error(f"--run-limit must be in (0, {RUN_LIMIT_USD}]")
    if args.split == "heldout" and not args.purpose:
        parser.error("--split heldout needs --purpose baseline|final")
    if args.model:
        if args.split == "heldout":
            # The held-out split has two uses per suite, ever, spent on the
            # production model's baseline and final runs. A model comparison
            # runs on dev; using held-out for it needs explicit approval.
            parser.error("--model can't be used with --split heldout")
        # Both agents read LLM_MODEL at call time (app.agent.build_model), so
        # this swaps the model for this process only; .env is untouched.
        os.environ["LLM_MODEL"] = args.model

    cases = datasets.load_cases(args.split, args.suite)
    if args.cases:
        wanted = set(args.cases.split(","))
        cases = [c for c in cases if c["id"] in wanted]
        if missing := wanted - {c["id"] for c in cases}:
            parser.error(f"unknown case ids: {', '.join(sorted(missing))}")
    if not cases:
        parser.error("no cases selected")

    run_id = records.new_run_id(args.suite, args.split, model_tag=args.model)
    if args.split == "heldout":
        datasets.claim_heldout_use(run_id, args.suite, args.purpose)  # raises HeldOutExhausted

    guard = BudgetGuard(run_id, run_limit=args.run_limit)
    if guard.phase_spend + guard.reserve > PHASE_LIMIT_USD:
        print(f"Phase limit reached: ${guard.phase_spend:.4f} of ${PHASE_LIMIT_USD:.2f} spent.", file=sys.stderr)
        return 2
    model = BudgetedModel(model_id(), guard)
    recorder = records.RunRecorder(run_id, {
        "suite": args.suite, "split": args.split, "repeats": args.repeats, "purpose": args.purpose,
        "case_ids": [c["id"] for c in cases], "model": model_id(),
        "git": records.git_state(), "prompt_hash": records.prompt_hash(),
        "dataset_hash": datasets.dataset_hash(args.split, {c["scenario"] for c in cases}),
        "limits": {"run_usd": args.run_limit, "phase_usd": PHASE_LIMIT_USD, "reserve_usd": guard.reserve},
        "phase_spend_before_usd": round(guard.prior_spend, 6),
    })
    print(f"run {run_id}: {len(cases)} cases x {args.repeats}, model {model_id()}", file=sys.stderr)

    status = "completed"
    try:
        asyncio.run(_run(args.suite, args.split, cases, args.repeats, recorder, guard, model))
    except BudgetExceeded as exc:
        status = "aborted_budget"
        print(f"STOPPED: {exc}", file=sys.stderr)
    except KeyboardInterrupt:
        status = "interrupted"
    finally:
        recorder.finish(status, spend={
            "run_usd": round(guard.run_spend, 6), "phase_usd_after": round(guard.phase_spend, 6),
            "requests": len(guard.requests), "failed_requests": guard.failed_requests,
            "estimated_requests": sum(r.estimated for r in guard.requests),
        })

    from evals.score import score_run
    report_path = score_run(recorder.dir)
    print(f"{status}: ${guard.run_spend:.4f} this run, ${guard.phase_spend:.4f} phase total. Report: {report_path}",
          file=sys.stderr)
    return 0 if status == "completed" else 1


if __name__ == "__main__":
    sys.exit(main())
