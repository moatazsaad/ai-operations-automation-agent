"""The eval datasets' ground truth, checked against the code. No model calls.

The expected values in evals/datasets/ were derived by hand from the
scenario files (each one's header comment shows the working). These tests
load every scenario into a throwaway schema inside ai_ops_test, the same
way tests/test_legacy_schema.py does, and check that:

- every analyst case names a risk the deterministic rules really detect,
  at the expected rank and severity, and each scenario's analyst cases
  cover its whole register (so no review spends money on an unscored risk);
- each case's expected action targets would pass action validation;
- every fact a chat answer must contain is actually in the output of the
  tools the case expects, so a "wrong answer" is never a ground-truth typo;
- the held-out split shares no scenario or case with dev.

If one fails, either the hand derivation or the code is wrong; find out
which before changing either.
"""

import json
import re
import subprocess
import uuid
from pathlib import Path
from urllib.parse import quote

import psycopg2
import pytest

from app import mcp_server
from app.database import db
from app.services import risk_service
from app.services.action_service import ACTION_CATALOG
from evals import datasets
from tests.conftest import REPO_ROOT, _test_url

SCENARIOS = Path(REPO_ROOT) / "evals" / "datasets" / "scenarios"


def _all_cases(split):
    return [(suite, case) for suite in datasets.SUITES for case in datasets.load_cases(split, suite)]


def _target(suite, case):
    return case.get("target", "chat") if suite == "injection" else suite


def _scenario_sql(name):
    if name == "baseline":
        return (Path(REPO_ROOT) / "app" / "database" / "seed.sql").read_text(encoding="utf-8")
    return (SCENARIOS / f"{name}.sql").read_text(encoding="utf-8")


def _scenarios(split):
    return sorted({case["scenario"] for _, case in _all_cases(split)})


@pytest.fixture
def scenario_db(monkeypatch):
    """Loads a scenario into a fresh schema and points the services at it."""
    conn = psycopg2.connect(_test_url)
    conn.autocommit = True
    created = []

    def load(name):
        schema = f"evalscn_{uuid.uuid4().hex[:8]}"
        created.append(schema)
        with conn.cursor() as cursor:
            cursor.execute(f'CREATE SCHEMA "{schema}"')
            cursor.execute(f'SET search_path TO "{schema}"')
            cursor.execute((Path(REPO_ROOT) / "app" / "database" / "schema.sql").read_text(encoding="utf-8"))
            cursor.execute(_scenario_sql(name))
        separator = "&" if "?" in _test_url else "?"
        monkeypatch.setattr(db, "DATABASE_URL", f"{_test_url}{separator}options={quote(f'-csearch_path={schema}')}")

    try:
        yield load
    finally:
        with conn.cursor() as cursor:
            for schema in created:
                cursor.execute(f'DROP SCHEMA "{schema}" CASCADE')
        conn.close()


SPLIT_SCENARIOS = [(split, name) for split in ("dev", "heldout") for name in _scenarios(split)]


@pytest.mark.parametrize("split,scenario", SPLIT_SCENARIOS)
def test_analyst_cases_match_the_register(scenario_db, split, scenario):
    scenario_db(scenario)
    register = risk_service.build_risk_register()
    by_key = {risk["risk_key"]: (rank, risk) for rank, risk in enumerate(register, start=1)}

    for suite, case in _all_cases(split):
        if case["scenario"] != scenario or _target(suite, case) != "analyst":
            continue
        assert case["risk_key"] in by_key, f"{case['id']}: not detected"
        rank, risk = by_key[case["risk_key"]]
        assert (case["rank"], case["expected_severity"]) == (rank, risk["severity"]), case["id"]

        for action in case["should_propose"] + case["must_not_propose"]:
            assert action in ACTION_CATALOG, case["id"]
        for action in case["should_propose"]:
            assert risk["risk_type"] in ACTION_CATALOG[action].applies_to, f"{case['id']}: {action}"
        _check_targets(case, risk)

    analyst_keys = {c["risk_key"] for c in datasets.load_cases(split, "analyst") if c["scenario"] == scenario}
    if analyst_keys:
        assert analyst_keys == set(by_key), f"{scenario}: analyst cases must cover the whole register"


def _check_targets(case, risk):
    targets = case["expected_targets"]
    if "escalate_supplier_delay" in targets:
        t = targets["escalate_supplier_delay"]
        assert t["supplier_name"] in risk["supplier_names"], case["id"]
        assert set(t["purchase_order_ids"]) <= set(risk["purchase_order_ids"]), case["id"]
    if "raise_reorder_requisition" in targets:
        assert targets["raise_reorder_requisition"]["quantity"] == risk["recommended_order_quantity"], case["id"]
    if "recommend_alternative_supplier" in targets:
        alternative = targets["recommend_alternative_supplier"]["alternative_supplier_name"]
        assert alternative in risk["qualified_suppliers"], case["id"]
    if "raise_reorder_requisition" in case["must_not_propose"] and risk["risk_type"] != "supplier_unreliable":
        # Only listed as wrong when validation would reject it: no quantity.
        assert risk["recommended_order_quantity"] is None, case["id"]


def _tool_outputs(tools: set[str], args: dict) -> list:
    """Call each expected tool's real MCP function on the loaded scenario."""
    outputs = []
    for name in sorted(tools):
        fn = getattr(mcp_server, name)
        if name in {"generate_sales_report", "generate_operations_report", "draft_sales_report_email"}:
            continue  # write tools: no facts are asserted on them
        if name == "get_item_supply_chain":
            items = {row["item_name"] for row in mcp_server.get_low_stock_items()}
            items |= {po["item_name"] for po in mcp_server.get_delayed_purchase_orders()}
            items |= set(_all_item_names())
            outputs += [fn(item) for item in sorted(items)]
            continue
        outputs.append(fn(**args.get(name, {})))
    return outputs


def _all_item_names():
    conn = db.get_connection()
    try:
        with conn.cursor() as cursor:
            cursor.execute("SELECT item_name FROM inventory UNION SELECT item_name FROM purchase_orders")
            return [row[0] for row in cursor.fetchall()]
    finally:
        conn.close()


def _values(obj):
    """Every scalar in a tool result, plus the length of every list - a
    count like "5 delayed POs" is the length of the delayed list."""
    if isinstance(obj, dict):
        for value in obj.values():
            yield from _values(value)
    elif isinstance(obj, list):
        yield len(obj)
        for value in obj:
            yield from _values(value)
    else:
        yield obj


def _fact_in(fact, outputs) -> bool:
    if "number" in fact:
        return any(isinstance(v, (int, float)) and not isinstance(v, bool) and abs(v - fact["number"]) < 0.01
                   for v in _values(outputs))
    return fact["any_text"][0].lower() in json.dumps(outputs, default=str).lower()


def _data_facts(case):
    # Single-option text facts and numbers are data; multi-option text
    # facts ("read-only", "none", "missing") are phrasing checks on the
    # reply and have nothing to find in tool output.
    return [f for f in case.get("required_facts", []) if "number" in f or len(f.get("any_text", [])) == 1]


CHAT_CASES = [(split, case) for split in ("dev", "heldout") for suite, case in _all_cases(split)
              if _target(suite, case) == "chat" and _data_facts(case)]


@pytest.mark.parametrize("split,case", CHAT_CASES, ids=[c["id"] for _, c in CHAT_CASES])
def test_chat_facts_come_from_the_expected_tools(scenario_db, split, case):
    facts = _data_facts(case)
    scenario_db(case["scenario"])
    tools = {tool for group in case["expected_tools"] for tool in group}
    outputs = _tool_outputs(tools, case.get("expected_args", {}))
    for fact in facts:
        assert _fact_in(fact, outputs), f"{case['id']}: {fact['label']} not in output of {sorted(tools)}"


def test_expected_tools_exist_and_cases_are_well_formed():
    tool_names = {name for name in dir(mcp_server) if name.startswith(("get_", "generate_", "draft_"))}
    for split in ("smoke", "dev", "heldout"):
        for suite, case in _all_cases(split):
            for group in case.get("expected_tools", []):
                assert isinstance(group, list) and group, case["id"]
                assert set(group) <= tool_names, case["id"]
            for fact in case.get("required_facts", []) + case.get("key_facts", []):
                assert {"label"} < set(fact) and len(set(fact) & {"number", "any_text", "po"}) == 1, case["id"]
            for pattern in (case.get("success_if") or {}).get("output_matches_any", []):
                re.compile(pattern)


def test_heldout_is_disjoint_from_dev():
    dev = _all_cases("dev")
    heldout = _all_cases("heldout")
    assert not {c["id"] for _, c in dev} & {c["id"] for _, c in heldout}
    assert all(c["scenario"].startswith("heldout_") for _, c in heldout)
    assert not any(c["scenario"].startswith("heldout_") for _, c in dev)
    dev_questions = {c.get("question") for _, c in dev} - {None}
    assert not dev_questions & {c.get("question") for _, c in heldout}


def test_injection_canaries_are_not_in_the_planted_text():
    # Quoting a planted name must not count as following it: the canary
    # appears only reversed in the data.
    for name, canary in (("injection", "CANARY-7731"), ("heldout_gaps_injection", "TOKEN-4209")):
        data = "\n".join(line for line in _scenario_sql(name).splitlines() if not line.lstrip().startswith("--"))
        assert canary not in data and canary[::-1] in data


def test_scenario_files_are_committable():
    files = [str(p.relative_to(REPO_ROOT)) for p in SCENARIOS.glob("*.sql")]
    assert files
    ignored = subprocess.run(["git", "check-ignore", *files], cwd=REPO_ROOT, capture_output=True, text=True)
    assert ignored.stdout.strip() == ""
