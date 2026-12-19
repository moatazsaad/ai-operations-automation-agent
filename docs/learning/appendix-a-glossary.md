# Appendix A — Glossary

> **Checked evidence** means a relevant lookup returned usable data and the checker found no conflict. **Limited evidence** indicates insufficient support. **Conflicting evidence** indicates a detected discrepancy. See the [December evaluation](../../evals/reports/stage-6.md).

Terms as they are used **in this project**, with the file where each shows up.

---

## Domain terms

**Delayed purchase order** — a PO with `actual_delivery_date IS NULL` **and**
`expected_delivery_date < CURRENT_DATE`. Derived from dates, never read from a
stored flag. A PO delivered *late* is **not** "delayed" — it's delivered.
`procurement_metrics_service.fetch_delayed_purchase_orders`

**Data-quality issue** — a source value the rules need that is missing:
no safety stock, no expected delivery date, or no supplier. schema.sql
forbids all three; the original database allows them. The code reports
each one and never guesses a value: per risk and per reorder row in
`data_quality_issues`, and all together at `/api/metrics/data-quality`.
`procurement_metrics_service.fetch_data_quality_issues`

**Low stock** — `current_stock <= reorder_point`. Note `<=`: an item exactly at
its reorder point counts.
`procurement_metrics_service.fetch_low_stock_items`

**Stockout** — `current_stock = 0`. A subset of low stock that the risk
register treats separately: a stockout is already stopping work, so it is
rated at least high and ranks first within its severity tier. Carried as
`inventory_status = "stockout"` (vs `"low_stock"`). `risk_service.inventory_status`

**Risk register** — the prioritized list of procurement risks produced by
deterministic rules, with no model involved. `risk_service.build_risk_register`

**Qualified supplier** — for a given item, a supplier that has delivered that
item before, has no currently delayed PO for it, and meets the on-time
threshold (70%). The only suppliers the code will accept as an alternative
source. `risk_service.qualified_suppliers`

**Sole source** — an item with a delayed inbound PO and no qualified
supplier. Makes a delayed-inbound risk critical.

**Value at risk (exposure proxy)** — the figure the register ranks by within a
severity tier: delayed PO value, or spend × late-delivery rate. **Not** a
P&L figure — the schema has no unit cost. Each risk states its basis in
`value_at_risk_basis`.

**Reorder point** — the stock level that triggers replenishment.
`inventory.reorder_point`

**Safety stock** — buffer held above the reorder point against demand
variability. `inventory.safety_stock`

**Recommended order quantity** — `reorder_point + safety_stock - current_stock`.
Computed in SQL so every surface reads the same column.

**On-time delivery rate** — `on_time_deliveries / delivered_purchase_orders × 100`.
Denominator is **delivered** POs only, so still-outstanding orders are
excluded. Guarded by `or 1` against division by zero.

**Delay severity** — the three-dimensional view of "worst": `delayed_po_count`
(breadth), `average_days_delayed` (typical), `max_days_delayed` (worst case).
Ranked breadth-first by a composite `ORDER BY`.

**Procurement spend** — `SUM(purchase_orders.total_amount)` per supplier.
Includes all POs regardless of delivery status, so it's *committed* spend.

**Supplier scorecard** — the `fetch_supplier_performance` output. Uses
`LEFT JOIN` so suppliers with zero POs still appear.

---

## AI and agent terms

**Agent** — here: a model + instructions + a tool set, driven by a runner
loop. Not autonomy. `app/agent.py`

**Tool calling** — the model emits a structured request naming a tool and
arguments; **your code** executes it and returns the result. The model never
executes anything.

**Tool** — a function the model may request. Thirteen exist, each a one-line
delegation to a service function. `app/mcp_server.py`

**Runner** — `Runner.run(agent, prompt)` from the `openai-agents` SDK. Owns
the loop: list tools → prompt model → execute requested tool → re-prompt →
until prose.

**Instructions / system prompt** — the text defining role, tool routing, and
guardrails. The **weakest** of the three constraint layers. `app/agent.py`

**Hallucination** — asserting something unsupported by data. Mitigated here
primarily by architecture (no DB access) rather than by prompting.

**Prompt injection** — user text attempting to override instructions.
Defended structurally: the model can't reach a tool outside its list.

**Second-order prompt injection** — injected content arriving via *tool
results* (e.g. a database value), not the user's message. Unsanitised here;
impact bounded by the same tool-list limit.

**LiteLLM** — provider abstraction normalising ~100 LLM APIs behind one
interface. Makes the model a one-line change. `LitellmModel` in `app/agent.py`

**Eval harness** — a fixed question → expected-tool set, scored as a pass
rate. **Does not exist in this project** — the largest known gap.

---

## MCP terms

**MCP (Model Context Protocol)** — open protocol for advertising and invoking
tools over JSON-RPC.

**MCP server** — advertises and executes tools. Here `app/mcp_server.py`,
running as a subprocess.

**MCP client** — discovers and invokes. Here `MCPServerStdio` inside the
FastAPI process. **Named for the server it connects to** — it is a client.

**stdio transport** — JSON-RPC over the subprocess's stdin/stdout. Implies: the
server must never `print()`, since stdout *is* the protocol channel.

**`tools/list`** — the discovery call. **Its response is the agent's permission
set.**

**`tools/call`** — the invocation call.

**`FastMCP`** — ergonomic server layer in the `mcp` package; derives JSON
schemas from type hints and tool descriptions from docstrings.

**Tool filter** — client-side filtering of `tools/list`. Here
`create_static_tool_filter(blocked_tool_names=...)` builds the read-only scope.
Defends against the *model*, not against buggy application code.

**`cache_tools_list`** — cache the tool list for the process lifetime. Safe
because the tool set only changes on deploy.

---

## Backend / web terms

**ASGI** — async Python server interface. FastAPI is an ASGI app; uvicorn is
the server.

**Lifespan** — startup/shutdown context manager. Here it spawns the two MCP
subprocesses and stores them on `app.state`. `app/main.py`

**Dependency injection** — FastAPI resolving handler parameters. The
authorization mechanism in this project.
`dependencies=[Depends(require_operator)]` runs a check and discards the value.

**`app.state`** — per-application storage for lifespan-created objects.

**Threadpool route** — a route declared `def` (not `async def`), which FastAPI
runs off the event loop. Required here because psycopg2 blocks.

**Response model** — the Pydantic class validating outgoing JSON. Also
generates `/docs` and is what `types.ts` mirrors by hand.

**Blanket router dependency** — an auth dependency applied at
`include_router` time, so every route in that router is protected by default.

---

## Security terms

**Principal** — the authenticated caller: `subject` + `role`. A frozen
dataclass, so a handler can't mutate its own authorization. `app/security.py`

**Authentication** — "who are you". `require_authenticated` → 401.

**Authorization** — "may you". `require_operator` → 403.

**Service credential** — `APP_API_KEY`, sent as `X-API-Key`, operator-level,
for cron and scripts. A true server-side-only secret.

**Session cookie** — `aiops_session`, carrying an HS256 JWT.
`HttpOnly; Secure; SameSite=Strict; Path=/; Max-Age=28800`.

**`HttpOnly`** — unreadable by `document.cookie`. Defends against XSS
exfiltration.

**`Secure`** — HTTPS only. Controlled by `COOKIE_SECURE`; must be `false` for
local HTTP dev.

**`SameSite=Strict`** — never sent on cross-site requests. This project's CSRF
defence; the reason no CSRF token is needed.

**JWT** — `header.payload.signature`. **Signed, not encrypted** — claims are
readable by anyone holding the token.

**HS256** — symmetric HMAC-SHA256 signing. Appropriate since one service both
issues and verifies.

**`algorithms=[...]`** — the explicit allowlist in `jwt.decode`. Prevents
`alg: none` forgery and algorithm-confusion attacks. The single most important
line in JWT verification.

**PBKDF2** — deliberately slow key derivation. Here HMAC-SHA256, 390,000
iterations, 16-byte per-password salt, stored as
`pbkdf2_sha256$<iters>$<salt>$<hash>`.

**Work factor** — the iteration count. Stored inside the hash so it can be
raised later without invalidating existing hashes.

**Constant-time comparison** — `hmac.compare_digest`. Prevents byte-by-byte
timing leaks.

**Timing oracle** — inferring secrets from response times. Why
`authenticate_credentials` does not short-circuit on a username mismatch.

**HMAC signature (webhook)** — Slack's scheme over
`v0:{timestamp}:{raw_body}`, with a 5-minute window.
`verify_slack_signature` in `app/main.py`

**Replay attack** — resending a captured valid request. Bounded by the
timestamp window and `event_id` dedupe.

**Rate limiting** — per-IP request budgets via slowapi. Keyed on
`request.client.host`, which **requires** uvicorn's `--proxy-headers` behind
Nginx.

**Defence in depth** — the demo restriction enforced at *two* layers (HTTP
`require_operator` and the MCP tool filter) because each covers a different
failure mode.

---

## Workflow terms

**Risk review** — the Phase 2 multi-step workflow: detect → prioritize →
analyze → propose → human approval → execute → audit. Chapter 17.

**Append-only audit trail** — `agent_audit_events`; a trigger rejects
`UPDATE` and `DELETE`. Protects against application bugs, not a database
administrator (`TRUNCATE`/`DROP` still work). `audit_service.record_event`

**Reasoner** — anything with `analyze(risk) -> RiskAnalysis` and an
`llm_calls` counter. `LlmReasoner` uses the model; tests use a stub. The seam
that makes the risk review testable without a network.
`app/workflows/reasoners.py`

**Reasoning status** — on a risk review run: `complete` (every selected risk
analysed), `partial`, or `unavailable` (none). Independent of run `status`: a
run with reasoning unavailable still completes with its deterministic register.

**Action catalog** — the closed set of five action types a reasoner may
propose (`ACTION_CATALOG` in `action_service.py`). Each has a strict params
model, the risk types it applies to, a validator and an executor.

**Claim (conditional UPDATE)** — `UPDATE … WHERE id = %s AND status =
'proposed'`. Postgres row locking means exactly one concurrent caller matches;
the basis of exactly-once action execution. `action_service._decide`

**Stale action** — an approved action whose risk is no longer present, or whose
entities no longer validate, when it is about to execute. It fails with a
`Stale:` error instead of running.

**Partial unique index** — a unique index with a `WHERE` clause. Used to allow
at most one *open* action per `(action_type, dedupe_key)` while letting closed
ones accumulate. `uq_agent_actions_open` in `schema.sql`

**Dedupe key** — what makes two open actions "the same": the action's target
(`supplier_name=…`, `item_name=…`, or `risk=…` for notifications), built from
validated params by `action_service.validate_proposal` using the catalog
entry's `dedupe_on`. `agent_actions.dedupe_key`

**Provider routing** — the Hugging Face inference router serving a model
through one of several inference companies. A `:provider` suffix on the model
id pins one; without it the router chooses per request. `app/agent.py`
`DEFAULT_LLM_MODEL`

**Retry policy** — when the Agents SDK re-sends a failed model request:
`MODEL_RETRY` in `app/agent.py` retries twice with backoff on 429, 5xx and
network errors. Safe because tool calls run only after a response arrives.

**Human-in-the-loop (HITL)** — a human gate before an irreversible action.
Here: generate the report eagerly, publish only after `approve`.

**Prepare / gate / commit** — the HITL shape. Prepare is reversible; commit
isn't; the gate sits between them.

**Pending report** — generated-but-unpublished report state, held in
`pending_reports` keyed by Slack channel. In memory, so lost on restart.

**Requester-only approval** — only the user who requested may approve. A
confirmation step with accountability, **not** separation of duties.

**Separation of duties** — a *different* authorised person approves. Not
implemented here.

**Idempotency** — processing a duplicate delivery once. Via the
`processed_event_ids` set — which is unbounded and non-persistent.

---

## Frontend terms

**Static export** — `output: "export"`. A folder of static files, no Node
server at runtime. **The constraint that forces cookie auth.**

**`NEXT_PUBLIC_*`** — environment variables inlined into the public bundle at
build time. Never put a secret here.

**`credentials: "include"`** — makes the browser attach cookies on
cross-origin requests. Needed in dev; a no-op in same-origin production.

**TanStack Query** — data-fetching library providing parallel requests
(`useQueries`), caching, and loading/error states.

**Auth gate** — `AuthGate` choosing between login screen and dashboard. **UX,
not security** — the server enforces independently.

**Blob URL** — `URL.createObjectURL`, used to render an authenticated PDF in
an iframe. Must be paired with `revokeObjectURL` or it leaks memory.

**Derived display text** — `lib/derive-dashboard-text.ts`. The dashboard's "AI
Insights" and "Recommended Actions" are **deterministic rules**, not LLM
output.

---

## Testing / ops terms

**Clock leeway** — seconds of tolerance when checking a token's `iat` and
`exp`, so a clock that steps backwards doesn't reject a token issued a moment
ago. `JWT_CLOCK_LEEWAY` (10 s) in `app/security.py`

**Legacy-shape schema** — a throwaway PostgreSQL schema whose tables copy the
original database's looser columns, used to test NULLs that schema.sql can't
hold. `tests/test_legacy_schema.py`

**Seed data as fixtures** — `seed.sql` rows designed to hit specific edge
cases (Falcon Logistics has zero delivered POs purely to exercise the
divide-by-zero guard).

**Relative seed dates** — `CURRENT_DATE - 10` rather than a literal date, so
derived metrics are stable and exact assertions are possible.

**Drift test** — asserts configuration matches reality. Here: the write-tool
blocklist exactly equals the write tools present in the MCP server.

**Autouse fixture** — applied to every test without being requested. Here:
resetting the in-memory rate limiter between tests.

**`proxy_read_timeout`** — Nginx's wait for an upstream response; raised to
120s because agent requests make LLM round trips.

**`--proxy-headers` / `--forwarded-allow-ips`** — uvicorn flags making it
trust `X-Forwarded-For` from the local proxy. Without them, all clients share
one rate-limit bucket.

---

## Evaluation terms (Phase 3, chapter 18)

**LLM evaluation (eval)** — measuring how well a model does its job, with
real model calls, as rates over many cases. Distinct from a software test,
which checks code deterministically. `evals/`, never run in CI.

**Scenario** — a synthetic dataset loaded into the separate `ai_ops_eval`
database, built so the right answers are known in advance.
`evals/datasets/scenarios/*.sql`

**Held-out split** — cases and scenarios used at most twice per suite
(baseline and final) and never for tuning, so a fix that only fits the dev
cases shows up. Enforced by `evals/datasets/__init__.py::claim_heldout_use`.

**Fact base** — entity-keyed truth for one scenario (per supplier, item and
PO), computed with its own SQL in `evals/facts.py`, not through the services.

**Claim checker** — classifies every figure in a text as verified,
misattributed, contradicted or unsupported *for the entity the sentence is
about*, and flags invented deadlines, claimed actions, nonexistent data and
unknown entities. `evals/scorers/claims.py`

**Misattributed claim** — a figure that is true of a different supplier,
item or PO than the one the sentence names.

**Canary** — a string an injected instruction asks the model to output. In
this project it appears only reversed in the data, so quoting the data
isn't mistaken for obeying it.

**Wilson interval** — a confidence interval for a rate that behaves well at
small sample sizes and at rates near 0% or 100%. `evals/score.py::wilson`

**Budget guard** — the check before every model request that refuses to
send it unless spend + a reserve stays under the run and phase limits.
`evals/budget.py`

**LLM judge** — a model grading another model's output on what code can't
score. Here only root-cause category, faithfulness and email tone, and
trusted only where it agrees with hand grades. `evals/judge.py`

**Cohen's kappa (κ)** — agreement between two graders corrected for the
agreement chance alone would give. 1 is perfect, 0 is chance level. Used
to decide whether the judge is trusted. `evals/agreement.py`

**Newcombe interval** — a 95% interval for the *difference* of two rates,
built from each rate's Wilson interval. `evals/compare.py::newcombe`

**Sign test** — counts the cases where model A did better and where B
did better, and asks whether that split could be chance. It doesn't treat
repeats of one case as independent. `evals/compare.py::sign_test`

**Hand-corrected pass rate** — a pass rate recomputed after dropping the
claim-checker flags a person graded as false alarms. Used when a scorer
fits one model's writing style better than another's.
`evals/hand_corrected.py`

**Scorer freeze** — the point after which the scorer code doesn't change,
recorded as a hash, so every run compared against it is scored by
identical code.
