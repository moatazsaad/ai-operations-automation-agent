# Chapter 3 — The Service Layer

**Study time:** ~3 hours
**Prerequisites:** Chapter 2 (schema, the three business rules)

---

## 1. Purpose

The service layer is where procurement questions become SQL and SQL becomes
business meaning. It is the **single implementation** of every rule in the
system, and it is the reason the dashboard and the AI agent can never
disagree.

```
  routers/metrics.py  ─┐
                       ├─► services/*.py ─► SQL ─► PostgreSQL
  mcp_server.py       ─┘        ▲
  (the agent)                   │
                      one implementation, two callers
```

Its contract is narrow and strict:

| Must | Must not |
|---|---|
| Own all SQL and business rules | Know about HTTP, status codes, or FastAPI |
| Return plain Python dicts/lists | Know about Slack, roles, or authentication |
| Validate its own inputs | Import anything from `app/routers/` |

That isolation is what makes the layer directly testable (chapter 13 calls
these functions with no web server running) and reusable from the cron scripts,
which import it in-process with no HTTP at all.

---

## 2. Prerequisite knowledge

- Chapter 2's three rules: low stock, delayed PO, reorder quantity
- `GROUP BY` with conditional aggregation (`SUM(CASE WHEN …)`)
- Inner vs `LEFT JOIN` semantics
- Python dict/list comprehensions

---

## 3. The six modules

| File | Functions | Returns | Reads DB |
|---|---|---|---|
| `metrics_service.py` | 5 fetchers + 2 validators | floats, ints, lists of dicts | yes |
| `procurement_metrics_service.py` | 6 fetchers | lists of dicts | yes |
| `report_service.py` | `build_sales_report()` | `{markdown_path, pdf_path}` | via metrics |
| `operations_report_service.py` | `build_operations_report()` | `{markdown_path, pdf_path}` | via procurement |
| `email_service.py` | `build_email_draft(path)` | file path | no |
| `slack_service.py` | `build_slack_report_notification(path)`; since Phase 2 also `ops_channel()`, `escape_slack_text()`, `post_message()` | string / side effect | no |

The two report builders are covered in [Chapter 4](04-report-generation.md).
This chapter covers the eleven data fetchers and the two pure-text helpers.

Phase 2 added four more service modules for the risk review —
`risk_service.py` (deterministic risk register), `action_service.py` (action
catalog and approval gate), `audit_service.py` (append-only audit trail) and
`review_run_service.py` (run records). They follow the same conventions
(connect → try → finally close → map rows to dicts, no HTTP or role
knowledge) and are covered in [Chapter 17](17-agentic-workflows.md).
`risk_service` deliberately calls `fetch_supplier_performance()` from this
chapter rather than recomputing supplier numbers, so the risk register and
the supplier table can't disagree.

---

## 4. `procurement_metrics_service.py` — the heart of the product

Six functions, each one question a procurement manager actually asks.

### 4.1 `fetch_low_stock_items()` — "what's running out?"

```sql
SELECT item_name, category, current_stock, reorder_point
FROM inventory
WHERE current_stock <= reorder_point
```

The simplest function in the system, and a good one to read first: no joins,
no aggregation, one predicate. Returns one dict per item.

### 4.2 `fetch_reorder_recommendations()` — "how much should I buy?"

Same filter, but computes the quantity **in SQL**:

```sql
SELECT item_name, category, current_stock, reorder_point, safety_stock,
       (reorder_point + safety_stock - current_stock) AS recommended_order_quantity
FROM inventory
WHERE current_stock <= reorder_point
```

**Why compute it in SQL rather than Python?** Because then there is exactly
one place the formula exists. The dashboard's "Inventory Risk" chart, the
agent's answer, and the PDF all read the same computed column. Had it been
computed in the frontend, the agent would have had to re-derive it — and that
is precisely how two surfaces start disagreeing.

**A missing safety stock is reported, not guessed.** The original database
allows `safety_stock` to be NULL (schema.sql doesn't; appendix B 4.13). SQL
arithmetic with a NULL gives NULL, so the quantity comes back `None`, and
the row says why:

```python
"data_quality_issues": (
    ["Safety stock is missing, so the order quantity can't be computed."] if row[4] is None else []
),
```

The response model types both fields `int | None`. Before that, one such
row made the whole endpoint return 500. Filling in `0` would have produced
a confident, wrong order quantity.

Note it duplicates the `current_stock <= reorder_point` predicate with
`fetch_low_stock_items`. Two functions, one rule written twice — a small
DRY violation. Arguably `fetch_low_stock_items` is redundant, since the
recommendation superset contains it. Kept because the MCP tool surface reads
more naturally with both ("show low stock" vs "what should I order").

### 4.3 `fetch_delayed_purchase_orders()` — "what's late right now?"

```sql
SELECT po.id, s.name, po.item_name, po.expected_delivery_date, po.status
FROM purchase_orders po
JOIN suppliers s ON po.supplier_id = s.id
WHERE po.actual_delivery_date IS NULL
  AND po.expected_delivery_date < CURRENT_DATE
```

Then, in the mapping:

```python
"status": "automatically_detected_delay",
```

Read that carefully: the query **selects** `po.status` but the dict
**discards** it and substitutes a constant. This is intentional — delay is
derived from dates, not trusted from a stored flag that an upstream ERP may
never have updated. The constant signals provenance to every consumer.

It's also dead weight: `po.status` is fetched and thrown away. Harmless, but
the kind of thing a reviewer notices. Either drop it from the `SELECT` or
surface both (`erp_status` and `derived_status`) — the latter is more useful,
because a PO the ERP calls "delivered" while `actual_delivery_date IS NULL` is
a data-quality problem worth seeing.

### 4.4 `fetch_top_delayed_suppliers(limit=5)` — "who is worst?"

The most interesting query in the project.

```sql
SELECT
    s.name AS supplier_name,
    COUNT(po.id) AS delayed_po_count,
    ROUND(AVG(CURRENT_DATE - po.expected_delivery_date), 2) AS average_days_delayed,
    MAX(CURRENT_DATE - po.expected_delivery_date) AS max_days_delayed
FROM purchase_orders po
JOIN suppliers s ON po.supplier_id = s.id
WHERE po.actual_delivery_date IS NULL
  AND po.expected_delivery_date < CURRENT_DATE
GROUP BY s.name
ORDER BY delayed_po_count DESC, max_days_delayed DESC
LIMIT %s
```

Three severity dimensions, because "worst" is genuinely ambiguous:

- **`delayed_po_count`** — breadth. Many late orders = systemic.
- **`average_days_delayed`** — typical badness.
- **`max_days_delayed`** — worst single case. One PO 90 days late is a
  different problem from nine POs 3 days late.

The composite `ORDER BY` encodes a judgement: **breadth first, then
severity.** Against the seed data that produces Acme Robotics (2 POs,
avg 7.5, max 10) above Falcon Logistics (1 PO, avg 25, max 25) — the supplier
with more late orders ranks higher even though the other is later. That's a
defensible choice and a great interview talking point, because the opposite
ordering is equally defensible. It is *not* self-evidently correct, and
`tests/test_procurement_metrics_service.py` pins the exact expected list so
the choice can't drift silently.

**The ordering is also load-bearing for the LLM.** The tool docstring says so:

```python
@mcp.tool()
def get_top_delayed_suppliers() -> list:
    """
    Returns suppliers ranked by delay severity.
    The result is already sorted by delayed PO count, average days delayed, and max days delayed.
    Do not reorder the result.
    """
```

and `app/agent.py` repeats it as a special rule:

```
Special rule for get_top_delayed_suppliers:
- Preserve the tool order exactly
- Do not reorder the suppliers
- Do not invent columns such as total days late unless the tool returns them
```

This is a concrete instance of a general lesson: **when ranking semantics live
in SQL, the model must be told not to re-rank.** Left to itself, an LLM will
happily "helpfully" sort by average days and silently change the answer.

Also note `LIMIT %s` — parameterised, and the MCP tool exposes no `limit`
argument at all (`get_top_delayed_suppliers()` takes none), so the model
always gets the default 5. The REST endpoint *does* expose `limit`, unbounded.
See chapter 2's security note.

### 4.5 `fetch_supplier_performance()` — the scorecard

The only query using `LEFT JOIN`, and the only one with conditional
aggregation:

```sql
SELECT
    s.name,
    COUNT(po.id) AS total_purchase_orders,
    SUM(CASE WHEN po.actual_delivery_date IS NULL
             AND po.expected_delivery_date < CURRENT_DATE
             THEN 1 ELSE 0 END) AS delayed_purchase_orders,
    SUM(CASE WHEN po.actual_delivery_date IS NOT NULL
             THEN 1 ELSE 0 END) AS delivered_purchase_orders,
    SUM(CASE WHEN po.actual_delivery_date IS NOT NULL
             AND po.actual_delivery_date <= po.expected_delivery_date
             THEN 1 ELSE 0 END) AS on_time_deliveries,
    SUM(po.total_amount) AS total_spend,
    SUM(CASE WHEN po.actual_delivery_date IS NOT NULL
             AND po.expected_delivery_date IS NULL
             THEN 1 ELSE 0 END) AS deliveries_without_due_date
FROM suppliers s
LEFT JOIN purchase_orders po ON s.id = po.supplier_id
GROUP BY s.name
ORDER BY delayed_purchase_orders DESC, total_spend DESC
```

**Why `LEFT JOIN`:** a scorecard must list every supplier, including one with
zero POs. An inner join would hide them — and a supplier you've stopped
ordering from is exactly the kind of thing you want visible.

**Three populations, counted separately.** This is the subtle part:

```
All POs for a supplier
├── actual_delivery_date IS NULL
│   ├── expected < today   → DELAYED      (outstanding and overdue)
│   └── expected >= today  → open, not yet due  (counted in total only)
└── actual_delivery_date IS NOT NULL      → DELIVERED
    ├── actual <= expected → ON TIME
    └── actual >  expected → delivered late (delivered, not "on time", not "delayed")
```

So `delayed + delivered ≠ total` in general — open-but-not-yet-due POs are in
neither bucket. Worth being able to say out loud, because it looks like a bug
until you see the third category.

**The rate, computed in Python** (abridged from the loop that builds each row):

```python
delivered = int(row[3] or 0)
undated = int(row[6] or 0)
on_time = int(row[4] or 0)
...
"on_time_delivery_rate": round((on_time / ((delivered - undated) or 1)) * 100, 2),
"deliveries_without_due_date": undated,
```

Denominator is **delivered POs that had a due date**, not total. So it
answers "of the orders that arrived, what fraction arrived on time?" — it
deliberately excludes still-outstanding orders, which have no outcome yet.
The `or 1` guards division by zero; Falcon Logistics (zero delivered) yields
`0.0`, asserted by a test.

**Why undated deliveries are excluded.** In the original database
`expected_delivery_date` can be NULL. `actual <= NULL` is NULL, so the
`on_time_deliveries` CASE doesn't count such a PO, and it used to count as
late: a supplier with one on-time delivery and one undated delivery scored
50% and could be flagged as unreliable. It is now left out of the rate,
and `deliveries_without_due_date` says how many were left out
(`tests/test_legacy_schema.py`). On a database built from schema.sql this
count is always 0, because the column is `NOT NULL` there.

Is `0.0` the right answer for "no data"? Arguably `None`/"N/A" would be more
honest — a supplier with no deliveries is unmeasured, not 0% reliable, and on
the dashboard it renders as a bar of zero height next to genuinely bad
performers. A real trade-off; `0.0` keeps the response model simple
(`float`, never null) at the cost of conflating "unknown" with "terrible".

**Why in Python and not SQL?** It could be `ROUND(100.0 * SUM(...) / NULLIF(SUM(...), 0), 2)`.
Python was chosen for readability of the zero-guard. Mild inconsistency with
`recommended_order_quantity`, which *is* computed in SQL — worth noting as
such rather than defending as principle.

### 4.6 `fetch_procurement_spend_by_supplier()` — "where does the money go?"

```sql
SELECT s.name, SUM(po.total_amount) AS total_spend
FROM purchase_orders po
JOIN suppliers s ON po.supplier_id = s.id
GROUP BY s.name
ORDER BY total_spend DESC
```

Inner join here (unlike the scorecard) because a supplier with no POs has no
spend to report. Pre-sorted descending, which is why
`lib/derive-dashboard-text.ts` can take `spendBySupplier[0]` as "highest
spend" with no client-side sorting — and the comment there says exactly that.

Note the total includes **all** POs regardless of status, so cancelled or
undelivered orders count toward spend. For *committed* spend that's right; for
*realised* spend it isn't. The schema has no cancellation flag on
`purchase_orders` (unlike `orders.status`), so the distinction can't currently
be made.

### 4.7 `fetch_data_quality_issues()` — "which numbers are incomplete?"

Three plain `IS NULL` queries: inventory with no `safety_stock`, POs with no
`expected_delivery_date`, POs with no `supplier_id`. Each hit becomes
`{"issue", "reference", "impact"}`, where `impact` says what the gap breaks
("Delivered: left out of the supplier's on-time rate."). Served at
`/api/metrics/data-quality` and shown as a notice at the top of the
dashboard.

It exists because the database this project was first built on allows all
three NULLs and schema.sql forbids them (appendix B 4.13). On a database
built from schema.sql it always returns `[]`, so the seed-based tests can't
exercise it; `tests/test_legacy_schema.py` builds a throwaway schema with
the original, looser column shape instead.

**Gap:** a PO with no supplier is only *reported* here. Every other query
inner-joins `suppliers`, so that PO is silently missing from spend, the
scorecard and the risk register. The notice says so; nothing else does.
The agent has no tool for this list either: it sees the per-row and
per-risk `data_quality_issues`, not the full list.

---

## 5. `metrics_service.py` — the sales/KPI module

Five fetchers over the sales domain, plus the project's only input validation.

### The validators

```python
def validate_days(days):
    if days is not None and days < 0:
        raise ValueError("days must be non-negative")

def validate_limit(limit):
    if limit < 1 or limit > 20:
        raise ValueError("limit must be between 1 and 20")
```

Every fetcher calls the relevant guard first. `limit <= 20` matters
specifically because `get_top_customers` and `get_top_products` are **MCP
tools with a `limit` parameter the LLM supplies**. A model asking for
`limit=1000000` gets a `ValueError`, not a million-row scan. This is the
clearest example in the codebase of *defending a service against its own
agent*.

### The optional-window pattern

All five share one shape — build a base query, conditionally extend it:

```python
query = """
    SELECT SUM(total_amount)
    FROM orders
    WHERE status = 'completed'
"""
params = []

if days is not None:
    query += " AND order_date >= CURRENT_DATE - (%s * INTERVAL '1 day')"
    params.append(days)

cursor.execute(query, tuple(params))
```

Three things to take from it:

1. **`WHERE status = 'completed'` is unconditional** in all five. Revenue,
   order counts, and averages only ever reflect completed orders. The
   `CHECK` constraint on `orders.status` (chapter 2) is what keeps a typo from
   silently emptying every figure.
2. **SQL text is appended; values are parameterised.** The appended fragment
   is a fixed literal — no user input reaches the query string.
3. **`days=None` means all time.** `fetch_total_revenue()` over the seed data
   returns 5500.00; `fetch_total_revenue(days=7)` returns 4000.00. Both are
   asserted in `tests/test_metrics_service.py`.

### Null-safe returns

```python
return float(revenue or 0)      # SUM over zero rows is NULL, not 0
return int(total_orders or 0)
return float(avg_order_value or 0)
```

`SUM`/`AVG` over an empty set return SQL `NULL` → Python `None`. Without
`or 0` an empty database would raise `TypeError` on the float conversion.

### `fetch_top_products` — a modelling wart worth seeing

```sql
SELECT p.name, SUM(o.total_amount) AS product_revenue
FROM orders o
JOIN products p ON o.product_id = p.id
```

This sums the **whole order amount** per product. Since `orders` has a single
`product_id` and no quantity or line items, an order *is* one product — so it
happens to be correct here. But it will silently become wrong the moment
multi-line orders are introduced, because `total_amount` would then include
other products. There is no `order_items` table; that's the real fix.

---

## 6. The two pure-text helpers

### `email_service.build_email_draft(report_path)`

```python
emails_dir = Path("reports")
emails_dir.mkdir(exist_ok=True)
email_file = emails_dir / "weekly_report_email.txt"
email_file.write_text(email_text.strip(), encoding="utf-8")
return str(email_file)
```

Builds a fixed-template email naming the report, writes it, returns the path.
Exposed to the agent as `draft_sales_report_email` — and classified as a
**write tool**, so it's in `READ_ONLY_BLOCKED_MCP_TOOLS` and unavailable to
the demo role.

Two real flaws:

- **Fixed filename** — always `weekly_report_email.txt`, so every call
  overwrites the previous draft. Unlike the reports, which are timestamped.
- **It drafts, it doesn't send.** Nothing in the codebase emails anything;
  there is no SMTP client. The name promises more than it does, and an
  interviewer reading `email_service.py` will notice. The honest description
  is "generates draft email text to a file."

### `slack_service.build_slack_report_notification(report_path)`

Returns a formatted notification string. **Currently unused** — `app/main.py`
builds its Slack message text inline, and the cron scripts build theirs
inline too. Dead code, flagged in appendix B.

---

## 7. How this layer communicates

```mermaid
graph LR
    R[routers/metrics.py] --> PS[procurement_metrics_service]
    M[mcp_server.py] --> PS
    M --> MS[metrics_service]
    M --> RS[report_service]
    M --> OS[operations_report_service]
    M --> ES[email_service]
    RS --> MS
    OS --> PS
    CR1[run_weekly_report.py] --> RS
    CR2[run_weekly_operations_report.py] --> OS
    MAIN[main.py Slack handler] --> RS
    MAIN --> OS
    PS --> DB[(db.py)]
    MS --> DB
```

Five distinct callers, all reaching the same functions:

1. **REST router** → procurement fetchers → dashboard
2. **MCP server** → all fetchers + report builders → the agent
3. **Report builders** → fetchers → Markdown/PDF
4. **Cron scripts** → report builders → Slack (no HTTP involved)
5. **Slack handler in `main.py`** → report builders directly

**Interface contract:** plain Python `list`/`dict`/`float`/`int`. No Pydantic
models, no custom classes. That's what lets the same return value be
JSON-serialised by FastAPI, embedded in an MCP tool result, and f-stringed
into Markdown with no conversion.

**The cost:** the dict shape is an implicit contract, duplicated in three
places — the service's mapping, the Pydantic model in `routers/metrics.py`,
and the TypeScript interface in `frontend/src/lib/types.ts`. Rename
`supplier_name` and you must change all three. Nothing enforces it at build
time; the Pydantic `response_model` catches a backend mismatch at runtime (as
a 500), and `tsc` catches frontend misuse, but the two are not linked. Chapter
15 discusses generating the TS types from the OpenAPI schema to close this.

---

## 8. Security, testing, performance

**Security.** Parameterised queries throughout; `validate_days`/`validate_limit`
on the sales side; no secrets or connection strings in return values. The gap:
no validation on the procurement side, where `limit` is unbounded via REST.

**Testing.** 16 tests across the two service test files, asserting exact
values against the seed data:

```python
assert top == [
    {"supplier_name": "Acme Robotics", "delayed_po_count": 2,
     "average_days_delayed": 7.5, "max_days_delayed": 10},
    ...
]
```

Pinning the *entire ordered list* is what makes the ranking decision in §4.4
a tested contract rather than an accident. Validation failures are tested too:

```python
def test_top_customers_rejects_out_of_range_limit():
    with pytest.raises(ValueError):
        fetch_top_customers(limit=0)
    with pytest.raises(ValueError):
        fetch_top_customers(limit=21)
```

**Performance.** One query per function, no N+1. Each opens its own
connection (chapter 2). `fetch_supplier_performance` and
`fetch_procurement_spend_by_supplier` both aggregate the whole
`purchase_orders` table — fine at seed scale, candidates for a materialised
view or a cached aggregate at millions of rows. The report builders issue
**four** queries each, so four connections per report.

---

## 9. Engineering decisions & trade-offs

### Functions, not classes

No repository or service objects — just module-level functions. Appropriate
for stateless query wrappers: nothing to hold, nothing to inject. The cost is
no interface to mock, which pushes tests toward a real database — a trade this
project makes deliberately and benefits from, since the SQL is the logic.

### Aggregation in SQL, formatting in Python

Counting, summing, and ranking happen in the database; percentage computation
and dict shaping happen in Python. Mostly principled — the database is better
at set operations, Python is clearer for a zero-guard. But it's applied
inconsistently: `recommended_order_quantity` is SQL, `on_time_delivery_rate`
is Python. Call that an inconsistency, not a doctrine.

### Returning dicts, not typed models

Keeps the layer free of framework dependencies and makes it usable from four
different callers unchanged. The price is a triplicated, unenforced contract
(§7). For a codebase this size the simplicity wins; past ~20 endpoints,
generating types from OpenAPI would pay for itself.

### No caching

Every request re-queries. Correct for a risk dashboard — stale stockout data
is actively harmful, and the data changes as POs arrive. The dashboard also
has no auto-refresh, so a page load is one burst of six queries, not a
sustained load.

---

## 10. Exercises

1. **Add a metric end to end.** Implement
   `fetch_inventory_value_by_category()` returning
   `[{category, item_count, total_units}]` grouped by `category`. Add a test
   asserting exact seed values. *Don't* wire it to HTTP or MCP yet — chapter
   15 does that. Verify with
   `python -c "from app.services.procurement_metrics_service import *; print(fetch_inventory_value_by_category())"`.

2. **Challenge the ranking.** Change `fetch_top_delayed_suppliers`' `ORDER BY`
   to `max_days_delayed DESC, delayed_po_count DESC`. Which test fails, and
   how does the ranking change? Write two sentences arguing which ordering a
   procurement manager actually wants. **Revert.**

3. **Find the third population.** Add a PO to `seed.sql` that is open but
   *not* yet due (`expected_delivery_date = CURRENT_DATE + 10`,
   `actual_delivery_date = NULL`). Re-seed, then check
   `fetch_supplier_performance` for that supplier: `total_purchase_orders`
   increases but `delayed` and `delivered` don't. Explain why.

4. **Fix the on-time denominator question.** Change
   `on_time_delivery_rate` to return `None` when there are no delivered POs.
   What breaks? (Hint: the Pydantic `response_model` in
   `routers/metrics.py`, and the chart in `procurement-analytics.tsx`.)
   Decide whether the honesty is worth the churn. **Revert.**

5. **Spot the duplication.** `fetch_low_stock_items` and
   `fetch_reorder_recommendations` share a predicate. Write the version where
   one calls the other, then argue whether it's actually better given both
   are MCP tools the LLM chooses between.

---

## 11. Interview questions

**Q: Why is there a service layer at all? Why not query from the routers?**

A: Because there are five different callers — the REST router, the MCP server,
two report builders, two cron scripts, and the Slack handler. If the SQL lived
in the router, the agent would need its own copy, and the day someone changed
the low-stock rule in one place the dashboard and the agent would start
reporting different numbers. That class of bug is very hard to debug and
destroys trust in the tool. One implementation, many callers, is the whole
point. It also makes the business logic testable without a web server.

**Q: Walk me through `fetch_supplier_performance`.**

A: It's a supplier scorecard. `LEFT JOIN` from suppliers so a supplier with
zero POs still appears — a vendor you've stopped using is worth seeing. Then
three conditional sums over the same rows: delayed means no actual delivery
date and expected date in the past; delivered means an actual date exists;
on-time means delivered and actual ≤ expected. Those don't sum to the total,
because POs that are open but not yet due fall in none of them. The on-time
rate is computed in Python over *delivered* POs only, so it measures outcomes
that have actually happened, with an `or 1` guard so a supplier with zero
deliveries returns 0.0 rather than dividing by zero — Falcon Logistics in the
seed data is that case, and there's a test for it.

**Q: Your delayed-PO definition excludes orders that arrived late. Is that right?**

A: For its purpose, yes. "Delayed" drives an action list — chase this supplier
— and you can't chase a delivery that already arrived. Historical lateness is
captured separately in the scorecard's on-time rate. The risk is that the two
numbers measure different populations, which looks inconsistent until you know
why, so it's worth documenting. If I wanted a single "lateness" metric I'd add
a derived `days_late` on delivered POs and report both current exposure and
historical reliability explicitly.

**Q: How do you stop the LLM from reordering a ranked result?**

A: Three reinforcing places. The SQL does the ranking, so there's a canonical
order. The MCP tool's docstring states that the result is pre-sorted and says
"do not reorder" — and tool docstrings are prompt, so the model reads it. And
the agent instructions in `app/agent.py` carry a specific rule for that tool,
including not inventing columns the tool didn't return. It's mitigation rather
than a hard guarantee, which is one more reason the missing eval harness
matters: tool-output fidelity is exactly what it would measure.

**Q: What's the weakest thing in this layer?**

A: The contract duplication. The dict shape exists three times — the service
mapping, the Pydantic response model, and the TypeScript interface — and
nothing links them, so a field rename is a three-file change with no
compile-time check across the boundary. I'd generate the TS types from the
OpenAPI schema. After that, the unvalidated `limit` on the procurement side,
and `email_service` being named as though it sends email when it only writes a
draft file.

---

## 12. Checklist

- [ ] I can name all 11 fetchers and the question each answers
- [ ] I can write the connect/try/finally/map pattern from memory
- [ ] I can explain why reorder quantity is computed in SQL
- [ ] I can explain the composite `ORDER BY` in `fetch_top_delayed_suppliers` and defend it
- [ ] I can explain the three PO populations and why they don't sum to the total
- [ ] I know why the on-time denominator is delivered POs, and the `or 1` guard
- [ ] I can explain why `validate_limit` caps at 20 and why that matters for the agent
- [ ] I can name the five callers of this layer
- [ ] I can name three real flaws here (contract duplication, unvalidated limit, `email_service` naming / unused `slack_service`)

**Next:** [Chapter 4 — Report Generation](04-report-generation.md)
