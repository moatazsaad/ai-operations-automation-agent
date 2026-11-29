# Chapter 0 — Orientation & System Architecture

**Study time:** ~2 hours
**Prerequisites:** none — start here

---

## 1. Purpose: the problem this system solves

In a mid-size manufacturer or distributor, procurement data already exists —
it sits in an ERP (SAP, Oracle, Coupa, Dynamics). The problem is not storage,
it's **latency of insight**:

- A buyer notices a late delivery when the production line stops, not when the
  PO became overdue.
- "Which supplier is worst?" takes someone an afternoon in Excel.
- The weekly ops report is assembled by hand, so it's always a week stale.
- Answering "what should I do about it?" requires a human to join four
  reports together.

This project is an **intelligence and automation layer** that sits *on top of*
operational data and closes that gap. It does not replace an ERP. It adds:

| Capability | Concretely |
|---|---|
| Ask questions in English | "Which suppliers have the worst delays?" → real numbers from SQL |
| Continuous risk detection | Overdue POs and below-reorder-point items computed on read, not on a schedule |
| Recommended actions | Derived from the same data, not invented by the model |
| Automated reporting | Markdown + PDF, generated on demand or weekly by cron |
| Delivery where people work | Slack, with a human approval gate before anything is published |
| Multi-step risk review *(Phase 2)* | Deterministic risk register → model investigates the top risks with read-only tools → proposes actions from a closed catalog → operator approves each → executed once → every step audited |

**The honest framing for an interview:** this is a *read-mostly analytics and
reporting agent*. It detects and recommends; it does not place orders or write
back to the ERP. Phase 2's approved actions produce documents (a supplier
escalation draft, a requisition, a sourcing recommendation) and Slack
messages — never an email or a purchase order. That boundary is deliberate —
see [§7 Decisions](#7-engineering-decisions--trade-offs).

---

## 2. The system in one diagram

```mermaid
graph TB
    subgraph Clients
        B[Browser — Next.js static export]
        S[Slack workspace]
        C[cron / scripts]
    end

    subgraph Edge
        N[Nginx :443<br/>TLS, static files, reverse proxy]
    end

    subgraph FastAPI[" FastAPI :8000 (systemd) "]
        AUTH[routers/auth.py<br/>login / logout / session]
        MET[routers/metrics.py<br/>6 read-only endpoints]
        REP[routers/reports.py<br/>serves PDF/MD files]
        SLACK[/slack/events<br/>HMAC-verified webhook/]
        AG[/run-agent<br/>natural language/]
        SEC[security.py<br/>auth tiers + rate limits]
    end

    subgraph AgentLayer[" Agent layer "]
        A[agent.py<br/>LLM + instructions]
        M1[MCP server — full tools]
        M2[MCP server — read-only tools]
    end

    SVC[services/*.py<br/>ALL business logic + SQL]
    DB[(PostgreSQL<br/>6 tables)]
    FS[reports/*.md + *.pdf]

    B -->|HttpOnly cookie| N
    S -->|signed webhook| N
    C -->|X-API-Key| N
    N --> FastAPI

    SEC -.guards.-> MET
    SEC -.guards.-> REP
    SEC -.guards.-> AG

    AG --> A
    SLACK --> A
    A -->|operator| M1
    A -->|demo| M2
    M1 --> SVC
    M2 --> SVC
    MET --> SVC
    SVC --> DB
    SVC --> FS
    REP --> FS
```

### The single most important structural idea

**Two paths reach the same business logic.**

```
Dashboard  →  REST endpoint  →  service function  →  SQL
Agent      →  MCP tool       →  service function  →  SQL
                                      ↑
                              one implementation
```

`app/services/procurement_metrics_service.py` is the only place the
procurement SQL lives. `routers/metrics.py` and `mcp_server.py` are both thin
wrappers over it. This is why the dashboard and the agent can never disagree
about a number — a property worth stating explicitly in an interview, because
"the AI said something different from the dashboard" is a classic failure of
naive LLM-over-database designs.

---

## 3. Prerequisite concepts, briefly

You need working familiarity with these. Chapter 1 has a sharper checklist.

- **HTTP request/response**, status codes, headers, cookies
- **REST** and JSON APIs
- **SQL** joins, `GROUP BY`, aggregates
- **Python** functions, modules, type hints; `async`/`await` at a basic level
- **React** components, props, hooks (for chapter 12 only)
- **LLM tool calling** — the idea that a model can emit a structured request
  to run a function, rather than answering from memory

---

## 4. Four request lifecycles

Trace these four and you understand the system. Each is covered in depth
later; this is the map.

### 4.1 Dashboard load (deterministic, no LLM)

```
Browser (authenticated via cookie)
  └─ 6 parallel GET /api/metrics/*          hooks/use-metrics.ts (useQueries)
       └─ require_authenticated              security.py — cookie or API key
            └─ rate limit 120/min per IP     security.py
                 └─ fetch_*() service fn     services/procurement_metrics_service.py
                      └─ psycopg2 SQL        database/db.py → PostgreSQL
  └─ computeKpis / buildInsights / buildActions   lib/derive-dashboard-text.ts
  └─ render KPI cards, 5 charts, 6 tables
```

Note what is **not** here: no LLM. Insights and recommended actions on the
dashboard are computed in TypeScript from the fetched arrays. They are
labelled "AI Insights" in the UI, but they are deterministic rules. That is an
honest thing to say out loud — and a good example of *not* using a model where
arithmetic suffices.

### 4.2 Natural-language question (the agent path)

```
POST /run-agent {"prompt": "which suppliers are worst?"}
  └─ require_authenticated → Principal(role)
  └─ rate limit 10/min, 300/day per IP
  └─ get_agent(read_only = role != operator)
       └─ picks MCP connection: full or tool-filtered
  └─ Runner.run(agent, prompt)              openai-agents SDK
       ├─ lists tools from MCP server (cached)
       ├─ LLM decides: call get_top_delayed_suppliers
       ├─ MCP stdio round trip → service fn → SQL
       ├─ tool result returned to the LLM
       └─ LLM writes a business-readable answer
  └─ {"response": "..."}
```

### 4.3 Report generation + Slack approval (human-in-the-loop)

```
Slack: "@bot generate weekly operations report"
  └─ POST /slack/events
       ├─ HMAC signature + 5-minute timestamp check
       ├─ duplicate event_id suppression
       ├─ build_operations_report()  → writes .md and .pdf
       ├─ stores paths in pending_reports[channel]  (in memory)
       └─ posts "ready — reply approve to upload"
Slack: "@bot approve"
  └─ same requester check → files_upload_v2(pdf)
```

The PDF is **not** published until a human replies `approve`, and only the
user who requested it may approve. Chapter 10 covers this, including its real
limitations (in-memory state, restart loses pending reports).

### 4.4 Weekly cron (no HTTP at all)

```
cron (Mon 09:00)
  └─ python -m app.run_weekly_operations_report
       ├─ build_operations_report()      calls services directly
       └─ slack files_upload_v2 → channel
```

This path bypasses FastAPI entirely — it imports the service layer in-process.
Worth noticing: the cron job does **not** go through the approval gate, so
scheduled reports publish automatically while ad-hoc Slack requests don't.

### 4.5 Risk review (Phase 2 — multi-step, human-approved)

```
operator clicks "Run AI risk review"
  └─ POST /api/risk-review/runs                 require_operator, 3/min
       ├─ risk_service: detect + prioritize     SQL rules, no model
       ├─ for each top-5 risk:
       │    LlmReasoner.analyze(risk)            read-only MCP tools
       │    action_service.propose_action()      closed catalog, validated
       ├─ agent_runs / agent_actions / agent_audit_events
       └─ (optional) one Slack message: counts only
operator clicks Approve on one action
  └─ POST /api/risk-review/actions/{id}/approve
       ├─ conditional UPDATE claims it           exactly once; repeat → 409
       ├─ re-validate against current data       stale → failed
       └─ execute: write a document / post to Slack
```

The model is one step in a fixed sequence, never the thing deciding what's a
risk, what order risks come in, or whether anything runs. Chapter 17 covers
it end to end.

---

## 5. Component responsibilities

| Layer | Files | Responsibility | Must NOT |
|---|---|---|---|
| Edge | `deploy/nginx.conf.example` | TLS, static files, proxy, client IP forwarding | Hold business logic |
| API | `app/main.py`, `app/routers/*` | HTTP contracts, auth enforcement, serialisation | Contain SQL |
| Security | `app/security.py` | Identity, roles, hashing, tokens, rate limits | Know about procurement |
| Agent | `app/agent.py` | Model choice, instructions, tool scope | Query the DB directly |
| MCP | `app/mcp_server.py` | Declare the agent's capability surface | Implement business rules |
| Services | `app/services/*` | All business logic and SQL | Know about HTTP or Slack |
| Data | `app/database/*` | Connections, schema, seed | Contain query logic |

The rule that holds this together: **dependencies point inward, toward
services.** A service function never imports a router; a router never writes
SQL. When extending the system (chapter 15), violating this is the most common
mistake.

---

## 6. Technology stack and why each piece is here

| Choice | Role | Why this, here |
|---|---|---|
| **FastAPI** | HTTP API | Pydantic validation + dependency injection + free OpenAPI docs |
| **PostgreSQL** | Data | Relational data with real joins and date arithmetic |
| **psycopg2** | DB driver | Mature, synchronous, simple; no ORM needed for ~12 queries |
| **openai-agents** | Agent runtime | Gives the tool-calling loop and native MCP support |
| **LiteLLM** | Model adapter | Swap providers without touching agent code |
| **MCP** (`mcp`/FastMCP) | Tool protocol | Makes the agent's capabilities an explicit, filterable list |
| **Next.js 16** (static export) | Dashboard | Typed, component-driven UI served as plain files |
| **TanStack Query** | Data fetching | Parallel requests, caching, loading/error states |
| **Recharts** | Charts | Declarative React charting |
| **ReportLab** | PDF | Programmatic PDF without a headless browser |
| **slack-sdk** | Slack | Official client for messages and file upload |
| **PyJWT + stdlib hashlib** | Auth | Signed sessions; PBKDF2 avoids a crypto dependency |
| **slowapi** | Rate limiting | Decorator-based per-IP limits |
| **pytest** | Tests | 292 tests against a real Postgres |

The default model is `huggingface/openai/gpt-oss-20b` (the Hugging Face
router picks the provider), set in `app/agent.py` and overridable with the
`LLM_MODEL` environment variable. Because it is behind LiteLLM, changing
provider is a configuration change — see chapter 7. Measured live, one risk
review costs under $0.001 and takes about 40 s (chapter 17 §4.8).

---

## 7. Engineering decisions & trade-offs

These are the decisions worth being able to defend. Each gets fuller treatment
in its own chapter.

### Why MCP instead of plain Python functions as tools?

The `openai-agents` SDK supports `@function_tool` decorators — simpler, no
subprocess, no protocol. MCP was chosen anyway because:

- **Capability scoping becomes structural.** The demo role gets a *different
  MCP connection* whose tool list omits write tools (`app/main.py` lifespan).
  The model cannot request a tool it was never shown. With in-process
  decorators you'd filter in application code — enforcement living in the same
  layer as the thing being enforced.
- **Process isolation.** Tools run in a subprocess, not the web worker.
- **Reusability.** The same MCP server can serve a desktop client, an IDE, or
  another agent runtime unchanged.

**Cost, stated honestly:** a subprocess per connection (two here), stdio
serialisation overhead per call, and a harder debugging story. For a
single-app deployment this is more machinery than strictly required. The
capability-scoping benefit is what justifies it.

### Why two MCP connections instead of one filtered dynamically?

`tool_filter` can be a callable evaluated per run, but the server is created
once at startup with `cache_tools_list=True`. Two static connections make the
read-only scope immutable for the process lifetime — easy to reason about and
to test. Cost: a second subprocess, and a new write tool must be added to
`READ_ONLY_BLOCKED_MCP_TOOLS` (a test enforces this, see chapter 13).

### Why synchronous DB calls in `def` (not `async def`) routes?

`psycopg2` is blocking and there's no connection pool. An `async def` route
doing blocking I/O would stall the event loop that also serves the Slack
webhook and the agent. Declaring the metrics routes as plain `def` makes
FastAPI run them in a threadpool instead. The comment in
`app/routers/metrics.py` documents this. Trade-off: a thread per concurrent
request, and a new connection per query — fine at this scale, the first thing
to fix under load.

### Why a cookie, not an `Authorization` header?

The frontend is a **static export** — any credential it holds ships in the
public bundle. An `HttpOnly` cookie is held by the browser and unreadable by
JavaScript, so there is no secret in the bundle at all. Chapter 11 covers the
full reasoning and the CSRF consequence.

### Why is the dashboard's "AI Insights" section not AI?

Counting overdue POs and ranking suppliers is arithmetic. Running it through
an LLM would add latency, cost, and a hallucination risk to replace a
`reduce()`. The agent is reserved for the genuinely open-ended case: a
question nobody wrote a query for.

---

## 8. Security, testing, performance, deployment — the overview

Each has a dedicated chapter; this is the altitude view.

**Security.** Four tiers: anonymous (`GET /`, `POST /auth/login` only),
`demo` (read-only), `operator` (full), and service key (automation,
operator-level). Enforced by FastAPI dependencies in `app/security.py`.
Slack authenticates separately by HMAC signature. Per-IP rate limits sit under
everything. → Chapter 11.

**Testing.** 292 pytest tests against a real `ai_ops_test` database created
from `schema.sql` + `seed.sql`, so the SQL itself is exercised rather than
mocked. Two tests start the real MCP subprocess. Not covered by pytest: the
live LLM (validated by hand with `scripts/live_risk_review.py`, chapter 17
§4.8) and the frontend. → Chapter 13.

**Performance.** No connection pooling; one connection per query. Six parallel
dashboard requests = six connections. The agent is the slow path (LLM round
trip, seconds). Reports render synchronously inside the request. → Chapters 2, 14.

**Deployment.** Single EC2 instance: Nginx terminates TLS and serves the
static export, FastAPI runs under systemd on `127.0.0.1:8000`, PostgreSQL
local, Cloudflare DNS. Port 8000 is not publicly exposed. → Chapter 14.

---

## 9. Exercises

1. **Trace without running.** Pick `GET /api/metrics/top-delayed-suppliers`
   and write down every file it touches, in order, from Nginx to SQL and back.
   Then verify by reading. (Answer: nginx → `main.py` router include →
   `security.require_authenticated` → `metrics.get_top_delayed_suppliers` →
   `procurement_metrics_service.fetch_top_delayed_suppliers` → `db.get_connection`.)

2. **Find the single source of truth.** `grep -rn "reorder_point" app/` — how
   many places implement the low-stock rule? Why does that matter?

3. **Spot the asymmetry.** Compare `app/run_weekly_operations_report.py` with
   the Slack `approve` flow in `app/main.py`. Both publish a PDF to Slack. One
   requires human approval; one doesn't. Is that correct? Argue both sides.

4. **Boot it.** Follow the local setup, log in, and load the dashboard. Then
   `curl` a metrics endpoint without a cookie and confirm you get `401`.

---

## 10. Interview questions

**Q: Walk me through your architecture in two minutes.**

A: A FastAPI backend serves procurement data from PostgreSQL over two paths.
The deterministic path is six read-only REST endpoints that a Next.js
dashboard renders. The agentic path is an LLM that answers free-form questions
by calling MCP tools. Critically, both paths call the *same* service-layer
functions, so the agent and the dashboard can never report different numbers —
the service layer is the only place SQL lives. The agent cannot touch the
database directly; it can only call tools the MCP server exposes, which makes
its capabilities an explicit list I can audit and filter per role. Reports
render to Markdown and PDF, delivered via Slack behind a human approval gate.
Auth is a role-scoped HttpOnly JWT cookie, with a separate service credential
for cron. It deploys on a single EC2 box behind Nginx with TLS.

**Q: Why MCP? Isn't that over-engineering for one app?**

A: For a single app, in-process function tools would be simpler, and I'd
concede that. MCP earns its place because capability scoping becomes
structural rather than conditional: the read-only demo role gets a separate
MCP connection whose tool list physically excludes the write tools, so no
prompt can request a tool the model was never shown. If I filtered in
application code, enforcement would live in the same layer as the thing being
enforced. The secondary benefits are process isolation and the fact that the
same server works unchanged with other MCP clients. The costs are real: two
subprocesses, serialisation per call, harder debugging.

**Q: What's the biggest weakness of this system?**

A: The agent has no evaluation harness. I can't prove it picks the right tool
or reports numbers faithfully — correctness currently rests on the instruction
prompt and manual checking. That's the first thing I'd build next, because for
an agent, tool-selection accuracy is the product. Second is in-memory state:
rate-limit counters and pending Slack approvals live in process memory, so
they reset on restart and won't survive a second instance.

**Q: How do you stop the LLM from inventing numbers?**

A: Three layers. The instructions in `app/agent.py` explicitly forbid
guessing, estimating, or recalculating, and require a tool call whenever the
answer depends on data. The agent has no database access, so the only numbers
available to it are literal tool outputs. And the tools return structured
dicts from parameterised SQL, not prose. It's mitigation, not a guarantee —
the model could still misreport a value it was given, which is exactly what an
eval harness would catch.

---

## 11. Checklist

- [ ] I can draw the architecture from memory, including both paths to the service layer
- [ ] I can explain why the dashboard and agent can't disagree about a number
- [ ] I can trace all four request lifecycles end to end
- [ ] I can state each layer's responsibility and what it must not do
- [ ] I can defend the MCP decision *and* name its costs
- [ ] I can explain why metrics routes are `def`, not `async def`
- [ ] I can name the system's three biggest limitations

**Next:** [Chapter 1 — Foundations & Prerequisites](01-foundations.md)
