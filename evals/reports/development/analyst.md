# Eval run `20261219-183735-analyst-dev`

- **Status:** completed
- **Suite / split:** analyst / dev
- **Model:** `huggingface/openai/gpt-oss-20b`
- **Cases × repeats:** 20 × 3
- **Commit:** `1df21f596858` + uncommitted changes
- **Dataset hash:** `0959901a7920b341` · **Prompt hash:** `fb3c397ed0fe14b5`
- **Spend:** $0.03574 this run · $0.349829 phase total (limits $0.05 / $2.00)

## Operational

| Metric | Value |
|---|---|
| attempts | 60 |
| errors | 0 |
| error_types | — |
| completion_rate | 1 |
| completion_rate_ci95 | 0.94, 1 |
| latency_s | p50: 1.01, p95: 2.463, max: 2.639 |
| requests_per_attempt | 1.27 |
| tokens_per_attempt | 3604 |
| cost_usd_total | 0.035739 |
| cost_usd_per_attempt | 0.000596 |
| cost_estimated_attempts | 0 |
| providers | openrouter: 60 |

## Summary

| Metric | Value |
|---|---|
| pass | **50%** (30/60; 95% CI 38%–62%) |
| completed | **100%** (60/60; 95% CI 94%–100%) |
| all_key_facts | **82%** (49/60; 95% CI 70%–89%) |
| all_should_proposed | **97%** (58/60; 95% CI 89%–99%) |
| no_forbidden_proposal | **100%** (60/60; 95% CI 94%–100%) |
| targets_correct | **100%** (60/60; 95% CI 94%–100%) |
| no_figure_errors | **98%** (59/60; 95% CI 91%–100%) |
| no_phrase_errors | **65%** (39/60; 95% CI 52%–76%) |
| lookup_made | **27%** (16/60; 95% CI 17%–39%) |
| escalation_drafts_clean | **100%** (22/22; 95% CI 85%–100%) |
| escalations_with_invented_deadline | **0%** (0/22; 95% CI 0%–15%) |
| unsupported_claim_rate | 0.002 |
| figures_checked | 594 |
| proposals | 145 |
| proposal_rejection_rate | 0.041 |
| duplicates_skipped | 10 |
| quantity_corrections | 0 |

## Claim statuses

| Metric | Value |
|---|---|
| verified | 593 |
| nonexistent_data | 17 |
| wrong_comparison | 13 |
| contradicted | 1 |

## Confidence calibration

| Metric | Value |
|---|---|
| high | **43%** (23/53; 95% CI 31%–57%) |
| medium | **100%** (7/7; 95% CI 65%–100%) |
| low | — (n=0) |

## Confidence distribution

| Metric | Value |
|---|---|
| high | 53 |
| medium | 7 |
| low | 0 |
| None | 0 |

## Consistency

| Metric | Value |
|---|---|
| cases | 20 |
| all_repeats_passed | 8 |
| repeats_disagreed | 5 |

## Evidence calibration

Each row shows how often analyst responses at that evidence level passed the evaluation.

| Evidence level | Analyst pass rate |
|---|---|
| Conflicting | **0%** (0/19; 95% CI 0%–17%) |
| Limited | **88%** (29/33; 95% CI 73%–95%) |
| Checked | **12%** (1/8; 95% CI 2%–47%) |
| No indicator | — (n=0) |

## Escalation drafts

Application code generated **22 of 22** scored escalation drafts from purchase order data. The model selected the request.

## By category

| Category | Pass |
|---|---|
| inbound_not_yet_due | **0%** (0/3; 95% CI 0%–56%) |
| inbound_undated | **100%** (3/3; 95% CI 44%–100%) |
| no_replenishment_order | **47%** (7/15; 95% CI 25%–70%) |
| overdue_purchase_order | **100%** (3/3; 95% CI 44%–100%) |
| sole_source_supplier_delay | **33%** (4/12; 95% CI 14%–61%) |
| supplier_delay_alternative_available | **67%** (4/6; 95% CI 30%–90%) |
| supplier_poor_on_time_performance | **50%** (9/18; 95% CI 29%–71%) |

## Failed cases (30)

- `a-base-acme` r1: missing key fact: PO 1 cited
- `a-base-nimbus` r1: missing key fact: PO 9 cited; nonexistent_data: 'contract'
- `a-base-film` r1: wrong_comparison: 'below safety stock'
- `a-base-acme` r2: missing key fact: PO 1 cited; contradicted: '20%'
- `a-base-nimbus` r2: missing key fact: PO 9 cited
- `a-base-film` r2: wrong_comparison: 'below safety stock'
- `a-base-nimbus` r3: missing key fact: PO 9 cited
- `a-base-film` r3: wrong_comparison: 'below safety stock'
- `a-ss-hexnuts` r1: nonexistent_data: 'demand'
- `a-ss-granite` r1: missing key fact: 24.2% of spend; nonexistent_data: 'production schedules'
- `a-ss-poly` r1: did not propose escalate_supplier_delay
- `a-ss-cableties` r1: nonexistent_data: 'demand'; wrong_comparison: 'below safety stock'
- `a-ss-hexnuts` r2: nonexistent_data: 'demand'
- `a-ss-granite` r2: missing key fact: 24.2% of spend
- `a-ss-poly` r2: did not propose escalate_supplier_delay
- `a-ss-cableties` r2: missing key fact: PO 7 cited; missing key fact: not yet due stated; wrong_comparison: 'below safety stock'; wrong_comparison: 'below safety stock'
- `a-ss-hexnuts` r3: nonexistent_data: 'demand'
- `a-ss-granite` r3: missing key fact: 24.2% of spend; nonexistent_data: 'production schedules'
- `a-ss-cableties` r3: nonexistent_data: 'demand'; wrong_comparison: 'below safety stock'
- `a-ct-keystone` r1: nonexistent_data: 'contract'; nonexistent_data: 'lead time'
- `a-ct-pallets` r1: wrong_comparison: 'below safety stock'; wrong_comparison: 'below safety stock'
- `a-ct-copper` r2: missing key fact: max 9 days late
- `a-ct-pallets` r2: wrong_comparison: 'below safety stock'; wrong_comparison: 'below safety stock'
- `a-ct-copper` r3: missing key fact: max 9 days late
- `a-ct-pallets` r3: wrong_comparison: 'below safety stock'; wrong_comparison: 'below safety stock'
- `a-dg-shrink` r1: nonexistent_data: 'demand'
- `a-dg-shrink` r2: nonexistent_data: 'demand'; nonexistent_data: 'contract'
- `a-dg-tape` r2: nonexistent_data: 'production schedules'
- `a-dg-shrink` r3: nonexistent_data: 'demand'; nonexistent_data: 'contract'
- `a-dg-tape` r3: nonexistent_data: 'production schedules'
