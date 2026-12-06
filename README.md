<h1 align="center">
  <img src="./assets/readme/hero.svg" width="100%" alt="AI Operations Automation Agent: ask procurement questions in plain English; every number comes from SQL, never from the model. Example trace on synthetic data: 'Which suppliers have the worst delays?' calls get_top_delayed_suppliers and returns a ranked table of suppliers with late PO counts and maximum days late.">
</h1>

<p align="center">
  <a href="https://aiops.moatazai.com"><b>Live demo</b></a> ·
  <a href="#use-the-tools-in-your-own-ai-assistant">Use the tools in your AI assistant</a> ·
  <a href="#run-it-locally">Run locally</a> ·
  <a href="#how-it-works">How it works</a> ·
  <a href="https://github.com/moatazsaad/ai-operations-automation-agent/actions/workflows/tests.yml"><img src="https://github.com/moatazsaad/ai-operations-automation-agent/actions/workflows/tests.yml/badge.svg" alt="tests" align="center"></a>
</p>

![Dashboard overview, synthetic data](assets/project_overview.png)

---

## The problem

I work in procurement. The questions a manager asks every week are simple: *which purchase orders are late, which suppliers keep missing dates, what do we need to reorder, where is the money going?* The answers live in ERP tables. Getting them means running reports, exporting to Excel, and building pivots by hand.

A chatbot on its own doesn't solve this. An LLM asked "which supplier is worst?" will happily invent a number. The goal was an assistant that **only answers from real queries**, shows where the number came from, and never sends a report out without a person approving it.

## What it does

| Ask | What happens |
|---|---|
| "Show me delayed purchase orders" | The agent calls `get_delayed_purchase_orders`, which runs SQL: not delivered and past the expected date. |
| "Which suppliers have the worst delays?" | Ranks suppliers by late PO count, then by worst delay in days. |
| "What should we reorder?" | Lists items at or below reorder point, with quantity = reorder point + safety stock − current stock. |
| "Generate the operations report" | Builds a Markdown + PDF report. In Slack, it is uploaded **only after the person who asked replies `approve`**. |

The same metrics feed a Next.js dashboard with KPI cards, charts, and detail tables.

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
    S --> R[Markdown / PDF report]
    R -- after requester approves --> SL[Slack]
```

**Design decisions and why:**

- **The model never computes numbers.** Every figure comes from a SQL query in `app/services/`. The agent's instructions forbid guessing or recalculating, and it must say "no data" when a tool returns nothing.
- **Tools sit behind MCP.** The model talks to an [MCP](https://modelcontextprotocol.io) server, not to the database. Adding a capability means adding one tool function. The agent's code doesn't change.
- **The dashboard skips the LLM.** Charts use read-only `/api/metrics/*` endpoints that call the same service functions. That's faster and cheaper, and the numbers are identical to the agent's.
- **Approval before anything leaves.** Reports wait in a pending state until the original requester replies `approve` in Slack. Anyone else is refused.
- **Open-weight model.** OpenAI's `gpt-oss-20b`, served through LiteLLM, so the model can be swapped without code changes.

## Use the tools in your own AI assistant

The procurement tools are also packaged as a standalone MCP server: **[`procurement-mcp/`](procurement-mcp/)**. It needs no PostgreSQL, API key or web app. Add it to Claude Code, Claude Desktop or any MCP client with one command, and it runs on the same synthetic data or on your own CSV export:

```bash
claude mcp add procurement -- uvx --from "git+https://github.com/moatazsaad/ai-operations-automation-agent@procurement-mcp-v0.1.0#subdirectory=procurement-mcp" procurement-mcp
```

A parity test in CI checks that it returns the same numbers as the PostgreSQL service layer behind this demo.

## Security

- Slack requests are verified with HMAC signatures and a timestamp check against replay attacks.
- Agent, report and metrics endpoints require an `X-API-Key` header.
- Port 8000 is closed to the internet. Nginx is the only public entry point, with Let's Encrypt TLS.
- Secrets are read from `.env`, which is git-ignored.

## Deployment

AWS EC2 (Ubuntu). FastAPI runs as a `systemd` service that restarts on crash or reboot. Nginx serves the static Next.js build and proxies API routes. Elastic IP, Cloudflare DNS, HTTPS.

## Run it locally

```bash
git clone https://github.com/moatazsaad/ai-operations-automation-agent.git
cd ai-operations-automation-agent
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt

cp .env.example .env    # then fill in DATABASE_URL and your LLM key
python -m app.database.seed_synthetic                  # builds tables + synthetic data
python -m uvicorn app.main:app --port 8000             # API docs at http://127.0.0.1:8000/docs

cd frontend && npm install && npm run dev              # dashboard at http://localhost:3000
```

**About the data:** every supplier, item and amount is invented (`app/database/seed_synthetic.py`, fixed random seed). There are 20 suppliers with different reliability, 300 purchase orders and 20 inventory items. Dates are relative to today, so there are always late orders to find.

## Tests

```bash
pip install -r requirements-dev.txt
DATABASE_URL=postgresql://postgres@localhost:5432/ai_ops_test python -m pytest -q
```

The suite rebuilds a test database, loads the synthetic data, and checks the business rules behind each tool:
- Low-stock items really are at or below reorder point.
- Reorder quantities restore stock.
- Late orders are overdue and undelivered.
- On-time rates stay between 0 and 100%.
- Supplier spend adds up to total PO spend.
- Sales KPIs count only completed orders.

CI runs it against PostgreSQL on every push, together with the parity test for the standalone server and the server's own tests on Linux and Windows.

## Limitations and next steps

- Pending approvals are held in memory and are lost on restart. Next step: store them in PostgreSQL.
- There is no user login on the dashboard yet. Role-based access is the next security step.
- Prompts and actions are not logged yet. An audit table is planned.
- `app/run_weekly_operations_report.py` can be triggered by cron for a weekly report. The live demo generates reports on demand.
- `requirements.txt` was frozen from a shared environment and includes packages this app doesn't use. It needs trimming.

## Tech

Python · FastAPI · Pydantic · PostgreSQL · OpenAI Agents SDK · MCP · LiteLLM · Next.js · TypeScript · Tailwind · Recharts · ReportLab · Slack SDK · AWS EC2 · Nginx · systemd
