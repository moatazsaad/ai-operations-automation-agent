"""LLM evaluation harness (Phase 3). See docs/learning/18-evaluation.md.

Unlike tests/, everything here that runs a suite makes real model calls,
costs money, and gives results that vary between runs. It is run by hand
(`python -m evals.run ...`), never in CI. What CI does check is the
deterministic part - the scorers, the spending guard, the dataset ground
truth - in tests/test_eval_*.py.

Import evals.environment before any app module: it points DATABASE_URL at
the separate ai_ops_eval database.
"""
