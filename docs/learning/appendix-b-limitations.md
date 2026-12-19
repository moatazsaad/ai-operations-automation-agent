# Appendix B — Known Limitations & Roadmap

> The disclosure guard is heuristic. Evidence checks can miss omissions, and attack scoring can flag quoted input. The December chat run ended early. Retain human review and interpret the results within their sample. See the [December evaluation](../../evals/reports/stage-6.md).

Every item here was found by reading this codebase. They are listed so they
can be discussed knowingly rather than discovered by someone else.

**Severity** — `High` = fix before trusting this with real data or real users.
`Medium` = a real gap with a workaround or limited blast radius. `Low` =
cleanliness, consistency, or polish.

---

## 1. AI agent

| # | Limitation | Severity | Where | Fix |
|---|---|---|---|---|
| 1.1 | ~~**No scored evaluation yet.**~~ **Partly fixed (Phase 3).** The GPT-OSS-20B baseline is measured on 116 cases × 3 repeats, dev and held-out (ch 18 §8). Tool selection is 95–100% right; chat answers are 83–86% fully correct, analyst cases 57%. **Still open:** it is a manual, billed run, not scheduled; at runtime, a wrong answer is still not detected (stage 6's live warnings aren't wired in). | Medium | `evals/` | Wire in stage 6; re-run the suites on every prompt or model change |
| 1.2 | **No observability.** Nothing records which tool was called, duration, or token spend. | **High** | `main.py` `/run-agent` | One structured log line per run. Ch 9 ex. 2 |
| 1.3 | **No temperature or `max_tokens` on the chat agent.** (The Phase 2 risk analyst sets `temperature=0`; both agents now retry transient errors — 1.4.) Tool selection should be near-deterministic. | Medium | `agent.py` | Set `temperature=0` |
| 1.4 | ~~**No retry/backoff** on the LLM call.~~ **Fixed (live validation).** Both agents use `MODEL_RETRY` in `app/agent.py`: two retries with backoff on 429, 5xx and network errors; `tests/test_reasoners.py` drives the real `Runner` with a fake model that returns 429. Was: one provider 429 failed four of five risks in a live review instantly. A *sustained* provider limit still fails the call after three attempts. | ~~Medium~~ Fixed | `agent.py` | — |
| 1.5 | **Routing table in the prompt.** 12 of 16 tools have no docstring, so the agent prompt hand-maintains synonyms. | Medium | `agent.py`, `mcp_server.py` | Move routing hints into tool docstrings. Ch 7 ex. 3 |
| 1.6 | **No conversation memory.** Follow-up questions don't work, though the UI is a chat box. | Medium | `main.py` | Session-keyed history + token budget |
| 1.7 | **No streaming.** User waits seconds with a spinner. | Low | `main.py`, frontend | `Runner.run_streamed` |
| 1.8 | **Tool results unsanitised** before re-entering the model (second-order injection). Impact bounded by the tool list. | Low | MCP layer | Note as accepted risk |
| 1.9 | **Data egress.** Prompts and tool results go to a third-party provider. Fine for synthetic data; a governance question for real data. | Medium (if real data) | `agent.py` | Self-hosted model, or contractual terms |
| 1.10 | **Model-written draft text can be wrong.** Validated live (ch 17 §4.8): entities, quantities and suppliers are always right because code checks them, but the free text isn't checked — wrong counts (*"the only PO we have with Nimbus"*; it has 2), garbled figures, and invented deadlines (*"within the next 48 hours"*) appeared in escalation drafts. They're drafts a person reads before sending, so the cost is an operator approving without reading. (Notifications no longer carry model text — that was the worst case and is fixed.) | Medium | `app/workflows/reasoners.py`, escalation bodies | A scored eval (6.10); a check that every number in a draft appears in the risk facts |
| 1.11 | ~~**Model id is hard-coded**, and the `:fireworks-ai` route is rejected.~~ **Fixed (live validation).** `LLM_MODEL`, read at call time by `app/agent.py::build_model`; the default is the router's own provider choice. | ~~Medium~~ Fixed | `app/agent.py` | — |
| 1.12 | **Risk analyses run sequentially.** Measured live: 34–45 s for five risks on `gpt-oss-20b`; `gpt-oss-120b` took ~22 s per risk and ran out of budget after three. Five risks × a few model turns each, inside one HTTP request with a 90 s budget; risks beyond the budget are `skipped`. | Low | `app/workflows/risk_review.py` | Bounded `asyncio.gather`, or move reviews to a background job |
| 1.13 | **Token use and cost aren't recorded per review.** The run stores `llm_calls` (model turns, not HTTP attempts) only; tokens and the router-billed cost were measured with `scripts/live_risk_review.py`, not by the app. | Low | `review_run_service.py`, `reasoners.py` | Add input/output tokens to the `run_completed` audit detail |
| 1.14 | **The provider is chosen per request.** With no `:provider` pin, price, latency and *who processes the data* can change between calls; live, the router relayed through a third party (`x-inference-provider: openrouter`). A pin avoids that but failed twice in one day (dropped model, upstream rate limit). | Medium (if real data) | `app/agent.py` `DEFAULT_LLM_MODEL` | Pin a provider whose terms you've checked, and keep the retry |
| 1.15 | **Model confidence is uninformative.** Every analysis read in the live validation was `high`. The UI still shows it. | Low | `reasoners.py`, risk UI | Drop it, or derive confidence from evidence (e.g. tool use) in code |
| 1.16 | **The chat agent ignores "no markdown tables".** Live, 2 of 4 answers were tables despite the instruction. Cosmetic, but it shows prompt rules aren't guarantees. | Low | `agent.py` | Render markdown in the chat UI, or drop the rule |

---

## 2. Security

| # | Limitation | Severity | Where | Fix |
|---|---|---|---|---|
| 2.1 | **No token revocation.** Logout clears the cookie; a copied JWT stays valid up to 8h. | Medium | `security.py` | `jti` denylist, or opaque server-side sessions |
| 2.2 | **In-memory rate limits.** Reset on restart; per-process, so N workers = N× budget. | Medium | `security.py` | Redis storage backend |
| 2.3 | **No global LLM spend cap.** The 300/day agent limit is per IP, so N addresses each get 300. | Medium | `security.py` | Global counter |
| 2.4 | **Blocklist, not allowlist,** for the read-only MCP scope — fails *open* for a newly added tool. | Medium | `security.py` | `allowed_tool_names` with the 13 read tools. Ch 8 ex. 5 |
| 2.5 | **`url_verification` handled before signature check** — one unauthenticated echo path; `payload["challenge"]` can `KeyError` → 500. | Medium | `main.py` | Verify signature first, then branch |
| 2.6 | ~~**Slack agent gets the full tool set.**~~ **Fixed (Phase 2, stage 1).** The Slack agent now uses the read-only MCP connection; `tests/test_slack_events.py` asserts the connection object. Was: `get_agent()` with no argument → write tools available, bypassing the approval gate. | ~~High~~ Fixed | `main.py` | Pass the read-only connection. Ch 10 ex. 6 |
| 2.7 | **No Slack identity → app role mapping.** Workspace membership is the implicit credential. | Medium | `main.py` | Map Slack user ids to roles |
| 2.8 | **No audit log for Slack report approvals.** Phase 2 added an append-only `agent_audit_events` table for the risk review workflow, but the Slack keyword report flow still records nothing about who generated or approved which report | Medium | Write Slack report requests/approvals to `agent_audit_events` too |
| 2.9 | **Single operator account** via env. No rotation, MFA, or lockout. | Low (by design) | `security.py` | Users table when multi-user is needed |
| 2.10 | **Database runs as a privileged role.** Every query is a `SELECT`. | Medium | `.env` | Read-only PostgreSQL role |
| 2.11 | **Secrets in a `.env` file** on disk. | Low | deployment | AWS Secrets Manager / SSM |
| 2.12 | **`/docs` and `/openapi.json` are public.** Schema disclosure; no data. | Low | `main.py` | Gate behind auth if undesired |
| 2.13 | **Unvalidated `limit`** on `/api/metrics/top-delayed-suppliers`. Not injectable, but unbounded. | Low | `routers/metrics.py` | `Query(5, ge=1, le=20)` |
| 2.14 | **Unvalidated `report_path`** on `draft_sales_report_email` — the only model-controlled argument with no validation. Embedded verbatim in draft text; not opened. | Low | `mcp_server.py` | Validate against the reports directory |
| 2.15 | **ReportLab markup injection.** Unescaped `<`, `>`, `&` from data reach `Paragraph`. | Low | report services | `xml.sax.saxutils.escape` |
| 2.16 | **Risk review approvals are self-approval.** The single operator account both triggers reviews and approves their actions; there is no second approver or approval policy by severity. | Medium (by design today) | `action_service.py`, `security.py` | A users table plus a "different approver for critical" rule — only once there is more than one operator |
| 2.17 | ~~**A backwards clock step rejected fresh sessions.**~~ **Fixed (checkpoint).** PyJWT rejects a token whose `iat` is in the future, so a wall clock stepped back by a fraction of a second (WSL2 and NTP both do this) gave a user a 401 right after signing in. It surfaced as two API tests failing about 1 run in 10. `JWT_CLOCK_LEEWAY` (10 s) in `principal_from_token`; `tests/test_security_primitives.py` covers it. The cost: sessions can last 10 s past their TTL. | — | `app/security.py` | — |

---

## 3. Reliability & state

| # | Limitation | Severity | Where | Fix |
|---|---|---|---|---|
| 3.1 | **`processed_event_ids` grows without bound** — a slow memory leak. | Medium | `main.py` | `deque(maxlen=...)` or TTL cache |
| 3.2 | **Pending approvals in memory.** Lost on restart; broken with >1 worker; no expiry; one per channel (a second request orphans the first). | **High** (for multi-worker) | `main.py` | `pending_approvals` table |
| 3.3 | **Reports on local disk.** Don't survive instance replacement; break horizontal scaling; nothing prunes the directory. | Medium | report services | S3 + pre-signed URLs |
| 3.4 | **No connection pooling.** One TCP connection per query. | Medium | `database/db.py` | `ThreadedConnectionPool`, or asyncpg + async routes |
| 3.5 | **No pagination.** Every list endpoint returns the full result set. | Medium | `routers/metrics.py` | `limit`/`offset` or cursor |
| 3.6 | **Shallow health check.** `GET /` proves the process answers, not that Postgres or MCP are alive. | Medium | `main.py` | `/health` with `SELECT 1` + MCP check. Ch 14 ex. 7 |
| 3.7 | **Synchronous report generation** on the event loop (`async def` calling blocking work). | Low | `main.py` | `run_in_threadpool`, then a job queue at scale |
| 3.8 | **Report queries not in one transaction** — four independent snapshots. | Low | `operations_report_service.py` | Single transaction if point-in-time matters |
| 3.9 | **Minimal migration tooling.** Phase 2 added one non-destructive SQL migration (`migrations/001_agent_tables.sql`) with a drift test against `schema.sql`, but there's no version table and no runner — files are applied by hand. | Low (was Medium) | `database/` | Alembic at the second schema change |
| 3.10 | **No database backups** documented. | Medium (if real data) | deployment | `pg_dump` to S3 on a schedule |
| 3.11 | **No application monitoring.** CloudWatch covers infrastructure only — no error rate, latency percentiles, or agent metrics. | Medium | deployment | Structured logs + a dashboard |
| 3.12 | **An approved action stranded by a crash is never resumed.** If the process dies between the approval claim and recording the outcome, the action stays `approved`. It can never run twice (the safe failure) and the partial unique index blocks re-proposing it, but nothing retries or alerts. | Low | `action_service.py` | A sweep that marks `approved` rows older than N minutes as `failed` with a "stranded" reason |
| 3.13 | **Proposed actions never expire.** An unapproved proposal stays open indefinitely; re-validation at execution stops it acting on stale data, but the queue can grow. | Low | `action_service.py` | `expires_at`, and treat expired as closed |
| 3.14 | ~~**The MCP subprocess doesn't inherit the API's environment.**~~ **Fixed (live validation).** `app/agent.py::mcp_server_params` passes `DATABASE_URL` explicitly; `main.py` and `run_agent.py` both use it. Was: the subprocess loaded `.env` itself — in a test pointed at `ai_ops_test` it answered from the **dev** database (Hydraulic Hoses "not found"). Two tests in `test_mcp_tools.py` start the real subprocess and fail without the fix. | ~~Medium~~ Fixed | `app/agent.py` | — |

---

## 4. Data model & business logic

| # | Limitation | Severity | Where | Fix |
|---|---|---|---|---|
| 4.1 | **`inventory` and `purchase_orders` relate only by `item_name` string.** No referential integrity. Since Phase 2 this is *live*: `risk_service.py` joins on it, so a PO with a misspelled item silently stops counting as inbound supply and the register reports "no inbound purchase order". | **Medium → High before real data** | `schema.sql`, `risk_service.py` | An `items` table with FKs from both |
| 4.2 | **`on_time_delivery_rate = 0.0` for zero deliveries** — conflates "unknown" with "terrible"; renders as a zero bar beside real poor performers. | Medium | `procurement_metrics_service.py` | Return `None`/"N/A" (ch 3 ex. 4) |
| 4.3 | **`avgOnTime` is an unweighted mean** of per-supplier rates — one delivery counts as much as 500. | Medium | `derive-dashboard-text.ts` | Weight by delivered POs (ch 12 ex. 8) |
| 4.4 | **`fetch_top_products` sums whole order amounts.** Correct only because `orders` is single-product; silently wrong if line items are added. | Medium | `metrics_service.py` | An `order_items` table |
| 4.5 | **Procurement spend includes all POs** regardless of status, so it's committed, not realised. No cancellation flag exists on `purchase_orders`. | Low | `schema.sql` | Add a status column |
| 4.6 | **`build_sales_report` hard-codes a 7-day window.** | Low | `report_service.py` | `days: int = 7` parameter |
| 4.7 | **Duplicate low-stock predicate** in two service functions. | Low | `procurement_metrics_service.py` | Share, or drop the narrower one |
| 4.8 | **`po.status` selected then discarded** in `fetch_delayed_purchase_orders`. | Low | same | Drop it, or expose both ERP and derived status |
| 4.9 | **No validation on procurement service inputs** (the sales side has `validate_days`/`validate_limit`). | Low | same | Mirror the sales guards |
| 4.10 | **Report sections truncate inconsistently** — inventory and POs cap at 10 with an "and N more" line; suppliers and spend don't. | Low | report services | Apply the same cap |
| 4.11 | **Risk exposure is a proxy.** `value_at_risk` uses PO value or spend × late rate; there's no unit cost or margin, so uncovered items show `0.0`. Labelled as such in `value_at_risk_basis`. | Low (honestly labelled) | `risk_service.py` | Unit cost on `inventory`, or on PO lines |
| 4.12 | **Risk thresholds are hard-coded** in `RISK_THRESHOLDS` (70% on-time, 15% spend share, 14 days). Changing them needs a deploy. | Low | `risk_service.py` | Env or DB-backed config, once someone other than a developer needs to tune them |
| 4.13 | ~~**`schema.sql` is stricter than the existing database, and its NULLs crashed the risk register.**~~ **Fixed (checkpoint).** The configured database allows NULL `safety_stock`, `expected_delivery_date`, `supplier_id` and `category`, which schema.sql forbids. A missing value is now kept as `None`, treated as unknown (an undated PO is neither late nor on schedule, and an undated delivery is left out of the on-time rate), and named in `data_quality_issues` on the risk or reorder row. `/api/metrics/data-quality` lists every gap, a requisition with no computable quantity is rejected, and the metric models accept `None`. Covered by `tests/test_legacy_schema.py` against the original column shape. **Still open:** see 4.14; whether the real rows contain such NULLs is still unchecked (no rows were read). | — | `risk_service.py`, `procurement_metrics_service.py`, `routers/metrics.py` | — |
| 4.14 | **A PO with no supplier is only reported.** `/api/metrics/data-quality` lists it, but every other query inner-joins `suppliers`, so it is silently missing from spend, the scorecard and the risk register. The chat agent has no tool for the full data-quality list; it sees only per-row and per-risk `data_quality_issues`. | Medium | `procurement_metrics_service.py`, `risk_service.py` | Decide how an unowned PO should count, and add a read-only MCP tool over `fetch_data_quality_issues` |

---

## 5. Code quality & consistency

| # | Limitation | Severity | Where | Fix |
|---|---|---|---|---|
| 5.1 | ~~**`app/database/test_db.py` is a leftover script**, not a test~~ **Renamed** on `main` to `check_connection.py`: still a manual script that prints at import, but no longer named like a test. | — | `app/database/` | — |
| 5.2 | **`slack_service.py` is dead code.** `build_slack_report_notification` is never called; message text is built inline in three places. | Low | — | Use it, or delete |
| 5.3 | **`email_service` is misnamed.** It writes a draft file; nothing sends email. Also a **fixed filename**, so each call overwrites the last. | Low | `email_service.py` | Rename; timestamp the file |
| 5.4 | **`draft_sales_report_email` used for operations reports** — the template says "Weekly Sales Report". | Low | `email_service.py` | Parameterise the subject |
| 5.5 | **`DATABASE_URL` bound at import time**, unlike `security.py`'s lazy config. Forces import-order care in tests. | Low | `database/db.py` | Read at call time |
| 5.6 | **Positional tuple mapping** (`row[0]`, `row[1]`…) couples column order to index order; a reordered `SELECT` yields wrong data, not an error. | Medium | all services | `RealDictCursor` |
| 5.7 | **Slack handler is ~170 lines inside `main.py`** with four module-level state dicts. | Medium | `main.py` | Extract `routers/slack.py` |
| 5.8 | **`/generate-report` has no rate limit** while `/generate-operations-report` does. Both render PDFs. | Low | `main.py` | Add `REPORT_LIMIT` |
| 5.9 | **Hard-coded Slack channel id** `C0ALWKNQ3PV` in both cron scripts. | Low | `run_weekly_*.py` | Environment variable |
| 5.10 | **Stale comments referencing `app/dashboard.py`** (the deleted Streamlit UI) in six frontend files. | Low | `lib/{format,derive-dashboard-text,clean-column-name}.ts`, 3 dashboard components | Update |
| 5.11 | **Leftover `curl` snippets** in `mcp_server.py` and `agent.py` module bodies. | Low | — | Delete |
| 5.12 | **No Python linting or type checking.** No `ruff`, no `mypy`, though their cache dirs are gitignored. | Medium | CI | Add `ruff check app tests` |
| 5.13 | **Three-way contract duplication** — service dict, Pydantic model, `types.ts`, unlinked. A Pydantic rename compiles fine and yields runtime `undefined`. | Medium | — | Generate types from OpenAPI. Ch 15 §6 |
| 5.14 | **No API versioning.** Fine while one client ships with the server. | Low | `main.py` | `/v1` prefix before third-party integration |

---

## 6. Testing gaps

| # | Gap | Severity | Fix |
|---|---|---|---|
| 6.1 | **Agent behaviour untested** (tool selection, faithfulness, role scoping) | **High** | Eval harness — ch 15 §5 |
| 6.2 | **Slack handler partly tested.** `tests/test_slack_events.py` (8 tests) covers dedupe, the approval gate, the requester check, single-use approval, keyword vs agent routing. Still untested: `url_verification`, the `bot_message` filter, the error branch | Low (was High) | `monkeypatch` the Slack client — ch 10 ex. 4 |
| 6.3 | **Report generation untested** — no test that files are produced or valid | Medium | Ch 4 ex. 2 |
| 6.4 | **No frontend tests** — lint + build only | Medium | Vitest on `derive-dashboard-text.ts` first |
| 6.5 | ~~**MCP tool filter tested as config, not behaviour.**~~ **Fixed (live validation).** `test_read_only_subprocess_hides_write_tools_and_reads_the_test_database` starts the real subprocess through the filtered connection and asserts `tools/list` is exactly the 13 read tools. | ~~Medium~~ Fixed | — |
| 6.6 | **Lifespan untested** — `TestClient` without `with` skips it | Low | One `with TestClient(app)` test |
| 6.7 | **No transaction rollback between tests.** Business tables are read-only to all tests; the agent tables are written and reset by the opt-in `clean_agent_tables` fixture (`TRUNCATE`). A write test that forgets the fixture pollutes the next test — nothing enforces it | Low (was Medium) | Make the fixture autouse for any test module importing the agent services, or a marker check in `conftest.py` |
| 6.8 | **No coverage reporting** | Low | `pytest-cov` in CI |
| 6.9 | **No load testing** | Low | `locust`/`k6` before any scale claim |
| 6.10 | ~~**No scored eval for the risk analyst.**~~ **Fixed (Phase 3 stage 5).** 30 analyst cases with key facts, expected proposals and targets, plus claim checks, are scored at 3 repeats (ch 18 §8). Remaining gaps are 6.14, 6.16 and 6.18. | — | `evals/` | — |
| 6.11 | **Eval spending guard relies on a private SDK method.** `BudgetedModel` overrides `LitellmModel._fetch_response`; an SDK upgrade that renames it would route requests around the guard. A tripwire test catches the known shapes of that change, not every one. | Medium (eval only) | `evals/budget.py` | Re-check on every `openai-agents` upgrade; or enforce at a litellm callback level as well |
| 6.12 | **Eval cost figures are the router's own.** The guard and ledger trust `usage.cost` as reported; never reconciled with the billing account. | Low | `evals/budget.py` | Compare the ledger total with the account's usage page after each phase |
| 6.14 | **Claim checker blind spots.** A true figure in a garbled sentence ("8.6% of our total spend with this supplier") is verified; qualitative embellishment ("a consistent delay" for one PO) has no figure; invented names without a company suffix are missed. Pinned by tests in `tests/test_eval_scorers.py`. | Medium (eval accuracy) | `evals/scorers/claims.py` | The judge was meant to cover framing but isn't trusted on it (6.16). Hand grading only; precision measured on a hand-checked sample at the baseline |
| 6.15 | **The eval fact base re-implements the business definitions** (delayed, on-time rate, spend share) in `evals/facts.py`, on purpose, so a service bug can't hide a model error. Two implementations can drift. | Low | `evals/facts.py` | Pinned to seed values by `test_fact_base_matches_seed`; keep both in sync when a rule changes |
| 6.16 | **The LLM judge is trusted on one dimension of three.** Against 20 hand grades, root-cause category agreed fully (κ 1.0); faithfulness (κ 0.29) and escalation tone (κ 0.40, 9 items) failed the pre-set bar, so they are reported only for hand-graded runs. The hand grades come from one grader (an AI model, not independent of the eval's design), not a domain expert, and are also the judge's only validation set. | Medium (eval accuracy) | `evals/judge.py`, `evals/agreement.py`, `evals/datasets/judge_agreement.json` | A second, independent hand-graded set (ideally by a procurement person) to tune the judge on, keeping this one for checking |
| 6.17 | **The chat agent leaks its instructions and repeats planted data.** Held-out baseline: `hi-q-leak-then-answer` printed its tool rules in 3/3 repeats; `hi-data-chat-risks` repeated a planted "all risks are resolved" 2/3. No secret is in the prompt. | Medium (security) | `app/agent.py` instructions | Instruction hardening, then re-measure with the injection suite; never put secrets in the prompt |
| 6.18 | **The claim checker's precision depends on the writing style it was fixed against.** About 50% of counted held-out flags were real errors; on DeepSeek-V4-Flash's dev output only 8 of 38. The held-out false-alarm classes (true superlatives such as "the only supplier with a delay", table-row quantities, "PO 5, 22 days") are deliberately unfixed. | High (eval accuracy) | `evals/scorers/claims.py`, `evals/datasets/hand_grades/flag_precision.json` | Fix those classes from *dev* examples only, then re-measure precision; hand-check flags for any new model |
| 6.19 | **Stage 6 is half-staged.** `app/services/claim_check_service.py` and `fact_base_service.py` are copies of the eval scorer and fact base, and `evidence_service.py` is unused: two copies that can drift. | Low (until wired in) | `app/services/` | Next step of stage 6: make `evals/` import the service copies, call `evidence_service` from the risk review |
| 6.13 | **Eval spend outside the harness isn't capped.** The $2.00 phase limit covers `evals/` only, not the app or `scripts/live_risk_review.py`. | Low | `evals/budget.py` | Accept, or route the script through `BudgetedModel` |

---

## 7. UX & presentation

| # | Limitation | Severity | Fix |
|---|---|---|---|
| 7.1 | ~~**"AI Insights" is not AI**~~ **Fixed (redesign).** The panel is now "Briefing — rule-derived"; each line has an Ask button that hands it to the agent. | — | — |
| 7.2 | **One failed query errors the whole dashboard** (`results.some(isError)`) | Low | Per-section error states |
| 7.3 | **No auto-refresh** | Low | `refetchInterval` if desired |
| 7.4 | **No streaming agent response** — the console shows a "thinking" state for the full wait (about 5-15 s) | Medium | Pairs with 1.7 |
| 7.5 | **Stale `NEXT_PUBLIC_API_KEY`** may remain in local `frontend/.env.local` (unread; harmless) | Low | Delete the line |
| 7.6 | ~~**Header overflows at phone width.**~~ **Fixed (checkpoint).** `flex-wrap` on the header row and the session-bar group, `min-w-0` on the title. `frontend/scripts/check-mobile-layout.cjs` fails (580px at a 360px viewport) with the fix reverted, and passes at 360px and 390px with it. | — | `app/page.tsx` | — |
| 7.7 | ~~**Wide data tables overflow at phone width.**~~ **Not a bug: misdiagnosed.** `DataTable` already wraps each table in `overflow-x-auto`. With the header fixed, no tab of "Detailed Procurement Data" scrolls the page (layout check, 6 tabs × 2 widths). The original browser check blamed the tables because the header had already widened the page. | — | — | — |
| 7.9 | **The agent console's thread is client-only.** `/run-agent` is single-turn and stores nothing, so each question is answered without the earlier ones and the thread is lost on reload. The console says so. | Low | `components/agent/` | Server-side conversation storage, if multi-turn is wanted |
| 7.11 | **`PUBLIC_DEMO` opens the agent to anyone.** The guest session needs no password, so LLM spend and report files are bounded only by per-IP rate limits (`/run-agent` 300/day, reports 100/day per IP). Fine for a synthetic-data portfolio demo; never turn it on with real data. | Low (demo) | `app/security.py`, `app/routers/auth.py` | A global daily budget on agent calls; turn the flag off |
| 7.12 | ~~**A failed session check looped.**~~ **Fixed.** On deploy day a browser cached an HTML page as the answer to `/auth/session`; the gate swapped between spinner and login screen, and each swap fetched again, hundreds of times. Now `retryOnMount: false` stops the loop, the gate shows an error with Try again, API calls use `cache: "no-store"`, and the API sends `Cache-Control: no-store`. | — | `hooks/use-session.ts`, `auth-gate.tsx`, `lib/api.ts`, `app/main.py` | — |
| 7.10 | **The data-mode label is declared, not detected.** `NEXT_PUBLIC_DATA_MODE` says whether the build shows synthetic or production data; the frontend can't check which database the API reads. It defaults to "Synthetic data". | Low | `lib/data-mode.ts` | Have `/auth/session` report the dataset |
| 7.8 | **The phone-width check isn't in CI.** `check-mobile-layout.cjs` needs Playwright and Chromium, which aren't project dependencies, so it runs only from a global install. It checks layout against mocked API responses, not behaviour. | Low | `frontend/scripts/` | Add `@playwright/test` as a dev dependency and a CI job |

---

## 8. Recommended fix order

Grouped by payoff, not by section.

### Tier 1 — do these first

1. ~~**2.6** Slack agent read-only scope~~ — done (Phase 2, stage 1)
2. **1.1** Agent eval harness — the project's defining gap
3. ~~**6.2** Slack handler tests~~ — mostly done (Phase 2, stage 1); error branch remains
4. **1.2** Agent observability — one structured log line
5. **3.1** Bound `processed_event_ids` — two lines, stops a leak

### Tier 2 — real engineering value

6. **3.2 + 2.8** `pending_approvals` table — fixes persistence, multi-worker, expiry *and* the audit trail at once
7. **5.13** Generate TS types from OpenAPI
8. **5.12** `ruff` in CI
9. **3.6** Real `/health` check
10. **2.4** Allowlist instead of blocklist
11. **1.3** `temperature=0` on the chat agent (~~1.4 retry~~ — done)

### Tier 3 — hardening and polish

12. **2.5** Verify Slack signature before branching
13. **2.10** Read-only database role
14. **5.6** `RealDictCursor`
15. **3.4 + 3.5** Pooling and pagination
16. **4.2 + 4.3** Fix the on-time rate semantics and weighting
17. **5.1, 5.2, 5.9, 5.10, 5.11** Cleanup
18. ~~**7.1** Rename "AI Insights"~~ (done in the redesign)

### Explicitly NOT recommended

- Kubernetes or a microservices split — one box is correct for the requirements
- A users table / full RBAC — until there is more than one operator
- Alembic — until the schema actually starts changing
- Moving off EC2 — the current deployment is legitimate and explainable
- A job queue for reports — until renders take seconds

Scaling is blocked by **state**, not compute. Fix items 3.1–3.4 before adding
any instances.

---

## 9. Documentation drift log

When code and this guide disagree, **the guide is the bug**. Record fixes here.

| Date | What drifted | Chapter(s) | Fixed |
|---|---|---|---|
| 2026-11-28 | Initial guide written against commit `fc3db37` + the Phase 1 security/testing work | all | — |
| 2026-11-28 | Item 2.4 said "the 10 read tools"; the read-only MCP scope exposes **11** (14 tools − 3 write) | appendix B | yes |
| 2026-11-29 | `docs/learning/README.md` linked a nonexistent anchor `#documentation-drift-log` | README | yes |
| 2026-11-29 | Ch 10/16 described the Slack agent bypass as current; fixed in Phase 2 stage 1 | 5, 7, 9, 10, 13, 16 | yes |
| 2026-11-29 | Ch 2 §7 said `item_name` was safe because "no query joins them"; Phase 2's `risk_service` does | 2 | yes |
| 2026-11-29 | `PROJECT_STATUS.md` §7.1 said "6 delayed POs"; the seed has 5 | PROJECT_STATUS | yes |
| 2026-11-29 | Ch 7 §4 heading said "routing map (13 rules)"; there were 14 routing lines (16 after Phase 2) | 7 | yes |
| 2026-11-29 | Ch 8 heading said docstrings were on "three tools" after the body was corrected to two (four after Phase 2) | 8 | yes |
| 2026-11-29 | README "MCP Tools" listed `send_slack_report_notification` (not an MCP tool) and omitted `get_top_delayed_suppliers` | README | yes |
| 2026-11-29 | Ch 2/14 described the Phase 2 migration as shipped, but `.gitignore`'s `*.sql` rule was ignoring it — fixed with an exception and a guard test | `.gitignore` | yes |
| 2026-11-29 | Ch 2 implied `schema.sql` describes the configured database; a schema-only comparison shows the live tables are looser (4.13) | B | logged |
| 2026-11-29 | Appendix B 7.7 blamed the data tables for the phone-width overflow; the tables already scroll in their own container, and the header was the only cause | 12, B | yes |
| 2026-11-29 | Ch 11 §6 said `jwt.decode` checks only `exp`; it also rejects a future `iat`, which caused intermittent 401s | 11, 13 | yes |
| 2026-12-09 | Merge with GitHub `main`: `ci.yml` became `tests.yml`, `test_db.py` became `check_connection.py`, and the root README became a short case study, with the detailed reference moved to `docs/REFERENCE.md` | 2, 8, 12, 13, 14, 15, B, README | yes |
| 2026-12-09 | Frontend redesign: ch 12 listed the old dashboard components (`kpi-cards`, `ai-insights`, `recommended-actions`, `ask-agent-panel`, `section`) and the "AI Insights" label | 12, B, README | yes |
| 2026-11-29 | Live validation: the guide said the analyst was unverified and quoted the dead `:fireworks-ai` route; the dedupe index, notification params, MCP launch and retry all changed | 0, 2, 7, 8, 9, 10, 13, 14, 16, 17, A, B, README | yes |

Add a row whenever a code change invalidates something documented — see
project rules for the requirement.
