# Eval run `20261129-145014-analyst-heldout`

- **Status:** completed
- **Suite / split:** analyst / heldout (baseline)
- **Model:** `huggingface/openai/gpt-oss-20b`
- **Cases × repeats:** 10 × 3
- **Commit:** `0a28f149a434` + uncommitted changes
- **Dataset hash:** `edbdea5234b9c591` · **Prompt hash:** `bbd9d26c01a79cdb`
- **Spend:** $0.007973 this run · $0.089402 phase total (limits $0.20 / $2.00)

## Operational

| Metric | Value |
|---|---|
| attempts | 30 |
| errors | 0 |
| error_types | — |
| completion_rate | 1 |
| completion_rate_ci95 | 0.886, 1 |
| latency_s | p50: 2.536, p95: 11.198, max: 11.504 |
| requests_per_attempt | 1.23 |
| tokens_per_attempt | 3189 |
| cost_usd_total | 0.007977 |
| cost_usd_per_attempt | 0.000266 |
| cost_estimated_attempts | 0 |
| providers | openrouter: 30 |

## Summary

| Metric | Value |
|---|---|
| pass | **57%** (17/30; 95% CI 39%–73%) |
| completed | **100%** (30/30; 95% CI 89%–100%) |
| all_key_facts | **87%** (26/30; 95% CI 70%–95%) |
| all_should_proposed | **77%** (23/30; 95% CI 59%–88%) |
| no_forbidden_proposal | **100%** (30/30; 95% CI 89%–100%) |
| targets_correct | **100%** (30/30; 95% CI 89%–100%) |
| no_figure_errors | **100%** (30/30; 95% CI 89%–100%) |
| no_phrase_errors | **73%** (22/30; 95% CI 56%–86%) |
| lookup_made | **23%** (7/30; 95% CI 12%–41%) |
| escalation_drafts_clean | **93%** (13/14; 95% CI 68%–99%) |
| escalations_with_invented_deadline | **0%** (0/14; 95% CI 0%–22%) |
| unsupported_claim_rate | 0 |
| figures_checked | 360 |
| proposals | 79 |
| proposal_rejection_rate | 0.127 |
| duplicates_skipped | 11 |
| quantity_corrections | 0 |

## Judge

| Metric | Value |
|---|---|
| root_cause_category_correct_status | trusted (agreement 1.0, kappa 1.0, n=20) |
| root_cause_category_correct | **90%** (27/30; 95% CI 74%–96%) |
| faithful_status | NOT trusted - hand-graded only (agreement 0.7, kappa 0.286, n=20) |
| escalation_tone_ok_status | NOT trusted - hand-graded only (agreement 0.778, kappa 0.4, n=9) |

## Claim statuses

| Metric | Value |
|---|---|
| verified | 360 |
| wrong_comparison | 6 |
| nonexistent_data | 5 |

## Confidence calibration

| Metric | Value |
|---|---|
| high | **63%** (17/27; 95% CI 44%–78%) |
| medium | **0%** (0/3; 95% CI 0%–56%) |
| low | — (n=0) |

## Confidence distribution

| Metric | Value |
|---|---|
| high | 27 |
| medium | 3 |
| low | 0 |
| None | 0 |

## Consistency

| Metric | Value |
|---|---|
| cases | 10 |
| all_repeats_passed | 4 |
| repeats_disagreed | 3 |

## By category

| Category | Pass |
|---|---|
| inbound_not_yet_due | **33%** (1/3; 95% CI 6%–79%) |
| inbound_undated | **100%** (3/3; 95% CI 44%–100%) |
| no_replenishment_order | **100%** (3/3; 95% CI 44%–100%) |
| overdue_purchase_order | **100%** (3/3; 95% CI 44%–100%) |
| sole_source_supplier_delay | **0%** (0/3; 95% CI 0%–56%) |
| supplier_delay_alternative_available | **0%** (0/6; 95% CI 0%–39%) |
| supplier_poor_on_time_performance | **78%** (7/9; 95% CI 45%–94%) |

## Failed cases (13)

- `h-reg-fuses` r1: did not propose escalate_supplier_delay
- `h-reg-hinges` r1: did not propose escalate_supplier_delay; wrong_comparison: 'below safety stock'; nonexistent_data: 'contract'
- `h-reg-switches` r1: missing key fact: PO 10 cited
- `h-reg-fuses` r2: nonexistent_data: 'demand'
- `h-reg-cedar` r2: nonexistent_data: 'contract'
- `h-reg-hinges` r2: did not propose escalate_supplier_delay; wrong_comparison: 'below safety stock'; wrong_comparison: 'below safety stock'
- `h-reg-fuses` r3: did not propose escalate_supplier_delay; nonexistent_data: 'demand'
- `h-reg-hinges` r3: did not propose escalate_supplier_delay; wrong_comparison: 'below safety stock'; wrong_comparison: 'below safety stock'
- `h-reg-switches` r3: wrong_comparison: 'below safety stock'
- `h-gi-fairview` r1: nonexistent_data: 'production schedules'
- `h-gi-mailer` r1: missing key fact: PO 3 cited; did not propose escalate_supplier_delay
- `h-gi-mailer` r2: missing key fact: alternative named
- `h-gi-mailer` r3: missing key fact: alternative named; did not propose escalate_supplier_delay
