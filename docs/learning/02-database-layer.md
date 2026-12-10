# Chapter 2 — The Database Layer

**Study time:** ~3 hours
**Prerequisites:** Chapters 0–1; SQL joins and aggregates

---

## 1. Purpose

The database is the system's ground truth. Every number the dashboard shows,
every figure the agent reports, and every line in a PDF traces back to one of
six business tables. Three more tables (added in Phase 2) record the agent
workflow — runs, proposed actions, and an append-only audit trail — and are
covered in [§4](#risk-review-tables-in-schemasql) below and in chapter 17.
This layer's job is narrow and important:

- **Define the schema** that models procurement reality (`schema.sql`)
- **Provide reproducible data** so the project runs from a clone (`seed.sql`)
- **Hand out connections** to the service layer (`db.py`)

It deliberately contains **no query logic**. Queries live in
`app/services/`. This separation is what lets chapter 13's tests swap in a
throwaway database without touching business code.

### The problem it solves

Before Phase 1, `schema.sql` was an **empty file**. The tables existed only
inside a live database and a `.sql` backup dump. Anyone cloning the repo could
not start the project, and the tests had nothing to run against. Committing a
real schema plus synthetic seed data turned the repository into something that
actually bootstraps — which is a prerequisite for CI.

**`schema.sql` doesn't describe that live database exactly.** A
catalog-only comparison (column names, types and nullability; no rows read)
shows the configured database is looser: `safety_stock`, `supplier_id`,
`expected_delivery_date` and most `orders` columns are nullable, text
columns are `varchar`, there are extra columns (`suppliers.contact_email`,
`customers.email`, `purchase_orders.quantity`/`unit_price`), and
`purchase_orders.total_amount` is a generated column. Every column the code
reads exists there, and the Phase 2 migration applies cleanly to it. The
services treat those NULLs as **unknown** rather than guessing a value: a
missing safety stock gives no order quantity, and a missing expected date
means a PO is neither late nor on schedule. Each case is reported as a
data-quality issue (ch 3 §4.7, appendix B 4.13). The rows that schema.sql
can't hold are tested against a throwaway schema with the original column
shape (`tests/test_legacy_schema.py`).

---

## 2. Prerequisite knowledge

- `CREATE TABLE`, primary and foreign keys, `CHECK` constraints
- Indexes, and why you'd add one
- `NULL` as "unknown / not yet", not zero
- Connection lifecycle: connect → cursor → execute → fetch → close
- Transactions and `commit()`

---

## 3. Concepts, beginner → advanced

### Beginner — the domain model

Six tables, two domains:

```mermaid
erDiagram
    customers ||--o{ orders : places
    products  ||--o{ orders : "appears in"
    suppliers ||--o{ purchase_orders : fulfils

    customers { int id PK
                text name }
    products  { int id PK
                text name }
    orders    { int id PK
                int customer_id FK
                int product_id FK
                numeric total_amount
                text status
                date order_date }
    suppliers { int id PK
                text name }
    purchase_orders { int id PK
                      int supplier_id FK
                      text item_name
                      date expected_delivery_date
                      date actual_delivery_date
                      text status
                      numeric total_amount }
    inventory { int id PK
                text item_name
                text category
                int current_stock
                int reorder_point
                int safety_stock }
```

**Sales domain** (`customers`, `products`, `orders`) — the project's origin as
a sales-KPI reporter. Still used by `/generate-report` and five MCP tools.

**Procurement domain** (`suppliers`, `purchase_orders`, `inventory`) — the
current focus, and everything the dashboard shows.

Note `inventory` is **not** joined to `purchase_orders` by a foreign key —
they relate only by matching `item_name` strings. See
[§7 trade-offs](#7-engineering-decisions--trade-offs).

### Intermediate — the three business rules encoded in data

These three definitions are the heart of the product. Learn them exactly.

**1. Low stock** — an item needs attention when it has fallen to or below its
reorder point:

```sql
WHERE current_stock <= reorder_point
```

`<=`, not `<`. An item exactly at its reorder point *is* low. `Safety Gloves`
in the seed data (`current_stock = reorder_point = 8`) exists specifically to
pin this boundary, and a test asserts it.

**2. Delayed purchase order** — no ERP "late" flag is trusted; delay is
*derived*:

```sql
WHERE actual_delivery_date IS NULL          -- hasn't arrived
  AND expected_delivery_date < CURRENT_DATE -- and was due before today
```

This is why the service returns a literal
`"status": "automatically_detected_delay"` instead of the stored `status`
column — the delay is computed, not reported.

A consequence worth understanding: a PO delivered *late* (it has an
`actual_delivery_date` after its expected one) is **not** "delayed" by this
definition. It's delivered. "Delayed" means *still outstanding and overdue*.
That's the right definition for an action list — you can't chase a delivery
that already arrived — but it means delayed-PO counts and on-time-rate
measure different populations. See chapter 3.

A PO with **no** expected date (possible only in the original database,
appendix B 4.13) is never delayed under this rule, since `NULL < CURRENT_DATE`
is not true. The risk register doesn't treat it as on schedule either: it
counts as *unknown* and is reported as a data-quality issue.

**3. Reorder quantity** — how much to buy:

```sql
(reorder_point + safety_stock - current_stock) AS recommended_order_quantity
```

Restock to reorder point *plus* a safety buffer. For `Steel Brackets`
(5 in stock, reorder 20, safety 10) → 25 units. With no safety stock the
expression is NULL, and the quantity stays unknown (`None`) rather than
being computed as if the buffer were 0.

### Advanced — date arithmetic and why the seed uses relative dates

PostgreSQL subtracts two `date`s into an **integer number of days**:

```sql
ROUND(AVG(CURRENT_DATE - po.expected_delivery_date), 2) AS average_days_delayed
MAX(CURRENT_DATE - po.expected_delivery_date)           AS max_days_delayed
```

No `EXTRACT`, no interval casting — `date - date` is just `int`. (This is
specific to `date`; `timestamp - timestamp` yields an `interval`.)

Because "delayed" is relative to `CURRENT_DATE`, fixed seed dates would rot:
a PO seeded as overdue in 2026 would be absurdly overdue later, and
`average_days_delayed` would drift every day, breaking tests. So `seed.sql`
expresses everything relative to today:

```sql
(1, 'Steel Brackets', CURRENT_DATE - 10, NULL, 1000.00),   -- 10 days overdue
(1, 'Steel Brackets', CURRENT_DATE - 5,  NULL, 1500.00),   --  5 days overdue
```

Acme Robotics therefore always has `average_days_delayed = 7.5` and
`max_days_delayed = 10`, whenever you load it. That stability is what makes
the exact-value assertions in `tests/test_procurement_metrics_service.py`
possible.

**Parameterised interval arithmetic** — the `days` filter needs a *variable*
interval, which can't be written `INTERVAL '%s days'`:

```python
query += " AND order_date >= CURRENT_DATE - (%s * INTERVAL '1 day')"
params.append(days)
```

Multiply a fixed one-day interval by an integer parameter. This keeps the
value a bound parameter rather than string-interpolated SQL.

---

## 4. How it works in this project

### `app/database/db.py` — the whole connection layer

```python
import os
import psycopg2
from dotenv import load_dotenv

load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL")

def get_connection():
    if not DATABASE_URL:
        raise ValueError("DATABASE_URL is not set in environment variables")
    conn = psycopg2.connect(DATABASE_URL)
    return conn
```

Thirteen lines, and three things to notice:

1. **A new TCP connection per call.** No pooling. Every service function opens
   and closes one. Six parallel dashboard requests = six connect/teardown
   cycles. Measurable (~1–5 ms each locally) but not the bottleneck at this
   scale; the first thing to fix under load.

2. **`DATABASE_URL` is read at import time.** It's a module-level constant, so
   the value is captured when `db.py` is first imported. This is why
   `tests/conftest.py` must set `DATABASE_URL` *before* anything imports
   `app.database.db` — and why its docstring says so explicitly.

   > Contrast with `app/security.py`, which was deliberately refactored to
   > read config *at call time* precisely to remove this ordering trap.
   > `db.py` still has it. Documented in
   > [appendix B](appendix-b-limitations.md).

3. **Fails loudly on missing config.** A `ValueError` at call time beats a
   confusing `psycopg2` error about connecting to `None`.

### The universal service-function shape

Every function in `app/services/` follows this pattern. Learn it once:

```python
def fetch_low_stock_items() -> list:
    conn = get_connection()
    cursor = conn.cursor()

    query = """
        SELECT item_name, category, current_stock, reorder_point
        FROM inventory
        WHERE current_stock <= reorder_point
    """

    try:
        cursor.execute(query)
        rows = cursor.fetchall()
    finally:
        cursor.close()
        conn.close()

    return [
        {
            "item_name": row[0],
            "category": row[1],
            "current_stock": row[2],
            "reorder_point": row[3],
        }
        for row in rows
    ]
```

Four phases: **connect → execute in `try` → close in `finally` → map rows to
dicts.**

Why `try/finally` with no `except`: the goal is *resource cleanup*, not error
suppression. If the query fails, the exception propagates (FastAPI turns it
into a 500, and the traceback reaches the log) but the connection is still
released. Swallowing the error would hide real failures and return empty
lists that look like "no data" — a far worse outcome for a risk dashboard.

Why map tuples to dicts: `psycopg2` returns positional tuples. Dicts give the
MCP tools and Pydantic models stable field names. The cost is that column
order in `SELECT` and index order in the mapping must stay in sync — a real
fragility. `psycopg2.extras.RealDictCursor` would remove it; see trade-offs.

### `app/database/schema.sql`

Idempotent for a throwaway database, and **destructive by design**:

```sql
DROP TABLE IF EXISTS agent_audit_events CASCADE;
DROP TABLE IF EXISTS agent_actions CASCADE;
DROP TABLE IF EXISTS agent_runs CASCADE;
DROP TABLE IF EXISTS purchase_orders CASCADE;
DROP TABLE IF EXISTS inventory CASCADE;
DROP TABLE IF EXISTS suppliers CASCADE;
DROP TABLE IF EXISTS orders CASCADE;
DROP TABLE IF EXISTS products CASCADE;
DROP TABLE IF EXISTS customers CASCADE;
```

Drop order is child-before-parent so foreign keys don't block it (`CASCADE`
makes it moot, but the order documents the dependency). The file header warns
in capital letters not to run it against data you want to keep — because CI
and local setup both run it on every invocation. Since Phase 2 that includes
the agent run history and the audit log: re-initialising a database erases
its audit trail along with everything else.

**Constraints that encode invariants:**

```sql
total_amount NUMERIC(12, 2) NOT NULL CHECK (total_amount >= 0),
status       TEXT NOT NULL CHECK (status IN ('completed', 'pending', 'cancelled')),
current_stock INTEGER NOT NULL CHECK (current_stock >= 0),
```

`NUMERIC`, not `FLOAT`, for money — binary floating point can't represent
`0.01` exactly, and summing thousands of rows accumulates error. The `status`
`CHECK` matters because every sales query filters `WHERE status = 'completed'`;
a typo'd `'complete'` would silently vanish from all revenue figures. The
constraint turns that into an insert-time error.

**Indexes:**

```sql
CREATE INDEX idx_orders_status_date      ON orders (status, order_date);
CREATE INDEX idx_purchase_orders_supplier ON purchase_orders (supplier_id);
CREATE INDEX idx_purchase_orders_delivery ON purchase_orders (actual_delivery_date, expected_delivery_date);
```

Each matches a real access pattern: `(status, order_date)` serves
`WHERE status='completed' AND order_date >= ...`; `supplier_id` serves the
joins; the delivery pair serves the delay predicate. At seed-data scale
Postgres will ignore them and sequential-scan — they're for shape, and they
matter at 10⁵+ rows.

### `app/database/seed.sql` — designed as test fixtures

The seed is not random filler. Each supplier encodes a distinct case the
tests need:

| Supplier | POs | Shape | Tests what |
|---|---|---|---|
| Acme Robotics | 4 | 2 delayed, 1 on-time, 1 delivered-late | Multi-PO aggregation; avg vs max |
| Blue Ridge Supplies | 3 | all on time | 100% on-time rate |
| Falcon Logistics | 1 | 1 delayed, **0 delivered** | Divide-by-zero guard |
| Nimbus Components | 2 | 1 delayed, 1 delivered late | Late ≠ delayed |
| Orion Parts | 3 | 1 delayed, 2 on-time | Mixed |
| Summit Materials | 1 | 1 on-time | Single-row edge |

Inventory likewise: five items at or below reorder point and four healthy
ones. Two of the five are deliberate edge cases:

| Item | Stock / reorder | Why it's there |
|---|---|---|
| `Safety Gloves` | 8 / 8 | Boundary: equal to reorder point still counts as low (`<=`) |
| `Hydraulic Hoses` | **0** / 6 | An actual **stockout**, with no PO history at all — lets the risk register (chapter 17) show a stockout distinctly from low stock, and gives an item with no qualified supplier |

`Hydraulic Hoses` was added in Phase 2. It changed the low-stock and reorder
lists from four items to five; nothing else (no PO, no supplier) moved.

**Everything is fabricated.** No real customer, supplier, or transaction
appears anywhere in this repository.

### Risk review tables in `schema.sql`

Three tables, added in Phase 2, hold the agent workflow's state. None of the
dashboard metrics read them.

```sql
CREATE TABLE agent_runs (        -- one row per risk review
    status           TEXT ... CHECK (status IN ('running', 'completed', 'failed')),
    reasoning_status TEXT ... CHECK (reasoning_status IN ('pending', 'complete', 'partial', 'unavailable')),
    findings         JSONB NOT NULL DEFAULT '[]'::jsonb,   -- snapshot of the register
    ...
);
CREATE TABLE agent_actions (     -- one row per proposed action
    dedupe_key TEXT NOT NULL,     -- the action's target, e.g. 'supplier_name=Acme Robotics'
    status TEXT NOT NULL DEFAULT 'proposed'
           CHECK (status IN ('proposed', 'approved', 'executed', 'failed', 'rejected')),
    params JSONB NOT NULL,
    ...
);
CREATE TABLE agent_audit_events (  -- append-only trail
    id BIGSERIAL PRIMARY KEY, event_type TEXT NOT NULL, actor TEXT NOT NULL,
    actor_role TEXT NOT NULL, detail JSONB NOT NULL DEFAULT '{}'::jsonb, ...
);
```

*(Abridged — see `app/database/schema.sql` for every column.)*

Three database-level guarantees, each chosen because the application alone
can't provide it reliably:

1. **`findings` is a snapshot.** A run stores the register as it was, so an
   old run still shows what its proposals were based on after the data moves.
2. **At most one open action per type and target** — a *partial* unique
   index:

   ```sql
   CREATE UNIQUE INDEX uq_agent_actions_open
       ON agent_actions (action_type, dedupe_key)
       WHERE status IN ('proposed', 'approved');
   ```

   `dedupe_key` is the action's target, computed by `action_service` from
   validated params: the supplier for escalations and supplier flags, the
   item for requisitions and alternative-supplier recommendations, the risk
   for notifications. A second review — or a second *risk* implicating the
   same supplier — that proposes the same thing is skipped rather than
   creating a duplicate for someone to approve twice. The index was first
   keyed on `(risk_key, action_type)`; the live validation showed Acme's
   reliability risk and the Steel Brackets delay both proposing the same
   escalation of the same two POs (chapter 17 §4.3). Closed actions
   (`executed`, `failed`, `rejected`) don't count, so a target can be acted
   on again later.
3. **The audit table is append-only**, enforced by a trigger:

   ```sql
   CREATE TRIGGER agent_audit_events_append_only
       BEFORE UPDATE OR DELETE ON agent_audit_events
       FOR EACH ROW EXECUTE FUNCTION reject_audit_event_change();
   ```

   Stated honestly: this stops application bugs and casual edits. It does
   **not** stop `TRUNCATE`, `DROP`, or the table owner removing the trigger.
   Tamper-*evidence* against a database administrator would need hash
   chaining or shipping events to external storage. The test fixture uses
   `TRUNCATE` to reset the table precisely because the trigger ignores it.

### `app/database/migrations/001_agent_tables.sql` (Phase 2)

`schema.sql` is for fresh databases. To add the three agent tables to a
database that already holds data, apply this file instead: `CREATE … IF NOT
EXISTS` for every table and index, `CREATE OR REPLACE` for the trigger
function, one transaction, nothing dropped except the trigger it re-creates.
`tests/test_migrations.py` keeps it identical to the agent block in
`schema.sql` — chapter 14 §6 has the procedure.

### `app/database/init_db.py`

```python
def main() -> None:
    conn = get_connection()
    try:
        with conn.cursor() as cursor:
            _run_sql_file(cursor, "schema.sql")
            _run_sql_file(cursor, "seed.sql")
        conn.commit()
        print("Applied schema.sql and seed.sql.")
    finally:
        conn.close()
```

Both files run inside **one transaction** and commit together — a failure
leaves no half-built schema. Note `conn.commit()`: psycopg2 opens a
transaction implicitly and does *not* autocommit, so DDL without a commit
would roll back on close. The read-only service functions never commit, which
is correct — their transactions are discarded.

---

## 5. How this layer communicates

```
┌──────────────────────────────────────────┐
│ services/metrics_service.py              │
│ services/procurement_metrics_service.py  │  ← the ONLY callers
└───────────────────┬──────────────────────┘
                    │ get_connection()
            ┌───────▼────────┐
            │ database/db.py │
            └───────┬────────┘
                    │ psycopg2 / TCP :5432
            ┌───────▼────────┐
            │  PostgreSQL    │
            └────────────────┘
```

Nothing else imports `db.py` — not routers, not the agent, not the MCP server.
Verify it yourself:

```bash
grep -rn "get_connection" app/ --include=*.py
```

You should see only the two metrics services plus `init_db.py` and the legacy
`app/database/check_connection.py`.

> `app/database/check_connection.py` is a **leftover manual script**, not a test. It
> has no asserts, runs `SELECT * FROM customers` at import, and prints rows.
> It is excluded from the suite because `pytest.ini` sets `testpaths = tests`.
> Listed in [appendix B](appendix-b-limitations.md) as cleanup.

---

## 6. Security notes

**SQL injection — handled correctly.** Every variable reaches SQL as a bound
parameter:

```python
cursor.execute(query, (limit,))                       # correct
# never: f"... LIMIT {limit}"                         # would be injectable
```

The `days`/`limit` filters append *fixed* SQL text and push the value into
`params`. The query string itself is never built from user input.

**Input validation before SQL** — `app/services/metrics_service.py`:

```python
def validate_days(days):
    if days is not None and days < 0:
        raise ValueError("days must be non-negative")

def validate_limit(limit):
    if limit < 1 or limit > 20:
        raise ValueError("limit must be between 1 and 20")
```

Defence in depth: parameterisation already prevents injection, but these stop
nonsensical queries and bound result size. `limit > 20` matters because
`limit` is reachable from an MCP tool the LLM controls — a model asking for
`LIMIT 1000000` is refused.

> **Gap worth noting:** the procurement service has no equivalent validation.
> `fetch_top_delayed_suppliers(limit=...)` accepts any integer, and
> `/api/metrics/top-delayed-suppliers?limit=` passes the query parameter
> straight through with no bound. Not injectable, but unbounded. See
> appendix B and the exercise below.

**Credentials** — `DATABASE_URL` comes only from the environment. The
connection string, including its password, never appears in code, logs, or
error messages shown to users.

**Least privilege — not implemented.** The app connects as a single
PostgreSQL role (in practice `postgres`, a superuser, per `.env.example`).
Since every query is a `SELECT`, a read-only role would be strictly better.
Appendix B.

---

## 7. Engineering decisions & trade-offs

### Raw SQL instead of an ORM

**Chosen:** hand-written SQL with psycopg2.

**Why it fits:** roughly twelve queries, several of which are analytical
aggregations (conditional `SUM`, date arithmetic, top-N ranking) that read
more clearly as SQL than as ORM expressions. No migrations are needed yet. And
the queries *are* the business logic here — making them explicit is a feature.

**What's given up:** no migration tooling, no identity map, manual row→dict
mapping, and column order coupled to tuple indices. SQLAlchemy would give
typed results and Alembic migrations.

**When to switch:** when the schema starts changing regularly, or when you
want result objects validated at the boundary. Note `SQLAlchemy` is already an
indirect dependency, so the door is open.

### No connection pooling

**Chosen:** one connection per query.

**Why:** it's the simplest thing that works, and it pairs with the sync-`def`
threadpool routes. There's no async driver to coordinate with.

**Cost:** per-query TCP + auth handshake; connection count scales with
concurrent requests; no backpressure if Postgres hits `max_connections`.

**The fix when needed:** `psycopg2.pool.ThreadedConnectionPool` sized to the
threadpool, or move to `asyncpg` + `async def` routes. The latter is a bigger
change because every service function's signature changes.

### Positional tuple mapping instead of `RealDictCursor`

**Chosen:** `row[0]`, `row[1]`, … mapped manually.

**Risk, concretely:** add a column to the middle of a `SELECT` and every
subsequent index silently shifts — producing wrong data, not an error.

**Why it survives:** the mapping sits directly beneath its query, so the
coupling is visible, and the exact-value tests in
`tests/test_procurement_metrics_service.py` would catch a shift immediately.

**Better:** `cursor = conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)`
gives dicts keyed by column name and removes the whole class of bug. A
worthwhile, low-risk refactor — guarded by existing tests.

### `inventory` and `purchase_orders` joined by `item_name` string

**Consequence:** `'Steel Brackets'` in inventory and in a PO are related only
by exact string match. A rename or typo breaks the relationship with no
referential integrity to catch it.

**Proper model:** an `items` table with `item_id` foreign keys from both.

**This used to be acceptable because no query joined them.** Phase 2 changed
that: `app/services/risk_service.py` correlates the two domains — exactly the
"which overdue POs would resolve which stockouts" question — by matching
`purchase_orders.item_name` to `inventory.item_name`. That was a conscious
trade-off, not an oversight: the seed data uses consistent names, and adding
an item master table is a schema migration across every service query. But
the risk is now live rather than theoretical — a PO typed `'Steel Bracket'`
would silently fail to count as inbound supply, and the register would report
the item as having no coverage. Appendix B tracks it; the `items` table is
the fix before this runs on real data.

### Date-relative seed data

**Chosen:** `CURRENT_DATE - 10` rather than `'2026-05-01'`.

**Benefit:** deterministic derived metrics forever; exact-value tests; the
demo never goes stale.

**Cost:** you can't seed a *historical* scenario, and tests can't pin
"as of a specific date". Acceptable; the alternative is injecting a clock,
which would mean threading a date parameter through every query.

---

## 8. Testing

Covered by `tests/test_metrics_service.py` and
`tests/test_procurement_metrics_service.py` — 16 tests that run **real SQL
against real PostgreSQL**, not mocks. This is deliberate: mocking a cursor
would test the Python mapping while leaving the SQL — the actual business
logic — unverified.

`tests/conftest.py` makes it safe and repeatable:

```python
TEST_DB_NAME = "ai_ops_test"
_test_url = os.environ.get("TEST_DATABASE_URL") or _with_db_name(_base_url, TEST_DB_NAME)
os.environ["DATABASE_URL"] = _test_url     # before app.database.db is imported
```

It reuses your credentials but **swaps the database name**, creates
`ai_ops_test` if absent, and applies `schema.sql` + `seed.sql`. Your
development database is never touched.

Representative assertions:

```python
def test_reorder_recommendations_match_seed_data():
    by_name = {rec["item_name"]: rec for rec in fetch_reorder_recommendations()}
    assert by_name["Steel Brackets"]["recommended_order_quantity"] == 25  # 20 + 10 - 5

def test_supplier_performance_matches_seed_data():
    # Falcon has zero delivered orders - must not divide by zero.
    assert performance["Falcon Logistics"]["on_time_delivery_rate"] == pytest.approx(0.0)
```

The inline arithmetic in comments is intentional: it documents the rule and
makes a wrong result obvious.

---

## 9. Performance notes

| Characteristic | Current state |
|---|---|
| Connection cost | New TCP + auth per query; no pool |
| Query shape | Full table scans at seed scale; indexes exist for growth |
| Result size | Unbounded for most procurement queries |
| Dashboard load | 6 parallel queries, 6 connections |
| N+1 queries | None — each endpoint issues exactly one query |

**The unbounded-result issue in practice.** `fetch_low_stock_items` and
`fetch_delayed_purchase_orders` have no `LIMIT`. With 50,000 low-stock items
the API would serialise all of them and the browser would try to render them.
The report builders already defend themselves by slicing in Python:

```python
for item in low_stock_items[:10]
...
if len(low_stock_items) > 10:
    low_stock_lines += f"\n- ... and {len(low_stock_items) - 10} more low-stock items."
```

but the API endpoints do not. Pagination is the natural next step.

---

## 10. Exercises

1. **Verify the boundary rule.** In `psql`, set `Safety Gloves`'
   `current_stock` to 9 and re-run `fetch_low_stock_items()`. It should
   disappear. Set it back to 8. Which test would have caught a `<` vs `<=`
   mistake?

2. **Break the index mapping deliberately.** In `fetch_low_stock_items`, swap
   `row[1]` and `row[2]`. Run `pytest tests/test_procurement_metrics_service.py`.
   Which test fails, and what does the message tell you? **Revert.** This is
   the fragility that `RealDictCursor` removes.

3. **Add the missing validation.** Write `validate_limit`-style guards for
   `fetch_top_delayed_suppliers`, plus a test asserting `limit=0` and
   `limit=10_000` raise `ValueError`. Then decide: should the *router* reject
   it with a 422 via `Query(ge=1, le=20)` instead, and why might that be
   better than raising from the service?

4. **Measure the connection cost.** Time 100 sequential
   `fetch_low_stock_items()` calls. Then refactor a copy to accept an existing
   connection and time 100 calls sharing one. Quantify the overhead — that
   number is your argument for or against pooling.

5. **Prove the transaction boundary.** Add a deliberate syntax error to the
   last statement of `seed.sql`, run `python -m app.database.init_db`, then
   check whether any tables exist. Explain the result in terms of
   `conn.commit()`. **Revert.**

---

## 11. Interview questions

**Q: Why raw SQL and not an ORM?**

A: Twelve queries, several of them analytical aggregations with conditional
sums and date arithmetic that read more clearly as SQL than as ORM
expressions. The queries *are* the business logic — "delayed" is a predicate,
not a column — so making them explicit is a feature. The costs I accept are
no migrations and manual row-to-dict mapping coupled to column order. I'd move
to SQLAlchemy when the schema starts churning, and I'd adopt `RealDictCursor`
before that to kill the index-coupling risk.

**Q: You open a new connection per query. Defend that.**

A: It's the simplest correct thing, and it pairs with running those blocking
calls in FastAPI's threadpool rather than on the event loop. At current
traffic the handshake is a few milliseconds against queries in the same range.
I'd pool it the moment concurrency rises — `ThreadedConnectionPool` sized to
the threadpool — or move to asyncpg with async routes, which is a larger change
since every service signature shifts. What I wouldn't do is claim the current
design scales; it's a deliberate, documented trade-off.

**Q: How do you prevent SQL injection?**

A: Every value is a bound parameter — `cursor.execute(query, (limit,))` — and
the query string is never built from user input. Where a filter is optional,
I append fixed SQL text and push the value into the parameter list; the
variable interval case uses `CURRENT_DATE - (%s * INTERVAL '1 day')`
specifically so the number stays a parameter. On top of that, the sales
service validates `days >= 0` and `1 <= limit <= 20` before querying, which
matters because `limit` is reachable from a tool the LLM controls.

**Q: Why is seed data expressed relative to `CURRENT_DATE`?**

A: Because "delayed" is defined against `CURRENT_DATE`, fixed dates would make
derived metrics drift daily and break exact-value tests. With relative dates,
Acme Robotics always has an average delay of 7.5 days and a max of 10,
whenever the seed is loaded — so the tests can assert precise numbers instead
of vague ranges, and the demo never goes stale.

**Q: What would you fix first in this layer?**

A: Three things, in order. Pagination on the unbounded procurement queries,
since they'd serialise an entire table at scale. `RealDictCursor` to remove
the positional-index fragility. And a read-only PostgreSQL role, because every
query is a `SELECT` yet the app connects with full privileges. Longer term,
an `items` table so inventory and purchase orders relate by key rather than by
matching strings.

---

## 12. Checklist

- [ ] I can draw all six business tables and their relationships from memory
- [ ] I can explain what the three agent tables record and why the audit table rejects `UPDATE`/`DELETE`
- [ ] I can state the low-stock, delayed-PO, and reorder-quantity rules exactly
- [ ] I can explain why "delivered late" is not "delayed", and why that's right
- [ ] I know why `date - date` returns an integer here
- [ ] I can explain why seed dates are relative and what that buys the tests
- [ ] I can write the connect/try/finally/map pattern from scratch
- [ ] I can explain why there's no `except` clause
- [ ] I can name three limitations of this layer and how I'd fix each
- [ ] I understand how `conftest.py` redirects to `ai_ops_test` safely

**Next:** [Chapter 3 — The Service Layer](03-service-layer.md)
