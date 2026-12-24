# Contributing

Start with the [local setup](README.md#run-it-locally). The [project log](docs/PROJECT_PROGRESS.md) tracks decisions and results. The [technical guide](docs/learning/README.md) explains the individual services.

## Before making a change

Work on the agreed branch in the primary checkout. Ask the project owner before changing the visible dashboard, switching the default model, spending evaluation credits, committing, publishing, deploying or running destructive operations. Keep examples synthetic. Keep credentials, private data, database dumps and generated reports out of Git.

## Where changes belong

- Put SQL and business rules in `app/services/`. Have the API and MCP tools call the same services. Close database connections even when a query fails.
- Use synchronous FastAPI handlers for blocking psycopg2 queries. Keep HTTP and role checks in the routers. Workflows coordinate services and the reasoner.
- Update the Pydantic response models and `frontend/src/lib/types.ts` together. Preserve missing values as `None` and explain them in `data_quality_issues`. Cover legacy nulls in `tests/test_legacy_schema.py`.
- When changing agent tables, update both the fresh schema and the matching migration. Use migrations on existing databases. The schema and setup scripts can erase data.

## Tool access and approvals

- Launch MCP with `app.agent.mcp_server_params()` so the server inherits the correct interpreter and database. Reserve stdout for the protocol and send logs to stderr. Give each tool a description that explains when to use it.
- The agent accesses data through MCP. Give the analyst, guests and Slack the read-only connection. Reviewed reads belong in `READ_ONLY_TOOLS` in `app/read_only_mcp.py` and the expected inventory in `tests/test_mcp_tools.py`. Record writes in `READ_ONLY_BLOCKED_MCP_TOOLS` and `tests/test_security_primitives.py`.
- Put new metrics endpoints in the authenticated router. Add read paths to `PROTECTED_READ_PATHS` in `tests/test_auth.py`. Rate-limited endpoints need a `request: Request` parameter. Risk review operations that change state or spend credits require `require_operator` first.
- Register new actions in `ACTION_CATALOG` with strict parameters, applicable risks, a validator, a deduplication target and an executor. Update `VALID_PROPOSALS` in `tests/test_action_service.py`. Validate against the original snapshot. Execute only after the approval claim succeeds. Keep external emails and writes to business records outside the workflow.
- Read security settings at call time. Use constant-time comparisons for secrets. Browser configuration is public. Keep session cookies secure except on local HTTP.
- Log Slack routing metadata only. Keep payloads, user IDs, message text and exception details out of Slack replies and public logs. Escape database and model text with `slack_service.escape_slack_text` before posting it.

## Checks

Run these from the repository root with the virtual environment active. The backend suite rebuilds `ai_ops_test`, which must be disposable. Use the real PostgreSQL fixture, derive expected results from `seed.sql`, and keep dates relative to the current date. Use `clean_agent_tables` for tests that write review data. Keep `tests/__init__.py` so pytest loads the fixtures once.

```bash
python -m pip install -r requirements-dev.txt -e ./procurement-mcp
python -m pytest -q
cd frontend
npm ci
npm run lint
npm run build
```

For layout changes, run the mobile check from `frontend/` after building. It uses a global Playwright installation with Chromium.

```bash
NODE_PATH="$(npm root -g)" node scripts/check-mobile-layout.cjs
```

## Model evaluations

[Chapter 18](docs/learning/18-evaluation.md) covers the evaluation commands. Live runs and model judging can cost money. Use a disposable `ai_ops_eval` database and keep `evals.environment` out of ordinary tests because it changes the database connection.

- Use `BudgetedModel` for every evaluation call. Keep the agreed limits and let the harness maintain the spend and held-out ledgers.
- Tune prompts and scoring rules on development data. Both uses of the original held-out set are exhausted. Use fresh unseen cases for a future final comparison.
- Rescore both sides of a comparison when changing scoring logic, including shared claim and fact services. Check false positives by hand before relying on a new model's scores.
- Only report judge dimensions supported by the agreement check. Update `JUDGE_VERSION` when the instructions or inputs change. Keep calibration examples separate from tuning.

## Documentation

Update affected documentation with the code. Check the [README](README.md), [reference](docs/REFERENCE.md), relevant [guide chapters](docs/learning/README.md) and environment examples. Record fixed or newly discovered limitations and documentation drift in [appendix B](docs/learning/appendix-b-limitations.md). Use working paths and examples, and distinguish measured results from proposals.
