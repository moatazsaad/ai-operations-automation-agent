# Chapter 9 — Tool Execution & the Reasoning Loop

**Study time:** ~4 hours
**Prerequisites:** Chapters 7 and 8

---

## 1. Purpose

Chapters 7 and 8 covered the agent and the protocol as *structures*. This
chapter follows a single request all the way down and back — through eight
layers, two processes, one network call to a model provider, and a SQL query —
so that when something goes wrong you know which layer to look at.

This is the chapter to reread before debugging an agent problem.

---

## 2. Prerequisite knowledge

- Chapter 7: agent construction, instructions, role scoping
- Chapter 8: the three MCP calls, stdio transport, tool filtering
- Chapter 3: what the service functions return

---

## 3. The full stack, named

```
 1. HTTP          POST /run-agent                       app/main.py
 2. Auth          require_authenticated → Principal     app/security.py
 3. Rate limit    10/min, 300/day per IP                app/security.py
 4. Agent build   get_agent(read_only=...)              app/main.py
 5. Runner loop   Runner.run(agent, prompt)             openai-agents SDK
 6. Model         HTTPS → provider                      LiteLLM
 7. MCP           tools/call over stdio                 MCPServerStdio ↔ subprocess
 8. Service       fetch_*()                             app/services/
 9. Database      SELECT …                               PostgreSQL
```

Layers 1–4 are this codebase. Layer 5 is library code. Layer 6 leaves the
machine. Layers 7–9 are this codebase again, in a different process.

---

## 4. Trace: a single-tool question

**Request:** `{"prompt": "Which suppliers have the worst delays?"}`
**Caller:** operator, authenticated by session cookie.

### Step 1 — HTTP and authorization

```python
@app.post("/run-agent")
@limiter.limit(AGENT_LIMIT)
async def run_agent(
    request: Request,
    agent_request: AgentRequest,
    principal: Principal = Depends(require_authenticated),
):
```

`require_authenticated` resolves the cookie into
`Principal(subject="operator", role="operator")`. The rate limiter increments
the per-IP counter. Pydantic has already validated that `prompt` is a string.

### Step 2 — agent construction

```python
agent = get_agent(read_only=not principal.is_operator)   # read_only=False
```

```python
def get_agent(read_only: bool = False, read_only_notice: str = READ_ONLY_NOTICE) -> object:
    server = app.state.mcp_server_read_only if read_only else app.state.mcp_server
    return create_operations_agent(server, read_only=read_only, read_only_notice=read_only_notice)
```

An operator, so `app.state.mcp_server` — the **full** 13-tool connection.
`create_operations_agent` binds the module-level model, the instruction block
(no `READ_ONLY_NOTICE` appended), and that server.

Cheap: no process spawn, no network. The subprocess has been running since
startup.

### Step 3 — the runner lists tools

```python
result = await Runner.run(agent, agent_request.prompt)
```

The SDK needs tool schemas before it can prompt the model. First call issues
`tools/list` over stdio; `cache_tools_list=True` means subsequent runs reuse
the cached result.

```json
{"jsonrpc":"2.0","id":2,"method":"tools/list"}
```

Response (abridged):

```json
{"result":{"tools":[
  {"name":"get_total_revenue",
   "inputSchema":{"type":"object","properties":{"days":{"type":["integer","null"]}}}},
  {"name":"get_top_delayed_suppliers",
   "description":"Returns suppliers ranked by delay severity.\nThe result is already sorted by delayed PO count, average days delayed, and max days delayed.\nDo not reorder the result.",
   "inputSchema":{"type":"object","properties":{}}},
  ... 11 more
]}}
```

Two things to notice. `get_top_delayed_suppliers` carries its docstring as
`description`; most tools carry none (chapter 8). And the schemas came from
type hints — `days: int | None` became `["integer","null"]`.

### Step 4 — the model call

The SDK sends the provider roughly:

```
system:  <the full instruction block from app/agent.py>
user:    Which suppliers have the worst delays?
tools:   [16 tool definitions]
```

The model matches "worst delays" against the routing line —

```
- For top delayed suppliers, worst suppliers, supplier delay ranking, delay
  severity, average days delayed, or max days delayed, use get_top_delayed_suppliers
```

— and replies with a tool call, not prose:

```json
{"tool_calls":[{"name":"get_top_delayed_suppliers","arguments":{}}]}
```

**The model executed nothing.** It emitted a structured request. This is the
single most misunderstood point about agents; if you remember one thing from
this chapter, make it this.

### Step 5 — tool invocation over MCP

The runner translates that into:

```json
{"jsonrpc":"2.0","id":3,"method":"tools/call",
 "params":{"name":"get_top_delayed_suppliers","arguments":{}}}
```

written to the subprocess's stdin. Inside the subprocess, FastMCP dispatches:

```python
@mcp.tool()
def get_top_delayed_suppliers() -> list:
    """..."""
    return fetch_top_delayed_suppliers()
```

### Step 6 — service and database

```python
def fetch_top_delayed_suppliers(limit: int = 5) -> list:
    conn = get_connection()          # new psycopg2 connection, in the subprocess
    cursor = conn.cursor()
    ...
    cursor.execute(query, (limit,))
    rows = cursor.fetchall()
    ...
    return [ {...} for row in rows ]
```

Note *where* this runs: the subprocess, not the web process. It opens its own
database connection. The web process is `await`ing on the pipe and is free to
serve other requests meanwhile.

Result against seed data:

```python
[
  {"supplier_name": "Acme Robotics",     "delayed_po_count": 2, "average_days_delayed": 7.5,  "max_days_delayed": 10},
  {"supplier_name": "Falcon Logistics",  "delayed_po_count": 1, "average_days_delayed": 25.0, "max_days_delayed": 25},
  {"supplier_name": "Nimbus Components", "delayed_po_count": 1, "average_days_delayed": 3.0,  "max_days_delayed": 3},
  {"supplier_name": "Orion Parts",       "delayed_po_count": 1, "average_days_delayed": 2.0,  "max_days_delayed": 2},
]
```

Serialised back over stdout as the `tools/call` result.

### Step 7 — second model call

The runner appends the tool result to the conversation and calls the model
again:

```
system:    <instructions>
user:      Which suppliers have the worst delays?
assistant: [tool_call get_top_delayed_suppliers]
tool:      [{"supplier_name": "Acme Robotics", ...}, ...]
```

Now the model has data. The special rule binds here:

```
Special rule for get_top_delayed_suppliers:
- Preserve the tool order exactly
- Do not reorder the suppliers
- Do not invent columns such as total days late unless the tool returns them
```

It returns prose — Acme Robotics first, despite Falcon having a higher average
delay, because the SQL ranked breadth before severity and the model was told
not to re-sort.

### Step 8 — response

```python
return {"response": result.final_output}
```

```json
{"response": "Acme Robotics has the most delayed purchase orders with 2, averaging 7.5 days late and a maximum of 10 days. Falcon Logistics has 1 delayed PO but it is the most severe at 25 days..."}
```

### The whole trip

```mermaid
sequenceDiagram
    autonumber
    participant C as Client
    participant API as FastAPI
    participant R as Runner (SDK)
    participant LLM as Model provider
    participant MCP as MCP subprocess
    participant DB as PostgreSQL

    C->>API: POST /run-agent
    API->>API: auth → Principal(operator)
    API->>API: rate limit ok
    API->>R: Runner.run(agent, prompt)
    R->>MCP: tools/list (cached after first)
    MCP-->>R: 16 tool definitions
    R->>LLM: instructions + prompt + tool schemas
    LLM-->>R: tool_call get_top_delayed_suppliers
    R->>MCP: tools/call
    MCP->>DB: SELECT … GROUP BY … LIMIT 5
    DB-->>MCP: 4 rows
    MCP-->>R: JSON result
    R->>LLM: conversation + tool result
    LLM-->>R: final prose
    R-->>API: result.final_output
    API-->>C: {"response": "..."}
```

**Two model calls for one question.** That is the minimum for any tool-using
answer, and it's why latency is seconds rather than milliseconds.

---

## 5. Trace: multi-tool chaining

**Prompt:** `"Generate the weekly operations report and draft an email about it"`

This exercises the one genuine tool dependency in the system.

```
Model call 1  →  tool_call generate_operations_report {}
   MCP        →  build_operations_report()
                   4 queries, writes .md + .pdf
                 → {"markdown_path": "reports/weekly_operations_report_2026-11-28_19-04-12.md",
                    "pdf_path":      "reports/weekly_operations_report_2026-11-28_19-04-12.pdf"}

Model call 2  →  tool_call draft_sales_report_email
                   {"report_path": "reports/weekly_operations_report_2026-11-28_19-04-12.md"}
                            ↑ taken from the PREVIOUS tool's output
   MCP        →  build_email_draft(path)
                 → "reports/weekly_report_email.txt"

Model call 3  →  final prose
```

Three model calls, two tool calls. The instruction that enables this:

```
- If the user asks for multiple actions, complete them in logical order
```

**What makes chaining work:** `generate_operations_report` returns a path, and
`draft_sales_report_email` accepts one. The model carries the value across.
That's the only output→input dependency in the tool surface, which is why
chaining is shallow here — most tools take no arguments at all.

**Two real flaws visible in this trace:**

1. `draft_sales_report_email` is named for *sales* but is being handed an
   *operations* report path, and its template says "Weekly Sales Report". The
   tool is misnamed/mistemplated for this use (chapter 3).
2. `report_path` is unvalidated (chapter 8 §7) — the model could supply
   anything and it would be embedded verbatim in the draft.

**Demo role, same prompt:** neither tool is in its tool list, so there is no
tool call at all. The model reads `READ_ONLY_NOTICE` and explains the
restriction. Nothing is written.

---

## 6. Failure modes — the debugging table

This is the practical core of the chapter. For each layer: what breaks, how it
surfaces, how to confirm.

| # | Layer | Failure | Surfaces as | Confirm with |
|---|---|---|---|---|
| 1 | HTTP | No cookie/key | `401` | `curl -i` without credentials |
| 2 | Rate limit | >10/min | `429` + `Retry-After` | hammer the endpoint |
| 3 | Agent build | `app.state.mcp_server` unset (lifespan skipped) | `AttributeError` → `500` | `TestClient` without `with` |
| 4 | MCP startup | bad `command` (the `"python"` bug) | **app won't boot**: `FileNotFoundError: 'python'` | startup log |
| 5 | MCP transport | subprocess died | hang, then error on `tools/call` | `pstree`; kill a child |
| 6 | MCP transport | tool `print()`s to stdout | protocol parse error | chapter 8 exercise 3 |
| 7 | Model | provider down / bad key | exception → `500` (429/5xx retried twice first) | unset `HF_TOKEN` |
| 7b | Model | provider route gone (`model_not_supported`) | `BadRequestError` → `500`; not retried | set `LLM_MODEL=…:fireworks-ai` |
| 8 | Model | wrong tool chosen | plausible but wrong answer | **nothing catches this** |
| 9 | Model | answers without calling a tool | invented numbers | **nothing catches this** |
| 10 | Tool | service raises (`ValueError` from `validate_limit`) | error text back to model, which may narrate it | `limit=999` |
| 11 | Database | Postgres down | exception in subprocess → tool error → `500` | stop postgres |
| 12 | Database | empty result | `[]` → model should say "no data" | truncate a table |

### The two that have no detection

Rows 8 and 9 are the important ones. If the model picks `get_supplier_performance`
when the user wanted `get_top_delayed_suppliers`, the answer is confident,
well-formatted, and wrong. Nothing in the system notices:

- no logging of which tool was chosen
- no assertion that reported numbers appear in tool output
- no eval set measuring selection accuracy

This is the concrete cost of the missing eval harness (chapter 7 §9) and the
missing observability. **It is the single most important thing to be able to
say about this system's weaknesses.**

### Error propagation, concretely

A tool raising inside the subprocess does **not** crash the server:

```
service raises ValueError
  └─ FastMCP catches → returns an error result over JSON-RPC
       └─ SDK surfaces it to the model as the tool's output
            └─ the model may narrate it: "I couldn't retrieve that because…"
                 └─ HTTP 200 with an explanatory answer
```

So a tool failure can arrive as a **200 with a polite explanation** rather than
a 5xx. That's friendly for users and awkward for monitoring — a dashboard
watching HTTP status codes would see nothing wrong. Worth knowing when
debugging "it says it can't find the data but the data is there."

Unhandled failures at the transport or model layer *do* produce a 500. Model
calls are retried first: `MODEL_RETRY` in `app/agent.py` re-sends a request
twice, with backoff, on HTTP 429, 5xx and network errors. That is safe
because the SDK only runs a tool after a response arrives, so a replayed
request can't execute a tool twice. A 400 (bad request, unknown model) is
not retried — it wouldn't get better.

---

## 7. Performance

| Step | Typical cost |
|---|---|
| Auth + rate limit | sub-ms |
| Agent construction | sub-ms |
| `tools/list` | once per process (cached) |
| **Model call** | **0.5–5 s each** |
| `tools/call` round trip | ~1 ms |
| SQL query | 1–10 ms at seed scale |
| **Total, one tool** | **~1–10 s (two model calls)** |
| **Total, chained** | **~2–15 s (three model calls)** |

Measured live on four one-tool questions (chapter 17 §4.8): **1.5–6.0 s**,
2.5K–4.6K tokens and about **$0.0001** per question, two model calls each.
The input side dominates the tokens: the instructions plus 16 tool schemas
(~1.6K tokens) are resent on every call.

The model dominates by two to three orders of magnitude. Which means:

- Optimising SQL or MCP overhead is pointless here.
- **Reducing model round trips** is the only lever that matters. One answered
  question costs two calls minimum; each additional tool adds one.
- Nginx's `proxy_read_timeout 120s` exists for this.
- There is no streaming, so the user stares at a spinner for the full
  duration. `Runner.run_streamed` would improve *perceived* latency
  substantially without changing total time — the highest-value UX change in
  the agent path.

---

## 8. Security in the loop

**Where untrusted input enters:**

```
user prompt ──────────────────────────► model      (untrusted text)
database values ──► tool result ──────► model      (second-order, chapter 7)
model output ─────► tool arguments                 (model-controlled)
model output ─────► HTTP response ────► browser    (rendered as text, not HTML)
```

**Model-controlled tool arguments** are the interesting row. The model chooses
`limit`, `days`, and `report_path`. The sales tools validate
(`validate_limit` caps at 20); `report_path` does not. No tool accepts SQL, a
file to read, or a command to run — so there is no code-execution or
file-read primitive to escalate into.

**Response rendering.** `result.final_output` goes to the browser and is
rendered in React as a text node:

```tsx
<p className="whitespace-pre-wrap">{data.response}</p>
```

React escapes by default, so model output cannot inject HTML or script. If
someone later rendered it as Markdown or with `dangerouslySetInnerHTML`, that
would become an XSS vector — worth remembering as a constraint on future UI
work.

**Role scoping happens before the model sees anything.** The tool list is
chosen at step 2, before any prompt is sent. So the restriction is in place
before the untrusted text is ever processed — not evaluated afterwards against
what the model asked for.

---

## 9. Exercises

1. **Watch the loop.** Run the CLI agent on a single-tool question and a
   chained one:
   ```bash
   python -m app.run_agent "which suppliers are worst?"
   python -m app.run_agent "generate the operations report then draft an email about it"
   ```
   For each, write down how many model calls and tool calls must have
   occurred, and check `reports/` for the files the second one created.

2. **Add the missing observability.** Instrument the loop so each run logs one
   structured line. The simplest honest version wraps the endpoint:
   ```python
   start = time.perf_counter()
   result = await Runner.run(agent, agent_request.prompt)
   logging.info(
       "agent run role=%s prompt_len=%d duration_ms=%d",
       principal.role, len(agent_request.prompt),
       int((time.perf_counter() - start) * 1000),
   )
   ```
   Then investigate `result` for a trace of tool calls (inspect
   `result.new_items` or the SDK's run-result attributes) and log the tool
   names too. **This closes failure-mode row 8's blind spot** and is the most
   valuable exercise in this chapter.

3. **Cause each failure mode.** Reproduce rows 2, 5, 7, 10, 11 and 12 from the
   table and record the exact client-visible behaviour of each. Keep notes —
   this becomes your debugging runbook.

4. **Prove the 200-on-tool-failure path.** Call the agent with a prompt that
   pushes a sales tool past its limit (e.g. *"show me the top 50 customers"*).
   Does `validate_limit` raise? Does the model narrate the failure? What HTTP
   status does the client get? Explain why that's a monitoring problem.

5. **Measure the model's share.** Time a full `/run-agent` request, then time
   the underlying service function directly. Compute what fraction of wall
   time is the model. Use the number to argue against optimising SQL.

6. **Force a wrong tool.** Craft a prompt deliberately ambiguous between two
   tools (e.g. *"how are our suppliers doing on lateness?"* — scorecard or
   delay ranking?). Run it five times. Does it pick consistently? This is
   exactly what an eval harness would measure.

7. **Trace role scoping.** Log in as demo and ask for a report via the
   dashboard. Then set a breakpoint or log line in `get_agent` and confirm
   which `app.state` server was selected. Verify no tool call occurred.

---

## 10. Interview questions

**Q: Walk me through what happens when a user asks the agent a question.**

A: The request authenticates and resolves to a `Principal`, which selects
which MCP connection the agent is built against — full tools for an operator,
write-filtered for demo. Then `Runner.run` takes over. It fetches the tool
list from the MCP subprocess over stdio, cached after the first call, and
sends the model my instruction block, the user's question, and sixteen tool
schemas. The model replies with a structured tool call rather than prose — it
executes nothing itself. My process translates that into a `tools/call` over
the pipe; the subprocess runs the service function, which opens its own
database connection and returns a list of dicts. That result goes back into
the conversation and the model is called a second time, now with data, and
produces the final prose. So one answered question is two model calls
minimum, which is why latency is seconds.

**Q: Who executes the tool?**

A: My process does. The model only emits a structured request naming a tool
and its arguments. The agent runtime validates it against the tool schema and
dispatches it over MCP to the subprocess. The model never has execution
capability — it has request capability. That distinction is the whole security
model: the set of things it can request is the tool list, and the tool list is
what I filter per role.

**Q: Where's the latency, and what would you do about it?**

A: Almost entirely the model — half a second to five seconds per call, versus
about a millisecond for the MCP round trip and single-digit milliseconds for
the SQL. So optimising queries or the protocol would be pointless. The only
real lever is reducing round trips, and the floor is two for any tool-using
answer. What I'd actually ship is streaming: `Runner.run_streamed` instead of
`Runner.run`, so the user sees tokens as they arrive. It doesn't reduce total
time but it transforms perceived latency, and right now the UI just shows a
spinner for the whole duration.

**Q: What happens when a tool fails?**

A: It depends on the layer, and one case is genuinely surprising. A service
exception inside the subprocess is caught by FastMCP and returned as an error
result over JSON-RPC; the SDK hands that to the model as the tool's output,
and the model typically narrates it — "I couldn't retrieve that because…". So
the client gets a **200 with a polite explanation**, not a 5xx. That's good
UX and bad observability, because anything monitoring HTTP status codes sees a
healthy request. A transport or model-layer failure does produce a 500 —
after two retries with backoff for the transient kinds (429, 5xx, network),
which the SDK's retry settings make safe because tools only run after a
response arrives.

**Q: How would you know if the agent picked the wrong tool?**

A: Right now I wouldn't, and that's the most important weakness in the system.
If it answers a delay-ranking question with the supplier scorecard, the
response is confident, well-formatted, and wrong — nothing logs which tool was
chosen and nothing checks that the numbers in the prose came from the tool
output. Two fixes, in order. First, structured logging per run: role, prompt
length, tools called, duration, token counts — so I can at least see
selection patterns in production. Second, an eval harness: twenty to thirty
question-to-expected-tool pairs scored as a pass rate, run on a schedule
rather than per commit because it needs live model calls. Tool-selection
accuracy is the product, so it's the thing that most needs measuring.

**Q: Could a prompt make the demo agent generate a report?**

A: No, and not because the model refuses. The tool list it's shown is built
before any user text is processed — the demo role resolves to a separate MCP
connection whose `tools/list` omits the three write tools. There's no
capability to invoke and no refusal to argue with. On top of that the HTTP
endpoint independently returns 403 for a demo principal, so even a bug in
agent construction wouldn't let a report be generated through the REST path.
The prompt append that explains read-only mode exists only so the model gives
a sensible answer instead of improvising when it can't find a matching tool.

---

## 11. Checklist

- [ ] I can trace all nine layers of a `/run-agent` request from memory
- [ ] I can explain that the model requests but never executes
- [ ] I know why one answered question costs two model calls
- [ ] I can explain where `fetch_*` runs (the subprocess) and why that matters
- [ ] I can trace the chained report→email flow and name its two flaws
- [ ] I can reproduce and recognise at least six failure modes
- [ ] I can explain why a tool failure can produce a 200
- [ ] I can state which failure modes have **no** detection, and why that matters
- [ ] I know the model is >95% of latency and what the real lever is
- [ ] I can explain why role scoping happens before the model sees the prompt

**Next:** [Chapter 10 — Slack Integration & Human-in-the-Loop](10-slack-and-hitl.md)
