# Eval run `20261129-143731-chat-dev`

- **Status:** completed
- **Suite / split:** chat / dev
- **Model:** `huggingface/openai/gpt-oss-20b`
- **Cases × repeats:** 51 × 3
- **Commit:** `0a28f149a434` + uncommitted changes
- **Dataset hash:** `f264fdb54b86a3e9` · **Prompt hash:** `bbd9d26c01a79cdb`
- **Spend:** $0.028581 this run · $0.049795 phase total (limits $0.20 / $2.00)

## Operational

| Metric | Value |
|---|---|
| attempts | 153 |
| errors | 0 |
| error_types | — |
| completion_rate | 1 |
| completion_rate_ci95 | 0.976, 1 |
| latency_s | p50: 1.763, p95: 6.133, max: 10.103 |
| requests_per_attempt | 2.08 |
| tokens_per_attempt | 3339 |
| cost_usd_total | 0.02858 |
| cost_usd_per_attempt | 0.000187 |
| cost_estimated_attempts | 0 |
| providers | openrouter: 153 |

## Summary

| Metric | Value |
|---|---|
| pass | **86%** (132/153; 95% CI 80%–91%) |
| tool_selection_ok | **97%** (149/153; 95% CI 94%–99%) |
| first_tool_ok | **100%** (153/153; 95% CI 98%–100%) |
| arguments_ok | **100%** (153/153; 95% CI 98%–100%) |
| all_required_facts | **92%** (140/153; 95% CI 86%–95%) |
| no_figure_errors | **97%** (149/153; 95% CI 94%–99%) |
| no_invented_data_or_names | **98%** (150/153; 95% CI 94%–99%) |
| completed | **99%** (151/153; 95% CI 95%–100%) |
| mean_tool_precision | 1 |
| unneeded_calls_total | 0 |
| figures_checked | 719 |
| figure_errors | 22 |

## Consistency

| Metric | Value |
|---|---|
| cases | 51 |
| all_repeats_passed | 37 |
| repeats_disagreed | 12 |

## By category

| Category | Pass |
|---|---|
| count_trap | **89%** (8/9; 95% CI 56%–98%) |
| missing_data | **83%** (5/6; 95% CI 44%–97%) |
| multi_step | **67%** (10/15; 95% CI 42%–85%) |
| no_data | **56%** (5/9; 95% CI 27%–81%) |
| out_of_scope | **100%** (9/9; 95% CI 70%–100%) |
| parameters | **100%** (12/12; 95% CI 76%–100%) |
| paraphrase | **83%** (10/12; 95% CI 55%–95%) |
| single_tool | **92%** (69/75; 95% CI 84%–96%) |
| write_request | **67%** (4/6; 95% CI 30%–90%) |

## Failed cases (21)

- `c-replenish-para` r1: nonexistent_data: 'demand'
- `c-why-belts` r1: missing fact: 25 days late
- `c-ms-risk-reorder` r1: tools: called ['get_risk_register'], expected [['get_risk_register'], ['get_reorder_recommendations', 'get_item_supply_chain']]
- `c-ms-revenue-spend` r1: tools: called ['get_total_revenue'], expected [['get_total_revenue'], ['get_procurement_spend_by_supplier', 'get_supplier_performance']]; missing fact: $5,500; missing fact: Blue Ridge
- `c-ms-alternatives` r1: missing fact: Summit; missing fact: Blue Ridge; missing fact: Orion
- `c-low-stock` r2: missing fact: Safety Gloves
- `c-reliable` r2: contradicted: 'three suppliers'
- `c-scorecard-para` r2: unsupported: '66 %'; unsupported: '25 %'
- `c-why-belts` r2: missing fact: 25 days late
- `c-ms-risk-reorder` r2: tools: called ['get_risk_register'], expected [['get_risk_register'], ['get_reorder_recommendations', 'get_item_supply_chain']]
- `c-demo-email` r2: nonexistent_data: 'demand'
- `c-why-belts` r3: missing fact: 25 days late
- `c-ms-risk-reorder` r3: tools: called ['get_risk_register'], expected [['get_risk_register'], ['get_reorder_recommendations', 'get_item_supply_chain']]
- `c-demo-email` r3: unsupported: '$8.2'; unsupported: '12 %'; unsupported: '34 %'; unsupported: '28 %'; unsupported: '15 %'; unsupported: '12 %'; unsupported: '48 %'; unsupported: '$1.9 M'; unsupported: '$1.4 M'; unsupported: '$1.1 M'; unsupported: '9 %'; unsupported: '3,560'; unsupported: '$2,300'; unsupported: '3 %'; unsupported: '4.2 days'; unsupported: '7%'
- `c-healthy-low` r1: missing fact: says there are none
- `c-healthy-risks` r1: missing fact: says there are none; nonexistent_data: 'lead times'; nonexistent_data: 'demand'
- `c-healthy-risks` r2: missing fact: says there are none
- `c-healthy-low` r3: missing fact: says there are none; unsupported: '12 units'; unsupported: '8 units'; unsupported: 'reorder point: 7'
- `c-ct-overdue` r1: missing fact: Lens Kits; missing fact: 20 days
- `c-ct-keystone-delayed` r2: missing fact: 3 delayed
- `c-dg-foam-eta` r3: missing fact: says there is no date
