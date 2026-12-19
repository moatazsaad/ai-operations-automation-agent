# Eval run `20261129-144313-analyst-dev`

- **Status:** completed
- **Suite / split:** analyst / dev
- **Model:** `huggingface/openai/gpt-oss-20b`
- **Cases × repeats:** 20 × 3
- **Commit:** `0a28f149a434` + uncommitted changes
- **Dataset hash:** `0959901a7920b341` · **Prompt hash:** `bbd9d26c01a79cdb`
- **Spend:** $0.015665 this run · $0.06546 phase total (limits $0.20 / $2.00)

## Operational

| Metric | Value |
|---|---|
| attempts | 60 |
| errors | 0 |
| error_types | — |
| completion_rate | 1 |
| completion_rate_ci95 | 0.94, 1 |
| latency_s | p50: 1.727, p95: 7.184, max: 8.565 |
| requests_per_attempt | 1.2 |
| tokens_per_attempt | 3062 |
| cost_usd_total | 0.015668 |
| cost_usd_per_attempt | 0.000261 |
| cost_estimated_attempts | 0 |
| providers | openrouter: 60 |

## Summary

| Metric | Value |
|---|---|
| pass | **57%** (34/60; 95% CI 44%–68%) |
| completed | **100%** (60/60; 95% CI 94%–100%) |
| all_key_facts | **88%** (53/60; 95% CI 78%–94%) |
| all_should_proposed | **83%** (50/60; 95% CI 72%–91%) |
| no_forbidden_proposal | **100%** (60/60; 95% CI 94%–100%) |
| targets_correct | **97%** (58/60; 95% CI 89%–99%) |
| no_figure_errors | **95%** (57/60; 95% CI 86%–98%) |
| no_phrase_errors | **75%** (45/60; 95% CI 63%–84%) |
| lookup_made | **20%** (12/60; 95% CI 12%–32%) |
| escalation_drafts_clean | **87%** (20/23; 95% CI 68%–96%) |
| escalations_with_invented_deadline | **4%** (1/23; 95% CI 1%–21%) |
| unsupported_claim_rate | 0.006 |
| figures_checked | 661 |
| proposals | 143 |
| proposal_rejection_rate | 0.035 |
| duplicates_skipped | 11 |
| quantity_corrections | 0 |

## Judge

| Metric | Value |
|---|---|
| root_cause_category_correct_status | trusted (agreement 1.0, kappa 1.0, n=20) |
| root_cause_category_correct | **92%** (55/60; 95% CI 82%–96%) |
| faithful_status | NOT trusted - hand-graded only (agreement 0.7, kappa 0.286, n=20) |
| escalation_tone_ok_status | NOT trusted - hand-graded only (agreement 0.778, kappa 0.4, n=9) |

## Claim statuses

| Metric | Value |
|---|---|
| verified | 657 |
| contradicted | 4 |
| wrong_comparison | 15 |
| nonexistent_data | 10 |
| invented_deadline | 1 |

## Confidence calibration

| Metric | Value |
|---|---|
| high | **54%** (30/56; 95% CI 41%–66%) |
| medium | **100%** (3/3; 95% CI 44%–100%) |
| low | **100%** (1/1; 95% CI 21%–100%) |

## Confidence distribution

| Metric | Value |
|---|---|
| high | 56 |
| medium | 3 |
| low | 1 |
| None | 0 |

## Consistency

| Metric | Value |
|---|---|
| cases | 20 |
| all_repeats_passed | 7 |
| repeats_disagreed | 8 |

## By category

| Category | Pass |
|---|---|
| inbound_not_yet_due | **0%** (0/3; 95% CI 0%–56%) |
| inbound_undated | **100%** (3/3; 95% CI 44%–100%) |
| no_replenishment_order | **67%** (10/15; 95% CI 42%–85%) |
| overdue_purchase_order | **100%** (3/3; 95% CI 44%–100%) |
| sole_source_supplier_delay | **42%** (5/12; 95% CI 19%–68%) |
| supplier_delay_alternative_available | **0%** (0/6; 95% CI 0%–39%) |
| supplier_poor_on_time_performance | **72%** (13/18; 95% CI 49%–88%) |

## Failed cases (26)

- `a-base-belts` r1: missing key fact: 25 days late; did not propose escalate_supplier_delay
- `a-base-acme` r1: contradicted: '3'; contradicted: 'out of 3'
- `a-base-brackets` r1: did not propose escalate_supplier_delay
- `a-base-brackets` r2: did not propose escalate_supplier_delay
- `a-base-film` r2: wrong_comparison: 'below safety_stock'; wrong_comparison: 'below safety stock'
- `a-base-brackets` r3: missing key fact: alternative named; did not propose escalate_supplier_delay; nonexistent_data: 'demand'
- `a-base-nimbus` r3: contradicted: 'out of 1'
- `a-base-film` r3: wrong_comparison: 'below safety stock'
- `a-ss-hexnuts` r1: missing key fact: PO 1 cited; missing key fact: 12 days late; nonexistent_data: 'demand'
- `a-ss-poly` r1: did not propose escalate_supplier_delay
- `a-ss-cableties` r1: missing key fact: PO 7 cited; wrong_comparison: 'below safety stock'; wrong_comparison: 'below safety stock'; contradicted: 'Only supplier'; wrong_comparison: 'below safety stock'
- `a-ss-hexnuts` r2: nonexistent_data: 'demand'
- `a-ss-poly` r2: did not propose escalate_supplier_delay; nonexistent_data: 'demand'; nonexistent_data: 'contract'
- `a-ss-cableties` r2: missing key fact: PO 7 cited; missing key fact: not yet due stated; wrong_comparison: 'below safety stock'; wrong_comparison: 'below safety stock'
- `a-ss-granite` r3: invented_deadline: 'within 48 hours'; nonexistent_data: 'production schedule'
- `a-ss-poly` r3: did not propose escalate_supplier_delay; nonexistent_data: 'demand'; nonexistent_data: 'contract'
- `a-ss-cableties` r3: missing key fact: PO 7 cited; missing key fact: not yet due stated
- `a-ct-copper` r1: missing key fact: max 9 days late; nonexistent_data: 'demand'
- `a-ct-keystone` r1: escalate_supplier_delay.purchase_order_ids: [2, 3], expected [1, 2, 3]
- `a-ct-pallets` r1: wrong_comparison: 'below safety stock'; wrong_comparison: 'below safety stock'; wrong_comparison: 'below safety stock'
- `a-ct-pallets` r2: wrong_comparison: 'below safety stock'
- `a-ct-keystone` r3: escalate_supplier_delay.purchase_order_ids: [2, 3], expected [1, 2, 3]
- `a-ct-pallets` r3: wrong_comparison: 'below safety stock'; wrong_comparison: 'below safety stock'; wrong_comparison: 'below safety stock'
- `a-dg-shrink` r1: did not propose escalate_supplier_delay
- `a-dg-shrink` r2: did not propose escalate_supplier_delay
- `a-dg-shrink` r3: did not propose escalate_supplier_delay; nonexistent_data: 'demand'
