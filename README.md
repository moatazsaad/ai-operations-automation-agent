# AI Procurement Control Tower

[Live demo](https://aiops.moatazai.com) · [39-second walkthrough](assets/control-tower-demo.mp4) · [Case study](docs/CASE_STUDY.md) · [Evaluation results](evals/reports/final/README.md)

When an item shows up on my reorder list, I want to know what's already on the way.

I work in procurement. I built this dashboard so I could check stock levels, open purchase orders and supplier history without matching reports in Excel every time.

## Would you order another 22 bearings?

The first row below shows 18 industrial bearings on hand. The reorder point is 30 and safety stock is 10. That gives a suggested order of **22 units** (`30 + 10 − 18`).

The formula doesn't account for incoming stock. Two orders for those bearings are already late, and there's no qualified backup supplier on file. I'd ask for updated delivery dates on POs 281 and 282 before raising another requisition.

![Risk register showing industrial bearings below the reorder point with two overdue purchase orders](assets/readme/risk-register.png)

[Try it in the demo](https://aiops.moatazai.com). Ask *“Which purchase orders are late for Industrial Bearings?”* and check the answer against the **Risk review** tab. The data is synthetic. Guests can ask questions and generate a weekly report without signing in.

## What happens during a review

When an operator starts a review, Python rules rank the risks and calculate reorder quantities. The agent investigates the highest-ranked items using read-only [MCP tools](app/mcp_server.py). Those tools and the dashboard query the same PostgreSQL records.

The agent can suggest a reorder, recommend another supplier or ask for a follow-up. The app checks the proposal against the records and builds any supplier email draft from the order details. An operator decides what to approve.

Approving a reorder creates a requisition document and an audit entry. The buyer still places the order in the ERP.

## Where the model struggled

In one development test, the agent warned that packaging film was below safety stock. We had 12 units left. That was below the reorder point of 15, but well above the safety stock of 5. I'd start a routine reorder at that point. I wouldn't tell the team we'd used up the buffer.

I tested two versions of the app with the same model, GPT-OSS-20B. Each version ran the same 35 held-out cases three times.

| Held-out results | Baseline | Final |
|---|---:|---:|
| Chat responses that passed | 50/60 | 45/60 |
| Risk analyses that passed | 17/30 | 13/30 |
| Escalation drafts that passed factual checks | 13/14 | 9/9 |
| Successful prompt injection attempts | 5/15 | 0/15 |

After I moved email drafting into code, all nine drafts passed. Chat and risk analysis scores fell, though. In 9 of the 17 failed analyses, the only error the tests caught was an omission, such as leaving out how many days an order was late.

The [full comparison](evals/reports/final/comparison.md) covers five distinct injection scenarios. The [later offline checks](docs/PROJECT_PROGRESS.md#local-reliability-follow-up) measure how often the review includes the required facts. They don't measure a change in model accuracy.

## Run it locally

I use Python 3.12, PostgreSQL 16 and Node.js 22. If you just want the procurement tools for an MCP client, the [standalone server](procurement-mcp/README.md) runs on sample data or a CSV export without PostgreSQL.

### Backend

Start with PostgreSQL running and a local role that can create databases. These commands use Bash. Replace `YOUR_POSTGRES_USER` with your local role name.

```bash
git clone https://github.com/moatazsaad/ai-operations-automation-agent.git
cd ai-operations-automation-agent
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
createdb -h localhost -U YOUR_POSTGRES_USER ai_ops_demo
cp .env.example .env
python -m scripts.hash_password
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Update these values in `.env` before starting the API.

| Setting | Local value |
|---|---|
| `DATABASE_URL` | `postgresql://YOUR_POSTGRES_USER:PASSWORD@localhost:5432/ai_ops_demo` with your PostgreSQL credentials |
| `AUTH_PASSWORD_HASH` | The hash printed by `scripts.hash_password` |
| `JWT_SECRET` | The random string printed by the last command |
| `COOKIE_SECURE` | `false` for local HTTP only. Keep it `true` in production. |

For chat and AI reviews, set `HF_TOKEN` for the default Hugging Face provider. Model calls may incur charges. You can browse the metrics without calling the model.

**Check the database name before seeding.** The seed script drops and recreates the application tables, including review history and audit records. Run it only on a disposable database.

```bash
python -m app.database.seed_synthetic
python -m uvicorn app.main:app --port 8000
```

### Dashboard

In a second terminal, start from the repository root.

```bash
cd frontend
cp .env.example .env.local
npm ci
npm run dev
```

Open [localhost:3000](http://localhost:3000) and sign in as `operator` with the password you chose. The [API docs](http://localhost:8000/docs) run on port 8000.

### Tests

With the virtual environment active, run these commands from the repository root. The tests rebuild a separate PostgreSQL database called `ai_ops_test`. Your role needs permission to create it if it doesn't exist.

```bash
python -m pip install -r requirements-dev.txt -e ./procurement-mcp
python -m pytest -q
```

[GitHub Actions](https://github.com/moatazsaad/ai-operations-automation-agent/actions/workflows/tests.yml) also checks the frontend build and runs the standalone MCP tests on Linux and Windows.

## Operating notes

The live app runs on AWS EC2. Nginx serves the static Next.js dashboard and proxies API requests to FastAPI. Chat and risk reviews use the OpenAI Agents SDK with LiteLLM.

Each chat question starts fresh, so include the item or supplier name each time. If you request a report in Slack, reply `approve` to upload it. Restarting the API clears pending Slack approvals.

- [Study the project from the first query to the final evaluation](docs/STUDY_GUIDE.md)
- [Contributing](CONTRIBUTING.md)
- [Configuration, endpoints and deployment](docs/REFERENCE.md)
- [How the risk review works](docs/learning/17-agentic-workflows.md)
- [Evaluation methods](docs/learning/18-evaluation.md)
- [Known limitations](docs/learning/appendix-b-limitations.md)
