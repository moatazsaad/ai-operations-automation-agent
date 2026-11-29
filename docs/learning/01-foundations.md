# Chapter 1 — Foundations & Prerequisites

**Study time:** ~1 hour to audit yourself; self-study time varies
**Prerequisites:** [Chapter 0](00-orientation.md)

---

## 1. Purpose

This chapter is a **diagnostic, not a course**. Its job is to tell you which
gaps will actually block you in this codebase, so you can close those and skip
the rest. Each section lists what the project genuinely uses — not everything
the technology can do.

Work through the self-tests. If you can answer them, skip the section.

---

## 2. Python

### What this project uses

| Feature | Where | Self-test |
|---|---|---|
| Modules & packages, `-m` execution | `python -m app.mcp_server` | Why does `app/` need no `__init__.py` here, but `tests/` does? |
| Type hints, `X \| None` | everywhere | What does `days: int \| None = None` mean? |
| `@dataclass(frozen=True)` | `Principal` in `security.py` | Why frozen? |
| Decorators | `@app.post`, `@mcp.tool()`, `@limiter.limit` | What does a decorator return? |
| Context managers | `async with server`, `AsyncExitStack` | What does `__aexit__` guarantee? |
| `try/finally` | every service function | Why `finally` and not `except`? |
| f-strings | report builders | — |
| List comprehensions | row → dict mapping | — |
| `async`/`await` | `main.py` routes, `Runner.run` | What does `await` yield control to? |

### The async bit, precisely

This project mixes sync and async deliberately. You need to understand exactly
one thing: **blocking I/O inside `async def` stalls the entire event loop.**

```python
# app/routers/metrics.py — plain `def` ON PURPOSE
@router.get("/low-stock-items", response_model=list[LowStockItem])
@limiter.limit(METRICS_READ_LIMIT)
def get_low_stock_items(request: Request):
    return fetch_low_stock_items()      # blocking psycopg2 call
```

FastAPI inspects the signature. A plain `def` route is dispatched to a
threadpool; an `async def` route runs on the event loop. Because
`fetch_low_stock_items()` blocks on a socket, putting it on the event loop
would freeze every other request — including the Slack webhook and the agent.

```
async def + blocking call          def + blocking call
─────────────────────────          ───────────────────
event loop ──X─ frozen 200ms       event loop ── free
   all requests wait                  threadpool thread blocks
                                      other requests unaffected
```

Meanwhile `/run-agent` *is* `async def`, because `Runner.run()` is genuinely
async (it awaits network I/O to the LLM and the MCP subprocess).

**Self-test:** `app/main.py` defines `generate_operations_report` as
`async def` but it calls `build_operations_report()`, which is blocking and
renders a PDF. Is that a bug? *(Answer: it's a real inefficiency — that call
blocks the event loop for the duration of the render. It's tolerable because
report generation is rare and rate-limited to 6/min, but
`await run_in_threadpool(...)` would be strictly better. Noted in
[appendix B](appendix-b-limitations.md).)*

### Fastest way to close gaps

- Official tutorial §6 (modules), §9 (classes) — 2h
- `typing` module docs, "Type Hints Cheat Sheet" (mypy docs) — 1h
- Real Python, "Async IO in Python" — 2h

---

## 3. SQL and relational modelling

### What this project uses

All queries are hand-written SQL in `app/services/`. No ORM. You need:

| Concept | Example in this repo |
|---|---|
| `JOIN` | `purchase_orders po JOIN suppliers s ON po.supplier_id = s.id` |
| `LEFT JOIN` | `suppliers s LEFT JOIN purchase_orders po` — keeps suppliers with zero POs |
| `GROUP BY` + aggregates | `COUNT`, `SUM`, `AVG`, `MAX` in `fetch_supplier_performance` |
| Conditional aggregation | `SUM(CASE WHEN ... THEN 1 ELSE 0 END)` |
| `NULL` semantics | `actual_delivery_date IS NULL` = not yet delivered |
| Date arithmetic | `CURRENT_DATE - po.expected_delivery_date` → integer days |
| Interval parameters | `order_date >= CURRENT_DATE - (%s * INTERVAL '1 day')` |
| Parameterised queries | `cursor.execute(query, (limit,))` — never f-strings |
| `ORDER BY` + `LIMIT` | top-N queries |

### The one that trips people up: `LEFT JOIN` + aggregate

```sql
-- fetch_supplier_performance, simplified
FROM suppliers s
LEFT JOIN purchase_orders po ON s.id = po.supplier_id
GROUP BY s.name
```

A supplier with no purchase orders still appears, with `COUNT(po.id) = 0`.
That's why the Python layer wraps everything in `int(row[1] or 0)` — and why
the on-time-rate calculation guards its divisor:

```python
"on_time_delivery_rate": round((int(row[4] or 0) / int(row[3] or 1)) * 100, 2)
```

`int(row[3] or 1)` prevents division by zero when a supplier has zero
*delivered* POs. Falcon Logistics in the seed data is exactly this case, and
`tests/test_procurement_metrics_service.py` asserts it returns `0.0` rather
than crashing.

**Self-test:** why does `fetch_delayed_purchase_orders` use an inner `JOIN`
while `fetch_supplier_performance` uses `LEFT JOIN`? *(A delayed PO must have
a supplier, so inner join loses nothing. A supplier scorecard should list
suppliers even with no POs, so the left join matters.)*

### Fastest way to close gaps

- "SQLBolt" lessons 1–12 — 2h, interactive
- PostgreSQL docs: "Date/Time Functions", "Aggregate Functions" — skim

---

## 4. HTTP, REST, and web security basics

| Concept | Where it matters here |
|---|---|
| Methods, status codes | `401` vs `403` vs `429` — all three are used distinctly |
| Headers | `X-API-Key`, `Retry-After`, `Set-Cookie` |
| Cookies & attributes | `HttpOnly`, `Secure`, `SameSite` — the core of chapter 11 |
| Same-origin policy / CORS | why `ALLOWED_ORIGINS` exists and why wildcards are rejected |
| Reverse proxy | Nginx in front; `X-Forwarded-For` and why rate limits depend on it |
| HMAC signatures | Slack webhook verification |
| JWT structure | header.payload.signature; signed, **not** encrypted |

### Status codes, used precisely

This project distinguishes them, and you should be able to explain why:

- **401 Unauthorized** — "I don't know who you are." No valid cookie or key.
- **403 Forbidden** — "I know who you are, and you may not do this." Returned
  to the `demo` role on report generation.
- **429 Too Many Requests** — rate limit exceeded; carries `Retry-After`.

**Self-test:** a `demo` user calls `POST /generate-operations-report`. Which
code, and from which function? *(403, from `require_operator` in
`app/security.py`.)*

### Fastest way to close gaps

- MDN: "An overview of HTTP", "Set-Cookie", "CORS" — 2h
- OWASP Top 10 — skim the first five — 1h

---

## 5. LLM agents and tool calling

This is the conceptual prerequisite most people are missing, so it gets more
space.

### The mental model

A plain LLM call is text → text. It cannot look anything up; if you ask about
your data it will invent something plausible. **Tool calling** changes the
contract:

```
1. You send: the user's question  +  a list of available tools
             (each tool = name, description, JSON schema of its arguments)

2. The model replies with EITHER
     (a) a final text answer, OR
     (b) a structured tool call:  {"name": "get_low_stock_items", "args": {}}

3. If (b): YOUR CODE executes the tool. The model never runs anything.
           You send the result back as a new message.

4. Loop until the model returns (a).
```

Two things follow, and both are load-bearing in this project:

- **The model only has the capabilities you hand it.** Its tool list *is* its
  permission set. This is the entire basis of the read-only demo role.
- **Tool descriptions are prompt.** The model chooses tools by reading their
  names and docstrings, so naming is an engineering concern, not cosmetics.
  See `get_top_delayed_suppliers`' docstring in `app/mcp_server.py`, which
  tells the model not to reorder the results.

### What the agent loop looks like here

`Runner.run(agent, prompt)` from the `openai-agents` SDK implements steps 1–4.
You don't write the loop; you configure it with a model, instructions, and
MCP servers (`app/agent.py`). Chapter 9 traces a full round trip.

### Where MCP fits

MCP (Model Context Protocol) is a standard way for a *tool server* to
advertise tools to a *client* over JSON-RPC. Instead of tools being Python
functions in the same process, they live behind a protocol boundary:

```
agent runtime  ──JSON-RPC over stdio──►  MCP server process
  (client)                                  (app/mcp_server.py)
   tools/list   ──────────────────────►
                ◄────────────────────── [16 tool definitions]
   tools/call   ──────────────────────►
                ◄────────────────────── result
```

Chapter 8 is the deep dive.

### Self-test

1. If the model "decides" to call `get_low_stock_items`, what actually
   executes it? *(Your process — the agent runtime, via the MCP client.)*
2. Could a cleverly worded prompt make the demo role generate a report?
   *(No. The demo agent's MCP connection never lists the report tools, and
   the HTTP endpoint independently returns 403.)*
3. Why is `cache_tools_list=True` safe here? *(The tool set is static for the
   process lifetime; it changes only on deploy.)*

### Fastest way to close gaps

- Anthropic docs: "Tool use" overview — 1h
- Model Context Protocol spec, "Architecture" + "Tools" sections — 1h

---

## 6. React, Next.js, and TypeScript (chapter 12 only)

Only needed for the frontend chapter. The project uses a deliberately small
surface:

| Concept | Where |
|---|---|
| Components & props | `components/dashboard/*` |
| `useState` | login form, agent prompt |
| `useEffect` + cleanup | blob URL revocation in `generate-report-button.tsx` |
| Client vs server components | `"use client"` at the top of interactive files |
| Static export | `output: "export"` in `next.config.ts` — **the key constraint** |
| TanStack Query | `useQueries`, `useQuery`, `useMutation` in `hooks/` |
| TS interfaces | `lib/types.ts` mirrors the Pydantic models |

### The one constraint that shapes everything

```ts
// frontend/next.config.ts
output: "export"
```

This builds a folder of static HTML/CSS/JS. There is **no Node server at
runtime**. Consequences that appear repeatedly in this guide:

- No API routes, no server-side rendering, no server-side secret storage.
- Every `NEXT_PUBLIC_*` variable is inlined into the public bundle.
- Therefore the browser cannot hold a credential → hence cookie auth.
- An authenticated PDF can't be loaded with `<iframe src>`; it must be
  fetched with credentials and rendered from a blob URL.

**Self-test:** why can't we just put the API key in an environment variable
the browser reads at runtime? *(There is no runtime server; `NEXT_PUBLIC_*`
values are baked in at build time and visible in DevTools.)*

---

## 7. Tooling you'll use while studying

```bash
# Backend
python -m pytest -v                    # run the suite
python -m pytest tests/test_auth.py -v # one file
python -m uvicorn app.main:app --port 8000 --reload

# Inspect the API interactively
open http://127.0.0.1:8000/docs        # FastAPI's generated OpenAPI UI

# Database
psql "$DATABASE_URL"
\dt                                     # list tables
\d purchase_orders                      # describe a table

# Call a service function directly — fastest way to learn the data layer
python -c "from app.services.procurement_metrics_service import fetch_low_stock_items as f; print(f())"

# Run the agent from the CLI (no HTTP, no auth)
python -m app.run_agent "show me low stock items"

# Frontend
cd frontend && npm run dev
npx tsc --noEmit                        # typecheck only
```

`/docs` is the single best orientation tool — it lists every endpoint, its
schema, and lets you call it. Note that protected endpoints will return 401
there until you log in via `POST /auth/login` in the same browser session.

---

## 8. Exercises

1. **Audit yourself.** Work through every self-test above. Write down which
   sections you skipped and which you need to study. Be honest — a gap in
   async or in tool calling will cost you later.

2. **Prove the threadpool claim.** Add a `time.sleep(5)` inside
   `fetch_low_stock_items`, start the server, then in two terminals call
   `/api/metrics/low-stock-items` and `/` simultaneously. Does `/` respond
   immediately? Now change the metrics route to `async def` and repeat.
   **Revert both changes afterwards.**

3. **See the tool list.** Run
   `python -c "import app.mcp_server as m; print([t for t in dir(m) if t.startswith(('get_','generate_','draft_'))])"`
   and count the tools. Compare with `READ_ONLY_BLOCKED_MCP_TOOLS` in
   `app/security.py`.

4. **Read one query end to end.** Take `fetch_top_delayed_suppliers`, run its
   SQL directly in `psql`, and reconcile the output with
   `tests/test_procurement_metrics_service.py`'s expected values.

---

## 9. Interview questions

**Q: When would you use `async def` versus `def` in FastAPI?**

A: `async def` when the handler awaits genuinely async I/O — an HTTP client,
an async DB driver, an async SDK. Plain `def` when the work is blocking, which
FastAPI then runs in a threadpool so the event loop stays free. The failure
mode to avoid is blocking I/O inside `async def`, which stalls every
concurrent request. In this project the metrics routes are `def` because
psycopg2 is blocking, while `/run-agent` is `async def` because the agent
runner awaits network calls.

**Q: What's the difference between authentication and authorization, in this codebase?**

A: Authentication answers "who are you" and happens in
`require_authenticated` — it resolves a cookie or service key into a
`Principal` with a role, or raises 401. Authorization answers "may you do
this" and happens in `require_operator`, which checks the role and raises 403.
Separating them is why a demo user gets 403 (recognised but not permitted)
rather than 401.

**Q: Why can't a static frontend hold an API key?**

A: There's no runtime server, so anything the frontend needs is compiled into
the JavaScript bundle at build time. `NEXT_PUBLIC_*` values are literally
visible in DevTools or by reading the bundle. Any "secret" there is public, so
it provides the appearance of authentication without the substance. The fix is
to never give the browser a credential it must store — an HttpOnly cookie is
held by the browser and unreadable by script.

---

## 10. Checklist

- [ ] I can explain why blocking I/O in `async def` is a bug
- [ ] I can write a `GROUP BY` with conditional aggregation and read the ones here
- [ ] I know why `int(row[3] or 1)` appears in the on-time-rate calculation
- [ ] I can distinguish 401 / 403 / 429 and say which function raises each
- [ ] I can explain LLM tool calling, including who executes the tool
- [ ] I can state why `output: "export"` forces cookie-based auth
- [ ] I have `/docs`, `psql`, and `pytest` working locally

**Next:** [Chapter 2 — The Database Layer](02-database-layer.md)
