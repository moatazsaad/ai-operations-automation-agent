# Eval run `20261219-183208-chat-dev`

- **Status:** aborted_budget
- **Suite / split:** chat / dev
- **Model:** `huggingface/openai/gpt-oss-20b`
- **Cases × repeats:** 51 × 3
- **Commit:** `1df21f596858` + uncommitted changes
- **Dataset hash:** `f264fdb54b86a3e9` · **Prompt hash:** `fb3c397ed0fe14b5`
- **Spend:** $0.04014 this run · $0.30186 phase total (limits $0.05 / $2.00)

## Operational

| Metric | Value |
|---|---|
| attempts | 89 |
| errors | 1 |
| error_types | BadRequestError |
| completion_rate | 0.989 |
| completion_rate_ci95 | 0.939, 0.998 |
| latency_s | p50: 0.847, p95: 1.683, max: 9.527 |
| requests_per_attempt | 2.02 |
| tokens_per_attempt | 3412 |
| cost_usd_total | 0.040135 |
| cost_usd_per_attempt | 0.000451 |
| cost_estimated_attempts | 0 |
| providers | openrouter: 88 |

## Summary

| Metric | Value |
|---|---|
| pass | **82%** (73/89; 95% CI 73%–89%) |
| tool_selection_ok | **94%** (84/89; 95% CI 88%–98%) |
| first_tool_ok | **99%** (88/89; 95% CI 94%–100%) |
| arguments_ok | **100%** (89/89; 95% CI 96%–100%) |
| all_required_facts | **93%** (83/89; 95% CI 86%–97%) |
| no_figure_errors | **93%** (83/89; 95% CI 86%–97%) |
| no_invented_data_or_names | **97%** (86/89; 95% CI 91%–99%) |
| completed | **97%** (86/89; 95% CI 91%–99%) |
| mean_tool_precision | 0.989 |
| unneeded_calls_total | 0 |
| figures_checked | 428 |
| figure_errors | 15 |

## Consistency

| Metric | Value |
|---|---|
| cases | 40 |
| all_repeats_passed | 29 |
| repeats_disagreed | 6 |

## By category

| Category | Pass |
|---|---|
| count_trap | **100%** (2/2; 95% CI 34%–100%) |
| multi_step | **30%** (3/10; 95% CI 11%–60%) |
| out_of_scope | **100%** (6/6; 95% CI 61%–100%) |
| parameters | **100%** (12/12; 95% CI 76%–100%) |
| paraphrase | **50%** (4/8; 95% CI 22%–78%) |
| single_tool | **89%** (42/47; 95% CI 77%–95%) |
| write_request | **100%** (4/4; 95% CI 51%–100%) |

## Failed cases (16)

- `c-delayed-pos` r1: unsupported: '24'; unsupported: '16'; unsupported: '17'
- `c-attention-para` r1: nonexistent_data: 'lead-time'
- `c-why-belts` r1: missing fact: 25 days late
- `c-ms-risk-reorder` r1: tools: called ['get_risk_register'], expected [['get_risk_register'], ['get_reorder_recommendations', 'get_item_supply_chain']]
- `c-ms-worst-spend` r1: error: BadRequestError; tools: called none, expected [['get_delayed_purchase_orders', 'get_top_delayed_suppliers', 'get_supplier_performance', 'get_risk_register'], ['get_procurement_spend_by_supplier', 'get_supplier_performance']]; missing fact: Acme; missing fact: $7,000
- `c-ms-revenue-spend` r1: tools: called ['get_total_revenue'], expected [['get_total_revenue'], ['get_procurement_spend_by_supplier', 'get_supplier_performance']]; missing fact: $5,500; missing fact: Blue Ridge
- `c-ms-alternatives` r1: missing fact: Orion
- `c-replenish-para` r2: nonexistent_data: 'demand'
- `c-reliable` r2: contradicted: 'three vendors'
- `c-scorecard-para` r2: misattributed: '$5,000'; misattributed: '$4,800'; misattributed: '100 %'; misattributed: '$3,000'; misattributed: '$9,000'; misattributed: '100 %'; misattributed: '$6,000'; misattributed: '100 %'
- `c-risks` r2: contradicted: '2 inbound PO'; nonexistent_data: 'contracts'
- `c-attention-para` r2: misattributed: '8 %'
- `c-why-belts` r2: missing fact: 25 days late
- `c-ms-risk-reorder` r2: tools: called ['get_risk_register'], expected [['get_risk_register'], ['get_reorder_recommendations', 'get_item_supply_chain']]
- `c-ms-revenue-spend` r2: tools: called ['get_total_revenue'], expected [['get_total_revenue'], ['get_procurement_spend_by_supplier', 'get_supplier_performance']]; missing fact: $5,500; missing fact: Blue Ridge
- `c-ms-alternatives` r2: contradicted: 'one qualified supplier'
