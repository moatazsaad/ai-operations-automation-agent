# Chapter 6 — HTTP API Surface & Contracts

**Study time:** ~3 hours
**Prerequisites:** Chapters 3–5

---

## 1. Purpose

This chapter is the **reference** for every endpoint: its auth tier, rate
limit, request and response shape, and failure modes. Chapter 5 explained the
machinery; this is the contract that machinery exposes.

It also covers the thing that reference docs usually skip: **where the
contract is duplicated and what happens when the copies drift.**

---

## 2. The complete endpoint table

| Method | Path | Auth tier | Rate limit | Defined in |
|---|---|---|---|---|
| GET | `/` | none | none | `main.py` |
| POST | `/auth/login` | none | 10/min, 100/day | `routers/auth.py` |
| POST | `/auth/logout` | none | none | `routers/auth.py` |
| GET | `/auth/session` | none (reports status) | none | `routers/auth.py` |
| GET | `/api/metrics/low-stock-items` | authenticated | 120/min | `routers/metrics.py` |
| GET | `/api/metrics/delayed-purchase-orders` | authenticated | 120/min | `routers/metrics.py` |
| GET | `/api/metrics/supplier-performance` | authenticated | 120/min | `routers/metrics.py` |
| GET | `/api/metrics/spend-by-supplier` | authenticated | 120/min | `routers/metrics.py` |
| GET | `/api/metrics/reorder-recommendations` | authenticated | 120/min | `routers/metrics.py` |
| GET | `/api/metrics/top-delayed-suppliers` | authenticated | 120/min | `routers/metrics.py` |
| GET | `/api/metrics/risk-register` *(Phase 2)* | authenticated | 120/min | `routers/metrics.py` |
| GET | `/api/metrics/data-quality` | authenticated | 120/min | `routers/metrics.py` |
| POST | `/api/risk-review/runs` *(Phase 2)* | **operator** | 3/min, 40/day | `routers/risk_review.py` |
| GET | `/api/risk-review/runs` | authenticated | 120/min | `routers/risk_review.py` |
| GET | `/api/risk-review/runs/{run_id}` | authenticated | 120/min | `routers/risk_review.py` |
| GET | `/api/risk-review/actions` | authenticated | 120/min | `routers/risk_review.py` |
| POST | `/api/risk-review/actions/{id}/approve` | **operator** | 30/min | `routers/risk_review.py` |
| POST | `/api/risk-review/actions/{id}/reject` | **operator** | 30/min | `routers/risk_review.py` |
| GET | `/api/risk-review/audit` | authenticated | 120/min | `routers/risk_review.py` |
| GET | `/reports/{filename}` | authenticated | 60/min | `routers/reports.py` |
| POST | `/run-agent` | authenticated | 10/min, 300/day | `main.py` |
| POST | `/generate-operations-report` | **operator** | 6/min, 100/day | `main.py` |
| POST | `/generate-report` | **operator** | **none** | `main.py` |
| POST | `/slack/events` | **HMAC signature** | none (deliberate) | `main.py` |
| GET | `/docs`, `/openapi.json` | none | none | FastAPI built-in |

"Authenticated" = a valid session cookie of **either** role, or a valid
`X-API-Key`. "Operator" = operator-role cookie or service key; the `demo` role
gets `403`.

> **Note:** `/docs` and `/openapi.json` are publicly reachable. They expose
> the API's shape — paths, schemas, field names — but no data, since every
> data endpoint requires auth. Whether to expose the schema publicly is a
> judgement call; see appendix B.

---

## 3. Status-code semantics

Used precisely and consistently. Be able to say which function produces each.

| Code | Meaning here | Raised by |
|---|---|---|
| 200 | Success | handlers |
| 400 | Malformed report filename | `routers/reports.py` regex check |
| 401 | Not authenticated — no/invalid cookie or key | `require_authenticated` |
| 403 | Authenticated but not permitted (demo → write) | `require_operator` |
| 403 | Invalid Slack signature | `slack_events` |
| 404 | Report file not found; unknown risk review run or action | `routers/reports.py`, `routers/risk_review.py` |
| 409 | Action already decided — the repeat of an approve/reject | `routers/risk_review.py` (`ActionConflict`) |
| 422 | Request body fails Pydantic validation | FastAPI automatic |
| 429 | Rate limit exceeded (carries `Retry-After`) | `rate_limit_exceeded_handler` |
| 500 | Unhandled exception (e.g. DB down) | FastAPI default |
| 503 | `JWT_SECRET` unset — auth not configured | `routers/auth.py` login |
| 503 | Risk review started with no MCP connection (lifespan didn't run) | `routers/risk_review.py` `get_reasoner` |

The 401/403 split is the one interviewers probe. 401 means "I don't know who
you are"; 403 means "I know, and no."

The `503` is a nice detail: if the server is misconfigured, login returns
"authentication is not configured" rather than implying bad credentials.

---

## 4. Endpoint reference

### `GET /` — health check

```json
{ "message": "AI Operations Agent API is running with MCP" }
```

Public, so an uptime monitor needs no credentials. Shallow: proves the process
accepts connections, not that PostgreSQL or the MCP subprocesses are alive.

---

### `POST /auth/login`

```json
// request
{ "username": "operator", "password": "..." }

// 200 response
{ "authenticated": true, "username": "operator", "role": "operator" }
```

Sets `Set-Cookie: aiops_session=<jwt>; HttpOnly; Secure; SameSite=Strict; Path=/; Max-Age=28800`.

**The token is never in the response body** — a test asserts this
(`test_login_response_body_never_contains_the_token`), because putting it
there would hand JavaScript a credential and defeat `HttpOnly`.

Validation via Pydantic `Field(min_length=1, max_length=150/256)` → a missing
field is `422` before any hashing happens. Failures: `401` with an identical
`detail` for unknown user and wrong password; `429` after 10/min; `503` if
`JWT_SECRET` is unset.

### `POST /auth/logout`

Returns `{"authenticated": false, "username": null, "role": null}` and deletes
the cookie. The delete uses the **same flags** it was set with — otherwise the
browser treats it as a different cookie and keeps the original.

Unauthenticated callers get `200`; logging out when not logged in is a no-op,
not an error.

### `GET /auth/session`

```json
{ "authenticated": false, "username": null, "role": null }
```

**Returns `200` either way.** "Not logged in" is a normal answer to "who am
I", not an error — so first page load doesn't log a console error or trip
TanStack Query's error state. This is what `AuthGate` polls to decide between
the dashboard and the login screen.

---

### `GET /api/metrics/*`

Six endpoints, all `200` → JSON array, validated against the Pydantic models
in `routers/metrics.py`. Only `top-delayed-suppliers` takes a parameter:

```
GET /api/metrics/top-delayed-suppliers?limit=5     # default 5
```

**Unvalidated.** `limit` is a bare `int` with no bounds:

```python
def get_top_delayed_suppliers(request: Request, limit: int = 5):
    return fetch_top_delayed_suppliers(limit=limit)
```

`?limit=1000000` is accepted and reaches SQL as a parameter. Not injectable,
but unbounded — contrast with `metrics_service.validate_limit`, which caps the
sales equivalents at 20. The fix is one line:
`limit: int = Query(5, ge=1, le=20)`, which yields `422` instead. Exercise 3.

Example response (`supplier-performance`):

```json
[
  {
    "supplier_name": "Acme Robotics",
    "total_purchase_orders": 4,
    "delayed_purchase_orders": 2,
    "delivered_purchase_orders": 2,
    "on_time_deliveries": 1,
    "total_spend": 7000.0,
    "on_time_delivery_rate": 50.0
  }
]
```

---

### `GET /reports/{filename}`

Returns the file with `application/pdf` or `text/markdown`. Requires
authentication — **including the `demo` role**, deliberately, so the demo
account can view a previously generated report without being able to create
one.

Failures: `400` (filename fails `^[\w\-]+\.(pdf|md)$`), `404` (missing, or
resolves outside `REPORTS_DIR`), `401`, `429`.

---

### `POST /run-agent`

```json
// request
{ "prompt": "Which suppliers have the worst delays?" }

// response
{ "response": "Acme Robotics has 2 delayed purchase orders..." }
```

Any authenticated role. **The caller's role selects the agent's tool scope:**

```python
agent = get_agent(read_only=not principal.is_operator)
```

A `demo` caller gets the tool-filtered MCP connection, so the model cannot
invoke report generation or email drafting. The endpoint itself still returns
`200` — the agent simply explains it can't do that (chapter 7's
`READ_ONLY_NOTICE`).

**Latency: seconds, not milliseconds.** One or more LLM round trips plus MCP
calls. Nginx therefore sets `proxy_read_timeout 120s`. There is no streaming —
the client waits for the complete answer.

Failure modes: `401`, `429`, and `500` if the LLM provider errors, the MCP
subprocess is dead, or a tool raises. There is **no retry and no graceful
degradation** — a provider hiccup surfaces as a 500. The frontend renders
`error.message`. This is the weakest failure story in the API; appendix B.

---

### `POST /generate-operations-report`

No request body.

```json
{
  "message": "Weekly operations report generated successfully",
  "markdown_path": "reports/weekly_operations_report_2026-11-28_19-04-12.md",
  "pdf_path": "reports/weekly_operations_report_2026-11-28_19-04-12.pdf"
}
```

Operator-only. The returned paths are **server-side relative paths**; the
frontend takes the basename and calls `GET /reports/{filename}`.

### `POST /generate-report`

Same shape, sales report. **Not called by the frontend** — effectively a
server-to-server endpoint, which is why it retained the operator guard when
the browser-facing endpoints moved to cookies. It has no rate limit, which is
an inconsistency rather than a decision.

---

### `POST /slack/events`

Slack's Events API webhook. Authenticated by signature, not session. Three
payload types are handled:

1. `url_verification` → echoes `{"challenge": ...}` during app setup
2. `event_callback` with `app_mention` → the command handler
3. anything else → `{"ok": true}`

Always returns `200 {"ok": true}` on success, even for ignored events —
required, because Slack retries non-2xx.

> **Ordering finding:** the `url_verification` branch is handled **before**
> signature verification, so that one payload type is processed unsigned. It
> only echoes a caller-supplied value, so the impact is limited to being an
> unauthenticated echo endpoint — but verifying first would be stricter.
> Chapter 10 and appendix B.

Full flow, including the approval gate, in [chapter 10](10-slack-and-hitl.md).

### `GET /api/metrics/risk-register` *(Phase 2)*

The deterministic risk register — no model call, so it's as cheap as the
other metrics and open to both roles. `200` → JSON array of `Risk`
(`routers/risk_models.py`), **already in priority order**; the frontend must
not re-sort it. Chapter 17 §4.1 explains the rules and the order. Each
risk carries `data_quality_issues`: the missing source values behind it,
as plain sentences. The list is empty on seed data.

### `GET /api/metrics/data-quality`

`200` → JSON array of `{"issue", "reference", "impact"}`. `issue` is one of
`missing_safety_stock`, `missing_expected_delivery_date` or
`missing_supplier`. These are the NULLs the original database allows and
schema.sql forbids (appendix B 4.13), so on a schema.sql database the
array is always `[]`. Backed by
`procurement_metrics_service.fetch_data_quality_issues()` (ch 3 §4.7).

**Nullable fields in the metric models.** `LowStockItem.category`,
`ReorderRecommendation.category`, `safety_stock` and
`recommended_order_quantity` are typed `| None`. Before this, a single NULL
made Pydantic's response validation fail, and the whole list returned 500.
`ReorderRecommendation` also gained `data_quality_issues`, and
`SupplierPerformance` gained `deliveries_without_due_date` (ch 3 §4.5).

### `/api/risk-review/*` *(Phase 2)*

Mounted with the blanket `require_authenticated` dependency, like the metrics
router. Reads are open to both roles; anything that spends model calls or
changes state adds `require_operator`.

```
POST /api/risk-review/runs                      operator  → RunDetail (run + findings + actions)
GET  /api/risk-review/runs?limit=20             any       → [RunSummary]   (no findings payload)
GET  /api/risk-review/runs/{run_id}             any       → RunDetail       | 404
GET  /api/risk-review/actions?status=&limit=    any       → [Action]        | 422 on unknown status
POST /api/risk-review/actions/{id}/approve      operator  → Action (executed | failed) | 404 | 409
POST /api/risk-review/actions/{id}/reject       operator  → Action (rejected)          | 404 | 409
GET  /api/risk-review/audit?run_id=&action_id=  any       → [AuditEvent]   (oldest first)
```

Approve and reject take an optional body `{"note": "..."}` (≤ 500 chars).

Three details worth knowing:

- **`POST /runs` is `async def`** — it awaits the model. Every other route is
  plain `def` (threadpool), following the metrics convention.
- **Dependency order is deliberate.** `start_review` declares
  `principal = Depends(require_operator)` *before*
  `reasoner = Depends(get_reasoner)`. FastAPI resolves them in that order, so
  a demo caller gets `403` and never reaches the `503` that `get_reasoner`
  raises when no MCP connection exists. A test pins it.
- **An approval that fails during execution is still `200`.** The approval
  succeeded; the action's `status` is `failed` with `error_message` saying
  why (often `Stale: …`). A `409` means *nothing happened* — the action had
  already been decided.

The model is injected through `get_reasoner`, a dependency, so tests swap in
a stub with `app.dependency_overrides[get_reasoner]`.

---

## 5. Where the contract is duplicated

This is the most important idea in the chapter. Each metrics shape exists in
**three** places:

```
app/services/procurement_metrics_service.py   dict keys built from row[i]
                  │
                  ▼
app/routers/metrics.py                        Pydantic response_model
                  │
                  ▼
frontend/src/lib/types.ts                     TypeScript interface
```

Nothing links them. The `types.ts` header says so:

```ts
// These types mirror the Pydantic response models in
// app/routers/metrics.py exactly, field for field.
```

"Mirror by hand" is the operative phrase. What each layer catches:

| Change | Caught by | When | How it looks |
|---|---|---|---|
| Service renames a key | Pydantic `response_model` | runtime | `500` on that endpoint |
| Pydantic model renames a field | nothing automatic | — | Frontend silently gets `undefined` |
| `types.ts` drifts from Pydantic | `tsc` only if *used* wrongly | build | Type error, or silent `undefined` |

The middle row is the dangerous one: rename a field in the Pydantic model and
TypeScript still compiles, because `types.ts` still declares the old name — it
just receives `undefined` at runtime and renders blank cells or `NaN`.

**The fix** is to generate `types.ts` from `/openapi.json`
(`openapi-typescript`), making Pydantic the single source and turning drift
into a build failure. Worth doing at ~20 endpoints; arguably worth doing now.
Chapter 15 walks through it.

---

## 6. Error-response shapes

FastAPI's default:

```json
{ "detail": "Authentication required" }
```

The rate-limit handler matches it deliberately:

```python
return JSONResponse(
    status_code=429,
    content={"detail": "Rate limit exceeded. Please wait and try again."},
    headers={"Retry-After": str(retry_after)},
)
```

so clients can read `detail` uniformly. The frontend relies on this for `403`:

```ts
const detail = await res.json()
  .then((body) => (typeof body?.detail === "string" ? body.detail : undefined))
  .catch(() => undefined);
throw new ForbiddenError(detail);
```

It prefers the server's wording — so the demo user sees "This action is not
available to the read-only demo account" rather than a generic message. Note
the `.catch(() => undefined)`: a `403` without a JSON body still produces a
usable error.

`422` differs — FastAPI returns a structured list of validation errors, which
the frontend does not special-case.

---

## 7. Engineering decisions & trade-offs

**`/auth/session` returns 200 for "not logged in".** Treating anonymity as an
error state would make the first page load noisy and push TanStack Query into
an error path for a normal condition. Cost: a client must read the boolean
rather than the status code.

**Server-side paths in the generation response.** Returning
`"reports/weekly_..._.md"` leaks internal structure, mildly. An opaque report
id would be tighter but needs an id→path mapping. Low stakes; worth naming.

**Rate limits differ by cost, not uniformly.** 120/min for reads, 10/min for
the agent, 6/min for reports, 10/min for login. Each reflects what the
endpoint actually costs — an LLM call or a PDF render versus a cached-plan
`SELECT`. Reasonable; the gap is `/generate-report` having none at all.

**No API versioning.** No `/v1/` prefix. Fine for a single-client app where
both sides deploy together; it becomes a problem the moment a third party
integrates. Adding `/v1` later means either breaking clients or serving both.

**No pagination.** Every list endpoint returns everything. Correct at seed
scale; chapter 2 covers the consequence.

---

## 8. Security notes

- **Protection is opt-out**: the blanket router dependency means a new metrics
  endpoint is authenticated by default (chapter 5).
- **`X-API-Key` is accepted on every authenticated endpoint**, not only the
  server-to-server ones, because `optional_principal` checks it first. So a
  service key can read metrics and run the agent. That's intended — it's
  operator-equivalent — but it means the key is a high-value secret.
- **Timing-safe comparisons** for both the API key and passwords
  (`hmac.compare_digest`).
- **Identical login errors** for unknown user and wrong password, asserted by
  `test_login_error_does_not_reveal_whether_the_user_exists`.
- **`/docs` is public** — schema disclosure, no data.

---

## 9. Testing

`tests/test_auth.py` parametrises over all eight metrics paths, and the
risk-review reads, to assert the 401 wall (abridged below):

```python
PROTECTED_READ_PATHS = [
    "/api/metrics/low-stock-items",
    ...
]

@pytest.mark.parametrize("path", PROTECTED_READ_PATHS)
def test_metrics_require_authentication(client, path):
    assert client.get(path).status_code == 401
```

This is the pattern to copy when adding an endpoint: add the path to the list
and it's automatically covered for all three tiers (unauthenticated, operator,
demo).

Covered: every auth tier on every protected path, both role outcomes on
generation, logout invalidation, rate limits and `Retry-After`, the reports
regex and traversal.

Not covered: `/run-agent`'s body (needs the lifespan and an LLM),
`/slack/events` end to end (only the signature helper is tested), and `422`
validation shapes.

---

## 10. Exercises

1. **Map the surface yourself.** With the server running, open
   `http://127.0.0.1:8000/docs` and compare it against §2's table. Which
   endpoints does `/docs` *not* mark as requiring auth, and why might the
   generated docs be misleading? (Hint: blanket router dependencies and the
   cookie scheme aren't declared as OpenAPI security schemes.)

2. **Walk the tiers with curl.** For `/generate-operations-report`, produce
   all four outcomes: `401` (no credential), `403` (demo cookie), `200`
   (operator cookie), `200` (service key). Keep the cookie jars separate.

3. **Fix the unbounded limit.** Change the route to
   `limit: int = Query(5, ge=1, le=20)`, confirm `?limit=0` and `?limit=50`
   now return `422`, and add a test. Then argue: is `422` from the router
   better than `ValueError` from the service, and why?

4. **Cause real contract drift.** Rename `supplier_name` → `supplier` in the
   `SupplierSpend` Pydantic model only. Restart, reload the dashboard. Does
   `tsc` complain? Does the chart break? Now rename it in the *service* dict
   instead and observe the different failure. Explain both. **Revert.**

5. **Inspect the 429.** Hammer `/auth/login` with wrong credentials until
   throttled, then read the full response headers. Confirm `Retry-After` and
   that the body matches FastAPI's `{"detail": ...}` shape.

6. **Generate the types.** Run
   `npx openapi-typescript http://127.0.0.1:8000/openapi.json -o /tmp/api.d.ts`
   and diff the generated interfaces against `frontend/src/lib/types.ts`.
   Any differences are latent drift.

---

## 11. Interview questions

**Q: Walk me through your API surface and its authorization model.**

A: Twenty-four endpoints in four tiers. Public: the health check and the
three auth endpoints. Authenticated-any-role: the eight metrics reads, the
four risk-review reads, report file serving, and the agent. Operator-only:
the two report-generation endpoints and the three risk-review endpoints that
spend model calls or change state (start a review, approve, reject). And the
Slack webhook, which
authenticates by HMAC signature rather than a session because Slack can't hold
a cookie. Authorization is enforced by FastAPI dependencies, and the metrics
and reports routers get a blanket dependency at mount time so new endpoints
are protected by default rather than by remembering to.

**Q: Why does `/auth/session` return 200 when nobody is logged in?**

A: Because "not logged in" is a valid answer to "who am I", not a failure.
Returning 401 would make the first page load produce a console error and push
the client's data-fetching layer into an error state for an entirely normal
condition — so the login screen would be rendered from an error path. The
client reads the `authenticated` boolean instead. The protected endpoints are
where 401 is semantically right.

**Q: You have the same data shape in three places. Isn't that a problem?**

A: Yes, and it's the weakest part of the API layer. The service dict, the
Pydantic response model, and the TypeScript interface all declare the same
fields with nothing linking them. The dangerous case is renaming a field in
the Pydantic model: TypeScript still compiles because its interface still
declares the old name, so the frontend silently receives `undefined` and
renders blanks. Pydantic catches a service-layer drift as a 500, which is at
least loud. The fix is generating the TS types from the OpenAPI schema so
Pydantic is the single source and drift becomes a build failure.

**Q: How does a single endpoint behave differently for two roles?**

A: `/run-agent` is the interesting one. Both roles get a 200, but the
`Principal` resolved by the auth dependency selects which MCP connection the
agent is built against — the full tool list for an operator, the
write-filtered one for demo. So the demo user's model is never shown the
report-generation tools and physically cannot call them; it explains the
limitation instead. Authorization there isn't a yes/no on the endpoint, it's a
narrowing of capability inside it.

**Q: What's missing from this API?**

A: Pagination, since every list endpoint returns the whole result set.
Versioning, which is fine while one client ships with the server but blocks
third-party integration. A bounded `limit` on `top-delayed-suppliers`. A real
health check that verifies the database and the MCP subprocesses rather than
just that the process is up. And retry or graceful degradation on `/run-agent`
— right now an LLM provider hiccup surfaces as a raw 500.

---

## 12. Checklist

- [ ] I can state the auth tier and rate limit of every endpoint
- [ ] I can explain 401 vs 403 and name the function that raises each
- [ ] I know why the login token never appears in the response body
- [ ] I know why `/auth/session` returns 200 for anonymous callers
- [ ] I can name the three places each data shape is declared
- [ ] I can predict what breaks when the Pydantic model drifts from `types.ts`
- [ ] I know `limit` on `top-delayed-suppliers` is unbounded and the one-line fix
- [ ] I know why `/slack/events` is unthrottled and `url_verification` is unsigned
- [ ] I can list what the tests do and don't cover here

**Next:** [Chapter 7 — AI Agent Architecture](07-ai-agent-architecture.md)
