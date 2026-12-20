<h1 align="center">
  <img src="./assets/readme/hero.svg" width="100%" alt="AI Operations Automation Agent: ask procurement questions in plain English; every number comes from SQL, never from the model. Example trace on synthetic data: 'Which suppliers have the worst delays?' calls get_top_delayed_suppliers and returns a ranked table of suppliers with late PO counts and maximum days late.">
</h1>

<p align="center">
  <a href="https://aiops.moatazai.com"><b>Live demo</b></a> ·
  <a href="./assets/control-tower-demo.mp4">Video</a> ·
  <a href="./docs/CASE_STUDY.md">Case study</a> ·
  <a href="./evals/reports/final/README.md">Evaluation results</a> ·
  <a href="#use-the-tools-in-your-own-ai-assistant">Use the tools in your AI assistant</a> ·
  <a href="#run-it-locally">Run locally</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="https://github.com/moatazsaad/ai-operations-automation-agent/actions/workflows/tests.yml"><img src="https://github.com/moatazsaad/ai-operations-automation-agent/actions/workflows/tests.yml/badge.svg" alt="tests" align="center"></a>
</p>

![Dashboard overview, synthetic data](assets/project_overview.png)

---

## The problem

I work in procurement. The questions a manager asks every week are simple: *which purchase orders are late, which suppliers keep missing dates, what do we need to reorder, where is the money going?* The answers live in ERP tables. Getting them means running reports, exporting to Excel, and building pivots by hand.

A chatbot on its own doesn't solve this. An LLM asked "which supplier is worst?" will happily invent a number. The goal was an assistant that **only answers from real queries**, shows where the number came from, and never acts without a person approving it.

## What it does

| Ask | What happens |
|---|---|
| "Show me delayed purchase orders" | The agent calls `get_delayed_purchase_orders`, which runs SQL: not delivered and past the expected date. |
| "Which suppliers have the worst delays?" | Ranks suppliers by late PO count, then by worst delay in days. |
| "What should we reorder?" | Lists items at or below reorder point, with quantity = reorder point + safety stock − current stock. |
| "Generate the operations report" | Builds a Markdown + PDF report. In Slack, it is uploaded **only after the person who asked replies `approve`**. |
| **Run AI risk review** (dashboard) | Rules rank the risks, the agent investigates the top ones with read-only tools and proposes actions from a fixed catalog, and an operator approves or rejects each one. Every step goes to an append-only audit table. |

The same metrics feed a Next.js dashboard. The agent console sits at the top, with KPI figures, a rule-derived briefing, a supplier risk map, charts and searchable tables below it, in light and dark themes.

| Executive overview | Procurement analytics | Report generation |
|---|---|---|
| ![](assets/executive_overview.png) | ![](assets/procurement_analytics.png) | ![](assets/executive_report_generation.png) |

## How it works

```mermaid
flowchart LR
    U[Manager<br/>web app or Slack] --> N[Nginx<br/>HTTPS]
    N --> F[FastAPI]
    F --> A[LLM agent<br/>gpt-oss-20b]
    A -- calls tools --> M[MCP tool server]
    M --> S[Python service layer<br/>parameterized SQL]
    S --> D[(PostgreSQL)]
    F -- read-only metrics --> S
    F -- risk review --> W[Rules rank risks<br/>agent proposes actions]
    W -- operator approves --> X[Documents / Slack<br/>+ audit table]
    S --> R[Markdown / PDF report]
    R -- after requester approves --> SL[Slack]
```

**Design decisions and why:**

- **The model never computes numbers.** Every figure comes from a SQL query in `app/services/`. The agent's instructions forbid guessing or recalculating, and it must say "no data" when a tool returns nothing.
- **Tools sit behind MCP.** The model talks to an [MCP](https://modelcontextprotocol.io) server, not to the database. Adding a capability means adding one tool function. The agent's code doesn't change.
- **The dashboard skips the LLM.** Charts use read-only `/api/metrics/*` endpoints that call the same service functions. That's faster and cheaper, and the numbers are identical to the agent's.
- **Rules find risks, the model explains them, a person decides.** The risk review ranks risks with fixed rules. The model only investigates and proposes from a closed list of five actions. The system validates each proposal and computes quantities itself. An approval executes exactly once and creates documents and Slack messages only, never a purchase order.
- **Approval before anything leaves.** Reports wait in a pending state until the original requester replies `approve` in Slack. Anyone else is refused.
- **Open-weight model.** OpenAI's `gpt-oss-20b`, served through LiteLLM, so the model can be swapped without code changes.

## Use the tools in your own AI assistant

The procurement tools are also packaged as a standalone MCP server: **[`procurement-mcp/`](procurement-mcp/)**. It needs no PostgreSQL, API key or web app. Add it to any MCP client, and it runs on the same synthetic data or on your own CSV export:

See the [setup instructions](procurement-mcp/README.md).

A parity test in CI checks that it returns the same numbers as the PostgreSQL service layer behind this demo.

## Security

- **Sign-in with roles.** The dashboard uses a signed session in an `HttpOnly`, `SameSite=Strict` cookie, so the browser never holds a credential. There are two roles: an operator, and a read-only demo account. Passwords are stored as PBKDF2 hashes.
- **Read-only means read-only.** Demo sessions are blocked at the HTTP layer and get a separate MCP connection without any write tool, so a prompt can't talk its way past the role.
- **Open public demo.** The live site runs with `PUBLIC_DEMO=true`: visitors land as a read-only guest without a password, so they can ask the agent and download the weekly report, but can't run the risk review or approve actions. It's off by default.
- **Service callers** such as cron jobs use an `X-API-Key` header that stays on the server.
- Per-IP rate limits on login, the agent, reports and metrics.
- Slack requests are verified with HMAC signatures and a timestamp check against replay attacks.
- Port 8000 is closed to the internet. Nginx is the only public entry point, with Let's Encrypt TLS.
- Secrets are read from `.env`, which is git-ignored.

## Deployment

AWS EC2 (Ubuntu). FastAPI runs as a `systemd` service that restarts on crash or reboot. Nginx serves the static Next.js build and proxies API routes. Elastic IP, Cloudflare DNS, HTTPS. Details are in [`docs/REFERENCE.md`](docs/REFERENCE.md).

## Run it locally

```bash
git clone https://github.com/moatazsaad/ai-operations-automation-agent.git
cd ai-operations-automation-agent
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env    # then fill in DATABASE_URL, JWT_SECRET, your LLM key
python -m scripts.hash_password                        # hash for AUTH_PASSWORD_HASH in .env
python -m app.database.seed_synthetic                  # builds tables + synthetic data
python -m uvicorn app.main:app --port 8000             # API docs at http://127.0.0.1:8000/docs

cd frontend && npm install && npm run dev              # dashboard at http://localhost:3000
```

For local HTTP, set `COOKIE_SECURE=false` in `.env` (never in production). To add the risk review tables to a database that already holds data, apply `app/database/migrations/001_agent_tables.sql` instead of rebuilding.

**About the data:** every supplier, item and amount is invented (`app/database/seed_synthetic.py`, fixed random seed). There are 20 suppliers with different reliability, 300 purchase orders and 20 inventory items. Dates are relative to today, so there are always late orders to find. The dashboard labels it as synthetic.

## Tests

```bash
pip install -r requirements-dev.txt
python -m pytest -q
```

The suite runs against real PostgreSQL in a separate `ai_ops_test` database, derived from your `DATABASE_URL` credentials. It never touches the database named in `DATABASE_URL`. It checks:
- The business rules behind each tool: low stock, reorder quantities, late orders, on-time rates, spend totals, and sales KPIs that count only completed orders.
- Sign-in, roles, rate limits, report file access and Slack signatures.
- The risk review: risk ranking, action validation, approve-once execution and the append-only audit trail.

CI runs it on every push, together with the parity test for the standalone server, the server's own tests on Linux and Windows, and a frontend lint and build.

An evaluation harness (`evals/`) scores the agent's answers against facts computed from SQL, with an LLM judge checked for agreement against hand grades. See [`docs/learning/18-evaluation.md`](docs/learning/18-evaluation.md).

## Limitations and next steps

- Slack report approvals are held in memory and are lost on restart. Next step: store them in PostgreSQL.
- The agent answers one question at a time. The dashboard's conversation lives in the browser only.
- `app/run_weekly_operations_report.py` can be triggered by cron for a weekly report. The live demo generates reports on demand.
- `requirements.txt` was frozen from a shared environment and includes packages this app doesn't use. It needs trimming.

The full list, with severity and fixes, is in [`docs/learning/appendix-b-limitations.md`](docs/learning/appendix-b-limitations.md).

## Documentation

- [`docs/REFERENCE.md`](docs/REFERENCE.md): endpoints, environment variables, deployment and operations
- [`docs/learning/`](docs/learning/README.md): a technical study guide to the whole system
- [`docs/PROJECT_STATUS.md`](docs/PROJECT_STATUS.md): current state and roadmap

## Tech

Python · FastAPI · Pydantic · PostgreSQL · OpenAI Agents SDK · MCP · LiteLLM · Next.js · TypeScript · Tailwind · Recharts · ReportLab · Slack SDK · AWS EC2 · Nginx · systemd
