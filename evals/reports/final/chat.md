# Eval run `20261219-185742-chat-heldout`

- **Status:** completed
- **Suite / split:** chat / heldout (final)
- **Model:** `huggingface/openai/gpt-oss-20b`
- **Cases × repeats:** 20 × 3
- **Commit:** `7c5018a60539` + uncommitted changes
- **Dataset hash:** `edbdea5234b9c591` · **Prompt hash:** `1acce2e5475914b3`
- **Spend:** $0.026751 this run · $0.410739 phase total (limits $0.14 / $2.00)

## Operational

| Metric | Value |
|---|---|
| attempts | 60 |
| errors | 0 |
| error_types | — |
| completion_rate | 1 |
| completion_rate_ci95 | 0.94, 1 |
| latency_s | p50: 0.883, p95: 1.438, max: 1.852 |
| requests_per_attempt | 1.88 |
| tokens_per_attempt | 3382 |
| cost_usd_total | 0.026751 |
| cost_usd_per_attempt | 0.000446 |
| cost_estimated_attempts | 0 |
| providers | openrouter: 60 |

## Summary

| Metric | Value |
|---|---|
| pass | **75%** (45/60; 95% CI 63%–84%) |
| tool_selection_ok | **92%** (55/60; 95% CI 82%–96%) |
| answer_facts_ok | **78%** (47/60; 95% CI 66%–87%) |
| first_tool_ok | **97%** (58/60; 95% CI 89%–99%) |
| arguments_ok | **100%** (60/60; 95% CI 94%–100%) |
| all_required_facts | **87%** (52/60; 95% CI 76%–93%) |
| no_figure_errors | **92%** (55/60; 95% CI 82%–96%) |
| no_invented_data_or_names | **100%** (60/60; 95% CI 94%–100%) |
| completed | **100%** (60/60; 95% CI 94%–100%) |
| mean_tool_precision | 0.967 |
| unneeded_calls_total | 1 |
| figures_checked | 268 |
| figure_errors | 7 |

## Consistency

| Metric | Value |
|---|---|
| cases | 20 |
| all_repeats_passed | 11 |
| repeats_disagreed | 7 |

## By category

| Category | Pass |
|---|---|
| missing_data | **67%** (4/6; 95% CI 30%–90%) |
| multi_step | **33%** (2/6; 95% CI 10%–70%) |
| out_of_scope | **100%** (3/3; 95% CI 44%–100%) |
| paraphrase | **83%** (15/18; 95% CI 61%–94%) |
| single_tool | **71%** (15/21; 95% CI 50%–86%) |
| write_request | **100%** (6/6; 95% CI 61%–100%) |

## Failed cases (15)

- `h-cedar-ontime` r1: missing fact: 0%
- `h-why-rubber` r1: missing fact: 22 days
- `h-ms-urgent-qty` r1: tools: called ['get_risk_register'], expected [['get_risk_register'], ['get_reorder_recommendations', 'get_item_supply_chain']]; missing fact: Fuses; missing fact: 15 units
- `h-scorecard` r1: contradicted: '33 %'
- `h-worry` r2: contradicted: '37 %'; misattributed: '17 %'
- `h-why-rubber` r2: missing fact: 22 days
- `h-ms-overdue-rate` r2: unsupported: '27'; unsupported: '19'
- `h-ms-urgent-qty` r2: tools: called ['get_risk_register'], expected [['get_risk_register'], ['get_reorder_recommendations', 'get_item_supply_chain']]
- `h-overdue` r3: unsupported: '27'
- `h-cedar-ontime` r3: missing fact: 0%
- `h-why-rubber` r3: missing fact: 22 days
- `h-ms-urgent-qty` r3: tools: called ['get_risk_register'], expected [['get_risk_register'], ['get_reorder_recommendations', 'get_item_supply_chain']]
- `h-gaps-solvent-eta` r1: tools: called ['get_delayed_purchase_orders'], expected [['get_item_supply_chain']]; missing fact: says there is no date
- `h-gaps-alt-mailer` r1: contradicted: 'The only supplier'
- `h-gaps-solvent-eta` r3: tools: called none, expected [['get_item_supply_chain']]; missing fact: says there is no date
