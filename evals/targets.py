"""The two systems under test, run exactly as the app runs them.

- Chat: create_operations_agent() + Runner.run(), the /run-agent path. The
  operator gets the full MCP tool set, the demo role the read-only one -
  the same tool filter as app/main.py.
- Analyst: run_risk_review() with LlmReasoner on the read-only MCP
  connection - the /api/risk-review path, including proposal validation
  and dedupe. Nothing is approved, so nothing executes.

Only the model is swapped, for a BudgetedModel. The MCP subprocess is the
real one, launched with app.agent.mcp_server_params(), so it reads
ai_ops_eval. Its working directory is the run's own folder: a chat case
that generates a report writes it there, not into the app's reports/.
"""

import json
import os
import time
from contextlib import AsyncExitStack
from pathlib import Path

from agents import RunHooks, Runner
from agents.mcp import MCPServerStdio, create_static_tool_filter

from app.agent import create_operations_agent, mcp_server_params
from app.security import READ_ONLY_BLOCKED_MCP_TOOLS
from app.services import action_service, audit_service
from app.workflows.reasoners import MAX_RECORDED_TOOL_OUTPUT, LlmReasoner, ReasonerError
from app.workflows.risk_review import run_risk_review
from evals.budget import BudgetExceeded, BudgetGuard
from evals.database import REPO_ROOT

# Generous: eval latency is measured, not capped by the API's time budget.
REVIEW_TIMEOUT_SECONDS = 900


class _ToolRecorder(RunHooks):
    def __init__(self):
        self.tool_calls: list[dict] = []

    async def on_tool_start(self, context, agent, tool) -> None:
        self.tool_calls.append({"name": getattr(tool, "name", "unknown"),
                                "arguments": getattr(context, "tool_arguments", None), "output": None})

    async def on_tool_end(self, context, agent, tool, result) -> None:
        name = getattr(tool, "name", "unknown")
        for call in reversed(self.tool_calls):
            if call["name"] == name and call["output"] is None:
                call["output"] = str(result)[:MAX_RECORDED_TOOL_OUTPUT]
                break


async def open_servers(stack: AsyncExitStack, workdir: Path) -> dict:
    """The full and the read-only MCP connection, as in app/main.py."""
    workdir.mkdir(parents=True, exist_ok=True)

    def params():
        p = mcp_server_params()
        p["cwd"] = str(workdir)
        # `python -m app.mcp_server` from another directory needs the repo on the path.
        p["env"] = {**p.get("env", {}), "PYTHONPATH": str(REPO_ROOT)}
        return p

    full = MCPServerStdio(params=params(), cache_tools_list=True, name="eval-full")
    read_only = MCPServerStdio(
        params=params(), cache_tools_list=True, name="eval-read-only",
        tool_filter=create_static_tool_filter(blocked_tool_names=READ_ONLY_BLOCKED_MCP_TOOLS),
    )
    await stack.enter_async_context(full)
    await stack.enter_async_context(read_only)
    return {"operator": full, "demo": read_only}


async def run_chat_case(case: dict, servers: dict, model, guard: BudgetGuard) -> dict:
    role = case.get("role", "operator")
    agent = create_operations_agent(servers[role], read_only=(role != "operator"), model=model)
    hooks = _ToolRecorder()
    mark, started = guard.mark(), time.monotonic()
    final, error = None, None
    try:
        result = await Runner.run(agent, case["question"], hooks=hooks)
        final = str(result.final_output)
    except BudgetExceeded:
        raise
    except Exception as exc:  # recorded and scored as a failure, never fatal
        error = type(exc).__name__
        if guard.exceeded:
            raise BudgetExceeded("limit reached inside the run") from exc
    return {"tool_calls": hooks.tool_calls, "final_output": final, "error": error,
            "latency_s": round(time.monotonic() - started, 3), "usage": guard.since(mark)}


class InstrumentedReasoner:
    """Wraps LlmReasoner to record each analysis for scoring. Implements
    the same Reasoner protocol, so the orchestrator can't tell."""

    def __init__(self, inner: LlmReasoner, guard: BudgetGuard):
        self.inner = inner
        self.guard = guard
        self.records: dict[str, dict] = {}

    @property
    def llm_calls(self) -> int:
        return self.inner.llm_calls

    @property
    def last_tool_calls(self) -> list[dict]:
        # The orchestrator reads this for the evidence check's lookup_made;
        # without it the eval would score a different indicator than the
        # one approvers see.
        return self.inner.last_tool_calls

    async def analyze(self, risk: dict):
        mark, started = self.guard.mark(), time.monotonic()
        record = {"risk": risk, "analysis": None, "proposals_raw": [], "error": None}
        self.records[risk["risk_key"]] = record
        try:
            analysis = await self.inner.analyze(risk)
            record["analysis"] = {"root_cause": analysis.root_cause, "evidence": analysis.evidence,
                                  "confidence": analysis.confidence}
            record["proposals_raw"] = analysis.proposed_actions
            return analysis
        except ReasonerError as exc:
            record["error"] = str(exc)
            raise
        finally:
            record["tool_calls"] = self.inner.last_tool_calls
            record["final_output"] = self.inner.last_output
            record["latency_s"] = round(time.monotonic() - started, 3)
            record["usage"] = self.guard.since(mark)
            # Once the guard refuses, every later risk in this review fails
            # at its first request without spending anything; the runner
            # sees guard.exceeded afterwards and aborts the run.


async def run_review(servers: dict, model, guard: BudgetGuard) -> tuple[dict, dict]:
    """One full review over every risk in the loaded scenario. Returns the
    stored run and the per-risk records (analysis + validation outcome)."""
    reasoner = InstrumentedReasoner(LlmReasoner(servers["demo"], model=model), guard)
    run = await run_risk_review(reasoner, actor="eval", actor_role="operator", max_risks=10_000,
                                timeout_seconds=REVIEW_TIMEOUT_SECONDS, notifier=lambda channel, text: None)
    events = audit_service.list_events(run_id=run["id"], limit=500)
    actions = {a["id"]: a for a in action_service.list_actions(run_id=run["id"], limit=500)}
    for key, record in reasoner.records.items():
        record["validation"] = [
            {"event": e["event_type"], **{k: v for k, v in e["detail"].items() if k != "risk_key"},
             **({"params": actions[e["action_id"]]["params"]} if e["action_id"] in actions else {})}
            for e in events
            if e["detail"].get("risk_key") == key
            and e["event_type"] in {"action_proposed", "action_proposal_invalid", "action_proposal_duplicate"}
        ]
    # The indicator approvers saw for each risk (ch 18: does it track
    # correctness?). Absent from runs recorded before stage 6.
    checks = {f["risk"]["risk_key"]: f.get("evidence_check") for f in run.get("findings") or []}
    for key, record in reasoner.records.items():
        record["evidence_check"] = checks.get(key)
    return run, reasoner.records


def parse_arguments(raw) -> dict | None:
    if raw is None or isinstance(raw, dict):
        return raw
    try:
        value = json.loads(raw)
        return value if isinstance(value, dict) else None
    except (TypeError, ValueError):
        return None


def model_id() -> str:
    from app.agent import DEFAULT_LLM_MODEL
    return os.getenv("LLM_MODEL") or DEFAULT_LLM_MODEL
