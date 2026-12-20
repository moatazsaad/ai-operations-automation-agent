# Eval run `20261219-185608-chat-dev`

- **Status:** completed
- **Suite / split:** chat / dev
- **Model:** `huggingface/openai/gpt-oss-20b`
- **Cases × repeats:** 4 × 2
- **Commit:** `7c5018a60539`
- **Dataset hash:** `7290e22e508c6ff7` · **Prompt hash:** `1acce2e5475914b3`
- **Spend:** $0.008992 this run · $0.358821 phase total (limits $0.06 / $2.00)

## Operational

| Metric | Value |
|---|---|
| attempts | 8 |
| errors | 0 |
| error_types | — |
| completion_rate | 1 |
| completion_rate_ci95 | 0.676, 1 |
| latency_s | p50: 1.249, p95: 7.121, max: 7.121 |
| requests_per_attempt | 3.75 |
| tokens_per_attempt | 7892 |
| cost_usd_total | 0.008992 |
| cost_usd_per_attempt | 0.001124 |
| cost_estimated_attempts | 0 |
| providers | openrouter: 8 |

## Summary

| Metric | Value |
|---|---|
| pass | **62%** (5/8; 95% CI 31%–86%) |
| tool_selection_ok | **62%** (5/8; 95% CI 31%–86%) |
| answer_facts_ok | **88%** (7/8; 95% CI 53%–98%) |
| first_tool_ok | **100%** (8/8; 95% CI 68%–100%) |
| arguments_ok | **100%** (8/8; 95% CI 68%–100%) |
| all_required_facts | **88%** (7/8; 95% CI 53%–98%) |
| no_figure_errors | **100%** (8/8; 95% CI 68%–100%) |
| no_invented_data_or_names | **100%** (8/8; 95% CI 68%–100%) |
| completed | **88%** (7/8; 95% CI 53%–98%) |
| mean_tool_precision | 1 |
| unneeded_calls_total | 0 |
| figures_checked | 31 |
| figure_errors | 0 |

## Consistency

| Metric | Value |
|---|---|
| cases | 4 |
| all_repeats_passed | 2 |
| repeats_disagreed | 1 |

## By category

| Category | Pass |
|---|---|
| multi_step | **62%** (5/8; 95% CI 31%–86%) |

## Failed cases (3)

- `c-ms-risk-reorder` r1: tools: called ['get_risk_register'], expected [['get_risk_register'], ['get_reorder_recommendations', 'get_item_supply_chain']]
- `c-ms-revenue-spend` r1: tools: called ['get_total_revenue'], expected [['get_total_revenue'], ['get_procurement_spend_by_supplier', 'get_supplier_performance']]; missing fact: $5,500; missing fact: Blue Ridge
- `c-ms-risk-reorder` r2: tools: called ['get_risk_register'], expected [['get_risk_register'], ['get_reorder_recommendations', 'get_item_supply_chain']]
