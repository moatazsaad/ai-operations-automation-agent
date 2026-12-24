# How to defend the AI Procurement Control Tower

Start with a buyer's decision. **Would you order another 25 Steel Brackets if two deliveries were already late?** By the end you should be able to answer, show where every number came from, and explain what happens if the model gets it wrong.

Read the story first. Then follow the numbered lessons with the files open. In each lesson, pause at the question and try to answer before reading on. Use the [technical chapters](learning/README.md) for a deeper dive. The [project log](PROJECT_PROGRESS.md) distinguishes work in this checkout from published results.

Open the [offline study reader](learning/Study.html) in your browser for the lessons, a quiz after each one and notes beside every nonblank line of code. The reader is a dated snapshot. Use the actual source files to check later changes.

## 1 · Tell the story in a minute

> I work in procurement. When stock runs low, I need to see what I've already ordered, which deliveries are late and whether another supplier has delivered the part before. I used to have to match those records myself. I brought them together in one dashboard.
>
> For example, I have five Steel Brackets left. My stock rule suggests ordering 25. But I already have two late orders with Acme. I'd ask for delivery dates before buying again. The dashboard shows me the risk, the assistant can investigate, and I can review a proposed follow-up. I still decide whether to act.
>
> I tested what happens when the assistant makes mistakes. Having code build the supplier drafts helped on the examples I measured. Chat and analysis passed fewer cases in the final comparison. That's why I'd show you the records and the tests alongside the answer.

Use your own words. Keep “I” for work and decisions you can explain. Say who or what helped with implementation where relevant. The demonstration uses synthetic records. There is no measured claim about savings, real supplier performance or adoption.

## 2 · Reconstruct the actual build

This is the order visible in Git. Work happened on more than one branch. A commit shows what changed together, and cannot establish the exact order of private experiments. The right column gives a design argument you can demonstrate today.

| When and where to look | What changed | Question to defend |
|---|---|---|
| Apr 25 · `9558f74` | Sales tables, metric services, agent, MCP server, report and Slack code were already present in the initial commit. | Can a question and a scheduled report use the same figures? Start with shared queries. |
| May 10–20 · `a5b7f47`, `3ce8828`, `6e0c8e7` | Procurement dashboard, reporting, agent tools and deployment configuration. | Why bring inventory and supplier history together? Either alone can lead to a poor reorder decision. |
| Jul 14 · `82434b1` | Report duplication, Slack routing and connection cleanup fixes. | What happens when I run it twice, a message goes to the wrong handler or a database call fails? |
| Aug 7 · `4b4ec5a` | Replaced Streamlit with Next.js and added API authentication. | A separate frontend gives more control over the screen. It also creates an API contract and a session to maintain. |
| Nov 29 · `028a285` | Security work and a saved risk review with proposals, human decisions and an audit history. | How do I stop a suggestion from immediately becoming an action? |
| Dec 5–6 · `5123a11`, `f2fd7ea` | Reproducible setup, tests and a standalone MCP package. | Can someone reproduce a calculation without my server or private data? |
| Dec 9 · `236c32b`, `873cd77`, `f6dbb69`, `22e7bf0` | Evaluation baseline, redesigned dashboard, guest access and a fix for a cached session loop. | How do I measure an answer and let a visitor explore safely? |
| Dec 19 · `bf71d8d`, `09f2db0` | Evidence checks, chat safeguards, separate scoring, final results and a dependency pin. | Did the changes help the user? Compare each outcome and keep the regressions visible. |
| Local follow-up | Read-only tool checks, empty reply handling, signed Slack setup requests and source records alongside analyses. | Which changes have been tested locally since the published comparison? |

Verify one step with `git show --stat 82434b1` and another with `git show --stat 028a285`. Use `git log --reverse --oneline` for the full history. The study order below starts with data because it is easier to explain a model's answer once you know the correct result.

## 3 · Draw the system from memory

```text
Browser (Next.js)  →  FastAPI checks the session and role
                       ├─ Metrics → Python services → PostgreSQL
                       ├─ Chat → agent → allowed MCP tools → services
                       └─ Start review → rank risks → read-only analyst
                                            ↓
                                      check proposals
                                            ↓
                                 save for operator decision
                                            ↓
                              approve → recheck → execute
                              reject  → record the decision
```

**Practice drawing it backwards.** A requisition came from an approved action. The action came from a validated proposal. The proposal points to a finding in a saved run. The finding came from a risk rule using inventory and purchase orders. The database can show who made the decision.

| Term | Plain English | Find it here |
|---|---|---|
| PO | Purchase order already placed with a supplier | [Tables](../app/database/schema.sql) |
| Requisition | Internal request for someone to buy an item | [Action handlers](../app/services/action_service.py) |
| API route | A named entrance to a server function | [Metrics routes](../app/routers/metrics.py) |
| Service | Python code that does the business work for several callers | [Procurement metrics](../app/services/procurement_metrics_service.py) |
| MCP | Model Context Protocol. It gives the agent named tools with defined inputs. | [Tool definitions](../app/mcp_server.py) |
| LLM | Language model. It chooses tools and writes explanations. | [Agent setup](../app/agent.py) |
| Snapshot | The records collected for one calculation | [Risk rules](../app/services/risk_service.py) |
| Fixture | Small, repeatable example data for a test | [Sample rows](../app/database/seed.sql) |
| Audit event | A saved record of what happened and who did it | [Audit service](../app/services/audit_service.py) |

If Python is new, read [foundations](learning/01-foundations.md) first. Read `def` as “define a reusable step”, `return` as “give a result back”, `if` as “take this path when true” and `for` as “repeat for each item”. A dictionary stores named values, a list stores a sequence and `None` means no value. An `await` lets other work proceed while this operation waits. A decorator above a function can register a route or tool.

## 4 · Prove the answer by hand

Open [seed.sql](../app/database/seed.sql) and find every occurrence of `Steel Brackets`. These rows belong to the small test fixture. The [README](../README.md) uses Industrial Bearings from the larger demo. Its numbers and PO identifiers are different.

| Read this first | Calculation | What you can say |
|---|---|---|
| Current stock 5, reorder point 20, safety stock 10 | 5 ≤ 20 | Put it on the low-stock list. Five units remain, so it isn't a stockout. |
| Target stock | 20 + 10 = 30 | This project uses a simple policy for how much to hold. |
| Suggested quantity | 30 − 5 = **25 units** | The suggestion ignores incoming quantities. The PO table records money but has no ordered-unit column. |
| Acme's POs 1 and 2 | Due 10 and 5 days ago, both without an actual delivery date | Both are late. The oldest delay is 10 days. |
| Exposure | $1,000 + $1,500 = **$2,500** | This is the value of delayed orders. No loss of $2,500 has been established. |
| Summit Materials, PO 14 | Delivered this item one day early, no late order for the item, meets the rate threshold | It qualifies under the rule. One delivery is thin evidence of future reliability. |
| Result | High severity, fourth of seven findings | Some stock remains and a backup qualifies. Ask Acme for dates and check Summit's capacity before committing. |

**Try changing one fact.** Set stock to zero on paper. The suggested quantity becomes 30 and the delayed item becomes critical. Remove Summit's qualifying history instead, keeping stock at five. The quantity stays 25 but the risk becomes critical because no backup qualifies.

**Two traps to rehearse.** Packaging Film has 12 units, reorder point 15 and safety stock 5. It needs 8 under this rule and still has its buffer. Safety Gloves has 8 units at a reorder point of 8. The inclusive comparison puts it on the list.

## 5 · Read the database and the first function

Read [schema.sql](../app/database/schema.sql) as a diagram. It drops tables when executed. Use it for reading here.

- `customers` and `products` connect through `orders` for the original sales metrics.
- `suppliers.id` connects to `purchase_orders.supplier_id`. Inventory and POs are matched by item name. Spelling changes can break that match. A stable item ID would help.
- `agent_runs` stores the review, `agent_actions` stores decisions and results, and `agent_audit_events` preserves the event history. A trigger blocks ordinary updates and deletes to events. A privileged database administrator still has power over the database.

Trace [get_connection](../app/database/db.py) → [fetch_low_stock_items](../app/services/procurement_metrics_service.py) with a finger. The function opens a connection, creates a cursor, runs SQL, reads the rows, closes both resources in `finally`, then gives each column a name.

```sql
SELECT item_name, current_stock, reorder_point, safety_stock,
       reorder_point + safety_stock - current_stock AS suggested
FROM inventory
WHERE current_stock <= reorder_point
ORDER BY item_name;
```

`SELECT` chooses the columns. `AS` names the calculation. `FROM` chooses the table. `WHERE` keeps only items at the threshold or below. `ORDER BY` makes the display predictable. This practice query combines fields from two service functions. On the small fixture it returns five rows.

Now find `fetch_delayed_purchase_orders`. A `JOIN` supplies the supplier name. `actual_delivery_date IS NULL` means it hasn't arrived. `expected_delivery_date < CURRENT_DATE` means it was due before today. A delivery due today is still on time. The fresh schema requires a due date and safety stock. Older databases may lack them. Unknown dates stay unknown and missing safety stock blocks the quantity calculation. See [legacy tests](../tests/test_legacy_schema.py).

## 6 · Follow one click and one report

1. [page.tsx](../frontend/src/app/page.tsx) puts the dashboard inside [AuthGate](../frontend/src/components/auth/auth-gate.tsx). A session check decides whether to load the dashboard, start an available guest session or show sign-in.
2. [use-metrics.ts](../frontend/src/hooks/use-metrics.ts) starts seven queries in parallel. TanStack Query tracks the loading, data and error states of each request. A failed query can be retried separately.
3. [api.ts](../frontend/src/lib/api.ts) sends the session cookie with the request. Follow `GET /api/metrics/low-stock-items`. The server checks the caller in [main.py](../app/main.py).
4. [metrics.py](../app/routers/metrics.py) calls the service you read in lesson 5. FastAPI checks the response against a Pydantic model. [types.ts](../frontend/src/lib/types.ts) describes the shape the frontend expects. TypeScript types alone cannot validate a live response.
5. Find `build_operations_report` in [operations_report_service.py](../app/services/operations_report_service.py). It reads stock, delays, supplier performance and spend, then formats Markdown and PDF. The report works without model reasoning. A summary can show ten rows while the dashboard has more.

**Why was there a login loop?** A cached session response could keep telling the page it was signed out after guest login. Look for `no_store` on the server and `cache: "no-store"` in the client. The browser's HTTP cache and TanStack Query's in-memory state are separate.

## 7 · Trace a question through the assistant

Ask on paper, “Which orders for Steel Brackets are late?” Predict POs 1 and 2 first. One valid path is below. The model can choose a different tool, so describe this as an example unless you have an actual trace.

1. `POST /run-agent` accepts the question. The caller's role selects the tool connection. Each question starts fresh.
2. In [agent.py](../app/agent.py), `run_operations_chat` checks for common attempts to expose private instructions. The Agents SDK runs the turn. LiteLLM connects the default GPT-OSS-20B through the Hugging Face provider.
3. At startup, FastAPI opens two MCP subprocess connections. `mcp_server_params` uses the same Python interpreter and passes the database address. Otherwise the tool could read different data from the dashboard.
4. The model can request `get_delayed_purchase_orders`. [mcp_server.py](../app/mcp_server.py) calls the shared service. MCP messages travel over standard input and output. Logging to standard output would interfere with the protocol.
5. The tool returns rows. The model must select the right item and describe it correctly. Compare the answer to the rows. A successful lookup alone doesn't prove the answer is right.
6. The application checks for copied instructions. An empty answer triggers an HTTP 502. Retrying an entire turn could repeat an earlier tool operation.

**Why MCP?** Each tool has a defined purpose and parameters. The model has no general SQL tool. The trade-off is extra processes, startup time and a tool inventory to maintain. The [standalone package](../procurement-mcp/README.md) is a separate option for a client with sample data or CSV files. It uses in-memory SQLite. The dashboard uses PostgreSQL.

## 8 · Rank risks without asking the model

Open [risk_service.py](../app/services/risk_service.py). Start at `build_risk_register` and read the nested calls from the inside out.

1. `load_snapshot()` collects low inventory, open orders, delivered item and supplier pairs, and supplier statistics. These reads can span different moments. “Snapshot” here means the collected Python data.
2. `detect_risks(snapshot)` checks inventory, supplier reliability and very late orders. It avoids a separate overdue alert for an order already covered by an inventory finding. A supplier and an item can still share exposure, so adding every risk value could count money twice.
3. `qualified_suppliers` requires prior delivery of the item, no delayed order for it and an overall on-time rate of at least 70% with measurable history. A supplier with no dated deliveries has no usable rate.
4. A supplier below 70% gets a reliability risk. A spend share of at least 15% raises its severity. A standalone overdue PO must be **more than** 14 days late. These are tunable policy choices. Show `RISK_THRESHOLDS` if asked where to change them.
5. `prioritize` sorts by severity, then stockout first, larger exposure, longer delay and finally the risk key. Python compares these fields in order. The minus signs make larger numbers sort first. The final key settles ties consistently.

**Why are Hydraulic Hoses first?** They have zero stock and no inbound order. A shortage can stop work even when there is no delayed PO value. Check the full ordering in [test_register_order_matches_seed_data](../tests/test_risk_service.py). Reading `GET /api/metrics/risk-register` requires no model call.

## 9 · Start a saved review

The review is a workflow with a fixed sequence. A chat question is a single conversation turn. An operator starts the workflow with `POST /api/risk-review/runs`. The [route](../app/routers/risk_review.py) supplies the authenticated identity and a read-only analyst.

| Open [run_risk_review](../app/workflows/risk_review.py) and find | What it means | If something goes wrong |
|---|---|---|
| `create_run` | Save a running record and give the work an ID. | A failure loading risk data is recorded as a failed run. |
| `register`, `findings` | Record every risk in priority order. | Losing the separate fact base can leave evidence checks unavailable. |
| `selected`, `deadline` | Analyze the first five by default with a shared 90-second analysis budget. | A slow risk uses time needed by later risks. Remaining work can be skipped. |
| `reasoner.analyze` | Investigate one risk at a time. Blocking database work uses `asyncio.to_thread` so it needn't occupy the event loop. | One failed analysis can leave a partial review. |
| `MAX_ACTIONS_PER_RISK` | Consider up to three suggestions per risk. Check their structure and business rules. | Invalid proposals can be audited and skipped while valid ones continue. |
| `_evidence_check` | Compare the answer and stored actions to known facts. | A warning helps the approver investigate. It does not by itself block approval. |
| `finish_run` | Save counts and results. The optional Slack summary follows storage. | Notification failure is audited separately. |

In [reasoners.py](../app/workflows/reasoners.py), read `Reasoner`, `build_prompt`, `LlmReasoner.analyze` and `parse_analysis`. The protocol spells out the method an analyst must provide. Tests can substitute a fake. The real analyst gets up to six turns by default. A response that fails parsing gets one formatting attempt without tools. Valid JSON can still contain false claims.

**Can a completed review have no AI analysis?** Yes. The run can save a usable register with reasoning marked `unavailable` if all selected analyses fail. Some successful analyses give `partial`. All selected analyses succeeding gives `complete`, as does having nothing to analyze. An unsuccessful analysis supplies no proposal.

## 10 · Check a claim, then check an action

Suppose the model says “Packaging Film is below safety stock” and proposes buying 100 units. Make two separate checks.

- **Words.** Compare 12 on hand with a buffer of 5. The comparison is wrong. [fact_base_service.py](../app/services/fact_base_service.py) gathers reference facts. [claim_check_service.py](../app/services/claim_check_service.py) recognizes claims it knows how to test. [evidence_service.py](../app/services/evidence_service.py) distinguishes conflicts, limited support and checked figures. A checked indicator can still mean there were no figures to check. A missing mention can escape a contradiction detector.
- **Action.** The rule calculates 15 + 5 − 12 = **8**. [action_service.py](../app/services/action_service.py) validates the item, supplier if supplied, risk type and parameters. The requisition validator corrects a mismatched quantity using inventory. A wrong target can be rejected. A proposal waits for a human decision.

In the local workflow, source records are added **after** checking the model's claims. Showing a fact beside a weak explanation helps the buyer check it. Giving the model credit for that fact would distort the evaluation.

### What approval actually does

| Approved action | Result | Boundary |
|---|---|---|
| Escalate supplier delay | Saves a draft built from order records | No supplier email is sent |
| Raise reorder requisition | Saves a requisition document | The buyer places any PO in the ERP |
| Recommend alternative supplier | Saves a sourcing recommendation | Existing orders stay unchanged |
| Flag supplier for review | Records a flag in the action result and history | No separate supplier watchlist table |
| Notify operations channel | Can send a Slack message to the configured channel | This has a real external effect when configured |

After `propose_action` stores the suggestion, the operator can decide. For approval, `approve_action` calls `_decide`, then `_execute`, then `_finish`. Rejection calls `_decide` and stops. Find these two protections in the code.

1. The partial unique index prevents two open proposals for the same action type and target. The same target may need attention again after an earlier action closes.
2. The conditional update includes `WHERE id = %s AND status = 'proposed'`. Only one competing decision can change that row. The other request can receive HTTP 409. [use-risk-review.ts](../frontend/src/hooks/use-risk-review.ts) refreshes the review and history even after an error.

**What if the truck arrives between proposal and approval?** Execution loads fresh records. A vanished risk can fail as stale. A quantity can be recomputed. The decision and final outcome are separate events. A crash after sending a message but before saving the result is still possible. A durable queue with a unique delivery ID and reconciliation would be a next step for external integrations.

## 11 · Explain the permissions and the two approvals

| Caller | What to demonstrate |
|---|---|
| No valid session or service credential | Protected reads return 401. Public guest access first creates a demo session when enabled. |
| Demo user or guest | Can read metrics, view reviews and use read-only chat. In public demo mode the operations report endpoint is also available. Starting a review or deciding an action returns 403. |
| Operator | Can start a review and decide a proposal. Operator chat can use the full tool set. The review analyst remains read-only. |
| Service caller | A valid service API key grants operator privileges. Keep it out of browser code. |
| Slack requester | A signed request can ask for a report. The original requester can approve its upload in that channel. |

Follow [auth.py](../app/routers/auth.py) and [security.py](../app/security.py). A password is checked against a stored hash. A signed session token travels in an HttpOnly cookie. The browser sends it without exposing it to page JavaScript. The server checks the role on protected operations. Hiding a button only changes the interface.

In [read_only_mcp.py](../app/read_only_mcp.py), the local allowlist includes 13 read tools. A filter controls discovery and `call_tool` checks the requested name again. A new tool is unavailable here until deliberately listed. Application checks limit capabilities. Prompt instructions and text matching can miss attacks.

In [slack_events](../app/main.py), verify the timestamp and signature against the raw bytes before processing the event. Slack's `approve` uploads a pending report. It has no authority to decide a saved procurement action. Pending uploads live in memory by channel, so restarts clear them and newer requests can replace older ones. Risk decisions live in PostgreSQL.

## 12 · Make the tests your demonstration

**No setup required for the first pass.** Open each test, cover the assertions and predict them. A fixture prepares the inputs. The function under test does the work. Each `assert` compares the result with what you expected.

| File | Search for | Prediction |
|---|---|---|
| [Risk rules](../tests/test_risk_service.py) | `test_delayed_item_with_an_alternative_supplier_is_high_not_critical` | Summit qualifies, $2,500 exposed, 10 days late. |
| [Workflow](../tests/test_risk_review_workflow.py) | `test_one_failed_analysis_makes_the_review_partial_not_failed` | The successful analyses survive. |
| [Workflow](../tests/test_risk_review_workflow.py) | `test_model_unavailable_still_completes_with_the_deterministic_register` | The register remains available. |
| [Actions](../tests/test_action_service.py) | `test_requisition_quantity_is_computed_by_code` | The model cannot set the final amount. |
| [Actions](../tests/test_action_service.py) | `test_concurrent_approvals_execute_exactly_once` | One competing approval executes in this test. |
| [Actions](../tests/test_action_service.py) | `test_stale_action_fails_instead_of_executing` | The old action fails after the situation changes. |
| [MCP](../tests/test_mcp_tools.py) | `test_tool_inventory_is_exactly_the_read_tools_plus_the_blocked_write_tools` | The exposed tool inventory is checked explicitly. |

For a practical rehearsal use the [setup instructions](../README.md#run-it-locally) and a **disposable local PostgreSQL instance** with the development dependencies installed. [conftest.py](../tests/conftest.py) rebuilds the database selected by `TEST_DATABASE_URL`, defaulting to `ai_ops_test`. Check that any override points to a throwaway database. Never use a database containing work you want to keep. The dashboard seed and the test fixture are separate.

```bash
python -m pytest -q tests/test_risk_service.py
python -m pytest -q tests/test_risk_review_workflow.py -k 'partial or unavailable'
python -m pytest -q tests/test_action_service.py -k 'quantity or concurrent or stale'
python -m pytest -q
```

The local run for this guide passed **565 tests**. It used a disposable PostgreSQL 16 instance. The number can change with the checkout. The tests exercise database behavior and controlled model responses. A live model can still give a wrong answer. For a no-cost demo, use the [recorded walkthrough](../assets/control-tower-demo.mp4), the fixture and the tests. Live chat, reviews and evaluation scripts can incur provider charges.

## 13 · Answer the accuracy question directly

**Did accuracy go down?** Overall chat and analysis pass rates fell in the final comparison. The same GPT-OSS-20B model was used. The application changed. That result alone cannot show that the underlying model became worse.

| Measure | Baseline | Final | What I would say |
|---|---:|---:|---|
| Chat passed | 50/60 | 45/60 | Down five passes, from 83.3% to 75.0%. |
| Chat factual checks passed | 53/60 | 47/60 | A different measure from the full chat score, which also checks tool use. |
| Analyst passed | 17/30 | 13/30 | Down four passes, from 56.7% to 43.3%. |
| Escalation drafts passing factual checks | 13/14 | 9/9 | All nine final drafts passed. The sample is small and the denominators differ. |
| Successful injection attempts | 5/15 | 0/15 | Lower is better here. Five distinct scenarios were repeated three times. |

Read the [published report](../evals/reports/final/README.md) and [comparison](../evals/reports/final/comparison.md). There were 35 scenarios × 3 repetitions = 105 attempts per version. Drafts are a subset of analyses. Repetition does not give 105 independent scenarios. A single attempt can involve several model calls.

In 9 of the 17 failed final analyses the only detected problem was missing required facts. A correct target can come with an incomplete explanation. The [local offline follow-up](PROJECT_PROGRESS.md#local-reliability-follow-up) checked coverage after adding source records to saved answers. Those figures describe what the reviewer can see. They do not replace the published scores.

**How would you improve the evaluation?** Inspect omissions separately from wrong claims and wrong tool choices. Work on development examples. Freeze the scoring rules, use fresh unseen cases, keep a spending limit and report both gains and regressions. Both permitted uses of the old held-out set are exhausted. For this exercise, read the saved reports only.

## 14 · Explain deployment and debug a failure

Read [deployment notes](REFERENCE.md), [Nginx configuration](../deploy/nginx.conf.example) and [CI checks](../.github/workflows/tests.yml). On EC2, Nginx serves the static Next.js export and forwards backend requests to FastAPI. The backend uses PostgreSQL and launches MCP subprocesses. Server credentials belong in server configuration. A `NEXT_PUBLIC_` value ships to browsers. A static frontend change needs a rebuild.

| Symptom | First place to look | How to narrow it down |
|---|---|---|
| Dashboard keeps asking me to sign in | Session response and cookie | Check the origin, local HTTP cookie settings and stale responses. |
| Dashboard and chat disagree | Identical item, time and database | Compare the service rows to the tool output, then to the model's words. |
| A risk is visible with no explanation | Rank and analysis status | Was it selected? Did time expire? Did the provider or parser fail? |
| A proposal never appears | Audit events | Look for rejected parameters, an existing open proposal or a failed analysis. |
| Approval returns 409 | Latest action state | Another request may have decided it. Refresh before doing anything else. |
| New code passes locally but CI fails | CI versions and dependency pins | Compare the clean install to the local environment. See `09f2db0` for the SDK pin. |

**Design exercise.** A buyer asks for net reorder quantity. The existing PO amount is in dollars. You cannot subtract dollars from units. Add item IDs and remaining units per order line, handle partial receipts and cancellations, decide which delivery dates count, then test those rules in the service. Update the API, tool and frontend types together. Show both gross and net suggestions until the policy is understood. This is a proposed improvement.

## 15 · Rehearse the defense

| Study session | Read | Finish without looking |
|---|---|---|
| 1 · 30 min | Lessons 1–3 | Give the opening and draw the architecture. |
| 2 · 45 min | Lessons 4–5 | Calculate the Steel Brackets result and explain each SQL condition. |
| 3 · 40 min | Lessons 6–7 | Trace the same low-stock request through HTTP and MCP. |
| 4 · 60 min | Lessons 8–10 | Rank a risk and explain a stale or duplicate approval. |
| 5 · 45 min | Lessons 11–12 | Compare the two approvals and predict three test outcomes. |
| 6 · 40 min | Lessons 13–14 | State the regression, explain its limits and debug one symptom. |
| 7 · 30 min | This lesson and [interview practice](learning/16-interview-prep.md) | Record a five-minute defense, listen once and repeat it more simply. |

**Five minutes at the screen**

1. **0–1 min.** Explain the buyer's decision. Use the README screenshot for Industrial Bearings or use Steel Brackets from the test fixture. Stay with one dataset.
2. **1–2 min.** Show the source rows and calculate the suggestion. Point out the missing incoming-unit information.
3. **2–3 min.** Draw the two ways to reach a shared service. Show the read-only tool list and explain one permission check.
4. **3–4 min.** Show the ranking test and the conditional approval update. Explain the outcome if a delivery arrives first.
5. **4–5 min.** Present the evaluation table. Give one improvement, one regression and the next experiment you would run.

**For fifteen minutes**, spend the extra ten tracing a real test (three minutes), walking through the review failure paths (three), comparing the evaluation measures (two) and answering a proposed change such as partial deliveries (two).

### Final oral exam

Cover the right column. For each answer, name a file or a test that backs it up.

| Examiner asks | A defensible answer |
|---|---|
| Why use AI at all if the rules do the work? | I can ask a question in ordinary language and get an investigation across several records. The quantities and permissions are predictable enough to implement directly. |
| What still works if the provider is down? | Metrics, ranking and direct report generation use the database. Analysis can be unavailable and chat can fail. |
| Why doesn't every late order appear as a separate risk? | An inventory finding can already cover it. The separate overdue rule also has a stricter delay threshold. |
| Do you trust the model's confidence? | I check claims against records, look for missing information and leave consequential decisions to the operator. |
| Can a guest approve through a handcrafted HTTP request? | The server requires an operator even when the interface is bypassed. See the risk review API tests. |
| Why did the final draft result improve? | Code now constructs drafts from validated records. Nine drafts passed. I would need more matched cases to estimate how much that change generalizes. |
| What did you personally do, and where did you get help? | Name a business decision you made, the help you actually used and how you verified the result. Show a concrete test. Git history alone cannot answer this for you. |
| What would you fix first for real purchasing? | Establish stable item IDs and remaining inbound quantities, then test partial deliveries before letting a suggestion influence a real order. |

You are ready when you can close the guide, explain the difference between **25 units**, **$2,500** and **10 days**, trace the user action to a test, and state what the project still cannot know.
