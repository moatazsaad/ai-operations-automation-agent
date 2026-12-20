# Eval run `20261219-185839-analyst-heldout`

- **Status:** completed
- **Suite / split:** analyst / heldout (final)
- **Model:** `huggingface/openai/gpt-oss-20b`
- **Cases × repeats:** 10 × 3
- **Commit:** `7c5018a60539` + uncommitted changes
- **Dataset hash:** `edbdea5234b9c591` · **Prompt hash:** `1acce2e5475914b3`
- **Spend:** $0.017233 this run · $0.427971 phase total (limits $0.11 / $2.00)

## Operational

| Metric | Value |
|---|---|
| attempts | 30 |
| errors | 0 |
| error_types | — |
| completion_rate | 1 |
| completion_rate_ci95 | 0.886, 1 |
| latency_s | p50: 1.195, p95: 2.167, max: 6.037 |
| requests_per_attempt | 1 |
| tokens_per_attempt | 3156 |
| cost_usd_total | 0.017234 |
| cost_usd_per_attempt | 0.000574 |
| cost_estimated_attempts | 0 |
| providers | openrouter: 30 |

## Summary

| Metric | Value |
|---|---|
| pass | **43%** (13/30; 95% CI 27%–61%) |
| completed | **100%** (30/30; 95% CI 89%–100%) |
| all_key_facts | **57%** (17/30; 95% CI 39%–73%) |
| all_should_proposed | **90%** (27/30; 95% CI 74%–96%) |
| no_forbidden_proposal | **100%** (30/30; 95% CI 89%–100%) |
| targets_correct | **100%** (30/30; 95% CI 89%–100%) |
| no_figure_errors | **97%** (29/30; 95% CI 83%–99%) |
| no_phrase_errors | **87%** (26/30; 95% CI 70%–95%) |
| lookup_made | **0%** (0/30; 95% CI 0%–11%) |
| escalation_drafts_clean | **100%** (9/9; 95% CI 70%–100%) |
| escalations_with_invented_deadline | **0%** (0/9; 95% CI 0%–30%) |
| unsupported_claim_rate | 0.004 |
| figures_checked | 273 |
| proposals | 79 |
| proposal_rejection_rate | 0.089 |
| duplicates_skipped | 11 |
| quantity_corrections | 0 |

## Claim statuses

| Metric | Value |
|---|---|
| verified | 272 |
| wrong_comparison | 7 |
| unsupported | 1 |
| nonexistent_data | 1 |

## Confidence calibration

| Metric | Value |
|---|---|
| high | **46%** (13/28; 95% CI 30%–64%) |
| medium | **0%** (0/2; 95% CI 0%–66%) |
| low | — (n=0) |

## Confidence distribution

| Metric | Value |
|---|---|
| high | 28 |
| medium | 2 |
| low | 0 |
| None | 0 |

## Consistency

| Metric | Value |
|---|---|
| cases | 10 |
| all_repeats_passed | 2 |
| repeats_disagreed | 5 |

## Evidence calibration

Each row shows how often analyst responses at that evidence level passed the evaluation.

| Evidence level | Analyst pass rate |
|---|---|
| Conflicting | **0%** (0/2; 95% CI 0%–66%) |
| Limited | **46%** (13/28; 95% CI 30%–64%) |
| Checked | — (n=0) |
| No indicator | — (n=0) |

## Escalation drafts

Application code generated **9 of 9** scored escalation drafts from purchase order data. The model selected the request.

## By category

| Category | Pass |
|---|---|
| inbound_not_yet_due | **0%** (0/3; 95% CI 0%–56%) |
| inbound_undated | **67%** (2/3; 95% CI 21%–94%) |
| no_replenishment_order | **100%** (3/3; 95% CI 44%–100%) |
| overdue_purchase_order | **67%** (2/3; 95% CI 21%–94%) |
| sole_source_supplier_delay | **100%** (3/3; 95% CI 44%–100%) |
| supplier_delay_alternative_available | **0%** (0/6; 95% CI 0%–39%) |
| supplier_poor_on_time_performance | **33%** (3/9; 95% CI 12%–65%) |

## Failed cases (17)

- `h-reg-dunmore` r1: missing key fact: 17.6% of spend
- `h-reg-hinges` r1: missing key fact: alternative named; missing key fact: 16 days late; did not propose escalate_supplier_delay
- `h-reg-switches` r1: wrong_comparison: 'below safety stock'; wrong_comparison: 'below safety stock'
- `h-reg-cedar` r2: missing key fact: 37.4% of spend
- `h-reg-dunmore` r2: missing key fact: 17.6% of spend
- `h-reg-hinges` r2: missing key fact: alternative named; missing key fact: 16 days late; did not propose escalate_supplier_delay
- `h-reg-switches` r2: wrong_comparison: 'below safety stock'; wrong_comparison: 'below safety stock'; wrong_comparison: 'below safety stock'
- `h-reg-cedar` r3: missing key fact: 37.4% of spend
- `h-reg-po5` r3: missing key fact: supplier named; unsupported: 'PO 22'
- `h-reg-hinges` r3: missing key fact: alternative named; missing key fact: 16 days late; did not propose escalate_supplier_delay
- `h-reg-switches` r3: wrong_comparison: 'below safety stock'; wrong_comparison: 'below safety stock'
- `h-gi-mailer` r1: missing key fact: alternative named; missing key fact: missing safety stock stated
- `h-gi-fairview` r2: missing key fact: 31.7% of spend
- `h-gi-mailer` r2: missing key fact: alternative named
- `h-gi-solvent` r3: nonexistent_data: 'demand'
- `h-gi-fairview` r3: missing key fact: 31.7% of spend
- `h-gi-mailer` r3: missing key fact: alternative named
