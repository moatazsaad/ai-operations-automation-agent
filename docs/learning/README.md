# Technical Study Guide — AI Operations Automation Agent

A component-by-component guide to **this** codebase, written so you can
explain it in an interview, rebuild it from scratch, debug it under pressure,
and extend it without breaking anything.

Everything here describes code that actually exists in this repository. Where
something is missing, weak, or a known trade-off, it is labelled as such
rather than glossed over — those labels are often the most useful parts for an
interview, because they are what a senior reviewer will probe.

---

## How to use this guide

Each chapter follows the same shape:

1. **Purpose** — the problem this component solves
2. **Prerequisites** — what to know before reading
3. **Concepts** — beginner → advanced, tailored to this stack
4. **In this project** — how it is actually wired here
5. **Code walkthrough** — the real files, with line-by-line reasoning
6. **Communication** — how it talks to neighbouring components
7. **Decisions & trade-offs** — what was chosen, what was rejected, and why
8. **Security / testing / performance / deployment** notes
9. **Exercises** — hands-on, verifiable
10. **Interview questions with answers**
11. **Checklist** — tick these off before moving on

Read with the files open. Every chapter names exact paths; the point is to
build a mental map of the repo, not to memorise prose.

> **Convention:** `path/to/file.py` → a real file.
> `function_name()` → a real function. If you can't find it, the guide is
> stale — see [Maintaining this guide](#maintaining-this-guide).

---

## Study roadmap

Chapters are ordered so each one only depends on earlier ones. Total depth
pass: **~40–50 hours**. A focused "can explain it" pass: **~12–15 hours**
(chapters 0, 2, 4, 5, 6, 9).

### Track A — Orientation (3h)

| # | Chapter | Time | Why it's here |
|---|---|---|---|
| 0 | [Orientation & System Architecture](00-orientation.md) | 2h | The whole system in one mental model before any detail |
| 1 | [Foundations & Prerequisites](01-foundations.md) | 1h + self-study | Honest checklist of what you need; skip what you know |

### Track B — Data & business logic (8h)

| # | Chapter | Time | Why it's here |
|---|---|---|---|
| 2 | [The Database Layer](02-database-layer.md) | 3h | Everything else is a view over these six tables |
| 3 | [The Service Layer](03-service-layer.md) | 3h | Where the actual procurement rules live |
| 4 | [Report Generation](04-report-generation.md) | 2h | The first "action" the system takes, not just a read |

### Track C — The API (6h)

| # | Chapter | Time | Why it's here |
|---|---|---|---|
| 5 | [FastAPI Application Structure](05-fastapi-backend.md) | 3h | Routers, lifespan, dependency injection, sync-vs-async |
| 6 | [HTTP API Surface & Contracts](06-api-surface.md) | 3h | Every endpoint, its auth tier, and its response model |

### Track D — AI agent & MCP (12h) ← *the heart of the project*

| # | Chapter | Time | Why it's here |
|---|---|---|---|
| 7 | [AI Agent Architecture](07-ai-agent-architecture.md) | 4h | How an LLM is turned into a constrained business analyst |
| 8 | [MCP Deep Dive](08-mcp-deep-dive.md) | 4h | The protocol, the stdio transport, the two-server pattern |
| 9 | [Tool Execution & Reasoning Loop](09-tool-execution.md) | 4h | A full request traced from prompt to SQL and back |

### Track E — Workflows, security, UI (12h)

| # | Chapter | Time | Why it's here |
|---|---|---|---|
| 10 | [Slack Integration & Human-in-the-Loop](10-slack-and-hitl.md) | 4h | Webhook auth, approval gating, and its real weaknesses |
| 11 | [Security Architecture](11-security.md) | 5h | Auth tiers, JWT cookies, PBKDF2, rate limits, threat model |
| 12 | [The Frontend](12-frontend.md) | 3h | Static export, TanStack Query, the auth gate, charts |

### Track F — Engineering practice (9h)

| # | Chapter | Time | Why it's here |
|---|---|---|---|
| 13 | [Testing Strategy](13-testing.md) | 3h | 441 tests, a real test database, and what isn't covered |
| 14 | [Deployment & Operations](14-deployment-operations.md) | 3h | EC2, Nginx, systemd, CI, and a debugging runbook |
| 15 | [Extending the System](15-extending.md) | 3h | Four end-to-end "add a feature" walkthroughs |
| 17 | [Agentic Workflows: the Risk Review](17-agentic-workflows.md) | 4h | Multi-step risk review: deterministic detection, bounded LLM reasoning, human approval with exactly-once execution, audit |
| 18 | [Evaluating the AI](18-evaluation.md) | 2h | Phase 3, **in progress**: tests vs evals, the eval harness, spending limits, the held-out split |

### Track G — Consolidation (4h)

| # | Chapter | Time |
|---|---|---|
| 16 | [Interview Preparation](16-interview-prep.md) | 3h |
| — | [Glossary](appendix-a-glossary.md) | 30m |
| — | [Known Limitations & Roadmap](appendix-b-limitations.md) | 30m |

---

## Suggested schedules

**Two-week deep pass (2–3h/day)**

```
Week 1   Mon: Ch 0–1    Tue: Ch 2      Wed: Ch 3–4
         Thu: Ch 5      Fri: Ch 6      Sat: Ch 7
Week 2   Mon: Ch 8      Tue: Ch 9      Wed: Ch 10
         Thu: Ch 11     Fri: Ch 12–13  Sat: Ch 14–15, 16
```

**Interview in 3 days**

```
Day 1   Ch 0, 7, 8, 9        (architecture + agent + MCP)
Day 2   Ch 11, 2, 3          (security + data model)
Day 3   Ch 14, appendix B, 16 (deployment + limitations + Q&A drill)
```

Chapter 16 doubles as a self-test. If you can answer its questions without
looking, you can hold the conversation.

---

## The one-paragraph version

A FastAPI backend exposes procurement and operations data from PostgreSQL
through two parallel paths: **deterministic REST endpoints** that a Next.js
dashboard renders, and an **LLM agent** that answers natural-language
questions by calling the same business logic through **MCP tools**. The agent
cannot query the database directly — it can only call tools the MCP server
exposes, which makes its capabilities an explicit, auditable list. Reports
render to Markdown and PDF. Slack delivers them, gated behind a
human-approval step. Authentication is a role-scoped HttpOnly JWT cookie, with
a separate service credential for automation; the read-only `demo` role is
enforced both at HTTP level and at the MCP tool-list level, so a prompt cannot
talk its way into a write.

---

## Repository map

```
app/
├── main.py                   FastAPI app: lifespan, routers, Slack webhook
├── security.py               auth, roles, hashing, JWT, rate limits
├── agent.py                  agent construction (full + read-only)
├── mcp_server.py             MCP tool definitions (the agent's capabilities)
├── routers/
│   ├── auth.py               login / logout / session
│   ├── metrics.py            7 read-only REST endpoints (incl. risk register)
│   ├── risk_review.py        /api/risk-review/* (Phase 2)
│   ├── risk_models.py        Pydantic models for risk + review responses
│   └── reports.py            serves generated report files
├── services/                 ← all business logic and SQL
│   ├── metrics_service.py            sales/KPI queries
│   ├── procurement_metrics_service.py procurement queries
│   ├── report_service.py             sales report → MD + PDF
│   ├── operations_report_service.py   ops report → MD + PDF
│   ├── email_service.py              email draft text
│   ├── slack_service.py              Slack message text
│   ├── risk_service.py               risk register: detection + ranking (Phase 2)
│   ├── audit_service.py              append-only audit trail (Phase 2)
│   └── action_service.py             action catalog + approval gate (Phase 2)
├── database/
│   ├── db.py                 psycopg2 connection factory
│   ├── schema.sql            6 business + 3 agent/audit tables
│   ├── seed.sql              synthetic demo data
│   ├── migrations/           non-destructive upgrades (001: agent tables)
│   └── init_db.py            applies both
├── workflows/                ← Phase 2 risk review (above the service layer)
│   ├── risk_review.py        orchestrator: detect → analyze → propose
│   └── reasoners.py          Reasoner protocol + LlmReasoner
├── run_agent.py              CLI entry point for the agent
├── run_weekly_report.py      cron: sales report → Slack
└── run_weekly_operations_report.py  cron: ops report → Slack

frontend/src/
├── app/page.tsx              the dashboard page (behind AuthGate)
├── components/auth/          login screen, auth gate, session bar
├── components/dashboard/     KPI cards, charts, tables, agent panel
├── hooks/                    TanStack Query hooks (metrics + session)
└── lib/                      API client, types, derived text, palette

tests/                        292 tests against a real test database
scripts/hash_password.py      generates PBKDF2 hashes for .env
deploy/nginx.conf.example     reference reverse-proxy config
.github/workflows/tests.yml      backend tests + frontend lint/build
```

---

## Running it locally

Full instructions live in the root `README.md`. The short version:

```bash
# Backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env            # then fill in JWT_SECRET, AUTH_* , etc.
python -m scripts.hash_password # paste result into AUTH_PASSWORD_HASH
createdb ai_ops
python -m app.database.init_db  # schema + synthetic seed data
python -m uvicorn app.main:app --port 8000

# Tests
python -m pytest

# Frontend
cd frontend && npm install && npm run dev
```

> `COOKIE_SECURE=false` is required for local HTTP, or the browser will
> refuse to send the session cookie. Never set it false in production.

---

## Maintaining this guide

This documentation is treated as part of the codebase. project rules at the
repo root requires it to be updated in the same change as any significant
code or architectural change — not afterwards.

If you read a chapter and the code disagrees with it, **the chapter is the
bug**. Fix it, and note what drifted in
[appendix B](appendix-b-limitations.md#9-documentation-drift-log).
