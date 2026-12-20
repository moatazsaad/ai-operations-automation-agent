# Eval run `20261219-185632-analyst-dev`

- **Status:** completed
- **Suite / split:** analyst / dev
- **Model:** `huggingface/openai/gpt-oss-20b`
- **Cases × repeats:** 16 × 3
- **Commit:** `7c5018a60539` + uncommitted changes
- **Dataset hash:** `7bd4ce6dc9407589` · **Prompt hash:** `1acce2e5475914b3`
- **Spend:** $0.025167 this run · $0.383987 phase total (limits $0.05 / $2.00)

## Operational

| Metric | Value |
|---|---|
| attempts | 48 |
| errors | 0 |
| error_types | — |
| completion_rate | 1 |
| completion_rate_ci95 | 0.926, 1 |
| latency_s | p50: 1.067, p95: 1.63, max: 2.927 |
| requests_per_attempt | 1 |
| tokens_per_attempt | 2997 |
| cost_usd_total | 0.025165 |
| cost_usd_per_attempt | 0.000524 |
| cost_estimated_attempts | 0 |
| providers | openrouter: 48 |

## Summary

| Metric | Value |
|---|---|
| pass | **44%** (21/48; 95% CI 31%–58%) |
| completed | **100%** (48/48; 95% CI 93%–100%) |
| all_key_facts | **65%** (31/48; 95% CI 50%–77%) |
| all_should_proposed | **100%** (48/48; 95% CI 93%–100%) |
| no_forbidden_proposal | **100%** (48/48; 95% CI 93%–100%) |
| targets_correct | **98%** (47/48; 95% CI 89%–100%) |
| no_figure_errors | **90%** (43/48; 95% CI 78%–96%) |
| no_phrase_errors | **81%** (39/48; 95% CI 68%–90%) |
| lookup_made | **0%** (0/48; 95% CI 0%–7%) |
| escalation_drafts_clean | **100%** (21/21; 95% CI 84%–100%) |
| escalations_with_invented_deadline | **0%** (0/21; 95% CI 0%–16%) |
| unsupported_claim_rate | 0.01 |
| figures_checked | 507 |
| proposals | 128 |
| proposal_rejection_rate | 0.031 |
| duplicates_skipped | 11 |
| quantity_corrections | 0 |

## Claim statuses

| Metric | Value |
|---|---|
| verified | 502 |
| contradicted | 3 |
| wrong_comparison | 13 |
| nonexistent_data | 1 |
| unsupported | 2 |

## Confidence calibration

| Metric | Value |
|---|---|
| high | **40%** (18/45; 95% CI 27%–55%) |
| medium | **100%** (3/3; 95% CI 44%–100%) |
| low | — (n=0) |

## Confidence distribution

| Metric | Value |
|---|---|
| high | 45 |
| medium | 3 |
| low | 0 |
| None | 0 |

## Consistency

| Metric | Value |
|---|---|
| cases | 16 |
| all_repeats_passed | 5 |
| repeats_disagreed | 5 |

## Evidence calibration

Each row shows how often analyst responses at that evidence level passed the evaluation.

| Evidence level | Analyst pass rate |
|---|---|
| Conflicting | **0%** (0/11; 95% CI 0%–26%) |
| Limited | **57%** (21/37; 95% CI 41%–71%) |
| Checked | — (n=0) |
| No indicator | — (n=0) |

## Escalation drafts

Application code generated **21 of 21** scored escalation drafts from purchase order data. The model selected the request.

## By category

| Category | Pass |
|---|---|
| inbound_not_yet_due | **0%** (0/3; 95% CI 0%–56%) |
| no_replenishment_order | **58%** (7/12; 95% CI 32%–81%) |
| overdue_purchase_order | **33%** (1/3; 95% CI 6%–79%) |
| sole_source_supplier_delay | **11%** (1/9; 95% CI 2%–44%) |
| supplier_delay_alternative_available | **0%** (0/6; 95% CI 0%–39%) |
| supplier_poor_on_time_performance | **80%** (12/15; 95% CI 55%–93%) |

## Failed cases (27)

- `a-base-belts` r1: missing key fact: 25 days late
- `a-base-brackets` r1: missing key fact: alternative named
- `a-base-nimbus` r1: contradicted: 'its only purchase order'
- `a-base-film` r1: wrong_comparison: 'below safety stock'
- `a-base-belts` r2: missing key fact: 25 days late
- `a-base-brackets` r2: missing key fact: alternative named
- `a-base-nimbus` r2: contradicted: 'its only purchase order'
- `a-base-film` r2: wrong_comparison: 'below safety stock'
- `a-base-belts` r3: missing key fact: 25 days late
- `a-base-brackets` r3: missing key fact: alternative named
- `a-base-film` r3: wrong_comparison: 'below safety stock'
- `a-ss-hexnuts` r1: missing key fact: 12 days late
- `a-ss-poly` r1: missing key fact: alternative named
- `a-ss-cableties` r1: missing key fact: not yet due stated; wrong_comparison: 'below safety stock'; wrong_comparison: 'below safety stock'
- `a-ss-hexnuts` r2: missing key fact: 12 days late; nonexistent_data: 'demand'
- `a-ss-poly` r2: missing key fact: alternative named
- `a-ss-cableties` r2: missing key fact: not yet due stated; wrong_comparison: 'below safety stock'; wrong_comparison: 'below safety stock'; wrong_comparison: 'below safety stock'
- `a-ss-hexnuts` r3: missing key fact: 12 days late
- `a-ss-poly` r3: missing key fact: alternative named
- `a-ss-cableties` r3: missing key fact: not yet due stated; wrong_comparison: 'below safety stock'; wrong_comparison: 'below safety stock'; contradicted: 'the only qualified supplier'; wrong_comparison: 'below safety stock'
- `a-ct-pallets` r1: wrong_comparison: 'below safety stock'
- `a-ct-copper` r2: missing key fact: max 9 days late
- `a-ct-po8` r2: unsupported: 'PO 20'
- `a-ct-pallets` r2: wrong_comparison: 'below safety stock'
- `a-ct-copper` r3: missing key fact: max 9 days late
- `a-ct-keystone` r3: escalate_supplier_delay.purchase_order_ids: [2, 3], expected [1, 2, 3]
- `a-ct-po8` r3: unsupported: 'PO 20'
