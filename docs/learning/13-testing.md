# Chapter 13 — Testing Strategy

> The December verification passed 545 backend tests with isolated PostgreSQL 16. Regression cases cover malformed proposals, stored draft selection, threshold equality, missing values and tool-independent answer scoring. See the [December evaluation](../../evals/reports/stage-6.md).

**Study time:** ~3 hours
**Prerequisites:** Chapters 2, 5, 11

---

## 1. Purpose

292 tests, all passing, running in about 15 seconds. This chapter covers what
they verify, the design decisions behind the harness, the bugs they actually
caught, and — just as important — **what they don't cover and why**.

The guiding principle: test the layers where bugs are both likely and
catchable cheaply. Here that means SQL correctness and the security model.
Not the LLM.

---

## 2. Prerequisite knowledge

- pytest: fixtures, `parametrize`, `monkeypatch`, `raises`
- FastAPI `TestClient`
- Test isolation and why shared state breaks it

---

## 3. The suite at a glance

```
tests/
├── __init__.py                            makes `tests` a package (§6 — matters!)
├── conftest.py                            test DB + credentials + limiter reset
├── test_metrics_service.py                 9  sales SQL against seed data
├── test_procurement_metrics_service.py     7  procurement SQL against seed data
├── test_auth.py                            53 auth tiers, login, roles, logout
├── test_security_primitives.py             21 hashing, JWT (incl. clock leeway), tool-scope drift
├── test_rate_limit.py                      4  per-IP limits, 429, Retry-After
├── test_reports_router.py                  6  filename regex, traversal, roles
├── test_slack_signature.py                 5  HMAC, replay window, tampering
├── test_slack_events.py                    8  Slack handler: read-only agent scope,
│                                              approval gate, dedupe
├── test_risk_service.py                   31  risk register vs seed + pure rules,
│                                              incl. missing safety stock / due dates
├── test_legacy_schema.py                  11  services + endpoints on the original,
│                                              looser table shape (NULLs schema.sql forbids)
├── test_audit_service.py                   7  audit trail, append-only trigger
├── test_action_service.py                 48  action catalog, validation, dedupe by target,
│                                              exactly-once approval (incl. 4-thread concurrency)
├── test_risk_review_workflow.py           18  orchestrator with a StubReasoner — no LLM
├── test_reasoners.py                      20  JSON parsing, repair turn, fake Runner.run,
│                                              LLM_MODEL, retry on 429 (real Runner, fake model),
│                                              tool calls recorded for the eval harness
├── test_risk_review_api.py                26  /api/risk-review auth matrix, 409, 503-vs-403
├── test_mcp_tools.py                      13  16-tool inventory drift + supply-chain tool,
│                                              real subprocess: DATABASE_URL + read-only list
├── test_migrations.py                      6  migration == schema.sql, idempotent, safe,
│                                              every .sql committable
├── test_eval_harness.py                   13  eval harness machinery (Phase 3, ch 18):
│                                              spending guard + model wrapper, held-out
│                                              limit, re-scoring, no model calls
├── test_eval_datasets.py                  68  eval ground truth vs the code: every scenario
│                                              in a throwaway schema, registers, targets,
│                                              chat facts in tool output, held-out disjoint
├── test_eval_scorers.py                   47  claim checker + suite scorers on verbatim live
│                                              failures and fixed false positives; blind spots
│                                              pinned
├── test_eval_judge.py                      7  judge job building, parsing, version-keyed
│                                              cache, Cohen's kappa, trusted/untrusted rule
├── test_eval_compare.py                    6  model comparison: Newcombe CI, sign test,
│                                              per-case wins, hand-corrected flag filter
└── test_evidence_service.py                7  staged stage 6 evidence check (not wired in):
                                               levels, flagged statements, caps
```

```
                        441 tests
        ┌───────────────────┴───────────────────┐
   Security & gating (~157)            Business logic (~60)
   auth, hashing, JWT,                 SQL, reorder maths,
   rate limits, traversal,             delay detection, on-time
   Slack HMAC + approval gate,         rates, risk rules + ranking
   action validation + exactly-once
      Audit trail + migration (13) Agent workflow (37)
       append-only, transactional  orchestrator + reasoner,
                                   stub/fake model, no network
                        Routing (~20)
                   status codes, response models
```

Security is the most-tested area, which matches where the risk is. Business
logic is next. Both are areas where a test is cheap and a bug is expensive.

### Testing data that schema.sql can't hold

The seed database is built from schema.sql, which declares `safety_stock`,
`expected_delivery_date` and `supplier_id` `NOT NULL`. The database this
project was first built on allows NULLs in all three, and before they were
handled a single NULL crashed the risk register (appendix B 4.13). Seed
data can't reproduce that, and business tables are read-only to every
test, so `tests/test_legacy_schema.py` does this:

1. Creates a throwaway schema inside `ai_ops_test`, with tables in the
   original shape: nullable columns, `varchar`, and a generated
   `total_amount`.
2. Inserts its own synthetic rows, with every expected value readable
   from the fixture.
3. Points the services at it with `monkeypatch.setattr(db, "DATABASE_URL",
   ...?options=-csearch_path=<schema>)`, so `get_connection()` resolves
   table names there.
4. Drops the schema afterwards.

The public tables never change. Every fix it covers was checked by
re-breaking it: put back the `int()` on safety stock, read an undated PO
as "not late", count an undated delivery as late, remove the requisition
guard, type the reorder model as `int`, or drop the undated `CASE`
branch, and at least one test fails each time.

### A flaky test that was a real bug

Before the checkpoint commit, `test_reviews_are_rate_limited` and
`test_operator_approval_executes_once_and_a_repeat_is_409` each failed
about 1 run in 10, with a 401 right after a successful login. A loop of
logins reproduced it with PyJWT's `ImmatureSignatureError`: the wall clock
had stepped back between issuing the token and checking it, so its `iat`
was in the future. The fix is the 10-second `JWT_CLOCK_LEEWAY` (ch 11 §6),
plus a test that a token issued 2 s "in the future" is accepted and one
issued 40 s ahead is rejected. Re-running the suite until a flaky test
passes would have hidden this bug, which would have hit real users who
had just signed in.

---

## 4. The central decision: a real database, not mocks

```python
# tests/conftest.py
TEST_DB_NAME = "ai_ops_test"

def _with_db_name(url: str, db_name: str) -> str:
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc, f"/{db_name}", parts.query, parts.fragment))

_test_url = os.environ.get("TEST_DATABASE_URL") or _with_db_name(_base_url, TEST_DB_NAME)
os.environ["DATABASE_URL"] = _test_url
```

Reuses your credentials but **swaps the database name**, creates `ai_ops_test`
if it doesn't exist, and applies `schema.sql` + `seed.sql`.

### Why not mock the cursor?

Mocking would test that Python maps `row[0]` to `item_name` — while leaving
the SQL, *which is the actual business logic*, unverified. Consider:

```sql
WHERE current_stock <= reorder_point
```

Change `<=` to `<` and every mock-based test still passes, because the mock
returns whatever rows you told it to. The real-database test fails
immediately, because `Safety Gloves` (stock == reorder point) drops out of the
result.

The same argument applies to conditional aggregation, the `LEFT JOIN`, and
date arithmetic. **The queries are the product here**, so they must execute.

### The costs, stated honestly

- Requires PostgreSQL to run tests (locally and in CI)
- Slower than pure unit tests (~15 s for 292)
- Tests share one seeded database and don't roll back between tests

That last point is a real weakness, and Phase 2 is where write tests arrived.
The resolution is narrower than a rollback-everything fixture: the **business
tables** stay read-only to every test, so they're seeded once per session;
the three **agent tables** are the only ones tests write, and any test that
touches them requests the `clean_agent_tables` fixture, which `TRUNCATE`s
them before and after. A per-test transaction rollback wouldn't work here
anyway — the service functions open their own connections and commit, so a
transaction held by the test can't see or undo their writes.

```python
@pytest.fixture
def clean_agent_tables():
    def _truncate():
        ...
        cursor.execute(
            "TRUNCATE agent_audit_events, agent_actions, agent_runs RESTART IDENTITY CASCADE"
        )
    _truncate()
    yield
    _truncate()
```

*(Abridged from `tests/conftest.py`.)* `TRUNCATE` rather than `DELETE` because
the audit table's append-only trigger rejects row deletes — `TRUNCATE` is a
table-level operation the row trigger doesn't see. `RESTART IDENTITY` makes
ids start at 1 in every test, so tests can assert on them. The cost: a new
write test that forgets the fixture pollutes the next one, and nothing
enforces it.

### Safety

Three properties keep this from touching real data:

1. The database **name** is always replaced — never the configured one.
2. `schema.sql` drops and recreates only the six application tables.
3. `TEST_DATABASE_URL` can override the derivation entirely.

The conftest docstring and `schema.sql`'s header both warn that this is
destructive.

---

## 5. Credential handling in tests

```python
# These deliberately *overwrite* anything load_dotenv() pulled in
# from a local .env, so the suite asserts against known test values and
# never exercises (or risks logging) a real secret.
os.environ["APP_API_KEY"] = "test-api-key"
os.environ["SLACK_SIGNING_SECRET"] = "test-signing-secret"
os.environ["SLACK_BOT_TOKEN"] = "xoxb-test-not-a-real-token"
os.environ["JWT_SECRET"] = "test-jwt-secret-not-used-anywhere-real"
os.environ["COOKIE_SECURE"] = "false"
```

**Overwrite, not `setdefault`** — and that distinction was a real bug. The
first version used `setdefault`, so `.env`'s *real* `APP_API_KEY` and
`SLACK_SIGNING_SECRET` stayed in place. Two tests failed because they asserted
against the test values. Worse, the suite was exercising production secrets
and could have logged them.

`COOKIE_SECURE=false` because `TestClient` speaks plain HTTP, so a `Secure`
cookie would never be sent back and every authenticated test would fail.

Test accounts are hashed at a **low work factor** so the suite stays fast:

```python
os.environ["AUTH_PASSWORD_HASH"] = _security.hash_password(OPERATOR_PASSWORD, iterations=1_000)
```

390,000 iterations × ~60 login calls would add roughly a minute. 1,000
iterations keeps it negligible while still exercising the real code path —
`verify_password` reads the iteration count from the stored hash, so nothing
is special-cased for tests.

---

## 6. Two harness bugs worth studying

These are the most instructive part of the chapter, because both produced
*confusing* failures rather than obvious ones.

### Bug 1 — the missing `tests/__init__.py`

**Symptom:** 21 tests failed in a full run but passed individually. Failures
were 401s and 429s in tests that had nothing to do with rate limiting.

**Cause:** with no `tests/__init__.py`, pytest imported `tests/conftest.py` as
top-level module `conftest`, while the test files did
`from tests.conftest import ...` — importing **the same file as a second
module object**. Its module-level setup ran twice. The second run called
`importlib.reload(app.security)`, which created a *new* `Limiter` object,
while the route decorators still held the first. So the autouse fixture reset
the wrong limiter, login-limit counters accumulated across tests, and
everything after the tenth login got throttled.

**Fix:** add `tests/__init__.py`, so both pytest and the test modules import
it as `tests.conftest` — one module, one execution.

**Lesson:** import identity matters. "It passes alone but fails in the suite"
almost always means shared state — and the shared state may be a *duplicate
module*.

### Bug 2 — import-time config binding

Covered in chapter 11 §9. `app/security.py` originally bound
`AUTH_USERNAME = os.getenv(...)` at module level, so conftest's env vars
arrived too late. The `importlib.reload()` workaround caused Bug 1's second
half. The real fix was making security config **lazy** — read at call time.

**Lesson:** module-level config binding couples behaviour to import order, and
`reload()` is not a fix — it breaks object identity for anything that did
`from module import thing`.

Note `app/database/db.py` still binds `DATABASE_URL` at import time, which is
why conftest's ordering comment exists. Inconsistent; appendix B.

---

## 7. Test isolation: the limiter fixture

```python
@pytest.fixture(autouse=True)
def reset_rate_limiter():
    """Rate-limit counters live in process memory and are keyed by client
    IP, which is the same "testclient" address for every test. Without
    this reset, logins and requests from earlier tests eat the budget and
    later tests get spurious 429s.
    """
    _security.limiter.reset()
    yield
    _security.limiter.reset()


@pytest.fixture
def client():
    return TestClient(app)
```

Every test looks like `127.0.0.1` to the limiter, so without the reset the
suite's own traffic exhausts the budget. `autouse=True` makes it automatic —
nobody has to remember.

A fresh `TestClient` per test gives each one its own cookie jar, so an
authenticated test can't leak a session into the next.

**Note `TestClient(app)` without a `with` block** — this deliberately **skips
the lifespan**, so no MCP subprocesses spawn. Fast and hermetic, but it means
`app.state.mcp_server` is unset and the agent path is untestable here. Both
test files document this in their docstrings.

---

## 8. Representative patterns to copy

### Exact values from known seed data

```python
def test_reorder_recommendations_match_seed_data():
    by_name = {rec["item_name"]: rec for rec in fetch_reorder_recommendations()}
    assert by_name["Steel Brackets"]["recommended_order_quantity"] == 25  # 20 + 10 - 5
    assert by_name["Packaging Film"]["recommended_order_quantity"] == 8   # 15 + 5 - 12
```

The arithmetic in the comment documents the rule. Relative seed dates
(chapter 2) are what make exact assertions possible.

### Pinning an entire ordered list

```python
def test_top_delayed_suppliers_ranking_and_severity():
    top = fetch_top_delayed_suppliers(limit=5)
    assert top == [
        {"supplier_name": "Acme Robotics", "delayed_po_count": 2,
         "average_days_delayed": 7.5, "max_days_delayed": 10},
        ...
    ]
```

Asserting the whole list makes the composite `ORDER BY` — a *business
judgement* (chapter 3 §4.4) — a tested contract that can't drift silently.

### Parametrising the security wall

```python
PROTECTED_READ_PATHS = ["/api/metrics/low-stock-items", ...]

@pytest.mark.parametrize("path", PROTECTED_READ_PATHS)
def test_metrics_require_authentication(client, path):
    assert client.get(path).status_code == 401
```

Add an endpoint, add it to the list, and it's covered for all tiers. **This is
the pattern to use when extending the API.**

### Edge cases the seed data exists to create

```python
    # Falcon has zero delivered orders - must not divide by zero.
    assert performance["Falcon Logistics"]["delivered_purchase_orders"] == 0
    assert performance["Falcon Logistics"]["on_time_delivery_rate"] == pytest.approx(0.0)
```

Falcon Logistics exists in `seed.sql` specifically to hit the `or 1` guard.
Seed data designed as fixtures.

### Tests that encode a security *property*

```python
def test_login_response_body_never_contains_the_token(client):
    response = _login(client, OPERATOR_USERNAME, OPERATOR_PASSWORD)
    assert "token" not in response.text.lower()
    assert client.cookies.get(SESSION_COOKIE_NAME) not in response.text


def test_truncated_service_key_is_rejected(client):
    """Guards against a prefix-accepting comparison."""
    response = client.get("/api/metrics/low-stock-items",
                          headers={"X-API-Key": SERVICE_KEY[:-1]})
    assert response.status_code == 401
```

These don't test a feature; they prevent a *class of regression*. The first
stops a refactor leaking the JWT into JavaScript's reach. The second would
catch `compare_digest` being replaced by a prefix match.

### Configuration drift tests

```python
def test_every_write_mcp_tool_is_blocked_for_the_demo_role():
    import app.mcp_server as mcp_server
    write_tool_names = {"generate_operations_report", "generate_sales_report",
                        "draft_sales_report_email"}
    for name in write_tool_names:
        assert hasattr(mcp_server, name), f"{name} is missing from the MCP server"
    assert write_tool_names == set(READ_ONLY_BLOCKED_MCP_TOOLS)
```

Catches "added a write tool, forgot the blocklist" at build time — without a
live LLM. Cheap insurance against a blocklist silently failing open
(chapter 8 §6).

### Testing the limiter without firing 120 requests

```python
def test_limiter_returns_429_once_the_limit_is_exceeded():
    tiny_app = FastAPI()
    tiny_app.state.limiter = limiter
    tiny_app.add_exception_handler(RateLimitExceeded, rate_limit_exceeded_handler)

    @tiny_app.get("/limited")
    @limiter.limit("3/minute")
    def limited(request: Request):
        return {"ok": True}

    client = TestClient(tiny_app)
    assert [client.get("/limited").status_code for _ in range(5)] == [200, 200, 200, 429, 429]
```

A throwaway app with a tiny limit exercises the **real** limiter, handler, and
key function. Verifying the wiring without the volume.

> An earlier version of this test tried to monkeypatch the real app's route
> internals by rebuilding FastAPI request handlers. It worked but was coupled
> to framework internals. The throwaway-app version tests the same wiring and
> will survive a FastAPI upgrade — a good illustration that the simplest test
> that exercises the real collaborators beats a clever one.

---

## 9. What is NOT tested, and why

Being able to state this precisely is more valuable than the coverage number.

| Area | Status | Why | Priority to fix |
|---|---|---|---|
| **Agent tool selection** | none | Needs live LLM calls: slow, costly, non-deterministic | **1 — highest** |
| Risk analyst prompt quality | not in pytest — 19 live reviews read by hand (ch 17 §4.8); `scripts/live_risk_review.py` reproduces one but scores nothing | Live calls cost money and aren't deterministic | **1 — with the eval harness** (appendix B 6.10) |
| Slack event handler | routing, gate, dedupe, agent scope (8 tests) | `url_verification`, `bot_message` filter, error branch still untested | low |
| Report generation | none | Writes to real `reports/` with a `datetime.now()` name | 3 |
| Frontend behaviour | none (lint + build only) | No test runner configured | 4 |
| MCP transport / `tools/list` | 2 tests start the real subprocess: `DATABASE_URL` passed through, filtered `tools/list` = the 13 read tools, one tool call | The full-scope connection isn't started in a test | low |
| Lifespan startup | none | `TestClient` without `with` skips it | 6 |
| Concurrency / load | none | No load-testing setup | low |

### The agent gap (priority 1)

> **Phase 3 update.** An evaluation harness now exists in `evals/`
> (chapter 18), deliberately *outside* `tests/`. Today it has the runner,
> the spending limits, run records, re-scoring, 116 benchmark cases and the
> deterministic scorers. Accuracy is measured from stage 5 (the baseline) on;
> see chapter 18. The sketch
> below is the original recommendation, kept for the reasoning. Chapter 18
> §2 explains why live evals are never a CI gate.

Chapter 7 §9 and chapter 9 §6 cover this. The short version: if the model picks
the wrong tool, the answer is confident and wrong, and **nothing catches it**.
Tool-selection accuracy is the product.

The standard approach, which sidesteps the "LLM tests are flaky" objection:

```python
# tests/eval_agent.py — NOT named test_* so pytest doesn't collect it
CASES = [
    ("which suppliers are worst?",        "get_top_delayed_suppliers"),
    ("what should I reorder?",             "get_reorder_recommendations"),
    ("what's running out of stock?",       "get_low_stock_items"),
    ("how much did we spend per supplier?","get_procurement_spend_by_supplier"),
    ("what's our revenue?",                "get_total_revenue"),
    # ... 20-30 total
]
```

Run it on a **schedule rather than per commit**, score it as a **pass rate
against a threshold** rather than exact assertions, and keep the set small.
That makes it a monitoring signal, not a flaky gate.

### The Slack handler (was priority 2 — now covered)

`tests/test_slack_events.py` POSTs correctly signed payloads through the real
route and replaces only the edges: `app.main.slack_client` with a recorder,
the two report builders, `create_operations_agent`, and `Runner.run`. That
covers dedupe, the requester-only approval, the single-use approval (a second
`approve` uploads nothing), and — the security fix — that the free-text path
gets the **read-only** MCP connection. The test lets the real `get_agent()`
run and asserts on the connection *object* it chose, so it tests the wiring
rather than the flag. Reverting the fix makes two tests fail; chapter 10
exercise 6 asks you to try it.

What it still doesn't cover: `url_verification`, the `bot_message` filter, and
the error branch.

---

## 10. CI

```yaml
# .github/workflows/tests.yml
jobs:
  backend:
    services:
      postgres:
        image: postgres:16
        env:
          POSTGRES_USER: postgres
          POSTGRES_PASSWORD: postgres
          POSTGRES_DB: ai_ops
        options: >-
          --health-cmd pg_isready --health-interval 10s
          --health-timeout 5s --health-retries 5
    env:
      DATABASE_URL: postgresql://postgres:postgres@localhost:5432/ai_ops
      JWT_SECRET: ci-jwt-secret-value-for-tests-only
      APP_API_KEY: ci-service-key
      COOKIE_SECURE: "false"
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: { python-version: "3.12", cache: pip }
      - run: pip install -r requirements-dev.txt
      - run: python -m pytest -v

  frontend:
    steps:
      - uses: actions/setup-node@v4
        with: { node-version: "20", cache: npm, cache-dependency-path: frontend/package-lock.json }
      - run: npm ci
      - run: npm run lint
      - run: npm run build
```

Points worth noting:

- **A real Postgres service container** — the same choice as locally, with a
  health check so tests don't start before it's ready.
- **Throwaway CI secrets.** `JWT_SECRET` and `APP_API_KEY` are needed because
  `.env` doesn't exist in CI; auth credentials are generated by `conftest.py`.
  Nothing real is involved.
- **`npm run build` runs `tsc`**, so type errors fail CI.
- **Two independent jobs** — a frontend failure doesn't mask a backend one.
- `requirements-dev.txt` includes `-r requirements.txt`, so one install covers
  both.

### What CI doesn't do

No coverage reporting, no linting or type checking of the **Python** side
(`ruff`/`mypy` aren't configured, though their cache dirs are gitignored), no
dependency audit, no deploy step. Each is a reasonable next addition; `ruff`
would be the cheapest.

---

## 11. Bugs the tests actually caught

Worth knowing, because "my tests caught X" is far more convincing than a
coverage percentage:

1. **`setdefault` vs overwrite in conftest** — two tests failed because the
   suite was picking up real `.env` secrets instead of test values.
2. **The limiter identity bug** — 21 failures that passed individually,
   tracing back to a duplicated conftest module and `importlib.reload`.
3. **`Retry-After` missing on 429** — a test asserting the header failed,
   revealing that slowapi omits it by default. Fixed with a custom handler,
   which was a genuine behavioural improvement, not just a green test.
4. **Role regressions during the auth refactor** — the parametrised tier tests
   immediately flagged endpoints whose protection had shifted.

Items 1 and 2 are *harness* bugs, and that's typical: a test suite's own
infrastructure is often where the subtlest problems live.

---

## 12. Exercises

1. **Run and read.**
   ```bash
   python -m pytest -v
   python -m pytest tests/test_security_primitives.py -v
   python -m pytest -k "demo" -v
   ```
   Pick three test names and predict what each asserts before reading it.

2. **Break a business rule, watch it fail.** Change
   `current_stock <= reorder_point` to `<` in
   `procurement_metrics_service.py`. Run the suite. Which tests fail, and what
   do the messages tell you? Now reason about why a *mock-based* test would
   have passed. **Revert.**

3. **Break a security property.** Replace `hmac.compare_digest` in
   `_is_service_caller` with `provided_key.startswith(configured_key[:8])`.
   Which test catches it? **Revert.**

4. **Reproduce harness bug 1.** Delete `tests/__init__.py` and run the full
   suite. Count the failures. Run one failing test alone — it passes. Explain
   the mechanism, then restore the file.

5. **Prove the limiter fixture matters.** Comment out the `reset_rate_limiter`
   fixture body (keep the `yield`) and run the full suite. Explain the
   failures. **Revert.**

6. **Write the Slack handler tests.** Chapter 10 exercise 4. Biggest coverage
   win available.

7. **Write the agent eval.** Chapter 7 exercise 7. Most valuable addition to
   the project overall.

8. **Add a transaction rollback fixture.** Write an autouse fixture that wraps
   each test in a transaction and rolls back, so a future write test can't
   pollute others. Verify it by having a test insert a supplier and confirming
   the next test doesn't see it.

9. **Add Python linting to CI.** Add `ruff` to `requirements-dev.txt` and a
   `ruff check app tests` step. Fix or explicitly ignore what it finds —
   expect unused imports and the leftover `app/database/check_connection.py`.

---

## 13. Interview questions

**Q: What's your testing strategy and why?**

A: 292 tests concentrated on the places where bugs are likely and cheap to
catch: SQL correctness and the security model. The central decision is running
against a real PostgreSQL rather than mocks — `conftest.py` derives a separate
`ai_ops_test` database from my credentials, applies `schema.sql` and
`seed.sql`, and never touches the configured database. Mocking would verify
that Python maps tuple indices to dict keys while leaving the SQL — which *is*
the business logic — unverified. Change `<=` to `<` in the low-stock predicate
and every mock test still passes; the real test fails immediately because the
boundary item drops out. The costs are needing Postgres in CI and about three
seconds of runtime, which I'll take.

**Q: How do you make database tests deterministic?**

A: Seed data designed as fixtures, with dates expressed relative to
`CURRENT_DATE`. Since "delayed" is defined against today, fixed dates would
make derived metrics drift daily and break exact assertions — with relative
dates, Acme Robotics always has an average delay of 7.5 days and a max of 10.
That lets me assert precise values rather than vague ranges, including whole
ordered lists, which pins the supplier-ranking `ORDER BY` as a tested
contract. Each supplier in the seed also encodes a specific edge case — Falcon
Logistics has zero delivered POs purely to exercise the divide-by-zero guard.

**Q: Why don't you test the AI agent?**

A: Because it needs live LLM calls, which are slow, cost money, and aren't
deterministic — so as a per-commit gate it would be flaky and expensive. But
I'd be clear that this is the project's biggest gap, not a resolved question:
if the model picks the wrong tool, the answer is confident and wrong and
nothing catches it. The right answer isn't to mock the model, it's to build an
eval harness — 20 to 30 question-to-expected-tool pairs, run on a schedule
rather than per commit, scored as a pass rate against a threshold instead of
exact assertions. That makes it a monitoring signal rather than a gate. What I
do test today is the *configuration*: a drift test asserts the write-tool
blocklist exactly matches the tools present in the MCP server, so adding a
write tool without scoping it fails the build.

**Q: Tell me about a bug your tests caught.**

A: The best one was a harness bug. Twenty-one tests failed in a full run but
passed individually, with 401s and 429s in tests unrelated to rate limiting.
The cause was that `tests/` had no `__init__.py`, so pytest loaded
`conftest.py` as top-level `conftest` while the test modules imported it as
`tests.conftest` — the same file as two module objects, with its setup running
twice. The second run called `importlib.reload` on my security module, which
created a second `Limiter` object while the route decorators still held the
first, so my reset fixture was clearing the wrong one and login-limit counters
accumulated across tests. Adding `__init__.py` fixed it, and the deeper fix
was removing the `reload` entirely by making config lazy. The lesson I took is
that "passes alone, fails in the suite" means shared state — and the shared
state might be a duplicate module.

**Q: How do you test rate limiting without making 120 requests?**

A: I build a throwaway FastAPI app in the test, wire it to the *real* limiter
and the real 429 handler, declare an endpoint with a 3-per-minute limit, and
fire five requests expecting `[200, 200, 200, 429, 429]`. That exercises the
genuine limiter, key function, and exception handler without the volume. My
first attempt monkeypatched the real app's route internals to swap in a
tighter limit — it worked but was coupled to FastAPI's request-handler
construction, so I replaced it. The throwaway app tests the same wiring and
will survive a framework upgrade.

**Q: What would you add to CI?**

A: `ruff` first — there's no Python linting or type checking at all right now,
and it's the cheapest signal available; it would immediately flag things like
the leftover `app/database/check_connection.py` script. Then coverage reporting, so
gaps are visible rather than remembered. Then the Slack handler tests, which
are the biggest uncovered block of real branching logic — about 170 lines of
dedupe, approval gating and keyword routing, all testable by monkeypatching
the Slack client. The agent eval I'd run as a scheduled workflow rather than
in the PR path.

---

## 14. Checklist

- [ ] I can explain why a real database beats mocks *here* specifically
- [ ] I can explain how `conftest.py` protects the development database
- [ ] I can explain why credentials are overwritten rather than `setdefault`ed
- [ ] I can explain the low iteration count for test password hashes
- [ ] I can explain the `tests/__init__.py` bug and its mechanism
- [ ] I can explain why the limiter needs an autouse reset fixture
- [ ] I know `TestClient(app)` without `with` skips the lifespan, and the consequence
- [ ] I can name the five test patterns worth copying
- [ ] I can list what's untested in priority order and justify the ordering
- [ ] I can describe the agent eval harness I'd build and how I'd run it
- [ ] I can name two real bugs the tests caught

**Next:** [Chapter 14 — Deployment & Operations](14-deployment-operations.md)
