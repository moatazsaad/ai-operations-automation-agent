"""Run one risk review against the live model and measure it.

Uses the synthetic ai_ops_test database only: importing tests.conftest
recreates it from schema.sql + seed.sql and points DATABASE_URL at it, so
this never reads or writes the database in your .env. It costs real model
calls (about $0.001 per review at the prices measured in
docs/learning/17-agentic-workflows.md §4.8).

Prints each analysed risk, every stored action, the validation and
duplicate events, token use, the cost the Hugging Face router billed, and
wall time. With --approve it then races four approvals on the first action
(exactly one may execute), approves the rest, and rejects the last. Slack
is never called: every notifier only records the text.

Usage:
    python -m scripts.live_risk_review [--max-risks 5] [--approve]

LLM_MODEL selects the model, as it does for the API.
"""

import argparse
import asyncio
import json
import os
import time

import tests.conftest  # noqa: F401  - resets ai_ops_test and points DATABASE_URL at it

import litellm
from agents.mcp import MCPServerStdio, create_static_tool_filter
from litellm.integrations.custom_logger import CustomLogger

from app.agent import build_model, mcp_server_params
from app.database.db import get_connection
from app.security import READ_ONLY_BLOCKED_MCP_TOOLS
from app.services import action_service, audit_service
from app.workflows.reasoners import LlmReasoner
from app.workflows.risk_review import run_risk_review

# A placeholder channel so notification proposals validate; nothing is sent.
os.environ["SLACK_OPS_CHANNEL"] = "#live-validation"
litellm.suppress_debug_info = True


class _Billing(CustomLogger):
    """Collects the router-reported usage and cost of every model request."""

    def __init__(self):
        super().__init__()
        self.ok, self.failed = [], 0

    async def async_log_success_event(self, kwargs, response_obj, start_time, end_time):
        usage = getattr(response_obj, "usage", None)
        self.ok.append((getattr(usage, "prompt_tokens", 0) or 0, getattr(usage, "completion_tokens", 0) or 0,
                        getattr(usage, "cost", 0) or 0))

    async def async_log_failure_event(self, kwargs, response_obj, start_time, end_time):
        self.failed += 1


def _clean_agent_tables() -> None:
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("TRUNCATE agent_audit_events, agent_actions, agent_runs RESTART IDENTITY CASCADE")
        conn.commit()
    finally:
        conn.close()


async def _review(max_risks: int) -> dict:
    server = MCPServerStdio(
        params=mcp_server_params(), cache_tools_list=True, name="live-readonly",
        tool_filter=create_static_tool_filter(blocked_tool_names=READ_ONLY_BLOCKED_MCP_TOOLS),
    )
    async with server:
        return await run_risk_review(LlmReasoner(server), actor="live-validation", actor_role="operator",
                                     max_risks=max_risks, notifier=lambda channel, text: None)


def _approve(action_id: int, notes: list) -> str:
    try:
        return action_service.approve_action(action_id, actor="live-validation", actor_role="operator",
                                             notifier=lambda channel, text: notes.append(text))["status"]
    except action_service.ActionConflict:
        return "409"


async def _exercise_approvals(action_ids: list[int]) -> None:
    notes: list[str] = []
    first, rest = action_ids[0], action_ids[1:]
    raced = await asyncio.gather(*[asyncio.to_thread(_approve, first, notes) for _ in range(4)])
    print(f"\nfour concurrent approvals of #{first}: {sorted(raced)}")
    for action_id in rest[:-1]:
        print(f"approve #{action_id}: {_approve(action_id, notes)}")
    if rest:
        rejected = action_service.reject_action(rest[-1], actor="live-validation", actor_role="operator")
        print(f"reject #{rest[-1]}: {rejected['status']}")
    print(f"repeat approval of #{first}: {_approve(first, notes)}")
    print(f"notifications an executor would have posted: {len(notes)}")
    print(f"documents written under {action_service.ACTIONS_DIR}/ (delete them when done)")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--max-risks", type=int, default=5)
    parser.add_argument("--approve", action="store_true", help="also exercise approve / reject / repeat")
    args = parser.parse_args()

    billing = _Billing()
    litellm.callbacks = [billing]
    _clean_agent_tables()

    started = time.monotonic()
    run = asyncio.run(_review(args.max_risks))
    elapsed = time.monotonic() - started

    print(f"model={build_model().model}  run #{run['id']}: {run['status']}, reasoning {run['reasoning_status']}, "
          f"{run['analyzed_count']} analysed, {run['llm_calls']} model turns, {elapsed:.1f}s")
    action_ids = []
    for finding in run["findings"]:
        if finding["analysis_status"] == "not_selected":
            continue
        analysis = finding["analysis"] or {}
        print(f"\n#{finding['rank']} {finding['risk']['risk_key']}: {finding['analysis_status']} "
              f"{finding['analysis_error'] or ''}")
        if analysis:
            print(f"  [{analysis['confidence']}] {analysis['root_cause']}")
            for item in analysis["evidence"]:
                print(f"    - {item}")
        for action_id in finding["proposed_action_ids"]:
            action = action_service.get_action(action_id)
            action_ids.append(action_id)
            print(f"  action #{action_id} {action['action_type']}: {json.dumps(action['params'])}")

    for event in audit_service.list_events(run_id=run["id"], limit=500):
        if event["event_type"] in {"action_proposal_invalid", "action_proposal_duplicate"}:
            print(f"\n{event['event_type']}: {json.dumps(event['detail'])}")

    tokens_in = sum(item[0] for item in billing.ok)
    tokens_out = sum(item[1] for item in billing.ok)
    print(f"\n{len(billing.ok)} model requests ({billing.failed} failed attempts), "
          f"{tokens_in} input + {tokens_out} output tokens, billed ${sum(item[2] for item in billing.ok):.6f}")

    if args.approve and action_ids:
        asyncio.run(_exercise_approvals(action_ids))


if __name__ == "__main__":
    main()
