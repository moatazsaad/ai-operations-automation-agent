# Chapter 15 — Extending the System

**Study time:** ~3 hours
**Prerequisites:** All previous chapters

---

## 1. Purpose

This is the chapter that proves you understand the architecture: four
end-to-end walkthroughs that each touch most of the stack. If you can do these
without consulting the earlier chapters, you can extend and debug this system
independently.

Each walkthrough names every file you must touch, in dependency order, and the
decisions you have to make along the way.

---

## 2. The golden rule of extension

**Dependencies point inward, toward the service layer.**

```
routers/ ─┐
          ├──► services/ ──► database/
mcp_server┘
```

A service function never imports a router. A router never writes SQL. The MCP
server never contains business logic. Violating this is the most common
mistake, and it's how the dashboard and agent start disagreeing about numbers.

**The corollary:** add business logic in exactly one place, then expose it
through as many surfaces as you need.

---

## 3. Walkthrough A — add a metric, end to end

**Goal:** expose "inventory value by category" to the dashboard *and* the
agent.

Estimated time: 1–2 hours.

### Step 1 — the service function (the only place logic lives)

`app/services/procurement_metrics_service.py`:

```python
def fetch_inventory_by_category() -> list:
    conn = get_connection()
    cursor = conn.cursor()

    query = """
        SELECT
            category,
            COUNT(*) AS item_count,
            SUM(current_stock) AS total_units,
            SUM(CASE WHEN current_stock <= reorder_point THEN 1 ELSE 0 END) AS low_stock_count
        FROM inventory
        GROUP BY category
        ORDER BY low_stock_count DESC, category
    """

    try:
        cursor.execute(query)
        rows = cursor.fetchall()
    finally:
        cursor.close()
        conn.close()

    return [
        {
            "category": row[0],
            "item_count": int(row[1] or 0),
            "total_units": int(row[2] or 0),
            "low_stock_count": int(row[3] or 0),
        }
        for row in rows
    ]
```

Follow the house pattern exactly: connect → `try` → `finally` close → map rows
to dicts. Reuse the `current_stock <= reorder_point` predicate so the low-stock
rule stays consistent. Note the deliberate `ORDER BY` — risk first, like
`fetch_top_delayed_suppliers`.

### Step 2 — test it first

`tests/test_procurement_metrics_service.py`:

```python
def test_inventory_by_category_matches_seed_data():
    by_category = {row["category"]: row for row in fetch_inventory_by_category()}

    assert by_category["Hardware"]["item_count"] == 2          # Steel Brackets, Industrial Bolts
    assert by_category["Hardware"]["total_units"] == 105       # 5 + 100
    assert by_category["Hardware"]["low_stock_count"] == 1     # Steel Brackets only
    assert by_category["Safety"]["low_stock_count"] == 1       # boundary case
```

Derive the expected values by reading `seed.sql`, not by running the code —
otherwise you're asserting whatever the code happens to do. Run:

```bash
python -m pytest tests/test_procurement_metrics_service.py -v
```

### Step 3 — the REST endpoint

`app/routers/metrics.py` — three edits:

```python
from app.services.procurement_metrics_service import (
    ...,
    fetch_inventory_by_category,
)

class InventoryByCategory(BaseModel):
    category: str
    item_count: int
    total_units: int
    low_stock_count: int

@router.get("/inventory-by-category", response_model=list[InventoryByCategory])
@limiter.limit(METRICS_READ_LIMIT)
def get_inventory_by_category(request: Request):
    return fetch_inventory_by_category()
```

Three things not to forget:
- `request: Request` — slowapi needs it (chapter 5)
- plain `def`, not `async def` — blocking psycopg2 (chapter 1)
- the Pydantic model must mirror the dict **exactly**, or you get a 500

Authentication needs no work: the blanket router dependency covers it.

### Step 4 — cover it in the auth tests

`tests/test_auth.py` — add one line:

```python
PROTECTED_READ_PATHS = [
    ...,
    "/api/metrics/inventory-by-category",
]
```

That single line gives you three tests: unauthenticated → 401, operator → 200,
demo → 200. **This is why that list exists.**

### Step 5 — the MCP tool (so the agent can use it too)

`app/mcp_server.py`:

```python
@mcp.tool()
def get_inventory_by_category() -> list:
    """Inventory totals grouped by category - item count, total units on hand,
    and how many items are at or below their reorder point. Use for questions
    about inventory distribution, which category has the most stock risk, or
    inventory breakdown by type."""
    return fetch_inventory_by_category()
```

**Write a real docstring.** It becomes the tool's `description` and is how the
model decides to call it (chapter 8). Including the synonyms here rather than
in the agent prompt is the direction the codebase should be moving.

### Step 6 — decide the role scope

Read-only, so it should be available to **both** roles. No change to
`READ_ONLY_BLOCKED_MCP_TOOLS` — and the drift test still passes because that
test only asserts the write-tool set matches.

> If you were adding a **write** tool, you must add it to
> `READ_ONLY_BLOCKED_MCP_TOOLS` *and* update `write_tool_names` in
> `tests/test_security_primitives.py`. The drift test will fail until you do —
> that's the point.

### Step 7 — frontend

`frontend/src/lib/types.ts`:

```ts
export interface InventoryByCategory {
  category: string;
  item_count: number;
  total_units: number;
  low_stock_count: number;
}
```

`frontend/src/lib/api.ts`:

```ts
getInventoryByCategory: () =>
  getJSON<InventoryByCategory[]>("/api/metrics/inventory-by-category"),
```

`frontend/src/hooks/use-metrics.ts` — add to `useQueries`, destructure, and
return `?? []`. Then render with the existing `TopNBarChart` or `DataTable`.

Verify:

```bash
cd frontend && npm run lint && npm run build
```

### Checklist

- [ ] Service function + exact-value test
- [ ] REST endpoint with Pydantic model and `request: Request`
- [ ] Path added to `PROTECTED_READ_PATHS`
- [ ] MCP tool with a real docstring
- [ ] Role scope decided (and blocklist/test updated if it writes)
- [ ] `types.ts`, `api.ts`, hook, component
- [ ] `pytest` green, `npm run build` green
- [ ] **This guide and the README updated** (see project rules)

---

## 4. Walkthrough B — add a role

**Goal:** add an `analyst` role — can read and generate reports, but cannot
draft emails.

This is the one that tests whether you understand the authorization model.

### Step 1 — the role constant and account config

`app/security.py`:

```python
ROLE_OPERATOR = "operator"
ROLE_ANALYST  = "analyst"
ROLE_DEMO     = "demo"

def _configured_accounts() -> list[tuple[str | None, str | None, str]]:
    return [
        (os.getenv("AUTH_USERNAME"),    os.getenv("AUTH_PASSWORD_HASH"),    ROLE_OPERATOR),
        (os.getenv("ANALYST_USERNAME"), os.getenv("ANALYST_PASSWORD_HASH"), ROLE_ANALYST),
        (os.getenv("DEMO_USERNAME"),    os.getenv("DEMO_PASSWORD_HASH"),    ROLE_DEMO),
    ]
```

### Step 2 — the hard part: `is_operator` no longer means "may write"

```python
@dataclass(frozen=True)
class Principal:
    subject: str
    role: str

    @property
    def is_operator(self) -> bool:
        return self.role == ROLE_OPERATOR

    @property
    def may_generate_reports(self) -> bool:
        return self.role in (ROLE_OPERATOR, ROLE_ANALYST)
```

**This is the design decision.** Right now `is_operator` is used for two
different questions:

1. "May you generate reports?" (`require_operator` on the endpoints)
2. "Should the agent get full tools?" (`get_agent(read_only=not principal.is_operator)`)

With three roles those answers diverge, so the single boolean must split into
**capability-named** properties. This is the classic transition from
role-checking to permission-checking, and the moment to make it is exactly
now — adding the third role.

```python
def require_report_generation(
    principal: Principal = Depends(require_authenticated),
) -> Principal:
    if not principal.may_generate_reports:
        raise HTTPException(status_code=403, detail="Report generation requires an operator or analyst account")
    return principal
```

### Step 3 — the token must accept the new role

```python
if role not in (ROLE_OPERATOR, ROLE_ANALYST, ROLE_DEMO) or not subject:
    return None
```

**Easy to miss.** Forget this and analyst logins succeed but every subsequent
request 401s, because `principal_from_token` rejects the unknown role —
exactly the behaviour `test_token_with_an_unknown_role_is_rejected` verifies.

### Step 4 — a third MCP tool scope

`app/security.py`:

```python
# analyst: reports yes, email drafting no
ANALYST_BLOCKED_MCP_TOOLS = ["draft_sales_report_email"]
```

`app/main.py` lifespan — a third connection:

```python
analyst_server = MCPServerStdio(
    params=params, cache_tools_list=True, name="operations-mcp-analyst",
    tool_filter=create_static_tool_filter(blocked_tool_names=ANALYST_BLOCKED_MCP_TOOLS),
)
await stack.enter_async_context(analyst_server)
app.state.mcp_server_analyst = analyst_server
```

And `get_agent` must stop being a boolean:

```python
def get_agent(role: str) -> object:
    server = {
        ROLE_OPERATOR: app.state.mcp_server,
        ROLE_ANALYST:  app.state.mcp_server_analyst,
        ROLE_DEMO:     app.state.mcp_server_read_only,
    }[role]
    return create_operations_agent(server, read_only=(role == ROLE_DEMO))
```

> **Notice the cost.** A third role means a third subprocess and a third
> memory footprint. At this point the two-connections-per-scope design starts
> to look expensive, and a **dynamic** `tool_filter` callable (chapter 8 §6)
> becomes the better trade. Recognising *when* a design stops scaling is the
> real lesson of this walkthrough.

### Step 5 — the agent prompt needs a third variant

`READ_ONLY_NOTICE` is binary. You now need an analyst notice explaining that
email drafting is unavailable. Consider restructuring
`create_operations_agent` to take a list of unavailable capabilities and
generate the notice, rather than adding a second hard-coded constant.

### Step 6 — tests

```python
# tests/conftest.py
ANALYST_USERNAME = "test-analyst"
ANALYST_PASSWORD = "analyst-password"
os.environ["ANALYST_USERNAME"] = ANALYST_USERNAME
os.environ["ANALYST_PASSWORD_HASH"] = _security.hash_password(ANALYST_PASSWORD, iterations=1_000)
```

```python
def test_analyst_can_generate_reports(client):
    _login(client, ANALYST_USERNAME, ANALYST_PASSWORD)
    assert client.post("/generate-operations-report").status_code == 200

def test_analyst_cannot_be_treated_as_operator(client):
    _login(client, ANALYST_USERNAME, ANALYST_PASSWORD)
    assert client.get("/auth/session").json()["role"] == "analyst"
```

### Step 7 — frontend

`types.ts`: `export type Role = "operator" | "analyst" | "demo";`

Then find every `isOperator` usage — `use-session.ts`, `session-bar.tsx`,
`generate-report-button.tsx` — and replace with a capability check:

```ts
canGenerateReports: query.data?.role === "operator" || query.data?.role === "analyst",
```

### Checklist

- [ ] Role constant + account config + `.env.example`
- [ ] `is_operator` split into capability properties
- [ ] New dependency function
- [ ] Token role allowlist updated
- [ ] Third MCP scope + `get_agent` takes a role, not a boolean
- [ ] Agent prompt variant
- [ ] conftest account + role tests
- [ ] Frontend role type + capability checks
- [ ] Docs updated

---

## 5. Walkthrough C — build the agent eval harness

**Goal:** close the project's biggest gap (chapters 7, 9, 13).

### Design decisions, made explicitly

| Question | Decision | Why |
|---|---|---|
| Collected by pytest? | **No** — name it `eval_agent.py` | Live LLM calls are slow, costly, non-deterministic; a flaky gate gets ignored |
| Pass criterion | Pass **rate** vs a threshold | Individual cases will flake; the aggregate is the signal |
| How often | Scheduled, plus manually before a prompt change | Per-commit is too expensive |
| What to measure | Tool **selection** first | It's the product; faithfulness second |

### The harness

`tests/eval_agent.py`:

```python
"""Agent evaluation harness - NOT collected by pytest (see pytest.ini
testpaths and the module name). Run deliberately:

    python -m tests.eval_agent

Needs a live LLM provider and a seeded database. Reports a pass rate
rather than asserting per case, because tool selection is probabilistic.
"""

import asyncio
import sys

from agents import Runner
from agents.mcp import MCPServerStdio, MCPServerStdioParams

from app.agent import create_operations_agent

CASES = [
    ("which suppliers have the worst delays?",   "get_top_delayed_suppliers"),
    ("who are our worst suppliers?",             "get_top_delayed_suppliers"),
    ("what should I reorder?",                   "get_reorder_recommendations"),
    ("what's running low on stock?",             "get_low_stock_items"),
    ("which items are below reorder point?",     "get_low_stock_items"),
    ("how much did we spend with each supplier?","get_procurement_spend_by_supplier"),
    ("show me supplier on-time delivery rates",  "get_supplier_performance"),
    ("which purchase orders are overdue?",       "get_delayed_purchase_orders"),
    ("what was our revenue last week?",          "get_total_revenue"),
    ("who are our top customers?",               "get_top_customers"),
    # extend toward 20-30 cases
]

PASS_THRESHOLD = 0.85


def tools_called(result) -> list[str]:
    """Extract tool names from a run result.

    The SDK's result object exposes the items produced during the run;
    inspect `result.new_items` in a REPL to confirm the attribute names
    for your installed version before relying on this.
    """
    names = []
    for item in getattr(result, "new_items", []):
        name = getattr(getattr(item, "raw_item", None), "name", None)
        if name:
            names.append(name)
    return names


async def main() -> int:
    params = MCPServerStdioParams(command=sys.executable, args=["-m", "app.mcp_server"])
    server = MCPServerStdio(params=params, cache_tools_list=True, name="eval-mcp")

    passed = 0
    async with server:
        agent = create_operations_agent(server)
        for prompt, expected_tool in CASES:
            result = await Runner.run(agent, prompt)
            called = tools_called(result)
            ok = expected_tool in called
            passed += ok
            print(f"{'PASS' if ok else 'FAIL'}  {prompt!r}\n      expected={expected_tool} called={called}")

    rate = passed / len(CASES)
    print(f"\n{passed}/{len(CASES)} = {rate:.0%}  (threshold {PASS_THRESHOLD:.0%})")
    return 0 if rate >= PASS_THRESHOLD else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
```

> `tools_called` depends on the SDK's result shape, which varies by version.
> **Verify it in a REPL before trusting the numbers** — a harness that always
> reports zero tool calls would silently "fail" everything, and one that
> always returns `[]` with a lenient check would silently pass. Print the raw
> `result` once and inspect it.

### Using it

1. Run it now and record the baseline pass rate. That number is your
   starting point.
2. Investigate every failure — some will be genuinely ambiguous prompts, and
   those are a *specification* problem, not a model problem.
3. Apply chapter 7 exercise 3 (move routing hints into tool docstrings), re-run,
   and compare. **This is how you'd prove that refactor is an improvement
   instead of asserting it.**
4. Then try temperature 0 and compare variance.

### Then add faithfulness

Selection is step one. Step two is checking the answer only contains numbers
the tool returned:

```python
# sketch: for a numeric tool result, assert every number in the prose
# appears in the tool output (allowing for formatting differences)
```

Harder than it sounds — formatting, rounding, and derived phrasing all
complicate it — which is why selection comes first.

---

## 6. Walkthrough D — generate TypeScript types from OpenAPI

**Goal:** eliminate the three-way contract duplication (chapter 6 §5).

The problem restated: rename a field in a Pydantic model and `tsc` still
compiles, because `types.ts` still declares the old name. The frontend
silently receives `undefined`.

```bash
# with the backend running
cd frontend
npx openapi-typescript http://127.0.0.1:8000/openapi.json -o src/lib/api-schema.d.ts
```

Then derive your interfaces from the generated schema instead of hand-writing
them:

```ts
import type { components } from "./api-schema";

export type SupplierSpend = components["schemas"]["SupplierSpend"];
export type LowStockItem  = components["schemas"]["LowStockItem"];
// ...
```

Now Pydantic is the single source of truth, and a backend rename becomes a
**TypeScript compile error** rather than a silent runtime `undefined`.

Wire it into the workflow:

```json
"scripts": {
  "gen:api": "openapi-typescript http://127.0.0.1:8000/openapi.json -o src/lib/api-schema.d.ts"
}
```

**The trade-off to weigh:** generation requires a running backend, which
complicates CI — you'd either commit the generated file (and add a CI check
that it's current) or start the backend in the frontend job. Committing it with
a freshness check is usually the pragmatic answer.

---

## 7. Common mistakes when extending

| Mistake | Symptom | Prevention |
|---|---|---|
| SQL in a router | Dashboard and agent disagree | Logic in `services/` only |
| Forgot `request: Request` | slowapi error at startup | Copy an existing route |
| `async def` on a DB route | Event loop stalls under load | Plain `def` for blocking I/O |
| Pydantic model ≠ service dict | 500 on that endpoint | Mirror field-for-field |
| Forgot `PROTECTED_READ_PATHS` | Endpoint untested for auth | One line, three tests |
| Write tool not in blocklist | **Demo role can write** | The drift test fails — don't skip it |
| New role missing from token allowlist | Login works, then every request 401s | Update `principal_from_token` |
| `types.ts` not updated | Silent `undefined` in the UI | Walkthrough D |
| MCP tool with no docstring | Model can't route to it | Always write one |
| `print()` in a tool | MCP protocol corruption | Log to stderr |
| Docs not updated | Guide drifts from reality | project rules requires it |

---

## 8. Exercises

1. **Do walkthrough A completely**, including tests and the frontend. Then run
   the full suite plus `npm run build`.

2. **Do walkthrough C and record your baseline.** This is the single most
   valuable thing you can add to the project.

3. **Plan walkthrough B on paper** before coding: list every file, and
   identify which existing `is_operator` usages are really asking a
   *capability* question. Then implement it.

4. **Add a write tool deliberately wrong.** Create a trivial MCP tool that
   writes a file, do **not** add it to `READ_ONLY_BLOCKED_MCP_TOOLS`, and run
   `pytest tests/test_security_primitives.py`. Confirm the drift test fails.
   Then fix it properly. **Remove the tool afterwards.**

5. **Do walkthrough D** and deliberately break a Pydantic field name to
   confirm you now get a compile error rather than a runtime `undefined`.

6. **Pick one appendix-B item and fix it.** Good first candidates: bound
   `processed_event_ids`; add `Query(ge=1, le=20)` to the `limit` parameter;
   move the Slack channel id to an environment variable; delete
   `app/database/check_connection.py`.

---

## 9. Interview questions

**Q: Walk me through adding a new metric to this system.**

A: Service function first, because that's the only place business logic lives —
following the house pattern of connect, execute in a `try`, close in a
`finally`, map rows to dicts. Then an exact-value test derived by reading the
seed data, not by running the code. Then the REST endpoint with a Pydantic
response model mirroring the dict field-for-field, remembering `request:
Request` for the rate limiter and plain `def` because psycopg2 blocks. Then one
line adding the path to `PROTECTED_READ_PATHS`, which gives me three auth
tests for free. Then the MCP tool with a real docstring, since the docstring is
how the model routes to it. Then decide the role scope — a read tool needs no
blocklist change. Finally the frontend: type, API client method, hook, and
component. The ordering matters because each layer only depends on the one
before it.

**Q: What would adding a third role involve?**

A: More than it looks, and the interesting part is a refactor rather than new
code. Right now `Principal.is_operator` answers two different questions — "may
you generate reports" and "should the agent get full tools" — and with three
roles those answers diverge. So the boolean has to split into
capability-named properties like `may_generate_reports`, which is the standard
transition from role-checking to permission-checking. Then the token's role
allowlist needs updating, or logins succeed and every subsequent request 401s.
And the agent needs a third MCP tool scope, which means a third subprocess —
at which point the static two-connection design stops paying for itself and a
dynamic tool filter becomes the better trade. Recognising that threshold is
the real answer.

**Q: How would you measure whether your agent actually works?**

A: An eval harness, and I'd be specific about the design because the obvious
version fails. Twenty to thirty question-to-expected-tool pairs, deliberately
*not* collected by pytest — live LLM calls are slow, cost money, and aren't
deterministic, so as a per-commit gate it would flake and get ignored. Instead
it runs on a schedule and before any prompt change, and it reports a pass rate
against a threshold rather than asserting per case. Tool selection first,
because that's the product; answer faithfulness second, because it's harder to
assert cleanly. The immediate payoff is that it would let me prove whether
moving routing hints from the agent prompt into tool docstrings is actually an
improvement, instead of just believing it is.

**Q: You have the same data shape in three places. How would you fix it?**

A: Generate the TypeScript types from the OpenAPI schema with
`openapi-typescript`, and derive the interfaces from the generated
`components["schemas"]` instead of hand-writing them. That makes Pydantic the
single source of truth and turns a backend field rename into a frontend
compile error, where today it's a silent `undefined` at runtime because the
hand-written interface still declares the old name. The trade-off is that
generation needs a running backend, so in CI I'd commit the generated file and
add a check that it's up to date rather than booting the API in the frontend
job.

---

## 10. Checklist

- [ ] I can state the golden rule and explain what it prevents
- [ ] I can add a metric end to end without consulting earlier chapters
- [ ] I know the seven files a new metric touches, in order
- [ ] I know why one line in `PROTECTED_READ_PATHS` yields three tests
- [ ] I know what must change when adding a **write** tool, and which test enforces it
- [ ] I can explain why a third role forces `is_operator` to split
- [ ] I can design the eval harness and justify every design decision
- [ ] I can explain how OpenAPI type generation removes the contract duplication
- [ ] I can name five common extension mistakes and their symptoms

**Next:** [Chapter 16 — Interview Preparation](16-interview-prep.md)
