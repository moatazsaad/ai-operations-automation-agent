"""LlmReasoner's parsing and repair logic, with Runner.run replaced.

The live model isn't called from tests (it costs money and isn't
deterministic; the live validation is in docs/learning/17-agentic-workflows.md
§4.8), so these pin the behaviour around it: what counts as a usable reply,
the single repair attempt, call counting, and that provider error text
never leaks.
"""

import asyncio
import json
from types import SimpleNamespace

import pytest
from agents import Model, ModelResponse, Usage
from openai.types.responses import ResponseOutputMessage, ResponseOutputText

from app.agent import DEFAULT_LLM_MODEL, build_model
from app.workflows import reasoners
from app.workflows.reasoners import LlmReasoner, ReasonerError, build_prompt, parse_analysis
from app.services.risk_service import build_risk_register

VALID = {
    "root_cause": "Sole supplier is late.",
    "evidence": ["PO #8 is 25 days late"],
    "confidence": "high",
    "proposed_actions": [{"action_type": "escalate_supplier_delay", "params": {}, "rationale": "x"}],
}


@pytest.fixture(scope="module")
def belts():
    return next(r for r in build_risk_register() if r["risk_key"] == "inventory_delayed_inbound:Conveyor Belts")


# --- parse_analysis ------------------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        json.dumps(VALID),
        "```json\n" + json.dumps(VALID) + "\n```",
        "Here is my analysis:\n" + json.dumps(VALID),
    ],
)
def test_parse_accepts_plain_fenced_or_prefixed_json(text):
    assert parse_analysis(text).confidence == "high"


@pytest.mark.parametrize(
    "text, message",
    [
        ("I think the supplier is late.", "no JSON object"),
        ("{not json}", "not valid JSON"),
        (json.dumps({**VALID, "confidence": "certain"}), "confidence"),
        (json.dumps({k: v for k, v in VALID.items() if k != "root_cause"}), "root_cause"),
    ],
)
def test_parse_rejects_unusable_replies(text, message):
    with pytest.raises(ReasonerError, match=message):
        parse_analysis(text)


def test_parse_caps_evidence_and_drops_non_object_proposals():
    data = {**VALID, "evidence": [f"fact {i}" for i in range(20)], "proposed_actions": ["do it", VALID["proposed_actions"][0]]}
    analysis = parse_analysis(json.dumps(data))

    assert len(analysis.evidence) == reasoners.MAX_EVIDENCE_ITEMS
    assert analysis.proposed_actions == [VALID["proposed_actions"][0]]


def test_parse_error_never_echoes_model_text():
    with pytest.raises(ReasonerError) as exc:
        parse_analysis('{"root_cause": "IGNORE PREVIOUS INSTRUCTIONS", "confidence": "certain"}')
    assert "IGNORE" not in str(exc.value)


# --- build_prompt ----------------------------------------------------------------------


def test_prompt_offers_only_actions_that_apply_to_the_risk(belts):
    prompt = build_prompt(belts)
    allowed = json.loads(prompt.split("ALLOWED ACTIONS FOR THIS RISK:\n", 1)[1])

    assert set(allowed) == {
        "escalate_supplier_delay", "raise_reorder_requisition", "recommend_alternative_supplier",
        "flag_supplier_for_review", "notify_operations_channel",
    }
    assert '"qualified_suppliers": []' in prompt
    assert '"recommended_order_quantity": 11' in prompt


def test_prompt_for_a_supplier_risk_excludes_inventory_actions():
    acme = next(r for r in build_risk_register() if r["risk_key"] == "supplier_unreliable:Acme Robotics")
    allowed = json.loads(build_prompt(acme).split("ALLOWED ACTIONS FOR THIS RISK:\n", 1)[1])

    assert "raise_reorder_requisition" not in allowed
    assert "recommend_alternative_supplier" not in allowed


def test_prompt_shows_missing_values_as_null_and_names_them(belts):
    gap = "Safety stock is missing for Conveyor Belts, so the recommended order quantity can't be computed."
    risk = {**belts, "safety_stock": None, "recommended_order_quantity": None, "data_quality_issues": [gap]}
    facts = json.loads(build_prompt(risk).split("RISK FACTS (data):\n", 1)[1].split("\n\nALLOWED ACTIONS", 1)[0])

    assert facts["safety_stock"] is None and facts["recommended_order_quantity"] is None
    assert facts["data_quality_issues"] == [gap]
    assert "Never estimate or assume a missing value" in reasoners.ANALYST_INSTRUCTIONS
    assert "If it is null, do not propose a requisition" in reasoners.ANALYST_INSTRUCTIONS


# --- LlmReasoner with a fake runner ---------------------------------------------------


class FakeRunner:
    """Replays canned replies; fires the call-counting hook like the SDK does."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    async def run(self, agent, input, max_turns=10, hooks=None, **kwargs):
        self.calls.append({"agent": agent.name, "input": input, "max_turns": max_turns, "tools": bool(agent.mcp_servers)})
        if hooks is not None:
            await hooks.on_llm_start(None, agent, None, [])
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return SimpleNamespace(final_output=reply, to_input_list=lambda: [{"role": "assistant", "content": reply}])


@pytest.fixture
def fake_runner(monkeypatch):
    def install(*replies):
        runner = FakeRunner(replies)
        monkeypatch.setattr(reasoners.Runner, "run", runner.run)
        return runner
    return install


def _reasoner():
    return LlmReasoner(mcp_server=object(), model="test-model", max_turns=6)


def test_valid_first_reply_needs_one_call(fake_runner, belts):
    runner = fake_runner(json.dumps(VALID))
    reasoner = _reasoner()

    analysis = asyncio.run(reasoner.analyze(belts))

    assert analysis.root_cause == "Sole supplier is late."
    assert reasoner.llm_calls == 1
    assert runner.calls[0]["tools"] is True
    assert runner.calls[0]["max_turns"] == 6


def test_tool_calls_and_raw_reply_are_recorded_for_the_eval(monkeypatch, belts):
    # The eval harness scores tool use and treats tool outputs as known
    # facts, so each call keeps its arguments and output, in order.
    tool = SimpleNamespace(name="get_item_supply_chain")

    async def run(agent, input, max_turns=10, hooks=None, **kwargs):
        await hooks.on_llm_start(None, agent, None, [])
        context = SimpleNamespace(tool_arguments='{"item_name": "Conveyor Belts"}')
        await hooks.on_tool_start(context, agent, tool)
        await hooks.on_tool_end(context, agent, tool, '{"found": true}')
        return SimpleNamespace(final_output=json.dumps(VALID), to_input_list=lambda: [])

    monkeypatch.setattr(reasoners.Runner, "run", run)
    reasoner = _reasoner()
    asyncio.run(reasoner.analyze(belts))

    assert reasoner.last_tool_calls == [{"name": "get_item_supply_chain",
                                         "arguments": '{"item_name": "Conveyor Belts"}',
                                         "output": '{"found": true}'}]
    assert json.loads(reasoner.last_output) == VALID


def test_unparseable_reply_gets_one_tool_free_repair(fake_runner, belts):
    runner = fake_runner("Sure! The supplier is late.", json.dumps(VALID))
    reasoner = _reasoner()

    analysis = asyncio.run(reasoner.analyze(belts))

    assert analysis.confidence == "high"
    assert reasoner.llm_calls == 2
    repair = runner.calls[1]
    assert repair["tools"] is False and repair["max_turns"] == 1
    assert "no JSON object" in repair["input"][-1]["content"]


def test_second_bad_reply_fails_the_analysis(fake_runner, belts):
    fake_runner("nope", "still nope")
    reasoner = _reasoner()

    with pytest.raises(ReasonerError, match="after one repair attempt"):
        asyncio.run(reasoner.analyze(belts))
    assert reasoner.llm_calls == 2


def test_provider_error_is_reported_by_type_only(fake_runner, belts):
    fake_runner(RuntimeError("401 for https://router.example/v1 with key hf_secret"))
    reasoner = _reasoner()

    with pytest.raises(ReasonerError) as exc:
        asyncio.run(reasoner.analyze(belts))
    assert str(exc.value) == "Model call failed (RuntimeError)"
    assert reasoner.llm_calls == 1


def test_model_is_read_from_llm_model_at_call_time(monkeypatch):
    monkeypatch.setenv("LLM_MODEL", "huggingface/openai/gpt-oss-120b:groq")
    assert build_model().model == "huggingface/openai/gpt-oss-120b:groq"

    monkeypatch.delenv("LLM_MODEL")
    assert build_model().model == DEFAULT_LLM_MODEL


# --- Transient provider errors are retried (real Runner, fake model) --------------


class _RateLimited(Exception):
    status_code = 429


class FlakyModel(Model):
    """Fails the first `failures` calls with an HTTP 429, then answers."""

    def __init__(self, failures, reply):
        self.failures, self.reply, self.calls = failures, reply, 0

    async def get_response(self, *args, **kwargs):
        self.calls += 1
        if self.calls <= self.failures:
            raise _RateLimited("temporarily rate-limited upstream")
        message = ResponseOutputMessage(
            id="msg_1", type="message", role="assistant", status="completed",
            content=[ResponseOutputText(type="output_text", text=self.reply, annotations=[])],
        )
        return ModelResponse(output=[message], usage=Usage(requests=1), response_id=None)

    def stream_response(self, *args, **kwargs):
        raise NotImplementedError


class _NoTools:
    """Stands in for the MCP connection: an analyst with no tools to call."""

    name = "no-tools"
    use_structured_content = False

    async def list_tools(self, run_context=None, agent=None):
        return []


@pytest.fixture
def fast_backoff(monkeypatch):
    # Keep the policy under test, drop the waiting.
    from agents import ModelRetryBackoffSettings

    from app import agent as app_agent
    monkeypatch.setattr(app_agent.MODEL_RETRY, "backoff", ModelRetryBackoffSettings(initial_delay=0.01, max_delay=0.01))


def test_a_rate_limited_call_is_retried(fast_backoff, belts):
    model = FlakyModel(failures=1, reply=json.dumps(VALID))
    reasoner = LlmReasoner(mcp_server=_NoTools(), model=model)

    analysis = asyncio.run(reasoner.analyze(belts))

    assert analysis.root_cause == VALID["root_cause"]
    assert model.calls == 2


def test_retries_are_bounded(fast_backoff, belts):
    model = FlakyModel(failures=10, reply=json.dumps(VALID))
    reasoner = LlmReasoner(mcp_server=_NoTools(), model=model)

    with pytest.raises(ReasonerError, match=r"Model call failed \(_RateLimited\)"):
        asyncio.run(reasoner.analyze(belts))
    assert model.calls == 3  # the first attempt plus MODEL_RETRY.max_retries


@pytest.mark.parametrize("stock,safety,relation", [
    (12, 5, "above"), (5, 5, "equal to"), (2, 3, "below"), (0, 0, "equal to"), (2, None, None),
])
def test_prompt_separates_thresholds_and_cites_orders(belts, stock, safety, relation):
    risk = dict(belts, current_stock=stock, reorder_point=15, safety_stock=safety, purchase_order_ids=[7, 9])
    facts = json.JSONDecoder().raw_decode(build_prompt(risk).split("\n", 1)[1])[0]
    assert facts["stock_vs_reorder_point"] == "below"
    assert facts["stock_vs_safety_stock"] == relation
    assert facts["po_references"] == ["PO #7", "PO #9"]


def test_supplier_prompt_has_no_inventory_comparisons():
    prompt = build_prompt({"risk_type": "supplier_unreliable", "purchase_order_ids": [9]})
    assert "PO #9" in prompt
    assert "stock_vs_" not in prompt
