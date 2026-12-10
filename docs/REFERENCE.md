# Technical reference

> The detailed reference for setup, endpoints, environment variables,
> deployment and operations. The project overview is the root
> [`README.md`](../README.md).

![Project Overview](../assets/project_overview.png)

**Demo video:** https://youtu.be/kknPR9j0y3s
**Live Application:** https://aiops.moatazai.com  

AI-powered procurement and operations control tower that lets managers ask business questions in plain English and receive KPI, supplier, inventory, spend, risk, and reporting insights from operational data.

The platform combines **FastAPI**, **PostgreSQL**, **Next.js**, **MCP tools**, **LLM agent orchestration**, **Slack workflows**, scheduled reporting, and a production-style AWS deployment with **Nginx**, **HTTPS**, and secured internal ports.

---

## Project Summary

This project started as an AI sales KPI reporting agent and evolved into a procurement and operations intelligence platform.

It helps managers answer questions such as:

- Which purchase orders are delayed?
- Which suppliers have the worst delivery performance?
- Which inventory items need reorder?
- Where is procurement spend concentrated?
- What operational risks should be prioritized this week?
- Can I generate a weekly executive operations report?

Instead of manually checking spreadsheets, dashboards, or ERP screens, users can interact with the system through a web dashboard, API endpoints, Slack workflows, and natural-language AI prompts.

---

## Live Production-Style Deployment

The application is deployed on AWS EC2 and available at:

```text
https://aiops.moatazai.com
```

Production-style deployment work completed:

- Deployed FastAPI backend and a Next.js frontend (static export) on AWS EC2
- Configured a `systemd` service so FastAPI restarts after crashes or EC2 reboot
- Added Nginx reverse proxy so users access the app through a standard web URL
- Attached an Elastic IP for a stable public server address
- Connected Cloudflare DNS using `aiops.moatazai.com`
- Enabled HTTPS/SSL for secure browser access
- Closed direct public access to the internal app port `8000`
- Kept traffic routed through Nginx as the public entry point

Production flow:

```text
User
  ↓
https://aiops.moatazai.com
  ↓
Cloudflare DNS
  ↓
AWS Elastic IP
  ↓
Nginx reverse proxy
  ↓
Next.js static frontend (Nginx serves it directly)  +  FastAPI backend on localhost:8000
  ↓
PostgreSQL database on localhost:5432
```

---

# Business Problem

In a real enterprise, this system can sit on top of ERP/MRP systems such as SAP, Oracle, Coupa, or Microsoft Dynamics.

The AI layer does not replace ERP systems. It adds an intelligence and automation layer that helps business users:

- Detect procurement risks faster
- Identify low-stock inventory items
- Track delayed supplier deliveries
- Generate weekly executive reports
- Ask operational questions without writing SQL
- Turn raw operational data into recommended actions

---

## Key Features

### Natural-Language AI Agent

Managers can ask questions such as:

```text
Show me delayed purchase orders.
Show me low-stock items.
Which suppliers have the worst delays?
Generate weekly operations report.
```

The FastAPI backend receives the prompt, routes it to the LLM agent, calls the correct tool or service, queries PostgreSQL, and returns a business-ready response.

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

The project includes Slack workflow support for operations reporting.

Slack capabilities include:

- Slack bot integration
- Scheduled weekly report delivery
- Report file uploads
- Slack signing secret verification
- Approval-ready workflow structure
- Notification workflow for generated reports

This allows managers to receive reports and operational updates directly inside Slack.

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
   and only accepts an alternative supplier that has delivered the item on
   time before.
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

The system generates executive-ready reports in:

```text
Markdown
PDF
```

Reports include:

- Inventory risks
- Low-stock items
- Delayed purchase orders
- Supplier performance
- Procurement spend
- Recommended actions

---

## Architecture

```text
Next.js Frontend
        ↓
FastAPI Backend
        ↓
LLM Agent / MCP Tools
        ↓
Python Service Layer
        ↓
PostgreSQL Database
        ↓
Markdown / PDF Reports
        ↓
Slack Notifications
```

The frontend uses read-only endpoints under `/api/metrics/*` (`app/routers/metrics.py`) instead of calling the service layer directly.

Deployment architecture:

```text
Cloudflare DNS
  ↓
AWS Elastic IP
  ↓
Nginx :80/:443
  ↓
Next.js static files (served directly by Nginx)  +  FastAPI :8000
  ↓
PostgreSQL :5432
```

---

# Infrastructure and DevOps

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

The dashboard is a Next.js **static export**, which means it has nowhere to
keep a secret - anything handed to the browser ships inside the public
JavaScript bundle. So the browser is never given a credential to store.
Instead, logging in sets a short-lived signed JWT in an **HttpOnly** cookie:
the browser attaches it automatically, and JavaScript can never read it.

Implementation lives in `app/security.py` and `app/routers/auth.py`.

### Trust tiers

| Caller | Credential | Access |
|---|---|---|
| Service / automation (cron, scripts) | `X-API-Key: $APP_API_KEY` | Operator-level. A true server-side-only secret. |
| Operator | Session cookie, `role=operator` | Full access, including report generation. |
| Demo | Session cookie, `role=demo` | Read-only: metrics, existing reports, and agent questions. |
| Guest (`PUBLIC_DEMO=true` only) | Session cookie from `POST /auth/guest`, `role=demo` | The demo role, without a password, plus generating the operations report. |
| Anonymous | none | Only `GET /`, `POST /auth/login`, and `POST /auth/guest` when `PUBLIC_DEMO=true`. |

Everything else - all of `/api/metrics/*`, `/run-agent`,
`/generate-operations-report`, `/generate-report`, and `/reports/{filename}` -
requires authentication.

### What "read-only" actually enforces

The demo role is blocked in two independent places, so a prompt can't talk
its way past it:

1. **HTTP layer** - `require_operator` rejects report-generation endpoints
   with `403`.
2. **MCP layer** - demo sessions get a *separate MCP connection* whose tool
   list excludes every write tool (`generate_operations_report`,
   `generate_sales_report`, `draft_sales_report_email`). The agent cannot
   call a tool it was never shown.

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

# Tech Stack

- **Languages:** Python, SQL
- **Backend:** FastAPI, Pydantic
- **Database:** PostgreSQL, psycopg2
- **AI/Agents:** LLM agents, MCP tools, LiteLLM, Hugging Face inference router (`gpt-oss-20b`)
- **Frontend:** Next.js, TypeScript, Tailwind CSS, shadcn/ui, Recharts, TanStack Query, Framer Motion
- **Auth/Security:** JWT session cookies (HttpOnly), PBKDF2 password hashing, role-based authorization, slowapi rate limiting
- **Reports:** ReportLab, Markdown, PDF
- **Automation:** Scheduled jobs, Slack SDK
- **Testing/CI:** pytest, GitHub Actions
- **Deployment:** AWS EC2, Ubuntu, systemd, Nginx
- **Networking/Security:** Elastic IP, Cloudflare DNS, HTTPS/SSL, secured internal ports

---

# MCP Tool Architecture

The AI agent uses MCP tools such as:

```text
get_total_revenue
get_top_customers
get_total_orders
get_average_order_value
get_low_stock_items
get_delayed_purchase_orders
get_supplier_performance
get_procurement_spend_by_supplier
get_reorder_recommendations
generate_sales_report
generate_operations_report
```

MCP was used instead of simple decorated functions to create a cleaner separation between the agent and business tools.

Benefits include:

* Reusable tools
* Better modularity
* Easier debugging
* More scalable architecture
* Better enterprise-style design

---

# Project Structure

```text
app/
├── agent.py                  # agent construction (full + read-only variants)
├── main.py
├── mcp_server.py
├── security.py               # auth, roles, password hashing, rate limits
├── run_agent.py
├── run_weekly_report.py
├── run_weekly_operations_report.py
│
├── routers/
│   ├── auth.py               # login / logout / session
│   ├── metrics.py            # read-only REST endpoints for the frontend
│   └── reports.py            # serves generated report files
│
├── database/
│   ├── db.py
│   ├── schema.sql            # table definitions
│   ├── seed.sql              # synthetic demo data
│   └── init_db.py            # applies both, for fresh setup
│
├── services/
│   ├── metrics_service.py
│   ├── procurement_metrics_service.py
│   ├── report_service.py
│   ├── operations_report_service.py
│   ├── email_service.py
│   └── slack_service.py
│
frontend/                     # Next.js dashboard (live at aiops.moatazai.com)
├── src/
│   ├── app/                  # page, layout, providers
│   ├── components/auth/      # login screen, auth gate, session bar
│   ├── components/agent/     # agent console, its context, the hero
│   ├── components/dashboard/ # KPI panel, briefing, charts, tables, report
│   ├── lib/                  # API client, types, palette, derived-text logic
│   └── hooks/                # TanStack Query hooks (metrics + session)
│
tests/                        # pytest suite (runs against a test database)
scripts/
└── hash_password.py          # generates PBKDF2 hashes for .env
deploy/
└── nginx.conf.example        # reference reverse-proxy config
.github/workflows/tests.yml      # backend tests + frontend lint/build
│
reports/
├── weekly_sales_report_*.md
├── weekly_sales_report_*.pdf
├── weekly_operations_report_*.md
└── weekly_operations_report_*.pdf
```

---

## Database Tables

Sales and KPI tables:

```text
customers
orders
products
```

Procurement and supply chain tables:

```text
suppliers
purchase_orders
inventory
```

---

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

## Local Setup

Clone the repository:

```bash
git clone https://github.com/moatazsaad/ai-operations-automation-agent.git
cd ai-operations-automation-agent
```

Create and activate a virtual environment:

```bash
python3 -m venv venv
source venv/bin/activate
```

Install dependencies:

```bash
pip install --upgrade pip
pip install -r requirements.txt
```

Create the database schema and load synthetic demo data:

```bash
createdb ai_ops
python -m app.database.init_db
```

**Upgrading an existing database** (one that already has data) to the risk
review tables: do *not* run `init_db` or `schema.sql`. Back up, then apply the
non-destructive migration:

```bash
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f app/database/migrations/001_agent_tables.sql
```

`init_db` applies `app/database/schema.sql` (six business tables plus three
agent workflow/audit tables) and
`app/database/seed.sql` (fabricated suppliers, purchase orders, inventory, and
orders - no real business data). Both files are idempotent for a fresh
database but **drop and recreate those tables**, so never point them at a
database holding data you want to keep. You can also apply them directly:

```bash
psql "$DATABASE_URL" -f app/database/schema.sql
psql "$DATABASE_URL" -f app/database/seed.sql
```

Seed dates are relative to `CURRENT_DATE`, so "overdue PO" and "last 7 days"
logic behaves the same whenever you load it.

Start FastAPI:

```bash
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

FastAPI docs:

```text
http://127.0.0.1:8000/docs
```

Start the Next.js frontend (needs FastAPI running first, with `ALLOWED_ORIGINS` including `http://localhost:3000`):

```bash
cd frontend
npm install
npm run dev
```

```text
http://localhost:3000
```

Sign in with the `AUTH_USERNAME` / password you hashed into `.env`.

---

## Running the Tests

The suite runs against a real PostgreSQL instance rather than mocks, so the
SQL in `app/services/` is genuinely exercised. It creates and uses a separate
`ai_ops_test` database derived from your `DATABASE_URL` credentials - it never
touches the database named in `DATABASE_URL` itself. Schema and synthetic seed
data are applied automatically by `tests/conftest.py`.

```bash
pip install -r requirements-dev.txt
python -m pytest
```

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

Generate operations report (operator or service key):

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

## Example Manager Workflow

1. Procurement and inventory data are stored in PostgreSQL.
2. The system detects low stock, delayed purchase orders, supplier risks, and spend concentration.
3. A manager opens the dashboard or asks the AI agent a natural-language question.
4. The agent calls the correct backend tools and returns insights.
5. The system generates a weekly Markdown/PDF operations report.
6. Slack workflows deliver reports or notifications to the team.
7. Managers use the insights to follow up with suppliers, approve replenishment, or escalate delays.

---

## Security and Production Notes

Completed:

- Deployed the application on AWS EC2 with Ubuntu Linux
- Configured FastAPI as a `systemd` service for automatic restart after crashes or server reboot
- Deployed the Next.js frontend as a static export, served directly by Nginx
- Added Nginx as a reverse proxy and single public entry point
- Connected Cloudflare DNS to the EC2 Elastic IP using `aiops.moatazai.com`
- Enabled HTTPS/SSL using Certbot and Let's Encrypt
- Removed direct public access to the internal app port `8000`
- Routed `/slack/events` through Nginx to FastAPI for Slack webhook handling
- Added Slack signature verification using HMAC and timestamp checks
- Added basic CloudWatch monitoring for CPU utilization, EC2 instance health checks, and NetworkIn/NetworkOut traffic

Planned:

- Store database backups outside EC2 using S3 or migrate PostgreSQL to RDS with automated backups
- Move secrets from `.env` to AWS Secrets Manager or Parameter Store
- Add CloudWatch alarms and deeper disk/log monitoring using CloudWatch Agent
- Add user activity logging to track prompts, report generation, and Slack workflow actions

---

## Documentation

| Document | What it covers |
|---|---|
| [`docs/PROJECT_STATUS.md`](PROJECT_STATUS.md) | Current state, completed work, architectural decisions, test results, open items, and the phase roadmap |
| [`docs/learning/`](learning/README.md) | 16-chapter technical study guide with a suggested study order, exercises, and interview questions |
| [`docs/learning/appendix-b-limitations.md`](learning/appendix-b-limitations.md) | Catalogued known limitations with severity, location, and fix |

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
