# Chapter 5 — FastAPI Application Structure

**Study time:** ~3 hours
**Prerequisites:** Chapters 1–4; HTTP basics; Python decorators

---

## 1. Purpose

`app/main.py` is the composition root. It is the only file that knows about
*all* the other pieces, and its job is to wire them together in the right
order:

- Create the FastAPI app and manage **process-lifetime resources** (two MCP
  subprocesses) via a lifespan handler
- Install **middleware** (CORS) and **exception handlers** (rate limiting)
- Mount **routers**, each with its authorization dependency attached
- Host the endpoints that don't belong to a router: the health check, the
  agent runner, report generation, and the Slack webhook

Everything else in `app/` is a leaf that `main.py` composes. If you understand
this file, you can navigate the backend.

---

## 2. Prerequisite concepts

- Decorators as registration (`@app.post("/x")` adds a route to a table)
- Dependency injection — FastAPI resolving function parameters for you
- ASGI, briefly: an async server interface; middleware wraps the app
- Context managers, including `AsyncExitStack`
- Pydantic models as request/response schemas

---

## 3. Concepts, beginner → advanced

### Beginner — routing and the decorator

```python
@app.get("/")
async def root():
    return {"message": "AI Operations Agent API is running with MCP"}
```

The decorator registers `(method, path) → function` in a routing table and
returns the function unchanged. FastAPI serialises the returned dict to JSON
and infers a `200` status.

### Intermediate — dependency injection as the authorization mechanism

This is the single most important FastAPI concept in this codebase.

```python
# app/main.py
@app.post("/generate-operations-report", dependencies=[Depends(require_operator)])
@limiter.limit(REPORT_LIMIT)
async def generate_operations_report(request: Request):
    paths = build_operations_report()
    return {...}
```

`dependencies=[...]` declares a dependency whose **return value is discarded**
— it runs purely for its side effect: raise `403` or do nothing. That's the
idiomatic way to express "this endpoint requires a permission."

Where the value *is* needed, it's a parameter instead:

```python
@app.post("/run-agent")
@limiter.limit(AGENT_LIMIT)
async def run_agent(
    request: Request,
    agent_request: AgentRequest,
    principal: Principal = Depends(require_authenticated),
):
    agent = get_agent(read_only=not principal.is_operator)
```

`/run-agent` needs to know *who* is calling in order to pick the tool scope,
so `require_authenticated` is injected as a value.

Dependencies compose into a chain, which is how two tiers are built from one
resolver:

```
optional_principal        reads cookie or X-API-Key → Principal | None
        ▲
require_authenticated     Depends(optional_principal); 401 if None
        ▲
require_operator          Depends(require_authenticated); 403 if role != operator
```

Declared once in `app/security.py`, reused everywhere. FastAPI caches a
dependency's result per request, so `optional_principal` resolves once even
though two layers depend on it.

### Intermediate — router mounting with a blanket dependency

```python
app.include_router(auth_router)                                            # public
app.include_router(metrics_router, dependencies=[Depends(require_authenticated)])
app.include_router(reports_router, dependencies=[Depends(require_authenticated)])
```

The dependency applies to **every route in the router**. The six original
metrics endpoints were protected by one line, and the two added later (the
risk register and the data-quality list) inherited it automatically. That is a meaningful security property: protection is
**opt-out by default** rather than something each new endpoint must remember
to declare.

`auth_router` is mounted with no dependency because login must be reachable
unauthenticated — it protects itself with a rate limit instead.

### Advanced — the lifespan handler and two MCP subprocesses

```python
@asynccontextmanager
async def lifespan(app: FastAPI):
    params = mcp_server_params()        # app/agent.py: sys.executable + DATABASE_URL

    full_server = MCPServerStdio(
        params=params, cache_tools_list=True, name="operations-mcp",
    )

    read_only_server = MCPServerStdio(
        params=params, cache_tools_list=True, name="operations-mcp-readonly",
        tool_filter=create_static_tool_filter(
            blocked_tool_names=READ_ONLY_BLOCKED_MCP_TOOLS,
        ),
    )

    async with AsyncExitStack() as stack:
        await stack.enter_async_context(full_server)
        await stack.enter_async_context(read_only_server)
        app.state.mcp_server = full_server
        app.state.mcp_server_read_only = read_only_server
        yield
```

Five things to understand:

**1. Why a lifespan at all.** Each `MCPServerStdio` spawns a child process and
performs a protocol handshake. Doing that per request would add startup
latency to every agent call. The lifespan starts them once at boot and tears
them down on shutdown. Code before `yield` is startup; after `yield` is
shutdown.

**2. `sys.executable`, not `"python"`.** This was a genuine bug. A bare
`"python"` resolves against `PATH`, which in many environments doesn't exist
at all (only `python3`), and in others resolves to a *different* interpreter
than the one running the app — so the subprocess would lack the venv's
packages. `sys.executable` guarantees the child runs the same interpreter and
therefore the same virtualenv. Symptom when wrong:
`FileNotFoundError: [Errno 2] No such file or directory: 'python'` during
startup, and the app refuses to boot. Both that choice and passing
`DATABASE_URL` through to the child now live in `app/agent.py`'s
`mcp_server_params()`, shared with `run_agent.py` — chapter 8 §3 explains
why the second one matters.

**3. `AsyncExitStack` for two resources.** `async with a, b:` would also work,
but the stack generalises cleanly and guarantees that if the second
`enter_async_context` raises, the first is still unwound. The pattern is the
right reflex for "N resources whose count might change."

**4. `app.state` as the handoff.** Lifespan-created objects are stashed on
`app.state` so request handlers can retrieve them:

```python
def get_agent(read_only: bool = False, read_only_notice: str = READ_ONLY_NOTICE) -> object:
    server = app.state.mcp_server_read_only if read_only else app.state.mcp_server
    return create_operations_agent(server, read_only=read_only, read_only_notice=read_only_notice)
```

**5. Both connections run `app.mcp_server` unchanged.** The *same* server
module, the *same* `params`. The only difference is the client-side
`tool_filter`. Chapter 8 examines what that means for the trust boundary — and
why it's a real but imperfect control.

> **Testing consequence:** the suite constructs `TestClient(app)` *without* a
> `with` block, which **skips the lifespan**. So tests never spawn MCP
> subprocesses — fast and hermetic, but it means `app.state.mcp_server` is
> unset during tests and the agent path is untested. Both test files document
> this in their docstrings.

### Advanced — decorator order with slowapi

```python
@app.post("/generate-operations-report", dependencies=[Depends(require_operator)])
@limiter.limit(REPORT_LIMIT)
async def generate_operations_report(request: Request):
```

Order matters. `@app.post` must be **outermost** so FastAPI registers the
already-wrapped function. And `@limiter.limit` requires a parameter literally
named `request` of type `Request` — it reads the client IP from it. That's why
every rate-limited endpoint carries a `request: Request` parameter, even when
the handler body ignores it. The metrics router says so explicitly:

```python
# The unused "request" parameter on each route is required by slowapi: it
# reads the client IP off the request to key the rate limit.
```

This constraint had a visible consequence: `/run-agent`'s body model had to be
renamed to `agent_request` so `request` could be the `Request`. A single
Pydantic parameter is still treated as the whole JSON body regardless of its
name, so the wire contract `{"prompt": "..."}` is unchanged.

---

## 4. Walkthrough: `app/main.py` top to bottom

### Imports and logging

```python
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
load_dotenv()
```

An explicit format adds timestamp, level, and logger name — necessary for
`journalctl` to be useful. `load_dotenv()` populates `os.environ` from `.env`
so module-level config reads work in development; in production systemd
supplies the environment.

### Module-level mutable state

```python
processed_event_ids = set()
pending_reports = {}
pending_report_users = {}
pending_report_labels = {}
slack_client = WebClient(token=os.getenv("SLACK_BOT_TOKEN"))
```

Four in-memory structures backing the Slack flow (chapter 10). Being able to
name their limitations is table stakes for this codebase:

- Lost on restart → pending approvals evaporate
- Not shared across processes → breaks with >1 worker or instance
- `processed_event_ids` **grows without bound** — a slow memory leak, since
  nothing ever evicts entries

### CORS with credentials

```python
allowed_origins = [
    origin.strip()
    for origin in os.getenv("ALLOWED_ORIGINS", "").split(",")
    if origin.strip()
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)
```

`allow_credentials=True` is what lets the session cookie travel on
cross-origin requests — needed in development, where the frontend is
`localhost:3000` and the API is `localhost:8000`. The CORS spec **forbids
combining credentials with a wildcard origin**, which is why
`ALLOWED_ORIGINS` must enumerate origins. Empty by default → no cross-origin
browser access, which is correct in production where both are same-origin.

`allow_methods` is restricted to the two verbs actually used.

### Rate limiter wiring

```python
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, rate_limit_exceeded_handler)
```

slowapi finds the limiter via `app.state.limiter`. The custom handler (in
`app/security.py`) returns `429` with a `Retry-After` header — slowapi's
built-in handler omits that unless `headers_enabled=True`, which would in turn
require adding a `response` parameter to all ten rate-limited endpoints.
Writing one handler was the cheaper path to the one header that matters.

### Endpoints defined in `main.py`

| Endpoint | Auth | Rate limit | Notes |
|---|---|---|---|
| `GET /` | none | none | Health check |
| `POST /run-agent` | authenticated | 10/min, 300/day | Role-scoped tool set |
| `POST /generate-operations-report` | **operator** | 6/min, 100/day | Writes files |
| `POST /generate-report` | **operator** | none | Sales report; not used by the UI |
| `POST /slack/events` | **HMAC signature** | none | See chapter 10 |

Two deliberate asymmetries worth noticing:

- `/generate-report` has **no rate limit** while `/generate-operations-report`
  does. Both render PDFs. Inconsistent — flagged in appendix B.
- `/slack/events` has no rate limit **on purpose**: throttling Slack would
  make it retry, amplifying load. It's authenticated by signature instead.

### Why a health check at all

```python
@app.get("/")
async def root():
    return {"message": "AI Operations Agent API is running with MCP"}
```

Public and unauthenticated so an uptime monitor or load balancer can probe it
without credentials. It's shallow — it proves the process is accepting
connections, not that PostgreSQL or the MCP subprocesses are healthy. A
`/health` that checks `SELECT 1` and MCP liveness would be more useful;
appendix B.

---

## 5. The routers

### `routers/metrics.py` — the deterministic read surface

Three structural decisions in one small file.

**Pydantic response models** mirror each service dict exactly:

```python
class TopDelayedSupplier(BaseModel):
    supplier_name: str
    delayed_po_count: int
    average_days_delayed: float
    max_days_delayed: int
```

These do three jobs: validate the outgoing payload (a service-layer shape
change becomes a loud `500` rather than silently wrong JSON), document the API
in `/docs`, and serve as the contract that `frontend/src/lib/types.ts` mirrors
by hand.

**Plain `def`, not `async def`** — the comment in the file explains it, and
chapter 1 covers the reasoning. Blocking psycopg2 calls run in FastAPI's
threadpool rather than stalling the event loop.

**Thin to the point of transparency:**

```python
@router.get("/low-stock-items", response_model=list[LowStockItem])
@limiter.limit(METRICS_READ_LIMIT)
def get_low_stock_items(request: Request):
    return fetch_low_stock_items()
```

One line of body. No query logic in the router — exactly the boundary chapter
0 described.

### `routers/reports.py` — serving generated files

Covered in chapter 4. The notable part is `FileResponse` plus the two-layer
path-traversal defence, and that `REPORTS_DIR` is a module-level constant,
which is what lets tests redirect it with
`monkeypatch.setattr(reports_module, "REPORTS_DIR", tmp_path)`.

### `routers/auth.py` — login, logout, session

Covered in chapter 11. Structurally it's the only router that writes
`Response` headers directly (`set_cookie` / `delete_cookie`) and the only one
mounted without an auth dependency.

---

## 6. How the pieces communicate

```mermaid
sequenceDiagram
    participant C as Client
    participant MW as CORS middleware
    participant R as Router
    participant D as Dependencies
    participant L as Rate limiter
    participant H as Handler
    participant S as Service

    C->>MW: HTTP request
    MW->>R: match (method, path)
    R->>D: resolve optional_principal (cookie / X-API-Key)
    D-->>R: Principal or 401/403
    R->>L: check per-IP counter
    L-->>R: ok, or raise RateLimitExceeded → 429
    R->>H: call handler
    H->>S: service function
    S-->>H: list[dict]
    H-->>C: JSON validated by response_model
```

**Order of operations:** CORS → routing → dependencies (auth) → rate limit →
handler. Authentication runs *before* the rate-limit check, which means an
unauthenticated flood consumes auth work before being throttled. Minor, worth
knowing.

**Startup/shutdown order:**

```
uvicorn starts
  └─ lifespan: spawn 2 MCP subprocesses, handshake, store on app.state
       └─ serve requests ...
  └─ lifespan teardown: AsyncExitStack unwinds both connections
uvicorn exits
```

---

## 7. Engineering decisions & trade-offs

### Routers for reads, inline handlers for actions

Metrics, reports, and auth are routers; the agent, report generation, and the
Slack webhook are defined inline in `main.py`. Not a deep principle — the
inline ones are few and need module-level state (`app.state`, the Slack
client, the pending-report dicts). The Slack handler in particular is ~170
lines inside `main.py` and would be clearer as `routers/slack.py`; its state
would then need to move too. Flagged in appendix B.

### `app.state` instead of a DI container

MCP servers are stashed on `app.state` and read by a module-level helper that
closes over the global `app`:

```python
def get_agent(read_only: bool = False, read_only_notice: str = READ_ONLY_NOTICE) -> object:
    server = app.state.mcp_server_read_only if read_only else app.state.mcp_server
```

Simple and idiomatic FastAPI. The cost is that `get_agent` is not injectable
through `app.dependency_overrides`, so tests have to `monkeypatch` module
attributes instead — `tests/test_slack_events.py` replaces `app.state`'s two
servers and `create_operations_agent`. The `/run-agent` HTTP path is still
untested. A `Depends`-based provider would be more testable.

### Blanket router dependencies over per-route decoration

Chosen because it's opt-out rather than opt-in: a new metrics endpoint is
protected by default. The cost is that reading `routers/metrics.py` alone
doesn't reveal that its routes are authenticated — you must look at
`main.py`. Worth a comment at the top of the router; the protection property
is worth the indirection.

### One shared limiter, per-endpoint limits

A single `Limiter` with limits declared per route, rather than global
`default_limits`. This is what allows `/slack/events` to be deliberately
unlimited. Cost: every new rate-limited endpoint must remember the decorator
*and* the `request: Request` parameter — opt-in, unlike auth.

---

## 8. Security, testing, performance, deployment

**Security.** Auth is enforced by dependencies, not by convention — see
chapter 11. CORS is credential-aware and wildcard-free. The Slack webhook
bypasses session auth and authenticates by HMAC.

**Testing.** `TestClient(app)` without a context manager skips the lifespan,
so no MCP subprocesses spawn. Tests cover routing, auth tiers, rate limiting,
and the reports router. Untested: the lifespan itself, `get_agent`, and
`/run-agent`'s body. The live smoke test in chapter 14's runbook is what
covers startup.

**Performance.** Metrics routes use the threadpool (good). Report generation
and the Slack handler run on the event loop while doing blocking work (less
good — see chapter 4). `cache_tools_list=True` avoids a `tools/list` round
trip per agent call.

**Deployment.** uvicorn under systemd on `127.0.0.1:8000`, behind Nginx, and
it **must** run with `--proxy-headers --forwarded-allow-ips=127.0.0.1` or
every request appears to originate from Nginx and all visitors share one
rate-limit bucket. Chapter 14.

---

## 9. Exercises

1. **Break the decorator order.** Swap `@app.post` and `@limiter.limit` on
   `/generate-operations-report` and start the server. What happens, and why?
   **Revert.**

2. **Remove the `request` parameter** from one metrics route and call it.
   Read the error carefully — it's the clearest possible explanation of what
   slowapi needs.

3. **Prove the blanket dependency.** Add a trivial
   `@router.get("/ping")` to `routers/metrics.py` returning `{"ok": True}`.
   Without touching `main.py`, call it with and without a cookie. Why is it
   already protected? **Remove it afterwards.**

4. **Observe the lifespan.** Add `logging.info("MCP up")` after the two
   `enter_async_context` calls and `logging.info("MCP down")` after `yield`.
   Start and stop the server. Then run `pytest -k test_root_health` and
   confirm neither line appears — demonstrating that tests skip the lifespan.
   **Revert.**

5. **Find the two inconsistencies.** Compare `/generate-report` and
   `/generate-operations-report` line by line. Name both differences and
   decide which is a bug.

6. **Measure the threadpool claim.** With the server running, open two
   terminals. In one, loop `curl /api/metrics/supplier-performance`; in the
   other, time `curl /`. Then change the metrics route to `async def` and
   repeat. Quantify the difference. **Revert.**

---

## 10. Interview questions

**Q: What does the lifespan handler do here and why does it matter?**

A: It starts two MCP server subprocesses once at boot, performs the protocol
handshake, caches their tool lists, and stores them on `app.state`; on
shutdown an `AsyncExitStack` unwinds both. Without it, every agent request
would pay process-spawn and handshake cost. The subtlety is the command:
`sys.executable`, not `"python"` — a bare `"python"` resolves against `PATH`,
which may not exist or may point at a different interpreter without the
virtualenv's packages. That was an actual startup failure I hit and fixed.

**Q: Explain how authorization is enforced.**

A: Through FastAPI's dependency injection, in a three-level chain.
`optional_principal` resolves a session cookie or `X-API-Key` into a
`Principal` or `None`. `require_authenticated` depends on it and raises 401 if
`None`. `require_operator` depends on that and raises 403 if the role isn't
operator. Endpoints that only need the check declare
`dependencies=[Depends(require_operator)]` and discard the value; `/run-agent`
injects the `Principal` as a parameter because it needs the role to choose the
agent's tool scope. Routers get a blanket dependency at mount time, so
protection is opt-out by default rather than something each new endpoint must
remember.

**Q: Why is `request: Request` on routes that never use it?**

A: slowapi's `@limiter.limit` decorator requires a parameter named `request`
of type `Request` so it can read the client IP and key the rate-limit bucket.
FastAPI injects it; the handler body ignores it. It also forced renaming
`/run-agent`'s body parameter to `agent_request`, which doesn't change the
wire contract because a single Pydantic parameter is still the whole JSON body
regardless of its name.

**Q: Why isn't the Slack webhook rate limited?**

A: Because Slack treats a non-2xx response as a failure and retries, so
throttling it would amplify traffic rather than reduce it. It's authenticated
differently instead — HMAC signature over the raw body plus a five-minute
timestamp window — and it suppresses duplicate `event_id`s. The trade-off is
that an attacker who obtained the signing secret would face no rate limit, so
the secret is the whole defence there.

**Q: What would you refactor in `main.py` first?**

A: Extract the Slack handler into `routers/slack.py`. It's roughly 170 lines
of branching inside the composition root, and it owns four module-level
dictionaries of mutable state. Moving it would make `main.py` purely
compositional and the Slack flow independently testable — it currently has no
tests beyond the signature helper. While doing that I'd move the pending-report
state behind a small interface so it can later be backed by Redis instead of a
dict.

---

## 11. Checklist

- [ ] I can explain what the lifespan handler creates and why it's not per-request
- [ ] I can explain `sys.executable` vs `"python"` and the symptom of getting it wrong
- [ ] I can draw the three-level dependency chain for authorization
- [ ] I can explain `dependencies=[...]` vs injecting a `Principal` parameter
- [ ] I know why blanket router dependencies are a security property
- [ ] I can explain why `allow_credentials=True` forbids a wildcard origin
- [ ] I can explain why `request: Request` appears on routes that ignore it
- [ ] I can explain why `/slack/events` is deliberately unthrottled
- [ ] I know that tests skip the lifespan, and what that leaves untested

**Next:** [Chapter 6 — HTTP API Surface & Contracts](06-api-surface.md)
