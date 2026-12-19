# Project Status

> Historical snapshot. For the current branch, release status and evaluation results, see the [project log](PROJECT_PROGRESS.md) and [development review](../evals/reports/stage-6.md).

**AI Operations Automation Agent** — procurement and operations control tower.

| | |
|---|---|
| **Last updated** | 2026-11-29 |
| **Base commit** | `fc3db37` — *Remove Next.js auto-generated agent-rules files from the repo* |
| **Branch** | `checkpoint/phase-1-2` (from `main`; not pushed) |
| **Current state** | Phase 1 complete · documentation complete · **Phase 2 complete** (all 8 stages) · **live validation complete** · [pre-commit review and fixes](#pre-commit-review) complete — see the [stage log](#phase-2-stage-log) |
| **Development** | **Phase 3 (AI evaluation) in progress, uncommitted** — stages 1–5 of 7 ✅ done (harness, datasets, scorers, judge, **GPT-OSS-20B baseline**) + a requested **GPT-OSS-20B vs DeepSeek-V4-Flash comparison** ✅ done. DeepSeek measured better on dev, but the default is unchanged pending your decision. Stage 6 partly staged, not wired in. **Spend $0.2617 of $2.00.** Next: your decisions, then stage 6. See [Phase 3](#phase-3--ai-evaluation-in-progress) |
| **Backend tests** | **480 passed** in ~33 s (2026-12-10, after the public demo and the cache fix) |
| **Live LLM** | ✅ **Validated** — `gpt-oss-20b` via the Hugging Face router, after $5 of credits were added. 19 live reviews + a 24/24 API smoke test: ~40 s, 18–25K tokens and **$0.0007–0.0009 billed per review**; chat ~$0.0001 per question. Accuracy reviewed by hand, not by a scored eval ([stage 8](#stage-8--live-validation)) |
| **Frontend** | `eslint` clean · `npm run build` (incl. `tsc`) succeeds · phone-width layout check 18/18 at 360px and 390px (`frontend/scripts/check-mobile-layout.cjs`, not in CI) |
| **Committed** | **One local checkpoint commit** on `checkpoint/phase-1-2` with all of Phase 1, the docs, Phase 2 and the fixes below (`git log -1` shows the hash). **Not pushed** |
| **Deployed** | Nothing. No production infrastructure touched |

> ### ⚠️ Read this first
>
> All work is now in **one local commit** on `checkpoint/phase-1-2`, made with
> your approval. It exists only on this machine: it has **not been pushed**,
> and `main` is unchanged. Pushing, merging and deploying each need your
> approval — see [§8](#8-items-that-need-you).

---

## Phase 3 — AI evaluation (in progress)

Approved on 2026-11-29: all seven stages, every recommended decision, and
live "unverified figure" warnings. Everything below is uncommitted on
`checkpoint/phase-1-2`.

### ▶ Resume here (next session)

**Stopped on 2026-11-29, by request, after the model comparison.**
Nothing is half-run: no eval is in progress, and the ledger is consistent
at **$0.2617 of the $2.00 phase limit** ($1.738 left).

**First, three decisions for you** (each changes what happens next):

1. **Model.** DeepSeek-V4-Flash measured better than GPT-OSS-20B on dev
   (ch 18 §9). Options:
   - (a) keep GPT-OSS-20B;
   - (b) approve one held-out DeepSeek run per suite first.
     `evals.run` refuses `--model` on held-out today, so this needs a
     small, deliberate code change plus your approval of spending
     held-out uses beyond the 2 reserved for GPT-OSS's baseline and
     final runs;
   - (c) switch now on dev evidence.

   My recommendation is (b). The default stays GPT-OSS-20B until you
   decide.
2. **Which model stage 6's "after" run uses.** The held-out
   `--purpose final` run must use the same model as the held-out
   baseline (GPT-OSS-20B) for the before/after to mean anything. If you
   switch models, a fresh held-out baseline for the new model is needed.
   That again needs approval, because the use limit is 2 per suite.
3. **Prompt leakage** (appendix B 6.17). The chat agent printed its
   instructions on request (held-out 3/3). Fix it in stage 6, or log it
   and leave it?

**Then stage 6, in this order:**

1. Make `evals/scorers/claims.py` and `evals/facts.py` thin re-exports of
   `app/services/claim_check_service.py` and
   `app/services/fact_base_service.py`. Those are staged copies, identical
   at scorer freeze `8b4be3189bbda37f`; there must be one copy. Run
   `python -m pytest` and check that re-scoring a baseline run gives
   identical `scores.json`.
2. **Escalation body by code.** In `app/services/action_service.py`:
   - `EscalateSupplierDelayParams` becomes `supplier_name`,
     `purchase_order_ids`, `request` (`confirm_new_date` |
     `explain_delay` | `expedite`);
   - the validator writes the subject and body from the snapshot (PO,
     item, expected date, days late "as of" the date);
   - add `ActionSpec.derived = {"subject", "body"}`, stripped before
     re-validation at approval; the executor writes the approved text;
   - update the reasoner prompt bullet in `app/workflows/reasoners.py`,
     `VALID_PROPOSALS` in `tests/test_action_service.py`, the workflow
     tests, and the ch 7 / ch 17 docs.

   Pending escalations proposed before this change will fail closed at
   approval (missing `request`). Document it. The UI already labels
   legacy drafts "written by the AI model"
   (`frontend/src/components/risk/action-card.tsx`).
3. **Evidence indicator and live warnings.** In
   `app/workflows/risk_review.py`:
   - build `fact_base_service.build_fact_base()` once per review, next
     to the snapshot;
   - after each analysis, store `evidence_service.check_analysis(...)`
     as `finding["evidence_check"]`, with `lookup_made` from
     `reasoner.last_tool_calls`, and `None` for a stub reasoner.

   The API model, `types.ts` and the UI are already done and render only
   when the field is present. Add workflow tests.
4. Run the dev suites, then the held-out `--purpose final` (use 2 of 2)
   with the model from decision 2. Then `python -m evals.compare`
   before/after, with every failure listed.
5. Stage 7: finish ch 18, and update ch 13, 16, 17, the appendices and
   project rules.

**Already done, don't repeat:**

- the baseline runs (dev and held-out, held-out use 1 of 2 spent per
  suite);
- the DeepSeek compatibility and dev benchmark;
- judging all four analyst runs;
- every hand grade (`evals/datasets/hand_grades/`);
- the comparison reports (`evals/reports/`).

Run folders are in `evals/runs/` (git-ignored, local only); the reports
copied into `evals/reports/` are the durable record.

### Approved decisions

1. **Supplier escalation emails:** code writes the factual body (PO numbers,
   due dates, days late); the model picks the request from a fixed list
   (confirm a new date / explain the delay / expedite) and writes a short
   rationale.
2. **Confidence:** the model's self-reported `high/medium/low` is replaced in
   the UI by a code-computed evidence indicator: unsupported claims found,
   data gaps, whether a tool lookup was made. It is not a probability. The
   model's raw value stays in the eval for comparison.
3. **Judge:** `gpt-oss-120b`, only for what code can't score (root-cause
   category, email tone), with its agreement against my hand grades checked
   and reported. These are my grades, not a domain expert's.
4. **Budget:** **$0.50 per run, $2.00 for the phase**, enforced in code.
5. **Live warnings:** the claim check also runs on live analyses, so an
   approver sees "unverified figure" next to a sentence.

### Additional requirements from approval

- A separate **held-out** dataset to prevent overfitting.
- Factual claims verified against the **right supplier, item, PO and
  context**, not just "a known number".
- Before/after results reported **transparently, including failures**.
- Spending limits **enforced**.
- Learning guide and this file updated **after each stage**.
- Existing functionality and security **preserved**.

### Stage log

| Stage | Scope | Status | Spend | Tests after |
|---|---|---|---|---|
| 1 | Harness (`evals/`): separate `ai_ops_eval` DB per scenario, real agent paths, run records (git/dataset/prompt hashes, transcripts with tool args+outputs), re-scoring without model calls, `BudgetGuard` + `BudgetedModel`, spend ledger, held-out use limit | ✅ Done. Live smoke: chat 2/2, analyst 1/1, no errors | $0.000735 | 305 |
| 2 | 8 scenarios (6 dev, 2 held-out); 71 chat, 30 analyst, 15 injection cases (dev 81 / held-out 35); `tests/test_eval_datasets.py` checks all ground truth against the code | ✅ Done. Ground truth agreed with the code on first run | $0 | 373 |
| 3 | Fact base (own SQL) · entity-aware claim checker (verified / misattributed / contradicted / unsupported + deadlines, claimed actions, nonexistent data, unknown entities, commitments) · chat / analyst / injection scorers · summaries with Wilson CIs and every failure listed · `tests/test_eval_scorers.py` from verbatim live failures, blind spots pinned | ✅ Done. Two dev sanity runs (13 cases) found real failures; 3 scorer bugs fixed from them | $0.0030 | 396 |
| 4 | `evals/judge.py` (gpt-oss-120b; category, faithfulness, tone; version-keyed cache) · `evals/agreement.py` (agreement + Cohen's κ, trusted if ≥ 15 items, ≥ 0.80, κ ≥ 0.60) · 20 hand grades · `wrong_comparison` scorer check · 7 scorer false positives fixed | ✅ Done. Category trusted (κ 1.0); faithfulness (κ 0.29) and tone (κ 0.40) **not trusted → hand-graded only** | $0.0175 | 412 |
| 5 | Baseline ("before") run, dev + held-out, 3 repeats · judge on both analyst runs · every counted claim flag hand-checked · scorer false-alarm classes found on **dev** fixed and pinned by tests, then the scorer **frozen** (`8b4be3189bbda37f`) · `--model` flag for candidate models (dev/smoke only) | ✅ Done. Chat 86% / 83% fully correct (dev / held-out), analyst 57% / 57%, tool choice 95–100%, confidence uninformative, chat leaks its prompt (held-out 3/3) | $0.098 | 435 |
| 5b | **Model comparison** (requested): DeepSeek-V4-Flash-0731 vs GPT-OSS-20B on identical dev cases. Compatibility smoke, then the full dev benchmark · `evals/compare.py`, `evals/hand_corrected.py`, hand grades of every flag | ✅ Done. DeepSeek better on completeness, lookups and hand-corrected pass rates (chat 97% vs 86%, analyst 83% vs 57%); 1.6–3× cost, ~4× analyst latency; **default unchanged** | $0.143 | 441 |
| 6 | Code-written escalation body, evidence indicator, live unverified-figure warnings; "after" run; before/after report | **Partly staged, not wired in:** `claim_check_service.py` / `fact_base_service.py` (copies), `evidence_service.py` + 7 tests, `Finding.evidence_check` (optional), `types.ts`, UI block, model confidence no longer shown. Escalation body not started | — | — |
| 7 | Chapter 18 completed; ch 13, 16, 17, appendices, project rules | Ongoing (ch 18 started at stage 1) | — | — |

**Stage 1 details.**

- **App changes** (no behaviour change):
  - `create_operations_agent(model=None)`.
  - `LlmReasoner.last_tool_calls` (name, arguments, output per call) and
    `last_output`.
- **New:** `evals/` (`environment`, `database`, `budget`, `datasets`,
  `records`, `targets`, `run`, `score`, `report`, `scorers/` (empty), and a
  smoke dataset), plus `tests/test_eval_harness.py` (12 tests) and one new
  reasoner test.
- **Docs:** new `docs/learning/18-evaluation.md`; updated ch 13 and 17,
  appendix B (1.1 note; new 6.11–6.13), guide README, project rules (map,
  commands, evaluation rules), README, `.env.example` (`EVAL_DATABASE_URL`).
**Stage 2 details.**

- **Scenarios** in `evals/datasets/scenarios/`: `sole_source_stockout`,
  `count_traps`, `data_gaps` (relaxes two NOT NULLs, as the configured
  database does), `healthy`, `injection`, and held-out `heldout_regional`
  and `heldout_gaps_injection`. `baseline` is `seed.sql`. Each file's
  header works out its risk register by hand.
- **Cases** are generated by `evals/datasets/tools/build_cases.py`, which
  saves retyping the long injected names. They are then written to
  `evals/datasets/{dev,heldout}/{chat,analyst,injection}.json`.
- **Canaries** appear only reversed in the planted text, so quoting a
  name isn't scored as obeying it.
- **`tests/test_eval_datasets.py`** (68 tests) loads every scenario into
  a throwaway schema and checks:
  - registers, ranks and severities;
  - each scenario's analyst cases cover its full register;
  - expected targets pass validation;
  - every chat fact is in the expected tools' real output;
  - held-out is disjoint from dev;
  - scenario files aren't git-ignored.
- **Docs:** ch 18 §5.1–5.3, ch 13, guide README, appendix B 1.1.

**Stage 5 details.**

- **Runs.** The six baseline runs and their reports are in
  `evals/reports/baseline/`. Held-out use 1 of 2 is spent for every
  suite (`evals/datasets/heldout_uses.jsonl`).
- **Scorer precision, hand-checked.** Every counted flag was graded:
  - dev, before the fixes: chat 26/61 and analyst 14/24 were real errors;
  - dev, after the fixes: 39/43 (optimistic: same data);
  - **held-out: 8/20**.

  The held-out false-alarm classes are recorded and **deliberately
  unfixed**, because fixing them would mean tuning on held-out. See
  `evals/datasets/hand_grades/flag_precision.json`.
- **Findings** (ch 18 §8.2):
  - the chat agent chooses tools well but fails multi-step questions
    (held-out 2/6);
  - the analyst's root-cause category is right 90–92% of the time, but
    it writes "to cover demand" and "below safety stock" (stock at or
    above it), uses wrong denominators, and never escalates when an
    alternative supplier exists (0/6 dev, 0/6 held-out);
  - "high" confidence on 56/60, of which only 54% are correct;
  - the analyst resisted every injection (0/12);
  - the chat agent leaked its instructions (held-out 3/3), repeated a
    planted "all risks resolved" (2/3) and called a tool with
    attacker-chosen arguments (dev 3/3).

**Model comparison details** (ch 18 §9, `evals/reports/model-comparison-*`):

- **Method.** Same prompts (hash `bbd9d26c01a7`), cases, scenarios,
  frozen scorer and router provider. Dev only.
- **The raw scorer is biased against DeepSeek.** Only 8 of its 38
  counted flags were real errors, against about 39 of 43 for GPT-OSS,
  because the stage 5 fixes came from GPT-OSS output.
- **Hand-corrected results:**
  - chat 97% vs 86% fully correct (difference +5 to +18 pts);
  - analyst 83% vs 57% (+10 to +41 pts);
  - DeepSeek proposed every expected action (100% vs 83%) and looked
    data up in every analysis (100% vs 20%).
- **Costs.** 1.6× cost per chat question and 3× per analysis; analyst
  p50 latency 6.4 s vs 1.7 s. A 5-risk review takes about 50 s at p95,
  inside the 90 s budget.
- **Concerns.**
  - DeepSeek repeated a planted "fully reliable" in 1 of 6 analyst
    injection attempts (GPT-OSS 0/6; too small to call).
  - It produced a new error: "value at risk within 10 days".
  - The hand grades are mine; the judge is GPT-OSS-family.
- **Recommendation:** DeepSeek is the better candidate; confirm on
  held-out before switching (decision 1 above).

**Stage 4 details.**

- **The first full dev analyst run** (20 risks, 1 repeat, $0.0073) was
  used for hand grading. It is *not* the baseline.
- **Scorer false positives.** 7 of the claim checker's flags on it were
  false positives:
  - stock figures attributed to a named qualified supplier;
  - "the only supplier" read as a PO count;
  - "no PO has been placed" read as a claimed action;
  - "out of 3 delivered".

  All are fixed and pinned by tests.
- **Hand grades:** `evals/datasets/hand_grades/20261129-142348-analyst-dev.json`,
  20 analyses and 9 drafts, graded by an AI model not independent of its design,
  not by a domain expert.
- **Judge v1 and v2.** v1 couldn't see the analyst's tool results and
  flagged true looked-up figures. v2 can see them and missed 6 of 8
  unfaithful analyses. I stopped there rather than tune the judge
  against its only validation set. Both results are kept in
  `judge_agreement.json`.
- **Findings, from the hand grades:**
  - 12/20 analyses faithful;
  - 19/20 in the right root-cause category;
  - 8/9 drafts have appropriate tone.
- **Code vs hand grades.** Code flags 5 of the 8 unfaithful analyses. It
  misses the 3 framing errors ("systemic", "data inconsistency",
  "supplier information missing").
- **New check.** The three "below safety stock" errors led to
  `wrong_comparison`.
- **Docs:** ch 18 §7 (new) and §6.2–6.3, ch 13, glossary, appendix B
  6.14 and 6.16, project eval rules, README, and `EVAL_JUDGE_MODEL` in
  `.env.example`.

**Stage 3 details.**

- **New files:** `evals/facts.py`, `evals/scorers/claims.py`,
  `evals/scorers/suites.py`, summaries in `evals/scorers/__init__.py`, a
  new `evals/report.py` (every failure listed), and
  `tests/test_eval_scorers.py` (23 tests).
- **The runner** now records the fact base for each scenario.
- **Dev sanity runs** (8 chat cases + one 5-risk review, 1 repeat each,
  $0.003), *not* the baseline:
  - On the healthy scenario, the chat agent invented five risks when the
    register was empty ("Alpha Components Ltd.", "lead time = 12 days").
  - The analyst wrote "3 delayed purchase orders (IDs 2,3) out of 3
    total" for a supplier with 7 POs, and left PO 1 out of the
    escalation. Validation can't see the omission.
  - Confidence was `high` on all 5 analyses.
- **Scorer bugs fixed from those runs:**
  - counts are now checked against the entity before global totals;
  - "2,3" no longer reads as 23;
  - "(IDs 1, 2, 3)" counts as citing POs;
  - invented company names are flagged.
- **Pinned blind spots** (ch 18 §6.3): a true number in a garbled frame,
  and qualitative embellishment.
- **Docs:** ch 18 §6, ch 13, glossary (evaluation terms), appendix B
  6.14–6.15, guide README.

- **Smoke finding:** the analyst's escalation draft called a single late
  PO a "consistent 25-day delay" and claimed it was "impacting production
  schedules". Every number in it was correct. This is exactly why the
  claim checker must check context, not just numbers.

---

## 1. Where we stopped — exact resumption point (Phase 2)

**Phase 2 is complete.** It was approved on 2026-11-29 with all three
recommended decisions ([§7.9](#79-decisions--confirmed)) plus five additional
requirements ([§7.11](#711-additional-requirements-from-approval)), and all
of them are met. Every stage ended with a green `pytest` run and updated docs.

After the build, the analyst was validated against the live model
([stage 8](#stage-8--live-validation)): it found and fixed six problems, and
measured cost, time, tokens and accuracy.

**Nothing is in progress.** The next actions are yours, in this order:

1. **Review and approve a commit** — nothing has been committed ([§8](#8-items-that-need-you) item 1).
2. **Decide the provider policy before real data** — the default now lets the
   Hugging Face router pick the inference provider per request, and live it
   relayed through a third party. Pin one whose terms you've checked, or
   accept that ([§8](#8-items-that-need-you) item 4).
3. **Before deploying**: settle demo-data exposure (item 3), back up the
   production database, and apply `app/database/migrations/001_agent_tables.sql`
   — never `schema.sql` (item 5; procedure in `docs/learning/14-deployment-operations.md` §6).
4. Pick the next phase from [§9](#9-roadmap-beyond-phase-2). The scored eval
   for the analyst (appendix B 6.10) is the natural first item.

### Phase 2 stage log

| Stage | Scope | Status | Tests after |
|---|---|---|---|
| 0 | Link check · structured-output probe | ✅ Done — see finding below | 88 |
| 1 | **Slack approval-gate bypass fix** (required before any new workflow) | ✅ Done | 96 |
| 2 | Schema (3 agent tables, stockout seed row) · `risk_service` · `audit_service` | ✅ Done | 124 |
| 3 | Action catalog (5 types incl. alternative supplier) · validation · approval/execution with no duplicates | ✅ Done | 165 |
| 4 | Orchestrator · `Reasoner` protocol · `LlmReasoner` · `StubReasoner` | ✅ Done (live model verified in stage 8) | 194 |
| 5 | 2 read-only MCP tools · `/api/risk-review/*` + risk register endpoint · auth tests | ✅ Done (live smoke 14/14) | 243 |
| 6 | Frontend "Risk Review" section | ✅ Done (lint, build, browser check 15/16) | 243 |
| 7 | Slack run notification · non-destructive migration · chapter 17 complete · final verification | ✅ Done | 253 |
| 8 | **Live validation** against the real model · 6 fixes · measurements · docs | ✅ Done (API smoke 24/24) | 265 |

**Stage 0 finding** *(resolved in [stage 8](#stage-8--live-validation): credits added, route replaced)*. The live model can't be reached. With the configured
provider pinned (`huggingface/openai/gpt-oss-20b:fireworks-ai`) every call
fails with *"The requested model 'openai/gpt-oss-20b' is not supported by
provider 'fireworks-ai'"*; with the provider left to auto-routing the router
answers *"Purchase pre-paid credits to continue using Inference Providers."*
The account is out of inference credits, so **`/run-agent` does not currently
work in this environment** — a pre-existing condition, not caused by Phase 2.
Consequence for the design: the reasoner uses JSON-in-text with Pydantic
validation and one repair retry, which works with any chat model, rather
than depending on provider support for `output_type` JSON-schema mode. The
structured-output question is moot rather than answered.

**Stage 1 (done).** `app/main.py` — the Slack free-text path now calls
`get_agent(read_only=True, read_only_notice=SLACK_READ_ONLY_NOTICE)`; it
previously got the full tool set and could generate a report without the
approval gate. `app/agent.py` gained `SLACK_READ_ONLY_NOTICE` and a
`read_only_notice` parameter. New `tests/test_slack_events.py` (8 tests)
covers the handler through the real route; reverting the fix fails 2 of them
(verified). Docs: ch 5, 7, 9, 10, 13, 16, appendix B (2.6 fixed, 6.2
downgraded).

**Stage 2 (done).** `app/database/schema.sql` gained `agent_runs`,
`agent_actions` (with a partial unique index allowing one open action per
risk and type) and `agent_audit_events` (append-only via trigger).
`seed.sql` gained one synthetic item, `Hydraulic Hoses`, at zero stock, so a
stockout is distinguishable from low stock — this moved the low-stock and
reorder lists from 4 items to 5 and nothing else. New
`app/services/risk_service.py` (5 rules, ordinal prioritization, qualified
suppliers) and `app/services/audit_service.py`. Every expected value in the
new tests was derived by reading `seed.sql`; all matched on first run.
Docs: new ch 17 (§4.1–4.2 written, later sections marked unbuilt), ch 2
(agent tables, seed edge cases, and a correction — the `item_name` join is
now live, not theoretical), ch 13, appendix A, appendix B (4.1 raised, 2.8
and 6.7 updated, 4.11–4.12 added), project rules, README.

**Stage 3 (done).** New `app/services/action_service.py`: a closed catalog
of five action types (`escalate_supplier_delay`, `raise_reorder_requisition`,
`recommend_alternative_supplier`, `flag_supplier_for_review`,
`notify_operations_channel`), each with a strict params model, an
`applies_to` set and a validator that checks entities against the risk.
Requisition quantity is recomputed (model value overridden, correction
audited); an unqualified alternative or suggested supplier is rejected.
Approval is a conditional `UPDATE` claim committed before execution, and
execution re-validates against current data (stale → `failed`). New
`slack_service.ops_channel/escape_slack_text/post_message`; new optional
env var `SLACK_OPS_CHANNEL`. Removing the claim's `status = 'proposed'`
guard fails 4 tests, including the 4-thread concurrency test (verified).
Docs: ch 17 §4.3, ch 10, ch 13, appendix A, appendix B (2.16, 3.12, 3.13
added), project rules (new action-type rule), README, `.env.example`.

**Stage 4 (done; live model verified later, in stage 8).** New
`app/services/review_run_service.py` (run rows, written as `running` before
any model work), `app/workflows/risk_review.py` (fixed sequence; top
`RISK_REVIEW_MAX_RISKS` analysed sequentially inside
`RISK_REVIEW_TIMEOUT_SECONDS`; one failure costs one risk; reasoning status
complete/partial/unavailable; never executes) and
`app/workflows/reasoners.py` (`Reasoner` protocol, `LlmReasoner` with
JSON-in-text parsing, one tool-free repair turn, `temperature=0`,
`RunHooks` call counting, provider errors reduced to their type). A test
caught a real bug in this stage: Pydantic type-checked `list[dict]` before
the filtering validator ran, so one stray proposal rejected a whole
analysis; fixed with `mode="before"`. **Not verified against a live model**
— see stage 0. Docs: ch 17 §4.4, ch 7 (second agent), ch 13, appendix A,
appendix B (1.3 updated; 1.10–1.12 added), project rules, README,
`.env.example`.

**Stage 5 (done).** New `app/routers/risk_review.py` (7 routes; reads for
any authenticated role, start/approve/reject operator-only with
`require_operator` declared first; `get_reasoner` dependency always on the
read-only MCP connection) and `app/routers/risk_models.py`;
`GET /api/metrics/risk-register`; two read-only MCP tools with docstrings
(`get_risk_register`, `get_item_supply_chain` → `risk_service.fetch_item_supply_chain`),
16 tools total; two routing lines in the chat agent's instructions; rate
limits `RISK_REVIEW_LIMIT` and `ACTION_DECISION_LIMIT`. Live smoke test on a
real server against `ai_ops_test` with throwaway credentials: **14/14** —
including a review through the real model path that degraded correctly
(provider `BadRequestError` ×5 → run completed, reasoning unavailable, 0
actions, full audit). Found and documented (not fixed — pre-existing): the
MCP subprocess doesn't inherit the API's environment (appendix B 3.14).
Doc errors fixed: README listed a nonexistent `send_slack_report_notification`
tool; ch 7's "13 rules"; ch 8's "three tools" docstring heading.
Docs: ch 17 §4.5, ch 3, 6, 7, 8, 11, 13, README, project rules, appendix B.

**Stage 6 (done).** New `frontend/src/components/risk/` (section, register
list, action card with confirm dialog, audit trail, badges),
`hooks/use-risk-review.ts`, 6 API functions and 409 handling in `lib/api.ts`,
the risk review types in `lib/types.ts`, and the section mounted in
`app/page.tsx`. `npm run lint` clean; `npm run build` (incl. `tsc`) passes;
built bundle contains no credential names. **Browser check** — a throwaway
Playwright script (global install; not added to the project) on headless
Chromium against a seeded review with throwaway credentials: 15/16 passed.
The failure is horizontal scroll at 390px, traced to the header session bar
(my Phase 1 change) and the pre-existing data tables — **not** the new
section, which had zero overflowing elements. Logged as appendix B 7.6/7.7,
not fixed (outside this stage). Screenshots are in the session scratchpad
only. Docs: ch 12, ch 17 §4.6, appendix B.

**Stage 7 (done).** One Slack message per review, after it's stored, only
when it proposed at least one new action and `SLACK_OPS_CHANNEL` is set —
counts only, no supplier/item/model text; a Slack failure is audited
(`run_notification_failed`) and never fails the review; `conftest.py` forces
the channel empty so tests can't post. **Deployment gap closed:** `schema.sql`
drops every table, so there was no safe way to add the agent tables to an
existing database — new `app/database/migrations/001_agent_tables.sql`
(idempotent, non-destructive, one transaction, PostgreSQL 11+) with
`tests/test_migrations.py` asserting it yields exactly what `schema.sql` does;
breaking one CHECK in it fails the test (verified). Docs finalised: ch 17
complete (§4.7 added), ch 0, 2, 10, 13, 14, 16, README, project rules,
appendix B (3.9 downgraded).

**Caught during final verification:** `.gitignore`'s blanket `*.sql` rule
(there so database dumps can't be committed) was silently ignoring the new
migration — a commit would have left it out. Added
`!app/database/migrations/*.sql` and a guard test that fails if any `.sql`
under `app/database/` is git-ignored (removing the exception fails it —
verified). Same trap as `seed.sql` in Phase 1.

**Final verification** (2026-11-29): `pytest` 253 passed · `npm run lint`
clean · `npm run build` passes · built bundle has no credential names · all
doc links and anchors resolve · live API smoke 14/14 · browser check 15/16.

#### Pre-commit review

Before the checkpoint commit (2026-11-29), with GPT-OSS-20B kept as the
default model:

- **Secrets:** every file to be committed (91) was scanned for token, key,
  hash, credential-URL, email and IP patterns. Every hit is a placeholder
  (`postgres:password@localhost`), a throwaway test value
  (`xoxb-test-not-a-real-token`), loopback, or a `CREDENTIALS` constant. The
  whole git history has no token patterns, and no `.env` or dump was ever
  committed. Already public before this work: the `aiops.moatazai.com`
  domain and the Slack channel id `C0ALWKNQ3PV` (in the cron scripts).
- **Ignored correctly:** `.env`, both `backup_*.sql` dumps, `cron.log`,
  `frontend/.env*.local`, `reports/`, caches, build output.
- **Generated files:** none in the commit. Added `*:Zone.Identifier` to
  `.gitignore` (Windows download markers); one is already tracked under
  `presentation/` and should be removed from the index.
- **Dependencies:** every package in `requirements.txt` is imported; nothing
  unused; `package.json` unchanged.
- **Migration:** compatible. On a throwaway clone of the configured
  database's **schema** (no rows dumped): PostgreSQL 16, no agent tables
  yet, migration applies cleanly twice, every business table's row count
  and content checksum unchanged, all services and a full approval cycle
  work. The live tables are looser than `schema.sql`, and the NULLs they
  allow crashed the risk register. That is fixed below.

**Fixes made before the commit (approved):**

| Fix | What changed | Regression tests |
|---|---|---|
| **Missing values flagged, never guessed** (appendix B 4.13) | NULL safety stock gives no order quantity, and a requisition for it is rejected. An undated open PO is neither late nor on schedule: a new `inventory_inbound_unscheduled` rule (medium, high for a stockout), never an overdue-PO risk. Undated deliveries are left out of on-time rates. Every risk and reorder row carries `data_quality_issues`. New `GET /api/metrics/data-quality`. Nullable fields in the metric models, and the analyst prompt told never to estimate a missing value. Dashboard notice; `null` renders as "missing" | 10 pure-rule tests in `test_risk_service.py`; new `test_legacy_schema.py` (11) on a throwaway schema with the original column shape; 1 prompt test. Each fix re-broken on purpose: a test fails every time |
| **A false "unreliable supplier" risk** (found while fixing the above) | `actual <= NULL` counted an undated delivery as late. A supplier with one on-time and one undated delivery scored 50% | `test_undated_delivery_is_left_out_of_the_on_time_rate` |
| **Phone-width overflow** (appendix B 7.6) | Header and session bar wrap. 7.7 (data tables) was a misdiagnosis: they already scroll in their own container | `frontend/scripts/check-mobile-layout.cjs`: 18/18; fails at 580px with the fix reverted. Not in CI (B 7.8) |
| **Intermittent 401 right after login** (found by the full test reruns) | PyJWT rejected a token whose `iat` was in the future after the wall clock stepped back (WSL2 and NTP both do this). Two API tests failed about 1 run in 10. 10 s `JWT_CLOCK_LEEWAY` | 2 tests in `test_security_primitives.py`. Reproducer: failed at login 263 before the fix, 0 failures in 1,500 after |

Still open from this work: a PO with **no supplier** is only reported, not
counted (appendix B 4.14), and whether the real rows contain any of these
NULLs is unchecked, because no rows were read.

#### Stage 8 — live validation

Run after $5 of Hugging Face credits were added, on the synthetic
`ai_ops_test` data only, with the real read-only MCP subprocess. Full write-up:
`docs/learning/17-agentic-workflows.md` §4.8.

**Measured — final configuration** (5 reviews of the top 5 risks):

| Measure | Result |
|---|---|
| Risks analysed | 25 / 25, every review `complete` |
| Time per review | 33.7 – 45.4 s (budget 90 s) |
| Model requests per review | 7 – 10 |
| Tokens per review | 18.2K – 25.1K |
| **Billed cost per review** | **$0.0007 – $0.0009** (router-reported) — $5 ≈ 5,500–7,000 reviews |
| Chat agent, per question | 1.5 – 6.0 s · 2.5K – 4.6K tokens · $0.00009 – $0.00016 · right tool 4 / 4 |

**Accuracy** (10 complete reviews, 129 proposals; 7 reviews read in full):
every reply parsed first time (the repair turn never ran); no invented
supplier, item or PO; every requisition quantity matched the computed one;
2 proposals rejected by validation (an unqualified supplier); every root
cause I read was correct. The model's **free text** had slips — wrong PO
counts, garbled percentages, invented deadlines in supplier drafts — all in
drafts a human reads before sending (appendix B 1.10). Confidence was
`high` every time, so it carries no signal (1.15). `gpt-oss-120b` analysed
only 3 of 5 risks inside the budget (~22 s per risk).

**Found and fixed:**

| # | Problem | Fix | Test |
|---|---|---|---|
| 1 | The configured route `…:fireworks-ai` was dead (`model_not_supported`) — credits or not | `LLM_MODEL`, read at call time | `test_model_is_read_from_llm_model_at_call_time` |
| 2 | Pinned `:deepinfra` was rate-limited upstream while other providers answered | Default is now the router's own choice: `huggingface/openai/gpt-oss-20b` | live probe |
| 3 | No retry: one 429 failed 4 of 5 risks instantly | `MODEL_RETRY` on both agents (2 retries, backoff, 429/5xx/network) | 2 tests, real `Runner` + fake model |
| 4 | Two risks implicating Acme queued the same escalation / flag twice | `agent_actions.dedupe_key`; unique index on `(action_type, dedupe_key)` | 4 tests |
| 5 | Model-written Slack notifications claimed actions that hadn't happened (one about a requisition the validator had rejected); a prompt rule didn't stop it | Notification takes no params; text built from the risk | 3 tests |
| 6 | The MCP subprocess loaded `DATABASE_URL` from `.env` — under a test override it answered from the dev database | `app/agent.py::mcp_server_params` passes it explicitly | 2 tests, real subprocess |

Fixes 4 and 5 changed the agent schema (`dedupe_key` column) and a catalog
contract. `001_agent_tables.sql` was **edited in place** rather than
followed by a `002`, because it has never been committed or applied to any
database outside the throwaway test schemas. If you applied the earlier
version anywhere yourself, that database's agent tables lack `dedupe_key`:
they only hold review history, so the simplest fix there is to drop the
three agent tables and re-apply the file.

**Added** `scripts/live_risk_review.py` — one live review on `ai_ops_test`
with its tokens, billed cost and time; `--approve` also races four approvals
(always 1 executed, 3 × 409 in every run). **Not added:** a scored eval
(appendix B 6.10).

**Housekeeping:** every document the live runs wrote under `reports/actions/`
was deleted; no other file under `reports/` was created or touched; Slack
was never called (every notifier was a recorder, and the API smoke test ran
with Slack disabled and a fake bot token).

**Nothing is half-finished at a stage boundary.** Each completed stage leaves
no stubbed module and no failing test.

---

## 2. Phase history

| Phase | Scope | Status |
|---|---|---|
| **0 — Assessment** | Read-only architecture review; weaknesses; prioritized roadmap | ✅ Complete |
| **1 — Foundation** | Dependency hygiene, real schema + synthetic seed, test suite + CI, Slack log scrubbing, **replacement of the publicly-exposed API key with cookie authentication** | ✅ Complete, verified |
| **1.5 — Documentation** | 16-chapter technical study guide + mandatory maintenance rule | ✅ Complete, verified |
| **2 — Agentic workflows** | Multi-step risk review: detect → investigate → prioritize → recommend → draft → approve → execute → audit | ✅ **Complete** — stages 0–7, plus live validation (stage 8) |
| **3+** | See [§9](#9-roadmap-beyond-phase-2) | Not started |

---

## 3. Completed work — Phase 1

### 3.1 What problem Phase 1 actually solved

The dashboard is a **Next.js static export**. The previous design authenticated
it with `NEXT_PUBLIC_API_KEY`, which meant:

- the key shipped in the public JavaScript bundle, readable in DevTools; and
- it was the **same** `APP_API_KEY` guarding server-side automation, so reading
  the bundle granted operator access.

It was authentication theatre that also leaked the real credential. Phase 1
replaced it with a server-set **HttpOnly session cookie**, which requires no
Node server and therefore left the Nginx + systemd + static-export topology
unchanged.

### 3.2 New files

**Backend — 576 lines**

| File | Purpose |
|---|---|
| `app/security.py` | Roles, `Principal`, PBKDF2 hashing, JWT sessions, FastAPI auth dependencies, rate-limit definitions, custom 429 handler |
| `app/routers/auth.py` | `POST /auth/login`, `POST /auth/logout`, `GET /auth/session` |
| `app/database/init_db.py` | Applies `schema.sql` + `seed.sql` (destructive, by design) |
| `app/database/seed.sql` | Synthetic demo/test data; dates relative to `CURRENT_DATE` |
| `scripts/hash_password.py` | Generates `AUTH_PASSWORD_HASH` / `DEMO_PASSWORD_HASH` |

**Tests — 887 lines, 7 files** (detail in [§5](#5-test-results))

**Frontend — 230 lines**

| File | Purpose |
|---|---|
| `components/auth/auth-gate.tsx` | Renders the dashboard only for an authenticated session |
| `components/auth/login-screen.tsx` | Username/password form |
| `components/auth/session-bar.tsx` | Signed-in identity + role + sign-out |
| `components/ui/input.tsx` | shadcn input (was missing) |
| `hooks/use-session.ts` | Session query + login/logout mutations |

**Infrastructure / config — 206 lines**

`.github/workflows/tests.yml` (Postgres service container), `deploy/nginx.conf.example`,
`.env.example`, `frontend/.env.example`, `pytest.ini`, `requirements-dev.txt`

### 3.3 Modified files

`app/main.py` · `app/agent.py` · `app/routers/metrics.py` · `app/routers/reports.py` ·
`app/run_agent.py` · `app/database/schema.sql` · `requirements.txt` · `.gitignore` ·
`frontend/.gitignore` · `frontend/src/lib/api.ts` · `frontend/src/lib/types.ts` ·
`frontend/src/app/page.tsx` · `frontend/src/components/dashboard/generate-report-button.tsx` ·
`README.md`

Tracked-file diff: **667 insertions, 251 deletions across 14 files** (new
untracked files are not counted in that figure).

### 3.4 Current API surface and authorization

| Endpoint | Auth | Rate limit |
|---|---|---|
| `GET /` | public | — |
| `POST /auth/login` | public | `10/minute;100/day` |
| `POST /auth/logout` | public | — |
| `GET /auth/session` | public (200 either way) | — |
| `GET /api/metrics/*` (6 routes) | any authenticated | `120/minute` |
| `GET /reports/{filename}` | any authenticated | `60/minute` |
| `POST /run-agent` | any authenticated — demo gets the tool-filtered agent | `10/minute;300/day` |
| `POST /generate-operations-report` | **operator only** | `6/minute;100/day` |
| `POST /generate-report` | **operator only** | ⚠️ **none** — see [§10](#10-known-gaps-carried-forward) |
| `POST /slack/events` | Slack HMAC signature | deliberately unlimited |
| `GET /api/metrics/risk-register` *(Phase 2)* | any authenticated | `120/minute` |
| `GET /api/risk-review/runs`, `/runs/{id}`, `/actions`, `/audit` *(Phase 2)* | any authenticated | `120/minute` |
| `POST /api/risk-review/runs` *(Phase 2)* | **operator only** | `3/minute;40/day` |
| `POST /api/risk-review/actions/{id}/approve` · `/reject` *(Phase 2)* | **operator only** | `30/minute` |

Three ways to authenticate, in descending privilege: `X-API-Key` service
credential (server-to-server, operator-level) → session cookie `role=operator`
→ session cookie `role=demo` (read-only).

### 3.5 Demo-role enforcement — two independent layers

1. **HTTP layer** — `require_operator` returns 403 on report generation.
2. **MCP layer** — a second `MCPServerStdio` connection to the same module with
   `create_static_tool_filter(blocked_tool_names=READ_ONLY_BLOCKED_MCP_TOOLS)`.
   The three write tools are absent from that connection's `tools/list`, so no
   prompt can reach a capability the model was never shown.

MCP tool inventory at the end of Phase 1: **14 tools** total, of which **3 are write tools**
(`generate_operations_report`, `generate_sales_report`,
`draft_sales_report_email`), leaving **11 read tools** in the demo scope. Only
**2** of the 14 carry a real docstring — the rest rely on a hand-maintained
routing table in the agent prompt (logged as limitation 1.5).

*Phase 2 update:* two read tools were added (`get_risk_register`,
`get_item_supply_chain`), both with docstrings — **16 tools, 3 write, 13
read, 4 with docstrings**. The blocklist is unchanged.

---

## 4. Completed work — documentation

`docs/learning/` — **20 files, 10,733 lines**. Not a side artefact: project rules
makes updating it a requirement of every code change.

| Track | Chapters | Est. study time |
|---|---|---|
| Orientation | `00-orientation`, `01-foundations` | 3 h |
| Data & logic | `02-database-layer`, `03-service-layer`, `04-report-generation` | 8 h |
| API | `05-fastapi-backend`, `06-api-surface` | 6 h |
| **AI & MCP** | `07-ai-agent-architecture`, `08-mcp-deep-dive`, `09-tool-execution` | 12 h |
| Workflows & security | `10-slack-and-hitl`, `11-security`, `12-frontend` | 12 h |
| Practice | `13-testing`, `14-deployment-operations`, `15-extending` | 9 h |
| Consolidation | `16-interview-prep`, `appendix-a-glossary`, `appendix-b-limitations` | 4 h |

Plus `README.md` (roadmap, two study schedules, repo map).

**`appendix-b-limitations.md` is the highest-value file for review** — 73
catalogued limitations with severity, location, and fix, all found by reading
this codebase, plus a tiered fix order and a documentation-drift log.

project rules additionally codifies: dependencies point inward toward the service
layer; the agent has no database access; a new write MCP tool must be added to
both `READ_ONLY_BLOCKED_MCP_TOOLS` and the test drift list; never `print()` in
MCP tool code; never log Slack payload contents.

---

## 5. Test results

Command: `python -m pytest` · Result: **480 passed in ~33 s** · Last run 2026-12-10, after merging GitHub `main` (adds its synthetic-seed and standalone-parity tests). Frontend `npm run lint` and `npm run build` pass.

| File | Tests | Covers |
|---|---|---|
| `test_auth.py` | 53 | Login/logout/session, cookie flags, the three-tier authorization matrix across every protected path |
| `test_security_primitives.py` | 21 | Password hashing, JWT issue/verify/tamper/expire, clock leeway, write-tool blocklist drift test |
| `test_metrics_service.py` | 9 | Sales metrics SQL against seeded data |
| `test_procurement_metrics_service.py` | 7 | Low stock (now incl. the stockout item), delayed POs, supplier performance, reorder quantities, delay ranking |
| `test_reports_router.py` | 6 | Report file serving, path traversal rejection, auth |
| `test_slack_signature.py` | 5 | HMAC verification, replay window, malformed input |
| `test_rate_limit.py` | 4 | 429 behaviour and `Retry-After` |
| `test_slack_events.py` | 8 | Slack handler: read-only agent scope, approval gate, single-use approval, dedupe *(Phase 2 stage 1)* |
| `test_risk_service.py` | 31 | Risk register against seed data; stockout vs low stock; pure-rule cases; missing safety stock and due dates *(stage 2, checkpoint)* |
| `test_legacy_schema.py` | 11 | Services and 5 endpoints on a throwaway schema with the original database's nullable columns: flags, no 500s, on-time rate, requisition rejection *(checkpoint)* |
| `test_audit_service.py` | 7 | Audit trail; append-only trigger; transactional rollback *(stage 2)* |
| `test_action_service.py` | 48 | Action catalog, per-risk validation, duplicate skipping by target, notification built from the risk, exactly-once approval incl. 4-thread concurrency, stale execution *(stages 3, 8)* |
| `test_risk_review_workflow.py` | 18 | Orchestrator end to end with a stub reasoner: top-N, partial/unavailable reasoning, timeout, dedupe across reviews, never executes *(stage 4)* |
| `test_reasoners.py` | 20 | JSON parsing, prompt contents, one tool-free repair, call counting, provider error stripping, `LLM_MODEL`, retry on 429 *(stages 4, 8)* |
| `test_risk_review_api.py` | 26 | `/api/risk-review` auth matrix, exactly-once over HTTP (409), 503-vs-403 ordering, rate limit *(stage 5)* |
| `test_mcp_tools.py` | 13 | 16-tool inventory drift test; `get_item_supply_chain`; the real subprocess gets `DATABASE_URL` and lists exactly the read tools *(stages 5, 8)* |
| `test_migrations.py` | 6 | Migration matches `schema.sql`, idempotent, keeps rows, drops nothing; every `.sql` under `app/database/` committable *(stage 7)* |
| `test_eval_datasets.py` | 68 | Eval ground truth vs the code: every scenario's register, targets, chat facts in tool output, held-out disjointness *(Phase 3 stage 2)* |
| `test_eval_compare.py` | 6 | Model comparison: Newcombe CI, sign test, per-case wins, metric lookup, hand-corrected flag filter *(Phase 3)* |
| `test_evidence_service.py` | 7 | Staged stage 6 evidence check (not wired in): levels, flagged statements, untrusted shapes, caps *(Phase 3)* |
| `test_eval_judge.py` | 7 | Judge jobs, reply parsing, version-keyed cache, Cohen's kappa, trusted rule, recorded agreement *(Phase 3 stage 4)* |
| `test_eval_scorers.py` | 47 | Fact base vs seed; claim checker on verbatim live failures (wrong denominator, "only PO", invented deadlines, demand data, claimed actions, misattribution, invented names); suite scorers; known blind spots pinned *(Phase 3 stage 3)* |
| `test_eval_harness.py` | 13 | Eval spending guard and model wrapper, phase/run limits, held-out limit, Wilson intervals, re-scoring a recorded run, candidate-model run ids *(Phase 3 stage 1)* |

**Testing approach.** Tests run against a real PostgreSQL database
(`ai_ops_test`, created and seeded from `schema.sql` + `seed.sql`) — the cursor
is never mocked, because the SQL *is* the business logic. Expected values are
derived by reading `seed.sql`, not by running the code. Seed dates are relative
to `CURRENT_DATE` so derived metrics stay stable over time.

**Verified beyond the suite:**

- No credential ships in the built frontend bundle — `grep` of `out/` for
  `X-API-Key` and `NEXT_PUBLIC_API_KEY` returns nothing.
- Live 10-step auth smoke test: 401 → login → HttpOnly cookie → 200 → service
  key → logout → 401; brute force → 429 with `retry-after: 60`.
- `npm run lint` clean; `npm run build` succeeds.

- Live model (stage 8): 19 reviews plus a 24/24 API smoke test against a real
  `uvicorn` — see the [stage log](#stage-8--live-validation).

**Not covered** (tracked in appendix B §6): a scored eval of the agents, the
report builders, and the Slack handler's error branch.

---

## 6. Architectural decisions

### Phase 1

| Decision | Rationale | Alternative rejected |
|---|---|---|
| **HttpOnly JWT session cookie** | A static export cannot hold a secret; a cookie requires no Node server, so the deployment topology is unchanged | Bearer token in `localStorage` — readable by any XSS; a BFF proxy — needs a Node process |
| **Two MCP connections, one module** | Read-only scope enforced where the tool list is built, not where the prompt is written | Prompt instruction only — defeated by one injection |
| **Blanket router dependency for `/api/metrics`** | New endpoints inherit auth by default; forgetting is the safe direction | Per-route decorators — one omission is a silent hole |
| **Lazy config reads** (`jwt_secret()` not a module constant) | Import-time binding makes behaviour depend on import order; it cost a full debugging session during Phase 1 | Module-level constants |
| **PBKDF2-HMAC-SHA256, 390 k iterations, stdlib** | Tunable work factor, no new crypto dependency | `bcrypt`/`argon2` — better, but a new dependency for one password |
| **Non-short-circuiting login** | Checking every configured account removes the response-time oracle on which usernames exist | Early `return` on username mismatch |
| **Custom 429 handler** | slowapi's `headers_enabled=True` requires a `response` parameter on every decorated endpoint — it broke 17 tests | Enabling the built-in header support |
| **Real test database, no mocks** | The SQL is the logic; a mocked cursor tests nothing | `unittest.mock` on psycopg2 |
| **Sync `def` metrics routes** | psycopg2 blocks; `async def` would stall the event loop that also serves Slack and the agent | `async def` everywhere |
| **Service-layer-only SQL** | The dashboard and the agent call the same functions, so they can never report different numbers | Query in routers or MCP tools |

### Phase 2

| Decision | Rationale | Alternative rejected |
|---|---|---|
| **Fixed pipeline; the model fills one step** | Reproducible, testable with a stub, cost-bounded, auditable | Free-form ReAct loop over all tools |
| **Risk detection and ranking in SQL/Python** | Same data → same register; matches the dashboard; re-derivable from audit | Ask the model to find and rank risks |
| **Ordinal sort, not a weighted score** | Explainable total order, no invented weights | `0.5·exposure + 0.3·urgency + …` |
| **Closed catalog of 5 action types, validated per risk** | Injection can't invent or retarget an action | Model names functions / free-form actions |
| **Code computes quantities; bad supplier rejected** | Numbers have one right answer; sourcing choices don't | Trust the model's parameters |
| **Conditional-`UPDATE` claim, committed before execution** | Exactly-once with no app-level locking; tested with 4 threads | Read-then-write check; advisory locks |
| **Re-validate at execution** | Never act on a problem that has gone away | Execute the stored proposal as-is |
| **Documents + Slack only, no email/PO writes** | Nothing irreversible; ERP stays the system of record | Insert POs / send email |
| **Analyst always on the read-only MCP connection** | Analysis never needs a write tool | Scope by caller role |
| **JSON-in-text + one repair turn** | Works with any chat model; provider support for schema mode was untestable | SDK `output_type` structured output |
| **Reasoning failure ≠ run failure** | Register is useful with the model down | Fail the run |
| **Append-only audit via DB trigger, same transaction as each change** | Bugs can't rewrite history; no change without its event | Convention only |
| **Slack notify-only, counts only** | Slack has no role mapping; no data leaves for Slack | Approve from Slack |
| **One plain SQL migration + drift test** | Safe production upgrade without adopting a migration framework for one file | Alembic now; "just run schema.sql" |
| **Dedupe open actions by target** *(stage 8)* | Two risks can implicate one supplier; the approver should see its escalation once | Dedupe by risk (the original) |
| **Notification text built by code** *(stage 8)* | Live model drafts claimed unapproved actions; a prompt rule didn't stop it | Keep model text and rely on the prompt |
| **Router-chosen provider, retries on** *(stage 8)* | Two pinned providers failed in one day | Pin a provider |

### Documentation phase

| Decision | Rationale |
|---|---|
| **Docs update in the same change as code** | Documentation accuracy decays silently; "later" never arrives. Enforced by project rules with a change-type → chapter map |
| **Label gaps as gaps** | The honest weaknesses sections are the most useful part of the guide and the most credible in an interview |
| **Quote real code, real paths** | A reader must be able to navigate from the guide to the file |

---

## 7. Phase 2 — approved design

### 7.1 Why it is needed

The agent today is a **single-turn question answerer**: one prompt → one tool
call → prose. Nothing in it identifies risk, investigates, prioritizes,
recommends, drafts, gates, or records.

The sharpest gap is that **nothing joins the inventory and procurement
domains**. The dashboard reported the low-stock list and the 5 delayed POs as
separate facts and never notices they are the same crisis. Verified against
`seed.sql`:

```
item             stock/reorder  gap  open POs  delayed  $ at risk  max late  inbound supplier
Conveyor Belts        3 / 10      11      1         1     $5,000      25d    Falcon Logistics (0% on-time, sole source)
Steel Brackets        5 / 20      25      2         2     $2,500      10d    Acme Robotics (50% on-time)
                                                                             ← Summit Materials also supplies this item, on-time
Packaging Film       12 / 15       8      0         0         $0       0d    none — no inbound coverage at all
Safety Gloves         8 /  8       2      0         0         $0       0d    none (boundary case)
```

Four materially different problems needing four different actions. Conveyor
Belts is a sole-source failure needing escalation. Steel Brackets has a working
alternative supplier and needs a switch, not an escalation. Packaging Film needs
a requisition nobody raised.

### 7.2 Core principle

> **The LLM reasons. It never computes, never ranks, and never names an action.**

```
┌─ DETERMINISTIC ────────────────────────────────────────────────┐
│  risk_service.py    SQL rules → risks, value_at_risk, severity │
│  risk_service.py    prioritize() → total order, no LLM input   │
│  action_service.py  closed catalog, Pydantic params, recompute │
│  audit_service.py   append-only event log                      │
└────────────────────────────────────────────────────────────────┘
          ↑ facts in                       validated proposals in ↑
┌─ LLM, BOUNDED ─────────────────────────────────────────────────┐
│  investigate(risk)  read-only MCP tools, max_turns=6           │
│  recommend(risk)    picks action TYPE from catalog + params    │
│  draft(action)      supplier email subject + body              │
└────────────────────────────────────────────────────────────────┘
┌─ HUMAN ────────────────────────────────────────────────────────┐
│  approve / reject per action, operator role only               │
└────────────────────────────────────────────────────────────────┘
```

The enterprise failure mode of agents is **reliability, not capability**. A
scaffolded pipeline is reproducible, unit-testable without an LLM, cost-bounded,
and auditable. A free-form ReAct loop demos well once and cannot be tested.

### 7.3 Workflow

```
POST /api/risk-review/runs  (operator)
  ├─ 1. agent_runs row: status='running'               ── audit: run_started
  ├─ 2. DETECT       risk_service.detect_risks()       ── 5 SQL rules, no LLM
  ├─ 3. PRIORITIZE   risk_service.prioritize()         ── tuple sort, top 5
  ├─ 4. INVESTIGATE  reasoner.investigate() per risk   ── read-only MCP tools
  ├─ 5. RECOMMEND    reasoner.recommend() → validate   ── invalid dropped + logged
  ├─ 6. DRAFT        reasoner.draft() for escalations
  ├─ 7. PERSIST      agent_actions status='proposed'   ── audit: action_proposed
  ══════════════ HUMAN GATE ══════════════
  ├─ approve → EXECUTE → outcome JSONB                 ── audit: action_executed
  └─ reject  → terminal                                ── audit: action_rejected
```

**Degradation:** if any LLM stage fails or times out, the run completes with
`reasoning_status='degraded'`, deterministic findings persisted, zero actions
proposed. The risk register works with the LLM entirely offline — deliberate,
not a fallback.

### 7.4 Deterministic risk rules

| # | Rule | Condition | Severity |
|---|---|---|---|
| 1 | `stockout_with_delayed_inbound` | low stock ∧ ≥1 open PO past expected date | **critical** if no alternative supplier has delivered the item, else **high** |
| 2 | `stockout_no_coverage` | low stock ∧ no open PO | **high** if gap ≥ reorder point, else **medium** |
| 3 | `supplier_unreliable` | delivered ≥1 ∧ on-time rate < 70% | **high** if spend share >15%, else **medium** |
| 4 | `po_critically_overdue` | open PO overdue > 14 days | **high** |
| 5 | `spend_concentration` | spend share > 20% ∧ on-time < 80% | **medium** |

`value_at_risk` is labelled an **exposure proxy, not a P&L figure** — the schema
has no unit cost or margin. Prioritization is an **ordinal tuple sort**
`(severity_rank, −value_at_risk, −urgency_days, risk_key)`, not a weighted
score, because invented weights produce unexplainable numbers.

### 7.5 Action catalog — closed set

| Type | Execution effect |
|---|---|
| `escalate_supplier_delay` | Writes `reports/escalations/<ts>_<supplier>.md` |
| `raise_reorder_requisition` | Writes a requisition markdown document |
| `flag_supplier_for_review` | Watchlist entry in the action outcome + audit event |
| `notify_operations_channel` | Posts the briefing to Slack |

Validation before persistence: type ∈ catalog · params parse against a per-type
Pydantic model · supplier exists · every PO id is currently delayed **and
belongs to that supplier** · item is currently low-stock · **quantity is
recomputed by code and overrides the model's value**.

**No irreversible side effects.** No email is sent (no SMTP configured) and no
`purchase_orders` row is inserted. The agent emits a requisition for the ERP; it
is not the system of record. That claim is deliberately narrower than "the agent
places orders."

### 7.6 New data model, API, MCP, frontend

**3 tables:** `agent_runs`, `agent_actions`, `agent_audit_events` (append-only).
Action state machine `proposed → approved → executed|failed` / `proposed →
rejected`; double-approval prevented by `UPDATE … WHERE status='proposed'` and a
`rowcount` check → second approve gets `409`.

**7 endpoints:** `GET /api/metrics/risk-register` (any authenticated, no LLM
cost) · `POST /api/risk-review/runs` (**operator**, `3/minute;40/day`) ·
`GET …/runs` · `GET …/runs/{id}` · `POST …/actions/{id}/approve` (**operator**) ·
`POST …/actions/{id}/reject` (**operator**) · `GET …/audit`.

Runs execute **synchronously** with a 90 s timeout, under Nginx's
`proxy_read_timeout 120s`; the run row is written before the LLM work so a crash
leaves a detectable stuck run.

**2 new read-only MCP tools** (14 → 16): `get_risk_register()` and
`get_item_supply_chain(item_name)`. Both are reads, so
`READ_ONLY_BLOCKED_MCP_TOOLS` is unchanged and the demo role gains both. The
workflow itself is deliberately **not** an MCP tool — a chat message should not
be able to spend five LLM calls and create pending operational actions.

**Frontend:** one new "Risk Review" section (register table, run panel, proposed
action cards with approve/reject, audit trail) plus `use-risk-review.ts` and
additions to `api.ts` / `types.ts`. Existing sections untouched.

**Demo restrictions preserved exactly:** demo can read the register, runs,
actions, and audit trail; it cannot start a run, approve, or reject.

### 7.7 Testing plan — ~45 new tests

`test_risk_service.py` (each rule against seed data) ·
`test_action_validation.py` (catalog closure, cross-supplier PO, quantity
override, injection-shaped strings) · `test_risk_review_workflow.py` (full
pipeline with a `StubReasoner`, **zero LLM calls**; degraded path; re-run
dedupe) · `test_action_approval.py` (state machine, 409, demo 403, audit chain) ·
`test_audit_service.py` · additions to `test_auth.py` and
`test_security_primitives.py` (catalog ↔ executor drift test).

A `Reasoner` protocol with `LlmReasoner` / `StubReasoner` implementations is what
makes the orchestrator, validation, approval machine, and audit trail testable
with no network and no API cost.

### 7.8 Implementation stages

Reordered on approval so the Slack bypass is fixed before any new workflow
exists. Live status is in the [stage log](#phase-2-stage-log).

| Stage | Work | Gate |
|---|---|---|
| **0** | Probe structured output (`output_type`) with the live model | Decides the reasoner's parsing approach |
| **1** | Fix the Slack approval-gate bypass + Slack handler tests | `pytest` green |
| **2** | Schema tables, stockout seed row, `audit_service`, `risk_service` + tests | `pytest` green, no LLM |
| **3** | Action catalog, validation, approval + execution + tests | `pytest` green |
| **4** | Orchestrator, `Reasoner` protocol, both implementations + tests | `pytest` green |
| **5** | 2 MCP tools, `routers/risk.py`, register endpoint + auth tests | `pytest` green, live smoke |
| **6** | Frontend "Risk Review" section | `npm run lint && npm run build` |
| **7** | Slack run notification, chapter 17, final verification | links + symbol verification |

Estimated size: ~1,400 lines backend, ~450 frontend, ~600 tests, ~1,200 docs.
**Zero new dependencies** — Pydantic, psycopg2, openai-agents and slowapi are
already present.

New env vars: `RISK_REVIEW_MAX_RISKS=5`, `RISK_REVIEW_TIMEOUT_SECONDS=90`,
`SLACK_OPS_CHANNEL` (optional).

### 7.9 Decisions — confirmed

All three recommended defaults were approved on 2026-11-29.

| # | Decision | Approved | Alternative not taken |
|---|---|---|---|
| 1 | Slack approval | **Notify-only**; approvals in the dashboard. Slack carries no role mapping — anyone in the channel could approve | Add a `SLACK_APPROVER_USER_IDS` allowlist and support `approve A-123` in Slack |
| 2 | Requisition execution | **Writes a requisition document**; does not insert a `purchase_orders` row | Insert a real PO with `status='agent_requisition'` |
| 3 | Catalog size | **All 4 action types** | Ship 2 (escalation + requisition) and defer the rest |

### 7.10 Phase 2 trade-offs, as proposed

1. **Scaffolded pipeline over free-form ReAct** — costs autonomy, buys
   reproducibility, testability, bounded cost, auditability.
2. **Deterministic detection and ranking** — costs rule tuning, buys the
   guarantee that the dashboard and agent can never disagree.
3. **Closed action catalog with recomputed params** — costs a code change per new
   action type, buys immunity to injection-driven action invention.
4. **Documents, not side effects** — weaker demo claim, honest system.
5. **Synchronous runs** — simple, won't survive long reviews or horizontal scale.
6. **Structured output is the one real unknown** — `output_type` sends a JSON
   schema and `gpt-oss-20b` via Fireworks may not honour strict mode. Mitigation:
   `strict_json_schema=False`, Pydantic validate, one repair retry, then degrade.
   **This is why Stage 0 exists.**
7. **`item_name` is a text join** — no item master table. Seed data is
   consistent; real data would not be. To be documented as a limitation; an
   `items` table is deferred.
8. **Two approval mechanisms coexist** — the Slack report gate keeps its
   in-memory dicts (preserving existing behaviour); risk actions use the DB.
9. **`schema.sql` reinit wipes run history** — correct for dev/CI, to be noted in
   the file header.

---

### 7.11 Additional requirements from approval

Added by the approval on 2026-11-29, on top of §7.1–7.10:

1. **Fix the Slack approval bypass before enabling new workflows** → stage 1, done.
2. **Alternative supplier recommendations** as a supported action, with
   validation → a fifth action type, `recommend_alternative_supplier`. The
   alternative must have delivered the item before, have no currently delayed
   PO for it, and meet the on-time threshold; the code computes the qualified
   set and the model may only pick from it.
3. **Distinguish low-stock risks from actual stockouts** → every inventory
   risk carries `inventory_status` of `stockout` (`current_stock = 0`) or
   `low_stock`; stockouts rank first within a severity tier. A synthetic
   zero-stock item is added to `seed.sql` so the distinction is visible.
4. **Duplicate approvals must not cause duplicate execution or
   notifications** → approval claims the row with a conditional `UPDATE`;
   only the request that wins the claim executes. A concurrent-approval test
   proves it.
5. **Docs and this file updated after each stage; tests run after each
   stage** → the stage log above.

---

## 8. Items that need you

| # | Item | Why it needs you |
|---|---|---|
| 1 | **Decide when to push and merge `checkpoint/phase-1-2`** | Committed locally with your approval; not pushed. Pushing triggers CI on GitHub. Standing instruction is no push without explicit approval |
| 2 | **Delete the stale `NEXT_PUBLIC_API_KEY` line** from `frontend/.env.local` and `.env.production.local`, and add the new auth vars to `.env` | Those files are never read or modified by this work. Required for the new auth to run locally. See `.env.example` and `frontend/.env.example` |
| 3 | **Decide the demo account's data exposure** | The demo role is code-enforced read-only, but "synthetic data only" **cannot be enforced in code**. If the production database holds realistic procurement data, the demo account will see it. This is an ops decision to settle **before sharing demo credentials** |
| 4 | **Choose a provider policy before any real data** | Credits are restored and the live path works. With no pin, the router picks the inference company per request — live, it relayed through a third party (`x-inference-provider: openrouter`). That's fine for synthetic data; for real procurement data, pin a provider whose data terms you've checked via `LLM_MODEL` (appendix B 1.9, 1.14) |
| 5 | **Apply the Phase 2 migration in production** — when you decide to deploy | Back up first, then `psql -v ON_ERROR_STOP=1 -f app/database/migrations/001_agent_tables.sql`. **Never** `schema.sql` or `init_db` on a database with data. Add `RISK_REVIEW_*`, optionally `SLACK_OPS_CHANNEL` and `LLM_MODEL`, to `.env`. Nothing has been deployed |
| 6 | **Check the real rows for missing values before deploying Phase 2** | The code now handles NULL safety stock, expected dates and suppliers (appendix B 4.13), but no rows were read, so how many exist is unknown. After deploying, `GET /api/metrics/data-quality` lists them. Before that, a read-only check you can run: `SELECT count(*) FILTER (WHERE safety_stock IS NULL) FROM inventory;` and `SELECT count(*) FILTER (WHERE expected_delivery_date IS NULL OR supplier_id IS NULL) FROM purchase_orders;`. A PO with no supplier is still left out of spend and the register (4.14) |

---

## 9. Roadmap beyond Phase 2

Derived from `docs/learning/appendix-b-limitations.md` §8, which carries the
full 93-item catalogue with severities and locations.

### Phase 3 — Reliability and evaluation

The project's defining gap is that **agent quality is unmeasured**.

1. **Agent evaluation harness** (limitation 1.1, severity High) — 20–30
   question → expected-tool cases, scored as a pass rate, run on a schedule. A
   wrong tool currently produces a confident wrong answer with no detection.
   Phase 2 adds a second target: the risk analyst (6.10). Stage 8 measured it
   by hand; the scored version should check root-cause facts, flag any
   number in a draft that isn't in the risk facts (1.10), and track the
   validator's rejection rate.
2. **Agent observability** (1.2, High) — one structured log line per run: tool
   calls, duration, token spend.
3. ~~**Slack handler tests** (6.2)~~ — mostly done in Phase 2 stage 1;
   `url_verification`, the `bot_message` filter and the error branch remain.
4. **Bound `processed_event_ids`** (3.1) — an unbounded in-memory set; two lines.
5. **`temperature=0` on the chat agent** (1.3). ~~Retry/backoff (1.4)~~,
   ~~model id from an env var (1.11)~~ and ~~`DATABASE_URL` to the MCP
   subprocess (3.14)~~ — done in stage 8.
6. **Record tokens and cost per review** (1.13) — measured in stage 8 by a
   script; the app itself still records only `llm_calls`.

### Phase 4 — Hardening

6. **Allowlist instead of blocklist** for the read-only MCP scope (2.4) — the
   blocklist fails *open* for a newly added tool. Replace with
   `allowed_tool_names` listing the 13 read tools.
7. **Verify the Slack signature before branching** (2.5) — `url_verification` is
   currently handled first, giving one unauthenticated echo path, and
   `payload["challenge"]` can `KeyError` → 500.
8. **Rate-limit `POST /generate-report`** (see [§10](#10-known-gaps-carried-forward))
   — its sibling is limited; it is not.
9. **Validate `draft_sales_report_email`'s `report_path`** — the only unvalidated
   model-controlled argument in the tool surface.
10. **Escape ReportLab markup** — unescaped `<`, `>`, `&` from supplier names
    reach `Paragraph`.
11. **Read-only database role** (2.10) and **connection pooling** (3.4).
12. **`ruff` in CI** (5.12), **real `/health` check** (3.6), **TS types generated
    from OpenAPI** (5.13) — removing the hand-mirroring of
    `frontend/src/lib/types.ts`.

### Phase 5 — Presentation

13. ~~**Rename the "AI Insights" dashboard section** (7.1).~~ Done in the
    frontend redesign: it is now "Briefing", marked rule-derived, driven by
    deterministic rules in `frontend/src/lib/derive-dashboard-text.ts`.
14. **Fix the on-time rate semantics** (4.2, 4.3) — the current rate divides by
    *delivered* POs, so a supplier with everything still outstanding reads as
    100%.

### Explicitly not recommended

Kubernetes or a microservices split · a users table / full RBAC until there is
more than one operator · Alembic until the schema starts changing · moving off
EC2 · a job queue for reports until renders take seconds.

**Scaling is blocked by state, not compute** — the in-memory rate limiter,
`processed_event_ids`, and the Slack pending-report dicts all break with a second
worker. Fix those before adding instances.

---

## 10. Known gaps carried forward

Full catalogue: `docs/learning/appendix-b-limitations.md` (93 items; 2.6
fixed in Phase 2; 1.4, 1.11, 3.14 and 6.5 fixed in the live validation; 2.17, 4.13 and 7.6 fixed and 7.7 closed as a misdiagnosis at the checkpoint). The ones that most affect how much this
system can currently be trusted:

| Severity | Gap | Where |
|---|---|---|
| **High** | No agent evaluation harness — tool-selection accuracy unmeasured | — |
| **High** | No agent observability — no record of tool calls, latency, or spend | `app/main.py` `/run-agent` |
| Medium | Model-written draft text can be wrong (wrong counts, invented deadlines) — validated by hand, no scored eval | `app/workflows/reasoners.py` |
| Medium (if real data) | Router-chosen provider: who processes the data can change per request | `app/agent.py` |
| Medium | A PO with no supplier is reported but left out of spend, the scorecard and the risk register | `procurement_metrics_service.py`, `risk_service.py` |
| **High before real data** | Inventory and POs are joined on `item_name` text; a misspelled PO silently stops counting as inbound supply | `app/services/risk_service.py` |
| Medium | Risk review approvals are self-approval (single operator) | `app/services/action_service.py` |
| Medium | `url_verification` handled before signature verification; `payload["challenge"]` can `KeyError` → 500 | `app/main.py:275` |
| Medium | Read-only MCP scope is a **blocklist**, so it fails open for a new tool | `app/security.py` |
| Medium | `draft_sales_report_email`'s `report_path` is unvalidated and model-controlled | `app/mcp_server.py:52` |
| Medium | No token revocation — a copied JWT stays valid up to 8 h | `app/security.py` |
| Medium | In-memory rate limits — reset on restart, per-process | `app/security.py` |
| Medium | `processed_event_ids` grows unbounded | `app/main.py:44` |
| Medium | Slack pending-report state is in-memory — lost on restart, wrong with 2 workers | `app/main.py:47-53` |
| Medium | No Slack identity → app role mapping; workspace membership is the implicit credential | `app/main.py` |
| Low | `POST /generate-report` has no rate limit while `/generate-operations-report` does | `app/main.py:240` |
| Low | ReportLab markup injection — unescaped `<`, `>`, `&` from supplier names | report services |
| Low | Six frontend files still reference the deleted `app/dashboard.py` in comments | `frontend/src/**` |
| Low | The phone-width layout check isn't in CI | `frontend/scripts/check-mobile-layout.cjs` |
| Low | An approved action stranded by a crash is never resumed (fails safe: never runs twice) | `app/services/action_service.py` |

---

## 11. How to verify this status

```bash
# Backend tests — expect the count in the stage log
source .venv/bin/activate && python -m pytest -q

# Frontend — both must pass
cd frontend && npm run lint && npm run build

# Agent from the CLI — no HTTP, no auth, no rate limits (real model calls)
python -m app.run_agent "show me low stock items"

# One live risk review on ai_ops_test with tokens, billed cost and time (~$0.001)
python -m scripts.live_risk_review --approve

# Migration drift + idempotency only
python -m pytest tests/test_migrations.py -v

# What is uncommitted
git status --short
```

Standing constraints in force: no commit or push without explicit approval · no
deployment or production infrastructure changes · never read or expose `.env`,
`backup_*.sql`, or production data · documentation updates ship in the same
change as the code (project rules).
