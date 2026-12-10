"""The spending limits, enforced before every model request.

Agreed limits (Phase 3 approval): $0.50 per run and $2.00 for the whole
phase. Every model the harness uses - the agent under test and the judge -
is a BudgetedModel, so no request can reach the provider without passing
BudgetGuard.check() first.

How a limit is enforced when the cost of a request is only known after it
returns: the guard holds back REQUEST_RESERVE_USD, a deliberately pessimistic
price for one request, and refuses to send a request unless
spent + reserve still fits under both limits. So a run stops *before* a
limit, never after it.

Where the cost comes from: the Hugging Face router reports the billed cost
in the response's usage (litellm exposes it as usage.cost). When a response
carries no cost, it is priced from its token counts at FALLBACK prices set
well above any rate measured, and marked `estimated` in the ledger. A
request that failed is assumed to have cost nothing - providers don't bill
rejected requests - and is counted separately.

The ledger (evals/spend_ledger.jsonl, committed) has one line per request.
The phase total is the sum of every line in it, so spend survives a crash:
each line is appended as soon as the response arrives.

Not covered: spend outside this harness (the app, scripts/live_risk_review.py)
is not in the ledger. The $2.00 phase limit is for eval spend only.
"""

import json
import time
from dataclasses import dataclass
from pathlib import Path

from agents.extensions.models.litellm_model import LitellmModel

RUN_LIMIT_USD = 0.50
PHASE_LIMIT_USD = 2.00

# Measured live: ~$0.0002 per gpt-oss-20b request (docs/learning/17 §4.8).
# One cent per request is ~50x that, and covers a long judge request to
# gpt-oss-120b too.
REQUEST_RESERVE_USD = 0.01

# Per million tokens, used only when the router reports no cost. Several
# times the published router prices for both models, on purpose.
FALLBACK_USD_PER_MILLION = {"input": 1.00, "output": 5.00}

LEDGER_PATH = Path(__file__).resolve().parent / "spend_ledger.jsonl"


class BudgetExceeded(Exception):
    """Raised instead of sending a request that could cross a limit."""


def ledger_total(path: Path = LEDGER_PATH) -> float:
    if not path.exists():
        return 0.0
    total = 0.0
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            total += float(json.loads(line)["cost_usd"])
    return total


@dataclass
class RequestRecord:
    model: str
    input_tokens: int
    output_tokens: int
    cost_usd: float
    estimated: bool
    provider: str | None
    latency_s: float


class BudgetGuard:
    def __init__(
        self,
        run_id: str,
        *,
        ledger_path: Path = LEDGER_PATH,
        run_limit: float = RUN_LIMIT_USD,
        phase_limit: float = PHASE_LIMIT_USD,
        reserve: float = REQUEST_RESERVE_USD,
    ):
        self.run_id = run_id
        self.ledger_path = ledger_path
        self.run_limit = run_limit
        self.phase_limit = phase_limit
        self.reserve = reserve
        self.prior_spend = ledger_total(ledger_path)
        self.run_spend = 0.0
        self.requests: list[RequestRecord] = []
        self.failed_requests = 0
        self.exceeded = False

    @property
    def phase_spend(self) -> float:
        return self.prior_spend + self.run_spend

    def check(self) -> None:
        if self.run_spend + self.reserve > self.run_limit:
            self.exceeded = True
            raise BudgetExceeded(f"run limit ${self.run_limit:.2f} would be crossed (spent ${self.run_spend:.4f})")
        if self.phase_spend + self.reserve > self.phase_limit:
            self.exceeded = True
            raise BudgetExceeded(
                f"phase limit ${self.phase_limit:.2f} would be crossed (spent ${self.phase_spend:.4f})"
            )

    def record(self, model: str, response, latency_s: float) -> RequestRecord:
        usage = getattr(response, "usage", None)
        tokens_in = int(getattr(usage, "prompt_tokens", 0) or 0)
        tokens_out = int(getattr(usage, "completion_tokens", 0) or 0)
        hidden = getattr(response, "_hidden_params", None) or {}
        cost = getattr(usage, "cost", None)
        if cost is None:
            cost = hidden.get("response_cost")
        estimated = cost is None
        if estimated:
            cost = (tokens_in * FALLBACK_USD_PER_MILLION["input"]
                    + tokens_out * FALLBACK_USD_PER_MILLION["output"]) / 1_000_000
        record = RequestRecord(model, tokens_in, tokens_out, float(cost), estimated,
                               _provider(hidden), round(latency_s, 3))
        self.run_spend += record.cost_usd
        self.requests.append(record)
        self.ledger_path.parent.mkdir(parents=True, exist_ok=True)
        with self.ledger_path.open("a", encoding="utf-8") as ledger:
            ledger.write(json.dumps({"run_id": self.run_id, "at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                                     **record.__dict__}) + "\n")
        return record

    def record_failure(self) -> None:
        self.failed_requests += 1

    def mark(self) -> int:
        """A position to measure one case's share of the requests from."""
        return len(self.requests)

    def since(self, mark: int) -> dict:
        records = self.requests[mark:]
        return {
            "requests": len(records),
            "input_tokens": sum(r.input_tokens for r in records),
            "output_tokens": sum(r.output_tokens for r in records),
            "cost_usd": round(sum(r.cost_usd for r in records), 6),
            "cost_estimated": any(r.estimated for r in records),
            "providers": sorted({r.provider for r in records if r.provider}),
            "model_latency_s": round(sum(r.latency_s for r in records), 3),
        }


def _provider(hidden: dict) -> str | None:
    # The router names the company that served the request in a response
    # header; litellm keeps response headers under additional_headers.
    headers = hidden.get("additional_headers") or {}
    for key, value in headers.items():
        if str(key).lower().endswith("x-inference-provider"):
            return str(value)
    return None


class BudgetedModel(LitellmModel):
    """LitellmModel that asks the guard before every request.

    Overrides LitellmModel._fetch_response, the one method that calls
    litellm.acompletion. It is private SDK API: openai-agents is pinned in
    requirements.txt, and tests/test_eval_budget.py fails if the override
    stops being on the request path. The SDK's retries call get_response
    again, so every retried attempt is checked too.
    """

    def __init__(self, model: str, guard: BudgetGuard):
        super().__init__(model=model)
        self.guard = guard

    async def _fetch_response(self, *args, **kwargs):
        if kwargs.get("stream"):
            raise NotImplementedError("The eval harness does not stream")
        self.guard.check()
        started = time.monotonic()
        try:
            response = await super()._fetch_response(*args, **kwargs)
        except Exception:
            self.guard.record_failure()
            raise
        self.guard.record(str(self.model), response, time.monotonic() - started)
        return response
