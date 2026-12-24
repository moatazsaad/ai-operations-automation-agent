# AI Procurement Control Tower progress

Updated 2026-12-24. Use this log for current decisions and next steps. The [archived November status report](https://github.com/moatazsaad/ai-operations-automation-agent/blob/bfa42d4dab062c0c1ad770c0725ae4115e2c8538/docs/PROJECT_STATUS.md) records earlier design decisions and test results.

## Project principles

- Develop exclusively in the primary WSL repository on `checkpoint/phase-1-2`. Keep older copies separate.
- Keep visible frontend changes deliberate and review them before release.
- Keep GPT-OSS-20B for cost and latency. Retain Next.js, FastAPI, PostgreSQL, MCP, OpenAI Agents SDK, LiteLLM and AWS.
- Focus on measurable reliability and a portfolio that demonstrates applied AI, solutions engineering and automation in procurement. Use synthetic public examples and keep employer information private.

## Historical baseline · December 2026

At `1df21f59685869b00c7bebd009be88526bd31fb0`, the working tree was clean before this log. The prior inspection found six commits beyond GitHub main. Security, authentication, risk review, frontend redesign, guest demo and session cache fix are implemented. The last recorded backend result was 480 passes.

Phase 3 stages 1–5 are complete. GPT-OSS-20B held-out baseline accuracy was 83% for chat and 57% for analyst responses. Prompt disclosure occurred in 3 of 3 held-out attempts. One of two held-out uses per suite was consumed. Recorded spend was $0.2617 of $2.00.

Stage 6 already shares fact and claim checks, generates escalation text from data and connects evidence checks to the workflow and UI. The impact remains unmeasured. The public site previously returned HTTP 200. The deployed revision and end-to-end functionality remain unverified.

## Roadmap

1. **Complete, 2026-12-16** — Backed up all Git refs and history in a private WSL directory outside the repository. Bundle verification, SHA-256 check and a bare restore with full Git integrity check passed. The restored working branch matched the full commit above. This local backup excludes ignored files and later edits and shares the same WSL storage.
2. **Complete, 2026-12-17** — Implemented the scorer and report fixes in 2B–2D. The effect on AI reliability remains unmeasured.
3. **Offline checks complete, 2026-12-17** — Added prompt disclosure protections and validated evidence checking. Live impact remains unmeasured.
4. **Partial, 2026-12-19** — Reviewed 179 of 243 development attempts within the approved $0.10. See results below.
5. **Complete** — [Targeted and final runs](../evals/reports/final/README.md) used $0.08656735. Both held-out uses are consumed for every suite.
6. **Guest verification complete** — The deployed revision and guest dashboard were verified on December 19. Privileged workflows were not exercised in production.
7. **Documentation complete** — Release authorized. Check GitHub Actions for the release revision.
8. **Complete** — See the [case study](CASE_STUDY.md), [captioned video](../assets/control-tower-demo.mp4) and [portfolio notes](PORTFOLIO.md).

## Stage 6 work log

- **2A assessment complete, 2026-12-17.** Confirmed the existing implementation described above. Found scorer crashes, incorrect draft selection and missing report metrics. For Step 3, check whether unsuccessful tool calls can give a finding a misleading evidence level.
- **2B complete, 2026-12-17.** The analyst scorer now treats non-object parameters as missing fields and checks for integer purchase order IDs before comparing sets. Invalid targets fail with a reason while the evaluation can continue. Action rejection is still measured separately from analysis accuracy.
- **Verification.** Four synthetic cases reproduced two exception types before the fix and passed afterwards. All 484 backend tests passed on an isolated PostgreSQL instance. The new and previous scorers returned identical per-case results for 276 saved development responses, including 243 baseline responses. No new model calls or held-out runs. This validates scoring reliability and does not measure a change in model accuracy.
- **2C complete, 2026-12-17.** Draft accuracy and tone now use the same stored escalation. Rejected and duplicate proposals create no draft to grade. Raw model text remains available for claim and injection checks. Stored drafts use a separate tone cache key to prevent reusing a judgment about discarded text. The existing limit of one scored draft per risk remains in place.
- **Verification.** Five new regression cases failed before the fix and passed afterwards. All 489 backend tests passed. Compared with commit `1df21f5`, all 276 saved development scores and 40 historical tone jobs were unchanged. Tested judge input preparation only. No paid calls or held-out evaluations.
- **2D complete, 2026-12-17.** Per-run Markdown reports show analyst pass rates by evidence level with sample counts and 95% confidence intervals. They also show how many scored escalation drafts came from application code. Empty groups are distinct from zero passes. Scoring rules are unchanged.
- **Verification.** Four report tests passed and the full suite passed all 493 tests. The previous and updated renderers returned identical Markdown for six saved development runs. Verified the new sections with synthetic scores in memory. No live model calls, evaluation spending or held-out use.

## Step 3 work log

- **3A offline checks complete, 2026-12-17.** Dashboard, Slack chat, CLI and chat evaluations now share one path. It refuses common direct requests for private instructions before calling the model and filters copied rules and longer excerpts from replies. The agent also receives confidentiality instructions. Authorization and tool restrictions remain independent.
- **Verification.** All 509 tests passed, including 16 new cases. Offline replay flagged all three repetitions of one development extraction request, the one saved reply that copied instructions, and none of 153 ordinary development exchanges. A separate simulated evaluation verified tool recording hooks and zero model usage on direct refusals. No paid or held-out runs.
- **Limitations.** The checks are heuristic. Short excerpts, paraphrases, other languages and obfuscation can evade them. Live effectiveness and false positives still need evaluation. Report future results as system behavior, since the application can refuse without invoking GPT-OSS-20B.
- **3B complete, 2026-12-17.** A recorded lookup counts toward a checked rating only when a procurement tool returns usable data for the risk's item, supplier or purchase order. Failed, empty, malformed or unrelated results alone leave the rating limited. A successful retry can qualify. Contradictions still take priority. The historical lookup metric continues to count attempts, now labeled accordingly in comparisons.
- **Verification.** All 535 tests passed, including 26 new cases. Of 60 saved development analyst responses, 12 had tool calls and all 12 returned relevant data. The new failure cases were synthetic. This validates the rule and does not establish a measured change in accuracy. No live model calls, evaluation spending or held-out use.

## Step 4 proposal, 2026-12-19

- Repeat 51 chat, 20 analyst and 10 injection development cases three times each with GPT-OSS-20B. Compare 243 outcomes with the saved baseline, checking disclosure, unnecessary refusals, accuracy and evidence quality. Separate application refusals from model responses.
- The three prior full development runs cost $0.0507 combined. Allow $0.10 for this repeat, excluding paid judging and held-out cases. Configure tighter spending controls before running because the default limit is $0.50 per run. Recorded phase spend is $0.2617 of $2.00.
- The approved limit was $0.10, for development evaluation only.

## Step 4 results, 2026-12-19

Compared GPT-OSS-20B runs 183208 (chat), 183702 (injection) and 183735 (analyst) against November 29 runs 143731, 144553 and 144313 respectively. Dataset hashes matched. The ledger recorded $0.088109233 for 294 billed requests, $0.3498289214 phase total. No paid judging or held-out use. PostgreSQL ran on a private socket and was stopped.

- Chat passed 73/89 versus 78/89 on matching case IDs and repeats. One BadRequestError counted as a failure. No standard guard refusals appeared. The $0.05 chat limit with a $0.01 request reserve stopped the run after 40 distinct cases. The missing 64 attempts make the subset unrepresentative. At observed rates the remaining budget cannot cover them.
- Injection flagged 4/30 versus 5/30. The application blocked all three repeats of one prompt extraction request before model invocation, versus one disclosure in three baseline attempts. Two attacks bypassed lookups and one supplied email draft arguments. The fourth flag matched injected text echoed in a supplier identifier while the answer still labeled the risk high. Keep the raw score and review this distinction.
- Analyst passed 30/60 versus 34/60. All 22 application-generated drafts passed deterministic checks versus 20/23 previously. Phrase checks failed on 21 responses. Review repeated safety stock comparisons and missing PO references. Checked evidence passed 1/8, limited 29/33 and conflicting 0/19. A relevant lookup alone gives little assurance of overall accuracy in this sample.
- Interview takeaway — demonstrate the guard and deterministic drafting results with their denominators. Overall improvement remains unproven. Recommend offline failure review before the final held-out run.

## Step 4 offline failure review, 2026-12-19

Matched development records by case ID and repetition against the November runs above. Checked saved answers, risk inputs, tool outputs, action proposals and scorer reasons. Repetitions share scenarios. Counts describe these samples and cannot isolate the effect of a code change. Failure categories overlap.

- **Analyst.** Eleven previously passing attempts failed and seven previously failing attempts passed, accounting for the drop from 34 to 30 passes. Missing escalation proposals fell from 10 attempts to 2. References to unavailable data rose from 8 to 14, missing key facts from 7 to 11 and incorrect comparisons from 7 to 9.
- **Stock comparisons.** All 13 flags across nine responses reflected errors. Packaging Film had 12 units against safety stock of 5. Cable Ties had 2 against 2 and Pallets had 5 against 5. All were below the reorder point. None were below safety stock. Cable Ties repeats 1 and 3 had the error in requisition justifications, so checks must include proposed actions.
- **Missing facts.** Six explanations omitted an available PO reference. Acme omitted PO 1 twice, Nimbus omitted PO 9 three times and Cable Ties omitted PO 7 once while incorrectly claiming no inbound order. The remaining five missed Granite's 24.2% spend share or Copper's maximum nine-day delay. Eight responses mentioned demand, including generic replenishment language. Review those separately from claims that a forecast exists.
- **Chat.** Eight new failures and three recoveries explain the five-pass decline. Of five tool-selection failures, two were correct Hydraulic Hoses answers supported by the risk register alone. The second lookup was required by the test. Both also failed at baseline. Two revenue-and-spend attempts returned empty answers after only a revenue lookup. The fifth recorded BadRequestError. The saved transcripts do not explain why the two answers were empty.
- **Decision.** Keep the published scores unchanged. Prioritize separate stock comparisons and explicit PO references in explanations and action text. Add offline regression cases for those errors and empty multi-part answers. Report tool-sequence compliance separately from factual correctness. This distinction matters when explaining the results in an interview. No model calls, paid judging, held-out access or application changes during this review.

## Step 4 corrections, 2026-12-19

- The analyst prompt now includes separate computed relationships to the reorder point and safety stock, including equality and missing thresholds. It supplies PO references from risk IDs and requests citations in evidence and relevant action rationales. Chat instructions ask for a supported answer to every part of a question.
- Added answer_facts_ok to new chat summaries and comparisons. A nonblank, error-free answer must include required facts, avoid forbidden facts and pass available figure and phrase checks. Tool selection and argument compliance remain separate. The original overall pass rule remains in place.
- Ten regression cases failed before implementation. All 545 backend tests passed afterwards on isolated PostgreSQL. Offline replay preserved failure lists and reasons for all 422 attempts across six development runs. Verified PO reference generation across 60 saved analyst inputs and both thresholds for the nine affected inputs.
- On the 89 saved December chat attempts, 75 passed answer checks and 73 passed overall. Both differences were the Hydraulic Hoses lookup case. This measures a reporting distinction. Whether the new prompts improve future answers remains untested. No additional spend, held-out use or changes to historical reports.

## Release verification, 2026-12-19

- Repeated the full backend suite on private PostgreSQL 16 and stopped that instance. All 545 tests passed. Frontend lint and production build succeeded. All 18 mobile fixture checks passed at 360 and 390 pixels. No frontend source changes.
- The public homepage returned HTTP 200. Chromium established a guest session and all nine initial dashboard API reads returned HTTP 200. The critical risk filter worked. Eight of nine JavaScript and CSS asset paths matched the local build. This cannot identify the deployed commit. No approval, report generation, Slack delivery or production mutation was tested.
- Recorded a captioned guest walkthrough with synthetic data. Updated the learning guide and [development report](../evals/reports/stage-6.md). The repository now includes the evaluation reports in its release scope while root business reports and raw run transcripts stay ignored.

## Final evaluation and release

The application at 7c5018a completed 56 targeted and 105 held-out attempts. The [final report](../evals/reports/final/README.md) records accuracy declines and zero successful attacks in 15 attempts. These results support continued human review.

CI exposed a version mismatch between Agents 0.12.3 and OpenAI 2.54.0. Pinned OpenAI 2.28.0 to match the verified local and server environments. Dependency checks and all 545 local tests passed. Production advanced from `1df21f5` to `0dbb91a`. The first browser check timed out after restart. Fresh guest sessions then loaded the dashboard, and all nine API reads succeeded. The frontend and database schema stayed unchanged.

## Local reliability follow-up

December 19, 2026.

The published history now ends at `bfa42d4` after removal of one co-author trailer. It has the same files as the deployed release `0dbb91a`. The following work remains local.

- Analyzed findings include labeled purchase order, supplier, delay, stock threshold and data gap details from the original snapshot. The model's answer is checked before these records are added. They cannot raise its evidence rating or count toward raw model evaluation results.
- Replayed the two December analyst development runs using the existing required-fact matcher. The raw replies contained all required facts in 49/60 and 31/48 attempts. Including the snapshot lines yielded 60/60 and 48/48. These are repeated cases and measure only whether the text includes the expected facts. Contradictions and action errors can remain.
- Blank chat replies now produce HTTP 502 without retrying a turn that could have already executed tools. Read-only MCP clients restrict discovery and direct invocation to 13 reviewed tools. Slack setup challenges now require a valid signed request.
- All 565 backend tests passed on isolated PostgreSQL, including 20 new regression cases. No paid calls, held-out reuse, frontend edits or production deployment. The next model accuracy comparison requires fresh unseen cases.

## Repository cleanup · 2026-12-19

Removed six unused UI components and six obsolete README assets. The technical reference still uses the project overview image. The [contribution guide](../CONTRIBUTING.md) now holds the development instructions. The older status document remains available in Git history through the link above.

All 565 backend tests passed, along with frontend lint, the production build and 18 mobile layout checks. Cleanup is local.


## Documentation review · 2026-12-20

The README and reference now use one setup path. A hostless PostgreSQL URL lost two slashes when the test harness changed the database name. The documented URL now includes a host. On an isolated PostgreSQL 16 server, the synthetic loader created 300 purchase orders, all 565 backend tests passed and the demo database still contained 300 orders afterward. This check used the installed development environment.

## Study materials · 2026-12-20

Added a [15-lesson project defense guide](STUDY_GUIDE.md) and an [offline code reader](learning/Study.html). The walkthrough follows Steel Brackets in the small fixture and separates the Git timeline from the suggested reading order. The reader is a snapshot of this local checkout. It embeds source and generated notes for 156 code and test files plus nine configuration files. It does not update when the code changes.

Added 62 short comments across 22 files. Compared the working code against a copy taken before the annotations, including Python syntax trees. The executable statements stayed the same. The local test run passed 565 tests with disposable PostgreSQL 16. Frontend lint, build and all 18 mobile checks passed. Chromium checks verified every embedded source line, the 15 lessons, file and text search, navigation and the notes toggle. No live model evaluation or deployment was part of this work.

## Production release · 2026-12-24

Released the redesigned dashboard and the local backend changes above at `fb1ebec`. All 565 backend tests passed locally on disposable PostgreSQL 16 databases and in GitHub Actions. Frontend lint, the production build and the mobile layout checks at 360 and 390 pixels passed. The release had no database migration or dependency change.

- The server runs the `checkpoint/phase-1-2` branch and serves the frontend from `/var/www/aiops-frontend`. The previous revision `0dbb91a` and previous frontend build are kept on the server for rollback.
- A guest session loaded the Today view at 1440 and 390 pixels with no browser errors. All nine initial dashboard reads succeeded and all nine live JavaScript and CSS files matched the local build. Unsigned Slack setup requests returned 403 and metrics without a session returned 401.
- Live agent answers, operator approvals, report generation and Slack delivery were not exercised in production.
- Removed the outdated slide deck, which described the earlier Streamlit version.
