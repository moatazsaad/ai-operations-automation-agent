# Technical reference

[Local setup](../README.md#run-it-locally) · [Live demo](https://aiops.moatazai.com) · [Dashboard walkthrough](../assets/control-tower-demo.mp4) · [Evaluation](../evals/reports/final/README.md)

Use this reference to configure the API, check permissions and run the application. The [project log](PROJECT_PROGRESS.md) distinguishes the deployed release from changes that have only been tested locally.

![Project overview](../assets/project_overview.png)

## Key Features

### Natural-Language AI Agent

Managers can ask questions such as:

```text
Show me delayed purchase orders.
Show me low-stock items.
Which suppliers have the worst delays?
Generate weekly operations report.
```

FastAPI passes the question to the agent. The agent chooses from the tools available to the caller. Check the response against the dashboard, especially when it contains dates, quantities or comparisons.

---

### Procurement and Inventory Analytics

The system supports:

- Low-stock detection
- Reorder recommendations
- Delayed purchase order tracking
- Supplier performance analysis
- Supplier spend analysis
- Inventory risk monitoring
- Weekly operations reporting

Example logic:

```text
Low stock:
current_stock <= reorder_point

Reorder recommendation:
recommended_order_quantity = reorder_point + safety_stock - current_stock

Delayed purchase order:
actual_delivery_date IS NULL
AND expected_delivery_date < CURRENT_DATE
```

---

### Frontend: AI Procurement Control Tower

A Next.js dashboard (`frontend/`) - TypeScript, Tailwind CSS, shadcn/ui, Recharts, TanStack Query - gives managers a visual control tower for procurement and operations.

Dashboard sections include:

- Operations agent console at the top: suggested questions, Markdown answers, and an Ask button on dashboard lines that hands them to the agent
- Executive KPI panel
- Rule-derived briefing and grouped recommended actions
- AI risk review: risk register, AI findings, approve/reject, audit trail
- Supplier risk map (on-time rate vs spend) with a watch list
- Spend, on-time delivery, delayed PO, inventory risk and delay severity charts
- Detailed procurement tables with search, sorting and CSV export
- Weekly report generation (operators)
- Light and dark themes; a "Synthetic data" label unless the build sets `NEXT_PUBLIC_DATA_MODE=production`

---

### Slack Integration

Slack verifies requests using a signing secret and timestamp. The agent answers mentions through a read-only MCP connection. For an on-demand report, the app generates the files and waits for the original requester to reply `approve` before uploading the PDF. Pending approvals live in memory and expire on restart. Scheduled reports use a separate script.

---

### AI Risk Review (multi-step, human-approved)

A multi-step workflow on its own dashboard section and API
(`/api/risk-review/*`):

1. **Detect and rank** procurement risks with fixed rules — no model involved.
   It joins inventory to inbound purchase orders, so in the synthetic demo
   data it sees that Conveyor Belts (3 on hand) depends on one PO that is 25
   days late from a supplier with no alternative. It tells an actual **stockout** (zero on hand) apart
   from low stock.
2. **Investigate** the top risks: an LLM agent with **read-only** MCP tools
   writes a root cause, evidence and confidence for each.
3. **Propose actions** from a closed catalog of five: supplier escalation
   draft, purchase requisition, **alternative supplier recommendation**,
   supplier review flag, Slack notification. The system validates every
   proposal against the risk and current data, computes quantities itself,
   and checks alternative suppliers against delivery history, open delays
   for the item and the minimum on-time rate.
4. **Human approval.** The operator approves or rejects each action. An
   approval executes **exactly once**; a repeat gets `409`. Execution
   re-checks current data first, and produces documents and Slack messages
   only — no email is sent and no purchase order is created.
5. **Audit.** Every step is written to an append-only audit table that
   rejects updates and deletes at the database level.

The read-only demo account can see every review, action and audit entry,
but can't start a review or decide an action. If the LLM provider is
unavailable, reviews still complete with the full risk register and propose
nothing. Full design: [`docs/learning/17-agentic-workflows.md`](learning/17-agentic-workflows.md).

---

### Report Generation

The weekly operations report covers inventory, late orders, supplier performance, spend and recommended actions. The application creates both Markdown and PDF files from the same data.

## Architecture

Dashboard metrics and chat use different paths to the same service functions.

```text
Next.js → FastAPI /api/metrics/* → Python services → PostgreSQL
Next.js → FastAPI /run-agent → agent → MCP tools → Python services → PostgreSQL
```

The dashboard can load metrics without a model call. When you ask a question, the agent selects tools and writes an answer. The [evaluation report](../evals/reports/final/README.md) shows where its answers missed facts or used the wrong tools.

## AWS EC2 Deployment

The system is deployed on AWS EC2 using Ubuntu Linux.

Production setup includes:

* FastAPI backend service
* Next.js frontend (static export, served by Nginx)
* PostgreSQL database
* Nginx reverse proxy
* HTTPS SSL certificates
* Elastic IP
* Cloudflare-managed DNS
* CloudWatch monitoring

---

## systemd Services

FastAPI runs as a systemd service (the frontend is static files, served directly by Nginx - no process needed).

Benefits:

* Automatic restart after crashes
* Auto-start on server reboot
* Centralized logs
* Easier production management

Example service:

```text
fastapi.service
```

---

## Nginx Reverse Proxy

Nginx routes requests based on URL path.

Routing logic:

```text
https://aiops.moatazai.com
→ Next.js static files (served directly by Nginx)

https://aiops.moatazai.com/api/metrics/*
https://aiops.moatazai.com/run-agent
https://aiops.moatazai.com/generate-operations-report
https://aiops.moatazai.com/slack/events
→ FastAPI :8000
```

Benefits:

* One secure HTTPS domain
* Internal app ports remain private
* Cleaner production architecture
* Slack webhook support
* HTTPS termination

---

## HTTPS and Security

HTTPS was configured using Certbot and Let's Encrypt.

Security improvements include:

* SSL/TLS encryption
* Protected internal ports
* Session-cookie authentication with role-based authorization
* Per-IP rate limiting on every browser-facing endpoint
* Slack signature verification
* HMAC verification for Slack events
* Timestamp validation to reduce replay attacks

Port `8000` is not exposed publicly.

---

## Authentication and Authorization

Nginx serves a static Next.js export. The frontend bundle contains no service key. When a user signs in, FastAPI sets a signed session token in an `HttpOnly` cookie. The browser sends the cookie automatically.

See [session and authorization helpers](../app/security.py) and [authentication routes](../app/routers/auth.py).

### Trust tiers

| Caller | Credential | Access |
|---|---|---|
| Service / automation (cron, scripts) | `X-API-Key: $APP_API_KEY` | Operator-level. A true server-side-only secret. |
| Operator | Session cookie, `role=operator` | Full access, including report generation. |
| Demo account | Session cookie, `role=demo` | Metrics, existing reports, chat and review history. May generate the operations report when `PUBLIC_DEMO=true`. |
| Guest | Passwordless demo session from `POST /auth/guest` | Available only with `PUBLIC_DEMO=true`. Same access as a demo account in that mode. |
| Signed out | No session | Health check, sign-in and session status. Guest sign-in depends on public demo mode. |

### What "read-only" actually enforces

The HTTP API restricts sales report generation, starting reviews and deciding actions to operators. The public demo makes a specific exception for the weekly operations report through `POST /generate-operations-report`.

The demo chat, Slack agent and risk analyst use a separate MCP connection. The [read-only client](../app/read_only_mcp.py) restricts discovery and invocation to the same 13 query tools. The operations report button calls the HTTP endpoint separately.

### Hardening details

* Passwords are stored as PBKDF2-HMAC-SHA256 hashes (390k iterations,
  per-password random salt) - stdlib `hashlib`, no extra crypto dependency.
  Plaintext passwords are never stored or logged.
* Session cookie is `HttpOnly; Secure; SameSite=Strict`. `SameSite=Strict`
  plus a JSON-only API is what covers CSRF.
* Password and API-key comparisons use `hmac.compare_digest`, so a wrong
  value can't be recovered by timing.
* Login failures are indistinguishable between "no such user" and "wrong
  password", and the login endpoint is rate limited to 10/min per IP.
* Slack event payloads are no longer logged - message text and Slack user
  IDs stayed out of the logs deliberately. Errors reaching Slack are generic;
  tracebacks go to the server log only.

### Rate limits (per IP)

| Endpoint | Limit |
|---|---|
| `/api/metrics/*` | 120/min |
| `/run-agent` | 10/min, 300/day |
| `/generate-*-report` | 6/min, 100/day |
| `/reports/{filename}` | 60/min |
| `/auth/login` | 10/min, 100/day |

Throttled requests get `429` with a `Retry-After` header. The
HMAC-verified Slack webhook is deliberately *not* rate limited, so Slack
retries aren't amplified.

> **Note:** rate limits are keyed on client IP, so uvicorn must be started
> with `--proxy-headers --forwarded-allow-ips=127.0.0.1` behind Nginx.
> Without it every request appears to come from the proxy and all visitors
> share one bucket. See `deploy/nginx.conf.example`.

---

## CloudWatch Monitoring

CloudWatch monitoring tracks:

* CPU utilization
* EC2 health status
* Network traffic
* Server activity

This helps monitor application health and server usage.

---

## Runtime components

FastAPI and Pydantic handle requests. The service layer uses psycopg2 for PostgreSQL queries. The OpenAI Agents SDK calls the [MCP tools](#mcp-tools) and uses LiteLLM to reach the model provider. Next.js renders the dashboard with TanStack Query and Recharts. ReportLab creates PDFs, and the Slack SDK handles uploads and notifications.

## Project structure

| Path | Responsibility |
|---|---|
| [app/main.py](../app/main.py) and [routers](../app/routers/) | FastAPI endpoints, authentication and Slack events |
| [app/agent.py](../app/agent.py) and [MCP tools](../app/mcp_server.py) | Chat and tool selection |
| [app/services/](../app/services/) | Database queries, business rules, validation, reporting and audit records |
| [app/workflows/](../app/workflows/) | Risk review orchestration and model calls |
| [app/database/](../app/database/) | PostgreSQL schema, migrations and synthetic data |
| [frontend/](../frontend/) | Next.js dashboard |
| [procurement-mcp/](../procurement-mcp/) | Standalone server for sample data and CSV exports |
| [tests/](../tests/) and [evals/](../evals/) | Automated tests and model evaluation |

## Database tables

The [schema](../app/database/schema.sql) creates nine tables. Sales uses `customers`, `orders` and `products`. Procurement uses `suppliers`, `purchase_orders` and `inventory`. Risk reviews use `agent_runs`, `agent_actions` and `agent_audit_events`.

## Environment Variables

Create a `.env` file in the project root.

`.env.example` is the authoritative, commented list - copy it and fill in
values:

```bash
cp .env.example .env
```

```env
DATABASE_URL=postgresql://postgres:password@localhost:5432/ai_ops

# Auth (see "Authentication and Authorization" above)
JWT_SECRET=                 # python -c "import secrets; print(secrets.token_urlsafe(48))"
AUTH_USERNAME=operator
AUTH_PASSWORD_HASH=         # python -m scripts.hash_password
DEMO_USERNAME=demo          # optional read-only account
DEMO_PASSWORD_HASH=
PUBLIC_DEMO=false           # true = passwordless read-only guest (public demo only)
SESSION_TTL_MINUTES=480
COOKIE_SECURE=true          # set false ONLY for local HTTP dev

APP_API_KEY=                # X-API-Key service credential for cron/scripts
ALLOWED_ORIGINS=http://localhost:3000

SLACK_BOT_TOKEN=
SLACK_SIGNING_SECRET=
SLACK_OPS_CHANNEL=          # optional: channel ID for risk review notifications
RISK_REVIEW_MAX_RISKS=5     # top-ranked risks the model analyses per review
RISK_REVIEW_TIMEOUT_SECONDS=90  # keep under Nginx proxy_read_timeout (120s)
LLM_MODEL=                  # optional; default huggingface/openai/gpt-oss-20b
OPENAI_API_KEY=
HF_TOKEN=
```

Generate the password hashes with:

```bash
python -m scripts.hash_password
```

It prompts for the password (so it stays out of shell history) and prints the
hash to paste into `.env`. The plaintext is never stored.

`ALLOWED_ORIGINS` is a comma-separated CORS allow-list, only needed when the
frontend runs on a different origin than the API (e.g. local dev). In
production both are served from the same domain, so it has no effect there.
Wildcards are rejected, because credentialed requests require explicit origins.

`SLACK_OPS_CHANNEL` is optional. When it is unset the risk review never
proposes a Slack notification, rather than proposing one that would fail.

`LLM_MODEL` is optional. Blank means `huggingface/openai/gpt-oss-20b` through
the Hugging Face router, which chooses the inference provider per request;
add `:<provider>` to pin one. Measured on the synthetic data, one risk review
costs under $0.001 and takes about 40 s; see
`docs/learning/17-agentic-workflows.md` §4.8. To run one live review against
the test database and print its measurements:

```bash
python -m scripts.live_risk_review --approve
```

The LLM evaluation harness (`evals/`, see
`docs/learning/18-evaluation.md`) uses a separate `ai_ops_eval` database,
derived from `DATABASE_URL` like the test database; set
`EVAL_DATABASE_URL` to use another. It makes real model calls, capped at
$0.50 per run and $2.00 in total. The optional LLM judge uses
`EVAL_JUDGE_MODEL` (default `gpt-oss-120b`):

```bash
python -m evals.run --suite chat --split smoke --repeats 1 --run-limit 0.05
python -m evals.judge evals/runs/<run_id> --run-limit 0.10
# Evaluate another model for one run only; the default model is unchanged:
python -m evals.run --suite chat --split dev --run-limit 0.25 --model huggingface/deepseek-ai/DeepSeek-V4-Flash-0731
python -m evals.compare --a <runs...> --b <runs...>
```

Results so far, including a GPT-OSS-20B vs DeepSeek-V4-Flash comparison,
are in `evals/reports/` and chapter 18.

`COOKIE_SECURE=false` is required for local HTTP development only - otherwise
the browser refuses to send the session cookie over `http://`. Leave it `true`
in production.

**The frontend has no secrets.** `frontend/.env.example` contains only
`NEXT_PUBLIC_API_BASE_URL`. If you previously set `NEXT_PUBLIC_API_KEY` in
`frontend/.env.local`, delete that line - nothing reads it any more.

Do not commit `.env` to GitHub.

---

## Local setup

Follow the [installation instructions](../README.md#run-it-locally) for the API and dashboard. The local demo uses the larger synthetic dataset. The tests use a smaller fixture so exact amounts and delivery dates can be checked by hand.

**Both initializers drop and recreate the nine application tables.** Use only a disposable database.

| Command | Data source |
|---|---|
| `python -m app.database.seed_synthetic` | Generated demo with 20 suppliers and 300 purchase orders |
| `python -m app.database.init_db` | Small fixture from [seed.sql](../app/database/seed.sql) |

To add the risk review tables to an existing installation, back up the database first. Export the intended connection string in your shell and apply the migration. The `psql` command does not read the application's `.env` file.

```bash
psql "${DATABASE_URL:?Set DATABASE_URL first}" -v ON_ERROR_STOP=1 -f app/database/migrations/001_agent_tables.sql
```

## Running the tests

The [test setup](../README.md#tests) installs the standalone MCP package so the parity test can run. By default, `tests/conftest.py` derives the disposable `ai_ops_test` database from your PostgreSQL credentials. Use a connection URL with an explicit host, such as `localhost`, so database name substitution preserves a valid URL.

Test credentials are generated inside `tests/conftest.py` and deliberately
overwrite anything in `.env`, so the suite never exercises a real secret.

Coverage:

| File | What it covers |
|---|---|
| `tests/test_auth.py` | Auth tiers, login, role enforcement, logout |
| `tests/test_security_primitives.py` | Password hashing, JWT issue/verify/tamper, tool-scope drift |
| `tests/test_rate_limit.py` | Per-IP limits, 429 + `Retry-After`, login brute-force |
| `tests/test_metrics_service.py` | Sales/KPI SQL against known seed values |
| `tests/test_procurement_metrics_service.py` | Reorder math, delay detection, on-time rates, divide-by-zero |
| `tests/test_reports_router.py` | Filename allow-list, path traversal, role-based file access |
| `tests/test_slack_signature.py` | HMAC verification, replay window, tampering |
| `tests/test_legacy_schema.py` | NULL safety stock / due dates / suppliers on a throwaway schema with the original database's looser columns |

The table lists a selection; the full per-file breakdown is in
`docs/learning/13-testing.md`.

CI (`.github/workflows/tests.yml`) runs the backend suite against a Postgres
service container, plus frontend lint and a static-export build.

A phone-width layout check for the dashboard runs outside CI, because it
needs a global Playwright install:

```bash
cd frontend && npm run build
NODE_PATH="$(npm root -g)" node scripts/check-mobile-layout.cjs
```

---

## Important API Endpoints

Health check (public):

```text
GET /
```

Authentication:

```text
POST /auth/login     # {"username": "...", "password": "..."} -> sets HttpOnly cookie
POST /auth/logout
POST /auth/guest     # public demo only
GET  /auth/session   # who am I; 200 either way
```

Run AI agent (any authenticated role; demo gets read-only tools):

```text
POST /run-agent
```

Generate sales report (operator or service key):

```text
POST /generate-report
```

Operators and service callers can generate the operations report. Demo sessions also have access while `PUBLIC_DEMO=true`.

```text
POST /generate-operations-report
```

Slack events endpoint (authenticated by Slack HMAC signature, not a session):

```text
POST /slack/events
```

Read-only metrics endpoints (any authenticated role - used by the frontend):

```text
GET /api/metrics/low-stock-items
GET /api/metrics/delayed-purchase-orders
GET /api/metrics/supplier-performance
GET /api/metrics/spend-by-supplier
GET /api/metrics/reorder-recommendations
GET /api/metrics/top-delayed-suppliers
GET /api/metrics/risk-register          # deterministic, prioritized; no model call
GET /api/metrics/data-quality           # missing safety stock / due dates / suppliers; [] on seed data
```

AI risk review (Phase 2). Reads are open to any authenticated role; starting a
review and approving/rejecting are operator-only:

```text
POST /api/risk-review/runs                    # operator: detect -> analyse -> propose
GET  /api/risk-review/runs                    # recent reviews
GET  /api/risk-review/runs/{run_id}           # findings + proposed actions
GET  /api/risk-review/actions?status=proposed
POST /api/risk-review/actions/{id}/approve    # operator: executes once; repeat -> 409
POST /api/risk-review/actions/{id}/reject     # operator
GET  /api/risk-review/audit?run_id=           # append-only audit trail
```

Report file endpoint (any authenticated role; only the exact generated filename works, and the frontend fetches it with credentials and renders it from a blob URL):

```text
GET /reports/{filename}
```

---

## Example API Calls

Every endpoint below requires authentication. For scripts and cron, the
simplest path is the `X-API-Key` service credential:

```bash
curl -X POST http://127.0.0.1:8000/run-agent \
  -H "Content-Type: application/json" \
  -H "X-API-Key: $APP_API_KEY" \
  -d '{"prompt":"Show supplier performance"}'
```

```bash
curl -X POST http://127.0.0.1:8000/generate-operations-report \
  -H "X-API-Key: $APP_API_KEY"
```

To exercise the same flow a browser uses, log in and keep the cookie jar:

```bash
# Log in once - stores the HttpOnly session cookie in cookies.txt
curl -c cookies.txt -X POST http://127.0.0.1:8000/auth/login \
  -H "Content-Type: application/json" \
  -d '{"username":"operator","password":"your-password"}'

# Then reuse it
curl -b cookies.txt http://127.0.0.1:8000/api/metrics/top-delayed-suppliers

curl -b cookies.txt -X POST http://127.0.0.1:8000/run-agent \
  -H "Content-Type: application/json" \
  -d '{"prompt":"Show reorder recommendations"}'
```

Without a credential, these return `401`:

```bash
curl -i http://127.0.0.1:8000/api/metrics/low-stock-items
# HTTP/1.1 401 Unauthorized
```

---

## Production Service Management

FastAPI is managed with `systemd`. The frontend is static files served directly by Nginx, so there's no frontend process to manage.

The service must pass uvicorn the proxy flags, or per-IP rate limiting sees
only Nginx's address:

```ini
# /etc/systemd/system/fastapi.service (ExecStart)
ExecStart=/home/ubuntu/ai-operations-automation-agent/venv/bin/python -m uvicorn app.main:app \
    --host 127.0.0.1 --port 8000 \
    --proxy-headers --forwarded-allow-ips=127.0.0.1
```

Check service status:

```bash
sudo systemctl status fastapi
sudo systemctl status nginx
```

Restart services:

```bash
sudo systemctl restart fastapi
sudo systemctl reload nginx
```

View logs:

```bash
sudo journalctl -u fastapi -f
sudo journalctl -u nginx -f
```

---

## Scheduled Weekly Operations Report

Example scheduled workflow:

```bash
0 9 * * MON cd /home/ubuntu/ai-operations-automation-agent && /home/ubuntu/ai-operations-automation-agent/venv/bin/python -m app.run_weekly_operations_report >> cron.log 2>&1
```

This runs every Monday at 9 AM and can generate/upload the weekly operations report to Slack.

---

## MCP Tools

The AI agent can use tools such as:

Sixteen tools, all defined in `app/mcp_server.py` as one-line delegations to
the service layer. The three write tools are withheld from the read-only demo
role, from the Slack agent, and from the risk analyst.

```text
# Read
get_total_revenue
get_top_customers
get_top_products
get_total_orders
get_average_order_value
get_low_stock_items
get_reorder_recommendations
get_delayed_purchase_orders
get_top_delayed_suppliers
get_supplier_performance
get_procurement_spend_by_supplier
get_risk_register            # prioritized risk register (Phase 2)
get_item_supply_chain        # one item's POs + qualified suppliers (Phase 2)

# Write (operator scope only)
generate_operations_report
generate_sales_report
draft_sales_report_email
```

---

## Operational limits

Interactive Slack approvals live in memory and disappear when the API restarts. Trace an approved risk action through the database audit log. The [limitations guide](learning/appendix-b-limitations.md) covers other open issues.

## Documentation

| Document | What it covers |
|---|---|
| [`docs/PROJECT_PROGRESS.md`](PROJECT_PROGRESS.md) | Current state, completed work, architectural decisions, test results, open items, and the phase roadmap |
| [`docs/learning/`](learning/README.md) | Technical study guide with a suggested study order, exercises, and interview questions |
| [`docs/learning/appendix-b-limitations.md`](learning/appendix-b-limitations.md) | Catalogued known limitations with severity, location, and fix |
| [Contributing](../CONTRIBUTING.md) | Working rules for this repository, including the documentation-maintenance requirement |

---

## Future Improvements

- Persistent approval storage using PostgreSQL or Redis
- Supplier risk scoring
- Spend by category analytics
- Open purchase order aging
- Lead time analytics
- ERP/SAP API integration
- AI chat history inside the dashboard
- Inventory demand forecasting
- Automated database backups to S3
- CloudWatch alarms, disk monitoring, and centralized application logs

---
