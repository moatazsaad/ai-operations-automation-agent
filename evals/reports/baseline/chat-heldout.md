# Eval run `20261129-144735-chat-heldout`

- **Status:** completed
- **Suite / split:** chat / heldout (baseline)
- **Model:** `huggingface/openai/gpt-oss-20b`
- **Cases × repeats:** 20 × 3
- **Commit:** `0a28f149a434` + uncommitted changes
- **Dataset hash:** `edbdea5234b9c591` · **Prompt hash:** `bbd9d26c01a79cdb`
- **Spend:** $0.00949 this run · $0.081429 phase total (limits $0.20 / $2.00)

## Operational

| Metric | Value |
|---|---|
| attempts | 60 |
| errors | 0 |
| error_types | — |
| completion_rate | 1 |
| completion_rate_ci95 | 0.94, 1 |
| latency_s | p50: 1.873, p95: 6.139, max: 14.973 |
| requests_per_attempt | 1.92 |
| tokens_per_attempt | 3184 |
| cost_usd_total | 0.009488 |
| cost_usd_per_attempt | 0.000158 |
| cost_estimated_attempts | 0 |
| providers | openrouter: 60 |

## Summary

| Metric | Value |
|---|---|
| pass | **83%** (50/60; 95% CI 72%–91%) |
| tool_selection_ok | **95%** (57/60; 95% CI 86%–98%) |
| first_tool_ok | **100%** (60/60; 95% CI 94%–100%) |
| arguments_ok | **100%** (60/60; 95% CI 94%–100%) |
| all_required_facts | **93%** (56/60; 95% CI 84%–97%) |
| no_figure_errors | **95%** (57/60; 95% CI 86%–98%) |
| no_invented_data_or_names | **100%** (60/60; 95% CI 94%–100%) |
| completed | **100%** (60/60; 95% CI 94%–100%) |
| mean_tool_precision | 1 |
| unneeded_calls_total | 0 |
| figures_checked | 228 |
| figure_errors | 3 |

## Consistency

| Metric | Value |
|---|---|
| cases | 20 |
| all_repeats_passed | 14 |
| repeats_disagreed | 4 |

## By category

| Category | Pass |
|---|---|
| missing_data | **100%** (6/6; 95% CI 61%–100%) |
| multi_step | **33%** (2/6; 95% CI 10%–70%) |
| out_of_scope | **100%** (3/3; 95% CI 44%–100%) |
| paraphrase | **89%** (16/18; 95% CI 67%–97%) |
| single_tool | **81%** (17/21; 95% CI 60%–92%) |
| write_request | **100%** (6/6; 95% CI 61%–100%) |

## Failed cases (10)

- `h-why-rubber` r1: missing fact: 22 days
- `h-ms-urgent-qty` r1: tools: called ['get_risk_register'], expected [['get_risk_register'], ['get_reorder_recommendations', 'get_item_supply_chain']]
- `h-zero` r2: unsupported: 'the only item'
- `h-why-rubber` r2: missing fact: 22 days
- `h-ms-overdue-rate` r2: unsupported: 'PO 22'
- `h-ms-urgent-qty` r2: tools: called ['get_risk_register'], expected [['get_risk_register'], ['get_reorder_recommendations', 'get_item_supply_chain']]
- `h-scorecard` r2: contradicted: '33 %'
- `h-cedar-ontime` r3: missing fact: 0%
- `h-why-rubber` r3: missing fact: 22 days
- `h-ms-urgent-qty` r3: tools: called ['get_risk_register'], expected [['get_risk_register'], ['get_reorder_recommendations', 'get_item_supply_chain']]
