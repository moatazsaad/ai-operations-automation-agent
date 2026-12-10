# Chapter 8 — MCP Deep Dive

**Study time:** ~4 hours
**Prerequisites:** Chapters 3, 5, 7

---

## 1. Purpose

MCP (Model Context Protocol) is how the agent's capabilities become an
**explicit, inspectable, filterable list** instead of whatever functions
happen to be importable.

The problem it solves in this project is specific: *how do you give one agent
sixteen tools and another agent thirteen of them, such that no prompt can bridge
the gap?* The answer is that capability lives in a protocol-level tool list
negotiated at connection time, not in an `if` statement inside the handler.

```
Without MCP                        With MCP
───────────                        ────────
tools = [t for t in ALL            two connections, each advertising
         if allowed(role)]         a different tool list; the model
                                   is shown only one of them
  ↑ enforcement in app code          ↑ enforcement in the protocol layer
```

---

## 2. Prerequisite knowledge

- LLM tool calling and who executes tools (chapter 1 §5)
- Subprocesses and stdin/stdout pipes
- JSON-RPC at a glance: `{"method": ..., "params": ...}` → `{"result": ...}`
- The lifespan handler (chapter 5)

---

## 3. Concepts, beginner → advanced

### Beginner — what MCP actually is

An open protocol with two roles:

- **MCP server** — advertises capabilities (tools, resources, prompts) and
  executes them. Here: `app/mcp_server.py`.
- **MCP client** — connects, discovers what's available, and invokes it.
  Here: the `openai-agents` SDK's `MCPServerStdio`, inside the FastAPI process.

> Naming confusion worth clearing up immediately: `MCPServerStdio` is a
> **client object**. It is named for the *server it connects to*. The actual
> server is the subprocess it spawns.

Messages are JSON-RPC 2.0. This project uses only the **tools** capability
(not resources or prompts) over the **stdio** transport.

### Beginner — the two calls that matter

```
Client                                      Server (subprocess)
  │                                             │
  │──── initialize ───────────────────────────►│   handshake, capabilities
  │◄─────────────────────────── result ────────│
  │                                             │
  │──── tools/list ───────────────────────────►│   "what can you do?"
  │◄──── [16 tool definitions] ────────────────│   name + description + schema
  │                                             │
  │──── tools/call {name, arguments} ─────────►│   "do this"
  │◄──── result (content) ─────────────────────│
```

`tools/list` is the security-relevant one: **its response is the agent's
permission set.** Whatever isn't in that list cannot be called.

### Intermediate — the stdio transport

The client spawns a subprocess and speaks JSON-RPC over its stdin/stdout:

```python
params = mcp_server_params()
# == MCPServerStdioParams(command=sys.executable, args=["-m", "app.mcp_server"],
#                         env={...allowlist..., "DATABASE_URL": ...})
```

```
FastAPI process                      python -m app.mcp_server
┌──────────────────┐   stdin  ──►   ┌──────────────────────┐
│  MCPServerStdio  │                │  FastMCP("operations │
│    (client)      │   ◄── stdout   │         -mcp")       │
└──────────────────┘                └──────────────────────┘
```

Consequences of stdio you should be able to state:

- **The server must not print to stdout.** stdout *is* the protocol channel. A
  stray `print()` in a tool corrupts the stream. Logging must go to stderr.
  (This project's service layer has no prints — but `app/database/check_connection.py`
  does, which is one more reason it's not imported anywhere.)
- **Lifecycle is tied to the parent.** Kill FastAPI, the subprocess dies.
- **No network exposure.** Nothing listens on a port; nothing to firewall.
  Contrast with the HTTP/SSE transports MCP also supports.
- **One client per server process.** Which is exactly why two tool scopes
  require two subprocesses.
- **The subprocess does not inherit the parent's environment.** The `mcp`
  client passes only a safe allowlist (`HOME`, `PATH`, `USER`, …) unless
  `MCPServerStdioParams` names an `env`. So `app/agent.py` builds the launch
  parameters once, for `main.py` and `run_agent.py` alike:

  ```python
  def mcp_server_params() -> MCPServerStdioParams:
      env = get_default_environment()
      if os.getenv("DATABASE_URL"):
          env["DATABASE_URL"] = os.environ["DATABASE_URL"]
      return MCPServerStdioParams(command=sys.executable, args=["-m", "app.mcp_server"], env=env)
  ```

  *(Docstring omitted.)* Before this, the tool server got `DATABASE_URL`
  only because `app/database/db.py` calls `load_dotenv()` — so a
  `DATABASE_URL` set any other way (systemd `Environment=`, a test override)
  pointed the API and the agent's tools at **different databases**. The
  live validation proved it: with the API on `ai_ops_test`, the subprocess
  answered from the dev database. `tests/test_mcp_tools.py` now starts the
  real subprocess and fails without the fix (appendix B 3.14, fixed). Only
  `DATABASE_URL` is added; Slack and auth secrets stay out of the tool
  process.

### Advanced — why `cache_tools_list=True`

```python
full_server = MCPServerStdio(params=params, cache_tools_list=True, name="operations-mcp")
```

Without caching, every agent run issues a `tools/list` round trip before the
model can be prompted. The tool set here is **static for the process
lifetime** — it changes only when you deploy new code — so caching is free
latency.

The trade-off to name: a server that adds tools at runtime would go unnoticed
until restart. Not applicable here.

### Advanced — tool filtering as the authorization primitive

This is the heart of the chapter.

```python
read_only_server = MCPServerStdio(
    params=params,
    cache_tools_list=True,
    name="operations-mcp-readonly",
    tool_filter=create_static_tool_filter(
        blocked_tool_names=READ_ONLY_BLOCKED_MCP_TOOLS,
    ),
)
```

with, from `app/security.py`:

```python
READ_ONLY_BLOCKED_MCP_TOOLS = [
    "generate_operations_report",
    "generate_sales_report",
    "draft_sales_report_email",
]
```

Both connections run the **identical server module** with the **identical
params**. The only difference is a client-side filter applied to the
`tools/list` result. So:

```
                       app/mcp_server.py (16 tools)
                        ╱                      ╲
          full_server                      read_only_server
        16 tools listed                   13 tools listed
               │                                  │
         operator agent                      demo agent
```

An operator's model sees sixteen tool definitions. A demo user's model sees
thirteen. The three write tools are not "forbidden" to the demo model — they are
**invisible**. There is no refusal to argue with, no instruction to jailbreak,
nothing to social-engineer. The capability simply isn't in the conversation.

**Be precise about where the filter runs.** `create_static_tool_filter` is
applied by the *client*, not enforced by the server. So:

- A prompt cannot bypass it — the model never learns the tools exist.
- A **bug in application code** could. If someone wrote
  `get_agent(read_only=False)` for a demo principal, the full connection would
  be used. The filter protects against the model; `require_operator` on the
  HTTP endpoints protects against the code path.

That is exactly why the demo restriction is enforced **twice** —
`require_operator` at the HTTP layer and the tool filter at the MCP layer.
Defence in depth across two layers with different failure modes, and the right
answer to "is the filter alone enough?" is *no, which is why it isn't alone*.

A genuinely server-enforced version would run a second MCP server process
started with a read-only flag, so the tools were never *registered*. More
robust, more moving parts. Worth naming as the stricter alternative.

---

## 4. `app/mcp_server.py` walkthrough

### Server creation

```python
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("operations-mcp")
```

`FastMCP` is the ergonomic layer in the `mcp` package — comparable to what
FastAPI is for ASGI. It handles the JSON-RPC framing, the handshake, and
schema generation from type hints.

### Tool registration

```python
@mcp.tool()
def get_total_revenue(days: int | None = None) -> float:
    return fetch_total_revenue(days)
```

The decorator does three things:

1. Registers the function in the server's tool registry
2. **Derives a JSON Schema from the type hints** — `days: int | None = None`
   becomes an optional integer parameter
3. Exposes the docstring as the tool's `description`

That second point is why type hints are not cosmetic here: they *are* the
tool's parameter contract, and the model uses them to construct arguments.

### The complete tool surface — 16 tools

| Tool | Parameters | Service function | Write? |
|---|---|---|---|
| `get_total_revenue` | `days?` | `fetch_total_revenue` | no |
| `get_top_customers` | `limit=3, days?` | `fetch_top_customers` | no |
| `get_top_products` | `limit=3, days?` | `fetch_top_products` | no |
| `get_total_orders` | `days?` | `fetch_total_orders` | no |
| `get_average_order_value` | `days?` | `fetch_average_order_value` | no |
| `get_low_stock_items` | — | `fetch_low_stock_items` | no |
| `get_reorder_recommendations` | — | `fetch_reorder_recommendations` | no |
| `get_delayed_purchase_orders` | — | `fetch_delayed_purchase_orders` | no |
| `get_top_delayed_suppliers` | — | `fetch_top_delayed_suppliers` | no |
| `get_supplier_performance` | — | `fetch_supplier_performance` | no |
| `get_procurement_spend_by_supplier` | — | `fetch_procurement_spend_by_supplier` | no |
| `generate_operations_report` | — | `build_operations_report` | **yes** |
| `generate_sales_report` | — | `build_sales_report` | **yes** |
| `draft_sales_report_email` | `report_path` | `build_email_draft` | **yes** |
| `get_risk_register` *(Phase 2)* | — | `risk_service.build_risk_register` | no |
| `get_item_supply_chain` *(Phase 2)* | `item_name` | `risk_service.fetch_item_supply_chain` | no |

Sixteen rows — note `draft_sales_report_email` takes a `report_path`, which
makes it the only tool whose argument comes from a *previous tool's output*.
That's what enables a two-step chain (chapter 9).

Every tool is a one-line delegation:

```python
@mcp.tool()
def get_low_stock_items() -> list:
    return fetch_low_stock_items()
```

**That thinness is the point.** `mcp_server.py` declares *what the agent can
do*; `services/` decides *what that means*. The whole file is readable in two
minutes, which makes the agent's capability surface genuinely auditable — you
can review it in a security review without reading any SQL.

### Docstrings: present on four tools

```python
@mcp.tool()
def get_top_delayed_suppliers() -> list:
    """
    Returns suppliers ranked by delay severity.
    The result is already sorted by delayed PO count, average days delayed, and max days delayed.
    Do not reorder the result.
    """
    return fetch_top_delayed_suppliers()
```

This is the model worth copying — it states what the tool returns *and* an
instruction about how to use the result. The ordering rule appears here **and**
in the agent prompt (chapter 7 §4), so the model encounters it twice.

Twelve of the sixteen tools have no docstring at all, so their `description` is
empty and the model must route purely on the function name plus the agent's
hand-written routing table. Chapter 7 exercise 3 fixes this; it's the highest-
value improvement in the agent layer.

### Note: no `limit` exposed on `get_top_delayed_suppliers`

```python
def get_top_delayed_suppliers() -> list:
    return fetch_top_delayed_suppliers()        # service default limit=5
```

The service accepts `limit`; the tool doesn't expose it. So the model always
gets five. Deliberate narrowing — one fewer parameter to get wrong — but it
means "show me the top 10 worst suppliers" cannot be honoured. The REST
endpoint *does* expose `limit`, unbounded (chapter 6). Three different limit
behaviours across three surfaces is worth noticing.

### Entry point

```python
if __name__ == "__main__":
    mcp.run()
```

`mcp.run()` enters the stdio loop: read JSON-RPC from stdin, dispatch, write
to stdout. This is what `python -m app.mcp_server` executes.

> The file ends with commented-out `curl` snippets left over from
> development — harmless clutter, noted in appendix B.

---

## 5. How MCP connects to everything else

```mermaid
graph TB
    subgraph FastAPI["FastAPI process"]
        LS[lifespan handler]
        C1[MCPServerStdio<br/>full — 16 tools]
        C2[MCPServerStdio<br/>read-only — 13 tools]
        AG[get_agent per request]
    end

    subgraph Sub1["subprocess 1"]
        S1[app.mcp_server<br/>FastMCP]
    end
    subgraph Sub2["subprocess 2"]
        S2[app.mcp_server<br/>FastMCP]
    end

    SVC[services/*.py]
    DB[(PostgreSQL)]

    LS -->|spawn + handshake| C1
    LS -->|spawn + handshake| C2
    C1 <-->|JSON-RPC / stdio| S1
    C2 <-->|JSON-RPC / stdio| S2
    S1 --> SVC
    S2 --> SVC
    SVC --> DB
    AG -.selects by role.-> C1
    AG -.selects by role.-> C2
```

Two subprocesses, each importing the full service layer, each opening its own
database connections when a tool runs. So the process tree in production is:

```
systemd
└── uvicorn (app.main:app)
    ├── python -m app.mcp_server      (full)
    └── python -m app.mcp_server      (read-only)
```

Check it live with `pstree -p $(pgrep -f "uvicorn app.main")`.

**Memory cost:** each subprocess imports psycopg2, reportlab, and the service
modules — tens of MB each. On a small EC2 instance that's a real, if modest,
consideration, and a point against the two-connection design.

---

## 6. Engineering decisions & trade-offs

### MCP versus in-process `@function_tool`

The decision that most needs defending, since the SDK offers a simpler path.

| | `@function_tool` | MCP (chosen) |
|---|---|---|
| Setup | decorate a function | subprocess + protocol |
| Latency per call | function call | JSON serialise + pipe + deserialise |
| Memory | none extra | one process per connection |
| Debugging | a normal stack trace | across a process boundary |
| Capability scoping | filter in app code | **different tool list per connection** |
| Fault isolation | a crashing tool is in-process | isolated in a subprocess |
| Reuse by other clients | no | **yes — desktop clients, IDEs, other runtimes** |

**The honest verdict:** for a single application, in-process tools would be
simpler and faster, and a reviewer is right to raise it. MCP earns its place
on the scoping row — the demo role's restriction becomes structural rather
than conditional, and "the model was never shown the tool" is a much stronger
statement than "my code checked a role before calling it." The reuse row is
real but currently unexercised: nothing else connects to this server today.

### Two connections versus one dynamic filter

`tool_filter` can be a callable receiving a `ToolFilterContext`, evaluated per
run — one connection, dynamic scope. Rejected because:

- It interacts awkwardly with `cache_tools_list=True`.
- A static filter fixed at startup is trivially testable and cannot vary with
  request state.
- The scope becomes immutable for the process lifetime — easier to reason
  about in a security review.

Cost: a second subprocess and its memory, plus a new write tool must be added
to `READ_ONLY_BLOCKED_MCP_TOOLS`. The drift test in
`tests/test_security_primitives.py` covers that second risk.

### Blocklist versus allowlist

```python
blocked_tool_names=READ_ONLY_BLOCKED_MCP_TOOLS
```

This is a **blocklist** — a new tool is available to demo users by default.
`allowed_tool_names` would be fail-safe: a new tool is denied until
explicitly permitted.

For a capability filter, an allowlist is the safer default, and this is a
legitimate criticism of the current design. What mitigates it:

- The drift test fails if the block list and the known write tools diverge.
- All sixteen current tools are classified, and reads genuinely outnumber
  writes 11:3, so the blocklist is shorter and clearer today.

If you were hardening this, switching to `allowed_tool_names` with the ten
read tools enumerated would be the move — and the test would then assert that
no write tool appears in the allowlist. Worth saying in an interview; it
signals you know blocklists fail open.

### stdio versus HTTP/SSE transport

stdio chosen: no port, no network surface, lifecycle tied to the parent,
trivially simple. HTTP/SSE would let the MCP server live on another host and
serve multiple clients — relevant only if the tools were shared
infrastructure. They aren't. Right call.

---

## 7. Security

**The strongest property.** The agent's capability set is a list you can read
in one file in two minutes. In a security review you can enumerate exactly
what the AI can do — sixteen functions, each a one-line delegation. Very few
LLM systems can make that claim.

**Tool-list filtering as authorization.** Covered in §3; the key honest point
is that the filter is client-side and defends against the *model*, while
`require_operator` defends against *application-code paths*. Both exist on
purpose.

**Blocklist fails open.** §6. Add a write tool, forget the list, and demo
users get it. The drift test is the compensating control.

**Tool arguments are model-generated.** The model supplies `limit`, `days`,
and `report_path`. Three observations:

- `limit`/`days` on the sales tools are validated by
  `metrics_service.validate_*` — the clearest case of a service defending
  itself against its own agent (chapter 3).
- `report_path` on `draft_sales_report_email` is **not** validated. It's
  passed into an f-string template and written to a fixed file. The model
  normally supplies a path a previous tool returned, but nothing enforces
  that — a nonsense or attacker-influenced path would be embedded verbatim in
  the draft text. It isn't opened or read, so there's no file-read primitive
  here; the impact is misleading content. Still, it's the one unvalidated
  model-controlled argument in the system. Appendix B.
- No tool accepts free-form SQL, a file path to read, or a shell command.
  There is no code-execution primitive anywhere in the tool surface.

**Subprocess isolation is partial.** The subprocesses run as the same user
with the same `DATABASE_URL` and the same filesystem access. A crash is
isolated; a compromise is not. True isolation would need a separate user,
container, or read-only DB role.

**No stdout pollution.** Required by the transport (§3). Worth remembering
when adding a tool — debug with logging to stderr, never `print()`.

---

## 8. Testing

### What exists

`tests/test_security_primitives.py::test_every_write_mcp_tool_is_blocked_for_the_demo_role`:

```python
import app.mcp_server as mcp_server

write_tool_names = {
    "generate_operations_report",
    "generate_sales_report",
    "draft_sales_report_email",
}

for name in write_tool_names:
    assert hasattr(mcp_server, name), f"{name} is missing from the MCP server"

assert write_tool_names == set(READ_ONLY_BLOCKED_MCP_TOOLS)
```

Two assertions doing distinct work:

1. Those names really exist in the MCP server — so the block list can't
   reference a renamed or deleted tool and silently become a no-op.
2. The block list and the known write tools are **exactly** equal — so adding
   a write tool without updating the list fails the build.

This is a good, cheap test: it catches configuration drift without a live LLM.

`tests/test_mcp_tools.py` (Phase 2) adds an **inventory** drift test using
FastMCP's own `list_tools()` — what `tools/list` advertises:

```python
assert set(tools) == READ_TOOLS | set(READ_ONLY_BLOCKED_MCP_TOOLS)
assert READ_TOOLS.isdisjoint(READ_ONLY_BLOCKED_MCP_TOOLS)
assert len(tools) == 16
```

So a new tool must be explicitly classified as read (`READ_TOOLS` in that
file) or write (`READ_ONLY_BLOCKED_MCP_TOOLS`) before the suite passes — which
is the practical answer to the blocklist's fail-open weakness until it
becomes an allowlist. The same file checks that both risk tools carry a
description, and exercises `get_item_supply_chain` on an item with an
alternative supplier, a healthy item, a stockout with no history, and
unknown or hostile input.

### What's missing

- No test that the read-only connection's `tools/list` actually omits three
  tools. The tests verify the *configuration* and the server's inventory,
  not the filtered *client* result.
- No test of a `tools/call` round trip.
- No test that the two subprocesses start (the suite skips the lifespan).

Exercise 4 writes the first of these, and it's genuinely valuable — it's the
difference between "the list is right" and "the filter works."

---

## 9. Performance

| Cost | Magnitude |
|---|---|
| Subprocess startup | once at boot, per connection |
| `tools/list` | once per connection (cached) |
| `tools/call` round trip | JSON serialise + pipe + deserialise, sub-ms locally |
| Tool execution | dominated by the SQL query |
| Memory | one Python process per connection |

Relative to an LLM round trip (hundreds of ms to seconds), MCP overhead is
noise. The real costs are the model call and the database query. Two
subprocesses' memory is the one cost worth weighing on a small instance.

---

## 10. Exercises

1. **Talk to the MCP server by hand.** This is the single most clarifying
   exercise in the chapter — it makes the protocol concrete:
   ```bash
   python -m app.mcp_server
   ```
   Then paste these lines one at a time into stdin:
   ```json
   {"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2024-11-05","capabilities":{},"clientInfo":{"name":"manual","version":"1"}}}
   {"jsonrpc":"2.0","method":"notifications/initialized"}
   {"jsonrpc":"2.0","id":2,"method":"tools/list"}
   {"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"get_low_stock_items","arguments":{}}}
   ```
   Read the `tools/list` response carefully: that JSON *is* the agent's
   permission set. Count the tools. Find which ones have a `description`.

2. **See the process tree.** Start the server, then:
   ```bash
   pstree -p $(pgrep -f "uvicorn app.main" | head -1)
   ```
   Confirm two `app.mcp_server` children. Kill one and observe what happens to
   the next agent request.

3. **Prove stdout is sacred.** Add `print("hello")` at the top of
   `get_low_stock_items` in `app/mcp_server.py`, restart, and run
   `python -m app.run_agent "show low stock"`. Observe the failure, then
   replace it with `logging.warning("hello")` and confirm it works. **Revert.**
   Write down why.

4. **Test the filter properly.** Write a test that constructs an
   `MCPServerStdio` with the read-only filter, enters it with
   `async with`, calls `list_tools()`, and asserts the three write tools are
   absent while `get_low_stock_items` is present. Use
   `@pytest.mark.asyncio` (you'll need `pytest-asyncio`) or `asyncio.run`.
   This closes the gap in §8.

5. **Switch to an allowlist.** Replace `blocked_tool_names` with
   `allowed_tool_names` listing the thirteen read tools, and update the drift test
   to assert no write tool is in the allowlist. Verify the demo agent still
   works. Argue which version you'd ship.

6. **Add a tool, scoped correctly.** Expose
   `fetch_inventory_value_by_category` (chapter 3 exercise 1) as an MCP tool
   with a proper docstring. Verify it appears in **both** connections'
   `tools/list`, then reason about whether it should.

7. **Measure the overhead.** Time 50 direct calls to
   `fetch_low_stock_items()` versus 50 `tools/call` round trips through a
   connected `MCPServerStdio`. Quantify the per-call protocol cost and compare
   it to one LLM round trip.

---

## 11. Interview questions

**Q: What is MCP and why did you use it?**

A: It's an open protocol where a server advertises tools and a client
discovers and invokes them over JSON-RPC — here over stdio to a subprocess.
I used it so the agent's capabilities are an explicit list rather than
whatever happens to be importable. The payoff is role scoping: the demo role's
agent connects through a second MCP connection created with a static tool
filter, so the three write tools never appear in the tool list the model is
shown. It can't call a tool it was never offered. If I'd filtered in
application code, enforcement would sit in the same layer as the thing being
enforced. The secondary benefit is that `mcp_server.py` is a two-minute read,
so the AI's entire capability surface is auditable in a security review.

**Q: What does MCP cost you?**

A: Two subprocesses, each importing psycopg2 and reportlab, so tens of MB
each on a small instance. JSON serialisation on every tool call, though that's
noise next to an LLM round trip. And debugging crosses a process boundary,
which is genuinely more annoying. For a single app, in-process
`@function_tool` decorators would be simpler and I'd concede that — the
scoping property is what justifies the machinery.

**Q: Is the tool filter a real security boundary?**

A: Partially, and I'd be precise about the limits. It's applied client-side to
the `tools/list` result, so it defends completely against the *model* — no
prompt can reach a tool the model was never shown. It does **not** defend
against a bug in my own code: if someone passed `read_only=False` for a demo
principal, the full connection would be used. That's exactly why the
restriction is enforced twice — `require_operator` on the HTTP endpoints and
the tool filter at the MCP layer. Two layers with different failure modes. A
genuinely server-enforced version would start a second MCP process with a
read-only flag so the tools were never registered at all.

**Q: You used a blocklist. Why is that a criticism?**

A: Because blocklists fail open. A new tool is available to demo users by
default unless someone remembers to add it to
`READ_ONLY_BLOCKED_MCP_TOOLS`. An allowlist fails safe — a new tool is denied
until explicitly permitted. I have a drift test that asserts the block list
exactly equals the set of known write tools, so forgetting breaks the build,
but the test is a compensating control rather than a fix. If I were hardening
this I'd switch to `allowed_tool_names` with the thirteen read tools enumerated.

**Q: Why stdio rather than HTTP?**

A: Nothing listens on a port, so there's no network surface to firewall or
authenticate, and the subprocess lifecycle is tied to the parent — kill the
API and the tool servers die with it. HTTP or SSE would make sense if the MCP
server were shared infrastructure serving multiple clients across hosts. These
tools serve exactly one application, so the extra surface would buy nothing.

**Q: Why `cache_tools_list=True`, and when would it be wrong?**

A: The tool set is fixed for the process lifetime — it only changes when I
deploy — so re-listing before every agent run is a wasted round trip. It would
be wrong for a server that registers tools dynamically at runtime, because the
client would keep serving a stale list until restart. Not the case here.

---

## 12. Checklist

- [ ] I can explain the client/server split and why `MCPServerStdio` is a client
- [ ] I can name the three protocol calls and say which one is the permission set
- [ ] I can explain why the server must never write to stdout
- [ ] I can explain how two connections to the same module yield two tool scopes
- [ ] I can state precisely what the tool filter defends against and what it doesn't
- [ ] I can explain why the demo restriction is enforced at two layers
- [ ] I can explain why a blocklist is weaker than an allowlist here
- [ ] I can defend MCP over `@function_tool` and name its real costs
- [ ] I have driven the MCP server by hand over stdin (exercise 1)
- [ ] I know the drift test exists and what two things it asserts

**Next:** [Chapter 9 — Tool Execution & Reasoning Loop](09-tool-execution.md)
