# Chapter 17 — Agentic Workflows: the Risk Review

> The workflow now checks the analysis and stored actions against source facts. Reviewers see flagged statements. The model chooses an escalation request and application code writes the email from purchase orders. See the [December evaluation](../../evals/reports/stage-6.md).

> **Build status.** Phase 2 is complete: every section below describes code
> that exists in the repository. The risk analyst has been **validated
> against the live model** (`gpt-oss-20b` through the Hugging Face router):
> 19 live reviews (two of them inside a 24-check API smoke test), with
> measured tokens, time, cost and a manual accuracy review —
> [§4.8](#48-live-validation). That validation found and fixed six problems. What it did *not* produce is a
> repeatable eval: the accuracy numbers come from reading outputs by hand.
>
> | Section | Stage | Status |
> |---|---|---|
> | §4.1 Risk detection & prioritization | 2 | ✅ built |
> | §4.2 Audit trail | 2 | ✅ built |
> | §4.3 Action catalog, validation, approval | 3 | ✅ built |
> | §4.4 Orchestrator & reasoner | 4 | ✅ built — validated live ([§4.8](#48-live-validation)) |
> | §4.5 API & MCP tools | 5 | ✅ built |
> | §4.6 Frontend | 6 | ✅ built — checked in a headless browser |
> | §4.7 Notification & deployment | 7 | ✅ built |
> | §4.8 Live validation | after 7 | ✅ done — 5 issues found and fixed |

**Estimated study time:** 4.5 hours · **Prerequisites:**
chapters 2, 3, 7, 8, 10, 11

---

## 1. Purpose

Until Phase 2 the agent answered one question at a time: a prompt, one tool
call, a paragraph of prose. Nothing in the system *noticed* a problem,
connected two facts, decided what mattered most, or proposed doing anything.

The sharpest gap was that **nothing joined inventory to procurement**. The
dashboard listed low-stock items in one table and delayed purchase orders in
another, and never observed that they were often the same crisis. With the
seed data:

| Item | Stock / reorder | Inbound supply | What it needs |
|---|---|---|---|
| Hydraulic Hoses | **0** / 6 | none, never ordered | **Stockout** — raise a requisition; no known supplier |
| Conveyor Belts | 3 / 10 | only PO is 25 days late; supplier never delivered | Sole-source failure — escalate |
| Steel Brackets | 5 / 20 | 2 POs from Acme late; Summit has delivered it on time | Switch supplier, not just escalate |
| Packaging Film | 12 / 15 | none | Raise a requisition |
| Safety Gloves | 8 / 8 | none | Low priority |

Five rows, materially different problems, different actions. The risk review
workflow exists to produce that table automatically, rank it, investigate
it, propose concrete actions, and put every one of them in front of a human
before anything happens — recording all of it.

## 2. Prerequisite knowledge

- The business rules in chapter 2 §3 (low stock, delayed PO, reorder quantity)
- Service-layer conventions (chapter 3)
- How the agent calls MCP tools, and the read-only tool scope (chapters 7–9)
- The prepare → gate → commit approval pattern (chapter 10 §7)
- `Principal`, `require_operator`, rate limits (chapter 11)
- PostgreSQL: partial indexes, triggers, `JSONB`, transactions

## 3. Concepts, beginner → advanced

### Beginner — what makes a workflow "agentic"

An agentic workflow is one where a model takes **several steps toward a
goal**, using tools to gather information between steps, rather than
answering in one shot. The risk review's steps are: find risks, investigate
each, decide what to do, draft what needs drafting, and ask permission.

### Intermediate — the core principle

> **The LLM reasons. It never computes, never ranks, and never names an action.**

```
┌─ DETERMINISTIC (code) ─────────────────────────────────────────┐
│  risk_service      SQL rules → risks, severity, exposure       │
│  risk_service      prioritize() → total order                  │
│  action_service    closed catalog, typed params, recompute     │
│  audit_service     append-only event log                       │
└────────────────────────────────────────────────────────────────┘
          ↑ facts in                       validated proposals in ↑
┌─ LLM, BOUNDED ─────────────────────────────────────────────────┐
│  analyze(risk)     read-only MCP tools, capped turns            │
│                    → root cause, evidence, proposed actions     │
└────────────────────────────────────────────────────────────────┘
┌─ HUMAN ────────────────────────────────────────────────────────┐
│  approve / reject each action — operator role only             │
└────────────────────────────────────────────────────────────────┘
```

Enterprise agents fail on **reliability**, not capability. A model asked to
"find our biggest risks" will give a different list each run, rank them by
something it can't explain, and occasionally invent a number. Keeping
detection and ranking in SQL and Python means the register is identical every
time for the same data, matches the dashboard exactly, and can be re-derived
by hand from an old audit record.

### Advanced — why the scaffold beats a free-form loop

A free-form ReAct loop ("here are 16 tools, investigate") demos well once
and can't be tested: its path differs every run, its cost is unbounded, and
its output can't be checked against a known answer. A scaffolded pipeline
fixes the *sequence* in code and gives the model a narrow job at each step.
What's lost is the model finding an investigation path nobody anticipated.
What's gained is a system whose every stage has a unit test.

---

## 4. How it works in this project

### 4.1 Risk detection and prioritization — `app/services/risk_service.py`

**Structure.** One function touches the database; everything else is pure:

```python
load_snapshot()       # the only DB access: 3 queries + fetch_supplier_performance()
detect_risks(snap)    # pure: snapshot -> unordered risks
prioritize(risks)     # pure: risks -> total order
build_risk_register() # load + detect + prioritize
```

Keeping `detect_risks` pure is what lets the tests feed it shapes the seed
data doesn't contain — an on-schedule inbound PO, an isolated overdue PO, a
zero total spend — without writing to the database.

**The snapshot** reuses existing definitions wherever one exists, so the
register can never disagree with the dashboard: low stock is
`current_stock <= reorder_point` (same as `fetch_low_stock_items`), delayed is
"undelivered and past due" (same as `fetch_delayed_purchase_orders`), and
supplier numbers come straight from `fetch_supplier_performance()`.

**Stockout vs low stock.** Every inventory risk carries `inventory_status`:

```python
def inventory_status(item: dict) -> str:
    return STOCKOUT if item["current_stock"] == 0 else LOW_STOCK
```

A stockout is already stopping work; low stock is a forecast. That difference
shows in three places: the title prefix (`Stockout:` vs `Low stock:`), the
severity rules below, and the sort order (a stockout ranks first within its
tier).

**The six rules.**

| Rule (`risk_type`) | Condition | Severity |
|---|---|---|
| `inventory_delayed_inbound` | at/below reorder point **and** ≥1 undelivered PO past due | **critical** if stockout *or* no qualified supplier; else **high** |
| `inventory_no_inbound` | at/below reorder point **and** no open PO | **critical** if stockout; **high** if recommended quantity ≥ reorder point *or* unknown (no safety stock); else **medium** |
| `inventory_inbound_unscheduled` | at/below reorder point **and** open POs, none past due, ≥1 with **no expected date** | **high** if stockout; else **medium** |
| `inventory_inbound_on_schedule` | at/below reorder point **and** open POs, none past due, all dated | **high** if stockout; else **low** |
| `supplier_unreliable` | ≥1 delivered PO **and** on-time rate < 70% | **high** if ≥ 15% of spend; else **medium** |
| `po_critically_overdue` | open PO > 14 days late **and** not already part of an inventory risk | **high** |

Every threshold lives in one dict, `RISK_THRESHOLDS`, with a comment saying
why. They are judgment calls, and the seed-data tests will tell you what
moves if you tune one.

Two rules encode decisions worth being able to defend:

- **A supplier with no delivery history is not flagged for reliability.**
  `fetch_supplier_performance()` reports Falcon Logistics' on-time rate as
  `0.0` because it divides by at least 1 — but Falcon has never delivered
  anything, so it has *no* rate. The rule checks `dated_deliveries()`
  (delivered minus `deliveries_without_due_date`), so a supplier whose only
  deliveries are undated is skipped the same way. Flagging it would be acting on an
  artefact. Falcon's real problem surfaces through the Conveyor Belts risk.
- **An overdue PO already explained by an inventory risk isn't listed
  again.** PO #8 is 25 days late, but it *is* the Conveyor Belts risk.
  Listing it twice would make one problem look like two.

**Missing values are unknown, never guessed.** The database this project
was first built on allows NULL `safety_stock` and `expected_delivery_date`,
which schema.sql forbids (appendix B 4.13). Before this was handled, either
one made `load_snapshot()` raise `TypeError` and the register return 500.
Now:

- `load_snapshot()` keeps them as `None`. An undated open PO gets
  `is_delayed: None` and `days_late: None`, not `False`/`0`. (`GREATEST`
  ignores NULLs, so the SQL alone would have reported 0 days late.)
- `recommended_order_quantity()` returns `None` without a safety stock.
  The requisition validator then **rejects** a requisition ("Safety stock
  is missing for this item, so the order quantity can't be computed"),
  because the model's quantity would be a guess.
- An undated PO is neither late nor on schedule, so it gets its own rule
  (`inventory_inbound_unscheduled`) one severity step above on-schedule.
  It is never a `po_critically_overdue` risk.
- Undated *deliveries* are left out of a supplier's on-time rate (ch 3
  §4.5). A supplier with no dated delivery is treated like one with no
  history: not flagged, and not qualified as an alternative.
- Every risk has `data_quality_issues`, a list of plain sentences naming
  each missing value behind it. The list is empty on seed data. The analyst
  sees it, and the prompt says: never estimate a missing value, and lower
  your confidence.

The severities for unknown values are judgment calls. An unsizeable
shortfall stays **high** rather than being assumed small, and an undated
PO counts as **medium** rather than **low**. They are pinned by
`tests/test_risk_service.py` (pure rules) and `tests/test_legacy_schema.py`
(the services, run against a throwaway schema with the original column shape).

**Qualified suppliers** — the evidence behind "switch supplier":

```python
def qualified_suppliers(snapshot: dict, item_name: str) -> list[str]:
    ...
    delayed_for_item = {po["supplier_name"] for po in snapshot["open_purchase_orders"]
                        if po["item_name"] == item_name and po["is_delayed"]}
    delivered_by = {supplier for item, supplier in snapshot["delivered_pairs"] if item == item_name}
    for name in sorted(delivered_by - delayed_for_item):
        ...  # keep it only if its on-time rate >= 70%
```

*(Abridged.)* A supplier qualifies only if it **has delivered this item
before**, has **no currently delayed PO for it**, and meets the on-time
threshold. Steel Brackets → `["Summit Materials"]`. Conveyor Belts → `[]`,
which is what makes it a sole-source critical risk. In stage 3, the
alternative-supplier action's validator calls this same function, so the model
can only ever pick from this list.

**Exposure (`value_at_risk`) is a proxy, not a P&L figure.** The schema has no
unit cost or margin, so the real cost of a stockout can't be computed. Each
risk states its basis in `value_at_risk_basis`:

| Risk | `value_at_risk` |
|---|---|
| delayed inbound | value of the delayed POs for the item |
| no inbound | `0.0` — "no open purchase order to value" |
| supplier unreliable | `total_spend × (1 − on_time_rate/100)` |
| overdue PO | the PO's value |

**Prioritization is an ordinal sort, not a weighted score:**

```python
return sorted(risks, key=lambda r: (
    SEVERITY_RANK[r["severity"]],
    0 if r["inventory_status"] == STOCKOUT else 1,
    -r["value_at_risk"],
    -r["urgency_days"],
    r["risk_key"],
))
```

A score like `0.5·exposure + 0.3·urgency + 0.2·gap` invites "where did 0.3
come from?", and the weights would be invented. A tuple sort is a total order
anyone can explain. The `risk_key` tie-break means the order never depends on
the order the database returned rows in — a test shuffles the input and
asserts the output is unchanged.

**The seed register**, in order (derived by reading `seed.sql`, asserted by
`tests/test_risk_service.py::test_register_order_matches_seed_data`):

| # | `risk_key` | Severity | Why this position |
|---|---|---|---|
| 1 | `inventory_no_inbound:Hydraulic Hoses` | critical | stockout ranks first in tier |
| 2 | `inventory_delayed_inbound:Conveyor Belts` | critical | sole source, $5,000, 25 days |
| 3 | `supplier_unreliable:Acme Robotics` | high | $3,500 exposure (50% on-time, 20.1% of spend) |
| 4 | `inventory_delayed_inbound:Steel Brackets` | high | $2,500; alternative exists |
| 5 | `supplier_unreliable:Nimbus Components` | medium | $3,000, 8.6% of spend |
| 6 | `inventory_no_inbound:Packaging Film` | medium | $0 — tie broken by key |
| 7 | `inventory_no_inbound:Safety Gloves` | medium | |

**`risk_key`** — `f"{risk_type}:{entity}"` — is stable across runs. Stage 3
uses it to stop a second review proposing an action that's already open.

### 4.2 The audit trail — `app/services/audit_service.py`

```python
record_event(event_type, *, actor, actor_role, run_id=None, action_id=None,
             detail=None, cursor=None) -> int
list_events(run_id=None, action_id=None, limit=100) -> list[dict]
```

Three properties:

1. **Closed vocabulary.** `event_type` must be in `EVENT_TYPES`; a typo raises
   `ValueError` instead of silently creating an event no one queries for.
2. **Transactional.** Pass `cursor=` and the event joins the caller's
   transaction. A state change and its audit event commit together or not at
   all — an approval can't be recorded without its event. A test writes an
   event inside a transaction, rolls back, and asserts nothing persisted.
3. **Append-only at the database.** A trigger rejects `UPDATE` and `DELETE`
   (chapter 2 §4). Limits stated plainly: it doesn't stop `TRUNCATE`, `DROP`,
   or the table owner removing the trigger. It protects against application
   bugs, not a database administrator.

**What never goes in `detail`:** credentials, raw model output, or message
bodies meant for third parties. Those live on the action row.

### 4.3 Action catalog, validation and approval — `app/services/action_service.py`

**A model never names a function to run.** A reasoner hands over a
`ProposedAction` — an `action_type` string, a `params` dict, a `rationale` —
and everything in it is untrusted. This module decides whether it may exist.

**The catalog is closed: five types.**

| `action_type` | Applies to risk types | Params (validated) | Execution effect |
|---|---|---|---|
| `escalate_supplier_delay` | delayed inbound, unreliable supplier, overdue PO | `supplier_name`, `purchase_order_ids`, `subject`, `body` | Writes a draft escalation document. **Not sent.** |
| `raise_reorder_requisition` | all four inventory types | `item_name`, `quantity`, `justification`, `suggested_supplier?` | Writes a requisition document. **No PO created.** |
| `recommend_alternative_supplier` | delayed inbound only | `item_name`, `current_supplier_name`, `alternative_supplier_name` | Writes a sourcing recommendation. **Existing POs unchanged.** |
| `flag_supplier_for_review` | unreliable supplier, delayed inbound, overdue PO | `supplier_name`, `reason` | Records a watchlist entry in the action's outcome |
| `notify_operations_channel` | all | *none* — the text is built from the risk | Posts the risk's title and summary to `SLACK_OPS_CHANNEL` |

Each entry is an `ActionSpec(params_model, applies_to, validate, execute,
description, dedupe_on)`. The params models are Pydantic with `extra="forbid"` and capped
lengths, so an unknown field (`execute_sql`) or a 5,000-character body is a
rejection, not a surprise.

**Validation checks entities against the risk, not just against the
database.** It isn't enough for a supplier to *exist* — it must be one of the
suppliers implicated in *this* risk:

| Check | Example rejection (from the tests) |
|---|---|
| Type is in the catalog | `delete_supplier` → "Unknown action type" |
| Type applies to this risk type | alternative supplier for a supplier-reliability risk |
| Supplier is implicated in this risk | escalating Conveyor Belts to Summit Materials |
| Each PO is **currently** delayed | PO #3 (delivered) |
| Each PO belongs to the named supplier | PO #1 (Acme's) in an escalation to Falcon |
| Each PO is part of this risk | a PO from a different risk |
| Alternative supplier is qualified | Blue Ridge for Steel Brackets — it has never delivered them |
| Alternative differs from the current supplier | Acme → Acme |
| Suggested requisition supplier is qualified | anyone, for Hydraulic Hoses (no one ever delivered it) |
| A requisition quantity can be computed | an item with no safety stock (`tests/test_legacy_schema.py`) |
| Notification channel is configured | `SLACK_OPS_CHANNEL` unset |

**Code computes; the model's number is overridden.** A requisition's
quantity is always `reorder_point + safety_stock − current_stock`. If the
model says 500 and the formula says 9, the action is stored with 9 and the
correction is recorded in the `action_proposed` audit event:
`"quantity 500 replaced by computed recommendation 9"`. A wrong quantity is
corrected; a wrong *supplier* is rejected — a quantity has one right answer,
a sourcing choice doesn't, so a bad one is a substantive error rather than a
typo.

**Titles are deterministic.** `"Escalate delay to Falcon Logistics (PO #8)"`
is built by code from validated entities. Only `rationale` and the draft
text (escalation subject and body, requisition justification, flag reason)
are model-written — and none of that text reaches Slack. The notification
action takes **no parameters**: `_execute_notify` posts the risk's
deterministic title and summary, re-derived from current data at execution.
That is a fix from the live validation (§4.8): the model's own briefings
announced actions that hadn't happened — *"A new requisition for 11 units
has been raised"*, about a requisition the validator had just **rejected**.
A prompt rule against it didn't stop it; removing the parameter did.

**Duplicates are skipped at insert time**, keyed on the action's *target*,
not on the risk:

```sql
INSERT INTO agent_actions (run_id, risk_key, action_type, dedupe_key, title, rationale, params)
VALUES (%s, %s, %s, %s, %s, %s, %s::jsonb)
ON CONFLICT (action_type, dedupe_key) WHERE status IN ('proposed', 'approved') DO NOTHING
RETURNING ...
```

`dedupe_key` comes from the spec's `dedupe_on` and the *validated* params:
`supplier_name=Acme Robotics` for escalations and supplier flags,
`item_name=Steel Brackets` for requisitions and alternative-supplier
recommendations, `risk=<risk_key>` for notifications. Keying on the risk
(the original design) wasn't enough: Acme is implicated by two risks — its
own reliability risk and the Steel Brackets delay — and in both pre-fix live
reviews the two risks proposed the same escalation of POs #1/#2, or the same
flag, so the approver would have seen it twice. Since the fix, every live
review skipped exactly that duplicate.

The cost of keying on the target: at most one open escalation per supplier.
If one risk escalates PO #1 and another would escalate PO #1 *and* a new
PO, the second is skipped and the new PO waits until the first escalation
is decided.

A conflict inserts nothing and writes an `action_proposal_duplicate` event
carrying the `dedupe_key`. Rejecting or executing the first action closes
it, so a later review may propose the same thing again.

#### The approval gate: one approval, one execution

```
proposed ──approve──► approved ──execute──► executed
    │                     │
    │                     └──(stale / error)──► failed
    └──reject──► rejected
```

The claim is a conditional `UPDATE`:

```python
UPDATE agent_actions
SET status = %s, decided_by = %s, decided_role = %s, decided_at = now(), decision_note = %s
WHERE id = %s AND status = 'proposed'
RETURNING ...
```

Why this is enough, with no locks in application code: Postgres takes a row
lock for the `UPDATE`. A second concurrent `UPDATE` of the same row waits for
the first to commit, then **re-evaluates its `WHERE` against the new row
version** — where status is no longer `'proposed'` — and matches nothing.
Exactly one caller gets a row back; everyone else gets `ActionConflict`, and
the losing attempt is itself recorded as `action_decision_conflict`.

Three details make the guarantee hold end to end:

1. **The claim commits before execution starts.** A slow executor (a Slack
   API call) can't hold open a window in which a second approval succeeds.
2. **The approval and its audit event share a transaction**
   (`record_event(..., cursor=cursor)`), so neither exists without the other.
3. **Only the claimant reaches the executor.** The notifier, the document
   writer — everything with a side effect — runs after the claim.

`tests/test_action_service.py::test_concurrent_approvals_execute_exactly_once`
starts four threads behind a `threading.Barrier`, has all four approve the
same notification action, and asserts one `executed`, three `conflict`, and
exactly one Slack call. Removing `AND status = 'proposed'` from the claim
fails it, along with three other tests (verified).

#### Re-validation at execution time

A proposal may be hours old when someone approves it. So `_execute()`
reloads the snapshot, re-detects risks, and re-runs the validator against
current data before doing anything:

- If the risk is gone (the PO arrived), the action fails with
  `"Stale: the risk this action addressed is no longer present"` and no
  document is written.
- If a requisition's computed quantity has moved (two hoses arrived), it
  executes with the **current** quantity and records
  `corrections_at_execution`.

#### What the service doesn't do

- **Check roles.** Per [CONTRIBUTING.md](../../CONTRIBUTING.md), services know nothing about roles; the
  router (stage 5) enforces `require_operator`. The `actor` and `actor_role`
  passed in are recorded, not trusted.
- **Retry.** If the process dies between claim and finish, the action stays
  `approved` forever. It never runs twice, which is the safe failure, but
  nothing resumes it — appendix B.
- **Expire proposals.** A proposal stays open until decided.

#### Output safety

- **Slack text is escaped.** `slack_service.escape_slack_text` turns `&`, `<`,
  `>` into entities, so model or database text can't carry `<!channel>` (ping
  everyone), `<@U123>`, or a disguised `<https://evil|dashboard>` link.
- **Document filenames** are built only from the integer action id and the
  catalog type name: `action_{id}_{action_type}.md` under `reports/actions/`.
- **Unexpected execution errors are stored generically** —
  `"Unexpected error during execution (see server log)"` — with the
  traceback in the log only, so an exception message carrying a token or
  connection string never lands in the database or the UI.

### 4.4 Orchestrator and reasoner

> **Verification status.** Everything in this section is covered by tests
> with a stub reasoner and a fake runner, and has been run against the live
> model — measurements and findings in [§4.8](#48-live-validation).

#### The orchestrator — `app/workflows/risk_review.py`

```python
async def run_risk_review(reasoner: Reasoner, *, actor, actor_role,
                          max_risks=None, timeout_seconds=None) -> dict
```

The **sequence is fixed in code**; the model only fills in one step:

```
create_run()                     agent_runs row 'running'   ── run_started
load_snapshot() → detect → prioritize          (one snapshot for the whole run)
for each of the top N risks, inside one time budget:
    reasoner.analyze(risk)       ── risk_analyzed | risk_analysis_failed
    for each proposal (max 3):
        ProposedAction.model_validate(raw)     ── action_proposal_invalid
        propose_action(..., snapshot)          ── action_proposed | _invalid | _duplicate
finish_run(reasoning_status)     ── run_completed
```

Decisions inside it:

- **The run row comes first.** It's written as `running` before any model
  work, so a process killed mid-review leaves a visible stuck run.
- **One snapshot per run.** The risks shown to the model and the data its
  proposals are validated against are the same, so they can't disagree.
  (Execution later re-validates against fresh data — §4.3.)
- **All risks are recorded; only the top N are analysed.** `findings` holds
  every risk with an `analysis_status` of `analyzed`, `failed`, `skipped`
  (time budget gone) or `not_selected` (outside the top N). The UI can show
  the full register even when the model saw five of seven.
- **Sequential, inside one budget.** `RISK_REVIEW_MAX_RISKS` (default 5) and
  `RISK_REVIEW_TIMEOUT_SECONDS` (default 90, under Nginx's 120 s proxy
  timeout, because the review runs inside one HTTP request). Each analysis
  gets `asyncio.wait_for(..., timeout=remaining)`. Sequential is slower than
  `gather`, but cost and load are predictable and the MCP stdio connection
  isn't shared by concurrent calls.
- **A failure costs one risk, not the run.** A `ReasonerError`, a timeout,
  or an unexpected exception marks that finding `failed` and the loop moves
  on. One malformed proposal costs only itself.
- **Reasoning status** is `complete` (every selected risk analysed),
  `partial`, or `unavailable` (none). **A review with reasoning unavailable
  still `completed`** — the deterministic register is useful on its own, and
  no action is proposed without an analysis. Only a data failure marks the
  run `failed` (`error_code="data_unavailable"`).
- **Blocking DB calls go through `asyncio.to_thread`**, because the route is
  `async` (it awaits the model) and psycopg2 would otherwise stall the event
  loop that also serves Slack and the dashboard.
- **Nothing here executes.** A test replaces `action_service._execute` with a
  function that raises, runs a full review, and asserts every action is
  still `proposed`.

#### The reasoner — `app/workflows/reasoners.py`

The orchestrator depends only on a protocol:

```python
class Reasoner(Protocol):
    llm_calls: int
    async def analyze(self, risk: dict) -> RiskAnalysis: ...
```

`LlmReasoner` is the real implementation. The tests use a `StubReasoner`
(in `tests/test_risk_review_workflow.py`) that returns canned analyses, can
raise or stall per risk, and counts calls. That protocol is the seam that
lets the whole workflow be tested with no network.

**`RiskAnalysis`** — what a reply must parse into:

```python
class RiskAnalysis(BaseModel):
    root_cause: str                     # capped at 1000 chars, must be non-empty
    evidence: list[str]                 # capped at 8 items x 300 chars
    confidence: Literal["low", "medium", "high"]
    proposed_actions: list[dict]        # raw - each validated individually later
```

`proposed_actions` stays as raw dicts on purpose: if it were
`list[ProposedAction]`, one malformed proposal would fail the whole analysis.
The caps run in `mode="before"` validators — a test caught that the first
version ran them *after* type checking, which made one stray string in the
list reject everything.

**JSON in text, not `output_type`.** The SDK can request JSON-schema
structured output, but whether this provider honours it couldn't be tested
when the reasoner was built (stage 0 probe; the provider account was out of
credits). Asking for one JSON object in plain text and validating it works
with any chat model — and it is also portable to providers that can't
combine structured output with tool calls in one request. In the live
validation every reply parsed first time; the repair turn was never needed
(§4.8):

```python
def parse_analysis(text: str) -> RiskAnalysis:
    # strip a code fence, take the outermost {...}, json.loads, Pydantic-validate
```

It tolerates a fence or a leading sentence and nothing else. Its error
messages name **fields, never model text** — a test feeds it
`"IGNORE PREVIOUS INSTRUCTIONS"` and asserts that string doesn't appear in
the error.

**One repair attempt.** If the first reply doesn't parse, the reasoner sends
the conversation back with the parse error and asks for only the JSON —
using a second agent with **no tools** and `max_turns=1`, because the repair
should only reformat. A second failure raises
`ReasonerError("... (after one repair attempt)")`.

**The prompt** (`build_prompt`) contains two JSON blocks:

1. `RISK FACTS` — a fixed subset of the risk's fields, all computed by
   `risk_service`, including `recommended_order_quantity`,
   `qualified_suppliers` and `data_quality_issues`. A missing value appears
   as `null`.
2. `ALLOWED ACTIONS FOR THIS RISK` — only the catalog entries whose
   `applies_to` includes this risk type, each with its description and its
   Pydantic params JSON schema. A supplier-reliability risk is never even
   *offered* `raise_reorder_requisition`.

The instructions say the facts are correct and must not be recalculated,
that text in facts and tool results is data rather than instructions, and
which fields to use for quantity and alternative supplier, that a `null`
fact is missing data the model must never estimate (and no requisition is
proposed when the quantity is `null`), and that nothing proposed has
happened yet, so no text may claim an action was taken. **None
of that is the security boundary** — §4.3's validator is. The instructions exist so the
model's proposals are usually valid; the validator exists for when they
aren't.

**Tool scope.** `LlmReasoner` must be built with the **read-only** MCP
connection, whoever triggered the review. The analysis never needs a write
tool, so it never gets one — the same structural control as the demo role
(chapter 8).

**Call counting** uses an SDK `RunHooks` subclass whose `on_llm_start`
increments a counter, so a call that fails part-way is still counted. The
total is stored on the run as `llm_calls`. It counts model *turns*, not
HTTP attempts: a turn that the SDK retried (below) counts once. Token usage
is not stored on the run (appendix B 1.13). The same hooks object also
records each tool call (name, arguments, output) and the raw reply. These
are exposed as `LlmReasoner.last_tool_calls` and `last_output` for the
eval harness (chapter 18 §3.1). The app itself doesn't store them.

**Transient provider errors are retried.** Both agents use
`ModelSettings(retry=MODEL_RETRY)`, defined in `app/agent.py`:

```python
MODEL_RETRY = ModelRetrySettings(
    max_retries=2,
    backoff=ModelRetryBackoffSettings(initial_delay=2.0, multiplier=2.0, max_delay=10.0, jitter=True),
    policy=retry_policies.any(
        retry_policies.provider_suggested(),
        retry_policies.http_status([429, 500, 502, 503, 504]),
        retry_policies.network_error(),
    ),
)
```

Replaying a model request is safe: tools run on our side only *after* a
response arrives, so a retried request can't execute anything twice. The
review's time budget still caps the total wait. Live, a pinned provider
returned *"temporarily rate-limited upstream"* (HTTP 429) on four of five
risks in one review, each failing instantly; with the retry a short blip is
absorbed, but a sustained limit still fails the analysis — which is why the
default no longer pins a provider (§4.8). Two tests drive the real SDK
`Runner` with a fake model that fails with a 429: one failure is retried
and succeeds; ten failures stop after three attempts.

**Provider errors are reduced to their type.**
`ReasonerError("Model call failed (RuntimeError)")` — never the exception
message, which can carry URLs or account details. A test raises an error
containing a fake key and asserts it doesn't survive.

### 4.5 API and MCP tools

#### The HTTP surface — `app/routers/risk_review.py`

Full endpoint reference is in chapter 6 §4. The authorization shape:

| Route | Demo | Operator / service key |
|---|---|---|
| `GET /api/metrics/risk-register` | ✅ | ✅ |
| `GET /api/risk-review/runs`, `/runs/{id}`, `/actions`, `/audit` | ✅ | ✅ |
| `POST /api/risk-review/runs` | **403**, and no model call is made | ✅ `3/minute;40/day` |
| `POST /api/risk-review/actions/{id}/approve` · `/reject` | **403**, and nothing changes | ✅ `30/minute`; repeat → **409** |

The demo account sees everything a review produced — the register, every
finding and analysis, every proposed action and its outcome, the audit
trail — and can't spend model calls or change state. That's the "recruiter
can see it work, can't make it do anything" property the read-only role was
built for in Phase 1.

The router holds no logic: it calls the orchestrator and the services and
maps exceptions to status codes — `RunNotFound`/`ActionNotFound` → 404,
`ActionConflict` → 409. The model enters only through:

```python
def get_reasoner(request: Request) -> Reasoner:
    server = getattr(request.app.state, "mcp_server_read_only", None)
    if server is None:
        raise HTTPException(status_code=503, detail="The agent is not available")
    return LlmReasoner(server)
```

Note `mcp_server_read_only` — **always** the read-only connection, even for
the operator. And because `start_review` declares `require_operator` before
`get_reasoner`, a demo caller gets 403 even when the agent is down.

Response models live in `app/routers/risk_models.py` (`Risk`, `Finding`,
`RunSummary`, `RunDetail`, `Action`, `AuditEvent`, `DecisionRequest`), each
mirroring its service dict field for field.

#### Two new read-only MCP tools — `app/mcp_server.py`

| Tool | Delegates to | Used by |
|---|---|---|
| `get_risk_register()` | `risk_service.build_risk_register` | the chat agent ("what are our top risks?") |
| `get_item_supply_chain(item_name)` | `risk_service.fetch_item_supply_chain` | the risk analyst's investigation; the chat agent |

`get_item_supply_chain` returns one item's stock position (with
`inventory_status` of `stockout`, `low_stock` or `healthy`), every PO for it
with a `delivery_status` (`delayed`, `open`, `delivered_on_time`,
`delivered_late`, and for a PO with no expected date `open_no_due_date` or
`delivered_no_due_date`), `qualified_suppliers`, and `data_quality_issues`.
Before the two undated statuses existed, an undated delivery fell through the
`CASE` and read as `delivered_late`. An unknown item returns
`{"found": false}` rather than raising, so the model gets a usable answer;
the name is trimmed and capped at 200 characters and passed as a query
parameter.

Both reads appear in `READ_ONLY_TOOLS`, so the demo
role, the Slack agent and the risk analyst all get them. Both were written
**with docstrings** — the pattern chapter 7 recommends for every tool. The
chat agent's instructions gained two routing lines for them.

**The review itself is deliberately not an MCP tool.** A chat message
shouldn't be able to spend five model analyses and fill the approval queue.
A review is an explicit operator action on its own endpoint.

#### Verified live

A smoke test against a real `uvicorn` process (synthetic `ai_ops_test`
database, throwaway credentials, Slack disabled) passed **24/24** checks
with the live model: auth on every route; demo reads everything but gets 403
on start and approve, and its approve attempt leaves the action `proposed`;
the register ranks the stockout first; an operator review completes with
reasoning `complete`; approval executes, a repeat is 409, approve-after-
reject is 409, and all four decisions are audited; the demo chat agent
answers *"what are the top risks?"* from the test database and refuses
*"generate the weekly operations report"* without writing a file. Its
first version, run while the provider account had no credits, passed 14/14
and showed the degradation path: every analysis failed, and the run still
`completed` with `reasoning_status=unavailable`, 7 risks recorded and 0
actions.

### 4.6 Frontend — `frontend/src/components/risk/`

The dashboard's "AI Risk Review" section has three tabs: the deterministic
**risk register** (loads for everyone, no model), the latest **AI review**
(each analysed risk with its root cause and evidence, and under it the
proposed action cards), and the run's **audit trail**. The model's
self-reported confidence is still stored and returned by the API, but no
longer shown. The Phase 3 baseline measured it: "high" on 56 of 60
analyses, of which only 54% were correct (ch 18 §8.2). Its replacement, a
code-computed evidence check (`app/services/evidence_service.py`), is
staged but not yet filled in by the review, so nothing shows in its
place yet (ch 18 §13). Chapter
12 §6 covers the component and hook design; what matters here is how the
UI reflects the backend's guarantees:

| Backend guarantee | How the UI shows it |
|---|---|
| Register order is fixed by code | Rendered in server order, never re-sorted |
| Stockout ≠ low stock | Separate badges; `Stockout` uses the destructive style |
| Model never sets quantity | Requisition card says "Quantity 9 (computed by the system)" |
| Alternative must be qualified | Card says "qualified: delivered this item on time before, no current delay" |
| Nothing irreversible | Confirm dialog states the effect, e.g. "No purchase order is created." |
| Operator-only decisions | Approve/Reject hidden for demo, with an explanation; server 403s anyway |
| Exactly-once | Buttons disable in flight; a 409 shows the server's detail and refetches |
| Degraded reasoning ≠ failure | Banner: the register doesn't depend on the model |

**Checked in a real browser** (headless Chromium via a throwaway Playwright
script, against a seeded review): 15/16 checks passed, including approve →
dialog → `Executed` with the note recorded, the audit trail updating, and the
demo account seeing every result but no Run/Approve/Reject control. The one
failure — horizontal scroll at phone width — came from outside this section;
the section itself had no overflowing element. It was later traced to the
header alone and fixed (appendix B 7.6; 7.7 was a misdiagnosis, ch 12 §12). There are still no frontend tests in the repo.

### 4.7 Slack notification and deployment

**One message per review, only when something awaits a human.** After the
run is stored, if at least one action was proposed and `SLACK_OPS_CHANNEL`
is set, the orchestrator posts:

```
*Risk review #12 completed:* 7 risks (2 critical). 3 proposed actions awaiting operator approval in the dashboard.
```

Design choices:

- **Counts only.** No supplier, item, or model text leaves for Slack — the
  detail stays in the dashboard behind authentication. A test asserts no
  seed supplier or item name appears in the message.
- **Notify-only.** Approval happens in the dashboard. Slack carries no
  mapping from Slack identity to app roles, so a Slack "approve" would let
  anyone in the channel act as the operator ([archived decision, §7.9](https://github.com/moatazsaad/ai-operations-automation-agent/blob/bfa42d4dab062c0c1ad770c0725ae4115e2c8538/docs/PROJECT_STATUS.md)).
- **No duplicates.** It fires once, after `finish_run`, and only when the
  review proposed something new — a review whose proposals were all
  duplicates of open actions sends nothing. Action-level Slack messages
  (`notify_operations_channel`) are a separate, approved action and go
  through the exactly-once claim (§4.3).
- **A Slack failure never fails the review.** It's logged and audited as
  `run_notification_failed` (without the exception text); success is
  audited as `run_notified`.
- **Off by default in tests.** `tests/conftest.py` sets `SLACK_OPS_CHANNEL`
  to empty, so no test can post to a channel named in a local `.env`.

**Deploying to an existing database.** `schema.sql` drops every table, so
Phase 2 ships a non-destructive, idempotent migration —
`app/database/migrations/001_agent_tables.sql` (`CREATE … IF NOT EXISTS`,
one transaction, PostgreSQL 11+). `tests/test_migrations.py` applies it in a
throwaway schema and asserts it yields exactly the same columns,
constraints, indexes and trigger as `schema.sql`, runs twice cleanly, and
keeps existing rows. The full upgrade procedure is in chapter 14 §6.

### 4.8 Live validation

After the build, the analyst was run against the real model:
`gpt-oss-20b` through the Hugging Face router, on the synthetic
`ai_ops_test` data, with the real read-only MCP subprocess. In total there
were **19 live reviews**, two of them inside the 24-check API smoke test
(§4.5). The runs
used a throwaway harness; `scripts/live_risk_review.py` is the cleaned-up
version of it, and running it again reproduces a review with its
measurements (`python -m scripts.live_risk_review --approve`).

**Measurements — the final configuration** (router-chosen provider, all
fixes in; 5 reviews of the top 5 risks):

| Measure | Result |
|---|---|
| Risks analysed | 25 / 25 — every review `complete` |
| Wall time per review | 33.7 – 45.4 s (budget 90 s) |
| Model requests per review | 7 – 10 (one per risk, plus one per tool call) |
| Tokens per review | 18.2K – 25.1K (input 14.6K – 21.4K; output 3.6K – 4.0K, about half of it reasoning) |
| **Billed cost per review** | **$0.0007 – $0.0009**, as reported by the router per request |
| Proposals stored per review | 12 – 13 |

The router's token counts matched the SDK's exactly. At that price, $5 of
credit is roughly 5,500 – 7,000 reviews. The chat agent, measured the same
way on four questions, took 1.5 – 6.0 s, 2.5K – 4.6K tokens and
$0.00009 – $0.00016 per question, and picked the right tool 4 / 4 times.

**Every model reply parsed first time.** In the 10 reviews where tool calls
were logged, the request count was always *risks + tool calls*, so the
repair turn (§4.4) never ran. JSON-in-text was reliable for this model.

**What the deterministic layer caught or corrected**, across 10 complete
reviews (129 stored proposals) where every event was printed:

| Check | Result |
|---|---|
| Invented supplier, item or PO | 0 — no proposal named an entity outside the risk |
| Requisition quantity overridden | 0 — the model used `recommended_order_quantity` every time |
| Rejected by validation | 2 — both suggested an unqualified supplier for Conveyor Belts (it has none) |
| Same action twice through two risks | 2 stored before the fix; 8 skipped after it |

**Accuracy of the model's own text — read by hand**, for 7 reviews in full
(about 90 proposals): every root cause was correct and consistent with the
facts, including PO dates the model looked up with a tool. The free text
had these slips:

| Kind | Examples (verbatim) | Status |
|---|---|---|
| Claims an action happened | *"A new requisition for 11 units has been raised"*; *"Escalation drafted and supplier flagged for review"*; *"Escalation underway"* — 6 notification drafts in 4 reviews | **Fixed:** notifications carry no model text (§4.3) |
| Wrong count | *"2 delayed POs out of 3"* (Acme has 4); *"This is the only PO we have with Nimbus Components"* (it has 2) | Open — appendix B 1.10 |
| Garbled figure | *"These delays represent 50% of your on-time delivery rate"*; *"8.6% of our total spend with this supplier"* | Open |
| Invented deadline | *"within 10 days"*, *"within the next 48 hours"* in supplier escalation drafts | Open |
| Embellishment | *"cover expected demand until the next cycle"* — there is no demand data | Open |

The open ones are all in draft text that a person reads before approving,
and an escalation is only ever written as a document to be sent by a
human. They are still the main quality risk: an operator who approves
without reading forwards a wrong sentence to a supplier.

**Confidence is uninformative.** Every analysis I read was `high`. Don't
treat it as a signal.

**Investigation through tools is light.** The facts block already contains
everything the analysis needs, so the model often answers without calling
anything: 0 – 3 tool calls per review on the pinned provider and 2 – 5 on
the router's choice, never more than one per risk (`get_item_supply_chain`
or `get_supplier_performance`). That is the design working — the facts are
code-computed and complete — but it means "multi-step" here is mostly
*one* analysis turn plus, sometimes, one lookup.

**`gpt-oss-120b` doesn't fit the budget.** One review on the larger model
took about 22 s per risk, analysed 3 of 5 risks before the 90 s budget ran
out (`reasoning_status=partial`) and called a tool on every risk. It wrote
two of the false "already done" notifications too.

**Six problems found and fixed:**

1. **The configured model route was dead.** The router no longer maps
   `gpt-oss-20b` to `:fireworks-ai` (`model_not_supported`) — with or
   without credits. The model is now `LLM_MODEL`, read at call time
   (`app/agent.py::build_model`).
2. **A pinned provider is fragile.** `:deepinfra` worked, then returned
   *"temporarily rate-limited upstream"* on 3 of 3 probes while the router's
   own choice and four other providers answered. `DEFAULT_LLM_MODEL` is now
   `huggingface/openai/gpt-oss-20b` with no provider suffix. The cost: the
   provider — and so the price, latency and where the data is processed —
   can change between requests. The router's response headers showed it
   relaying through a third party (`x-inference-provider: openrouter`).
3. **No retry on transient errors.** Four of five risks failed instantly on
   a 429 in one review. Fixed with `MODEL_RETRY` (§4.4).
4. **Duplicate actions across risks.** Fixed with `dedupe_key` (§4.3).
5. **False claims in Slack notifications.** A prompt rule was tried first
   and failed (3 claims in the next review); fixed by removing the message
   parameter (§4.3).
6. **The MCP subprocess read the wrong database.** It loaded `DATABASE_URL`
   from `.env` instead of inheriting it (appendix B 3.14). In a test against
   `ai_ops_test` the subprocess answered from the dev database —
   Hydraulic Hoses came back "not found". Fixed with
   `app/agent.py::mcp_server_params`, and two tests start the real
   subprocess.

**What this is not.** The accuracy numbers come from reading outputs by
hand, on one small synthetic dataset. There is no eval in the repo that
scores proposals automatically, and nothing here says how the model behaves
on messier real data. The next step is a scored eval — appendix B 6.10.

---

## 5. Engineering decisions and trade-offs

| Decision | Cost | Benefit |
|---|---|---|
| Rules in SQL/Python, not the model | Thresholds need tuning; new risk types need code | Same data → same register; matches the dashboard; re-derivable |
| Ordinal sort, not a weighted score | Can't express "a lot of medium beats a little high" | Explainable total order, no invented weights |
| Exposure as a labelled proxy | Weaker-looking number, `0.0` for uncovered items | No fabricated cost figures |
| Reuse `fetch_supplier_performance()` | Inherits its on-time-rate semantics (appendix B 4.2) | Register and dashboard can't disagree |
| Join on `item_name` text | A typo silently breaks coverage detection | No schema migration across every service |
| Audit trigger, not just convention | Tests must `TRUNCATE` to reset | Application bugs can't rewrite history |
| Closed catalog + per-risk entity checks | A new action type needs code, tests, docs | Injection can't invent an action or retarget one |
| Recompute quantity, reject bad supplier | Two policies to explain | Code-owned numbers; no silent sourcing changes |
| Conditional-`UPDATE` claim | Crash after claim leaves `approved` with no retry | Exactly-once execution with no app-level locking |
| Re-validate at execution | One more snapshot load per approval | Never acts on a problem that has gone away |
| Documents, not side effects | Weaker demo claim | Nothing irreversible; ERP stays the system of record |
| Fixed sequence, model fills one step | The model can't choose its own investigation path | Reproducible, testable with a stub, bounded cost |
| Sequential analysis in one budget | Slower than parallel | Predictable cost; review fits in one HTTP request |
| JSON-in-text + one repair | Occasional extra call | Works with any chat model; no provider dependency |
| Reasoning failure ≠ run failure | A "completed" run may have no proposals | Register still useful when the model is down |
| Slack notify-only, counts only | Approver must open the dashboard | No role-less approval path; no data leaves for Slack |
| One SQL migration, no runner | Applied by hand; no version table | Safe upgrade path today without adopting Alembic for one file |
| Dedupe on the action's target, not the risk | One open escalation per supplier, even if a second risk adds a PO | The approver never sees the same supplier action twice |
| Notification text built by code | Slack gets no model wording | A broadcast channel can't carry a false "already done" claim |
| Router picks the provider (no pin) | Price, latency and processor can vary per request | Survives one provider dropping or throttling the model |
| Retry model calls twice on 429/5xx | Up to ~6 s extra per failing turn, inside the budget | A short provider blip doesn't cost a risk its analysis |

## 6. Testing

- `tests/test_risk_service.py` — 21 tests: the full seed register (order,
  stockout vs low stock, sole source, alternative supplier, no-history
  exclusion, no double-counting), plus pure-rule tests on hand-built
  snapshots for the shapes seed data lacks.
- `tests/test_audit_service.py` — 7 tests: ordering, filtering, limit,
  closed vocabulary, append-only (`UPDATE` and `DELETE` both rejected),
  transactional rollback.
- `clean_agent_tables` fixture in `tests/conftest.py` truncates the three
  agent tables before and after each test that writes them.
- `tests/test_action_service.py` — 48 tests: one valid case per catalog type
  (with a drift test that fails if a type has none), every rejection in the
  table above, duplicate skipping — including the same supplier through two
  risks, different targets not colliding, notifications per risk, and a
  check that every `dedupe_on` names a real param — the full audit chain,
  double and concurrent approval, reject/approve conflicts, stale execution,
  quantity recomputation at execution, that a notification accepts no
  message and posts the current risk's title and summary, Slack escaping,
  and that an unexpected error's message is never stored.
- `tests/test_risk_review_workflow.py` — 18 tests: the full review with a
  `StubReasoner` (top-N selection, all risks recorded, validated proposals
  stored, invalid ones audited), partial and unavailable reasoning, timeout
  then skip, malformed proposals, the per-risk cap, no duplicates across
  reviews, the audit bracket, data failure, that a review never executes,
  and the Slack notification (once, counts only, not when nothing is new,
  not without a channel, failure audited but not fatal).
- `tests/test_migrations.py` — 6 tests: the migration matches `schema.sql`,
  is idempotent, keeps rows, installs the trigger, drops nothing but the
  trigger it re-creates, and — a guard added after `.gitignore`'s blanket
  `*.sql` rule silently ignored the migration file — every `.sql` under
  `app/database/` is visible to git.
- `tests/test_risk_review_api.py` — 26 tests: 401 on every route, the
  register endpoint, operator/demo/service-key matrix for starting a review
  (demo makes no model call), 503 vs 403 ordering, rate limit, reads for both
  roles, approve executes once and the repeat is 409, reject then approve is
  409, demo decisions change nothing, 404s, note length.
- `tests/test_mcp_tools.py` — 13 tests: the 16-tool inventory drift test, both
  risk tools' descriptions, `get_item_supply_chain` across item shapes, and
  two that start the **real subprocess** with `mcp_server_params()` — it gets
  this process's `DATABASE_URL`, the filtered connection lists exactly the 13
  read tools, and a tool call answers from `ai_ops_test`.
- `tests/test_reasoners.py` — 18 tests: `parse_analysis` accepting and
  rejecting replies, prompt contents per risk type, `LlmReasoner` with a
  fake `Runner.run` — one call when valid, one tool-free repair, failure after
  a second bad reply, provider error text stripped — `LLM_MODEL` read at call
  time, and two retry tests that run the real SDK `Runner` against a fake
  model returning HTTP 429.
- **Not in pytest:** the live model. `scripts/live_risk_review.py` runs one
  real review on `ai_ops_test` and prints its measurements (§4.8).

## 7. Exercises

1. **Move a threshold.** Change `po_overdue_days` from 14 to 9 and run
   `pytest tests/test_risk_service.py`. Which tests fail, and does PO #1
   (10 days late) appear as its own risk? Explain why or why not.
2. **Break the join.** In `psql` against `ai_ops_test`, rename PO #8's item to
   `'Conveyor Belt'`. What does the register now say about Conveyor Belts?
   What risk would a reviewer miss? Re-seed afterwards.
3. **Argue the Falcon rule.** Make the case *for* flagging a supplier that
   has never delivered. What would the rule need to look at instead of the
   on-time rate?
4. **Try to edit history.** Insert an audit event, then try `UPDATE` and
   `DELETE` on it. Then try `TRUNCATE`. Explain the difference.
5. **Break exactly-once.** Remove `AND status = 'proposed'` from `_decide()`
   and run `pytest tests/test_action_service.py`. Read the four failures,
   then restore it. Explain why the concurrent test fails *without* any
   sleep in the notifier.
6. **Add a sixth action type.** Design `expedite_purchase_order` (ask the
   current supplier to expedite a delayed PO). Which risk types does it apply
   to? What must its validator check? What does the drift test force you to
   write?
7. **Approve something stale.** Propose an escalation for PO #8, then in
   `psql` set PO #8's `actual_delivery_date` to today and approve it. Predict
   the status and error message before you look.
8. **Run it against a real model.** `python -m scripts.live_risk_review`
   (about $0.001). For each risk, check whether the validator rejected
   anything (`action_proposal_invalid`), then read every escalation body
   against the risk facts and count the sentences that state something the
   facts don't. Run it three times: how much does that count vary? That is
   the start of the scored eval in appendix B 6.10.
9. **Make it parallel.** Change the loop to `asyncio.gather` with a
   semaphore of 2. What has to change about the time budget? What could go
   wrong with one MCP stdio connection shared by concurrent calls?

## 8. Interview questions

**Q: Why not let the model decide which risks matter most?**

A: Because the ranking is the part someone will act on, so it has to be
reproducible and explainable. Rules in SQL give the same register every time
for the same data, match the dashboard's numbers exactly, and can be
re-derived from an audit record a year later. The model's job is the part
rules are bad at — reading the evidence around one risk and proposing what to
do — and even then it picks from a closed set of actions that code validates.

**Q: How do you tell a stockout from low stock, and why does it matter?**

A: Zero on hand is a stockout; at or below reorder point is low stock. A
stockout is already stopping work, so it always rates at least high, it's
critical if nothing is inbound or what's inbound is late, and it ranks first
within its severity tier. Low stock with a PO arriving on schedule is just
low.

**Q: Your audit table is "append-only". How true is that?**

A: True against the application, not against an administrator. A trigger
rejects `UPDATE` and `DELETE` for every role, so a bug can't rewrite
history, and events are written in the same transaction as the state change
they describe. But `TRUNCATE`, `DROP`, or the owner removing the trigger all
get past it. Real tamper-evidence would mean hash-chaining events or
streaming them to write-once storage.

**Q: How do you guarantee a double-clicked approve doesn't send two Slack messages?**

A: The approval is a conditional `UPDATE … WHERE id = %s AND status =
'proposed'` that commits before anything executes. Postgres serialises updates
to the same row, so a concurrent second update re-checks the `WHERE` after the
first commits and matches nothing — it gets a conflict, and the attempt is
audited. Only the caller that won the claim ever reaches the Slack call. I
test it with four threads behind a barrier: one executes, three conflict,
exactly one notification.

**Q: The model proposes "order 500 units". What happens?**

A: The action is stored with the computed quantity — reorder point plus
safety stock minus current stock — and the audit event records that 500 was
replaced. Quantities have one right answer, so code supplies it. A wrong
*supplier* is different: it's rejected outright, because a sourcing choice
isn't something to silently correct.

**Q: What happens to a risk review if the LLM provider is down?**

A: It completes. Detection and ranking don't use the model, so the full
register is stored on the run; each analysis fails individually, the run's
reasoning status is `unavailable`, and no action is proposed — nothing is
ever proposed without an analysis behind it. That's not hypothetical: during
the build the provider account ran out of credits, which is exactly that
path. Partial outages are handled the same way per risk — a 429 is retried
twice, and if it persists that one risk fails and the review moves on.

**Q: How do you test an agent workflow without calling the model?**

A: The orchestrator depends on a two-member protocol — `analyze(risk)` and an
`llm_calls` counter — so the tests pass a stub that returns canned analyses,
raises for chosen risks, or stalls to trigger the timeout. Everything else is
real: detection, validation, persistence, audit. The reasoner's own logic —
parsing, the one repair attempt, call counting — is tested separately by
replacing `Runner.run` with a fake. What that can't tell you is whether the
prompt produces good proposals. For that I ran 19 live reviews and read the
output: the deterministic checks held — no invented entity, every quantity
right — while the free text had slips, like an escalation saying "the only PO
we have" with a supplier that has two. Those are in drafts a human reads.
The next step is a scored eval, not more reading.

**Q: What did running it against the real model change?**

A: Six things, and none of them was the prompt. The configured provider
route was dead. A pinned provider was rate-limited while others were fine,
so the default now lets the router choose, and calls retry on 429. Two risks
implicating the same supplier proposed the same escalation, so duplicates
are now keyed on the target, not the risk. The model's Slack drafts claimed
actions had happened that were still awaiting approval — a prompt rule
didn't stop it, so the notification now carries no model text at all. And
the tool subprocess had been reading the wrong database. The pattern: when
the model misbehaved, the fix that held was structural.

## 9. Checklist

- [ ] I can state the core principle and say which parts are code vs model
- [ ] I can list the five risk rules and their severity logic from memory
- [ ] I can explain stockout vs low stock and the three places it shows
- [ ] I can define "qualified supplier" and say why Steel Brackets has one and Conveyor Belts doesn't
- [ ] I can defend the ordinal sort over a weighted score
- [ ] I can explain why exposure is a proxy and what it would take to make it real
- [ ] I can say exactly what the audit trigger does and doesn't protect against
- [ ] I can explain why `record_event` takes an optional `cursor`
- [ ] I can name the five action types and which risk types each applies to
- [ ] I can say what `dedupe_key` is for each action type, and why keying on the risk wasn't enough
- [ ] I can list what the escalation validator checks, and why "exists" isn't enough
- [ ] I can explain why quantity is corrected but a bad supplier is rejected
- [ ] I can explain why the conditional `UPDATE` gives exactly-once execution
- [ ] I can say what happens to an action approved after its problem went away
- [ ] I can explain what `escape_slack_text` prevents
- [ ] I can walk through `run_risk_review` and name every audit event it writes
- [ ] I can explain complete / partial / unavailable and why unavailable still completes
- [ ] I can explain why `proposed_actions` is `list[dict]` and the validators run `mode="before"`
- [ ] I can say why the repair turn has no tools
- [ ] I can quote the measured cost, time and token use of one review
- [ ] I can say what the live validation verified, what it didn't, and the six problems it found
- [ ] I can draw the demo/operator matrix for the risk review routes
- [ ] I can explain why the review isn't an MCP tool, and why the analyst always gets the read-only connection
- [ ] I can map each backend guarantee to how the UI shows it
- [ ] I can explain why the review notification carries counts only, and when it doesn't fire
- [ ] I can upgrade an existing database to Phase 2 without losing data
