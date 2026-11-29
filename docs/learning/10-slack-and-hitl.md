# Chapter 10 — Slack Integration & Human-in-the-Loop

**Study time:** ~4 hours
**Prerequisites:** Chapters 4 (reports), 5 (`main.py`), 7–9 (the agent)

---

## 1. Purpose

Two distinct problems, solved in the same endpoint.

**Problem 1: delivery.** A dashboard requires someone to visit it. Operations
managers live in Slack. So the system meets them there — ask the bot a
question, receive a weekly report, follow up on a supplier, without opening a
browser.

**Problem 2: trust.** The system can generate and publish a report to a
channel other people read. That is an outward-facing action, and an LLM is in
the loop. So there is an **approval gate**: the report is generated, but
nothing is published to the channel until a human replies `approve`.

That second problem is the genuinely interesting one, and it's where this
project does something most portfolio AI projects don't: it models the
difference between *preparing* an action and *committing* it.

---

## 2. Prerequisite knowledge

- Webhooks: a third party POSTs to you, unprompted
- HMAC-SHA256 and why signatures beat shared bearer tokens for webhooks
- Replay attacks and timestamp windows
- At-least-once delivery and idempotency
- Slack Events API basics: `app_mention`, `event_id`, `url_verification`

---

## 3. Concepts, beginner → advanced

### Beginner — why a webhook can't use session auth

Every other endpoint authenticates a *person* holding a cookie. Slack is a
*service* POSTing to you. It has no cookie, no API key you issued, and no
session. The authentication question is different: **"did Slack really send
this, and is it fresh?"**

The answer is a signature over the request body using a secret only you and
Slack know. If the signature verifies, the body hasn't been tampered with and
the sender holds the secret.

### Intermediate — Slack's signing scheme

```python
def verify_slack_signature(request_body: bytes, timestamp: str, slack_signature: str) -> bool:
    signing_secret = os.getenv("SLACK_SIGNING_SECRET")

    if not signing_secret or not timestamp or not slack_signature:
        return False

    # Reject old requests to help prevent replay attacks
    if abs(time.time() - int(timestamp)) > 60 * 5:
        return False

    sig_basestring = f"v0:{timestamp}:{request_body.decode('utf-8')}"

    computed_signature = "v0=" + hmac.new(
        signing_secret.encode("utf-8"),
        sig_basestring.encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()

    return hmac.compare_digest(computed_signature, slack_signature)
```

Five properties, each deliberate:

| Line | Property |
|---|---|
| `if not signing_secret or not timestamp or not slack_signature` | **Fails closed.** Missing secret or headers → reject, never "allow because unconfigured" |
| `abs(time.time() - int(timestamp)) > 60 * 5` | **Replay window.** A captured request is useless after 5 minutes |
| `f"v0:{timestamp}:{body}"` | **Timestamp is inside the signed payload**, so it can't be altered independently |
| `hmac.new(..., hashlib.sha256)` | Keyed hash — unforgeable without the secret |
| `hmac.compare_digest` | **Constant-time** — no byte-by-byte timing leak |

`abs()` matters: it rejects timestamps in the *future* too, not just the past.

**The raw-body requirement.** The signature covers the exact bytes Slack sent:

```python
raw_body = await request.body()      # exact bytes — used for the signature
payload = await request.json()       # parsed — used for logic
```

Both are read, in that order. Re-serialising the parsed JSON would produce
different bytes (key order, whitespace, unicode escaping) and the signature
would never match. This is the classic webhook bug, and getting it right here
is worth pointing out.

Five tests cover this in `tests/test_slack_signature.py`: valid, tampered,
wrong secret, stale timestamp, missing header.

### Intermediate — idempotency under at-least-once delivery

Slack retries on any non-2xx, and may deliver duplicates even on success. Both
would cause a duplicate report generation or a duplicate reply.

```python
event_id = payload.get("event_id")

if event_id in processed_event_ids:
    return {"ok": True}

if event_id:
    processed_event_ids.add(event_id)
```

Two deliberate details and one real bug:

- Returning `{"ok": True}` for a duplicate (not an error) stops Slack retrying.
- `if event_id:` guards against `None` polluting the set.
- **The set grows forever.** Nothing evicts entries. A long-running process
  accumulates one string per event indefinitely — a slow memory leak. A
  bounded structure (`collections.deque` with `maxlen`, or a TTL cache) fixes
  it in two lines. Appendix B.

And a deeper design point: because this set is **in process memory**, a
restart loses it — so a Slack retry arriving after a restart is processed
twice. Correctness here depends on process uptime.

### Advanced — the human-in-the-loop pattern

This is the chapter's centrepiece. The general shape:

```
        PREPARE                 GATE                 COMMIT
   ┌──────────────────┐   ┌───────────────┐   ┌──────────────────┐
   │ do the expensive │──►│ wait for an   │──►│ perform the      │
   │ reversible work  │   │ authorised    │   │ irreversible /   │
   │                  │   │ human signal  │   │ outward action   │
   └──────────────────┘   └───────────────┘   └──────────────────┘
     generate .md/.pdf      reply "approve"      upload to channel
```

The split matters because the two halves have different risk profiles:

- **Prepare** is cheap to undo. A generated file nobody has seen harms nothing.
- **Commit** is not. Once a PDF is in a shared channel, people have read it.

So the system does the work eagerly (so approval is instant) and defers only
the publication. That's the right place to put the gate.

**Where the LLM sits relative to the gate:** outside it. Report generation and
upload are triggered by *keyword matching* on the Slack message, not by the
agent (see §4). The agent handles everything *else*. So the gated action is
deterministic code, and the gate protects against a *human* mis-requesting,
not against the model. Worth being precise about — see §7.

---

## 4. Walkthrough: `/slack/events`

### Step 1 — read body twice, log safely

```python
raw_body = await request.body()
payload = await request.json()

inner_event = payload.get("event") or {}
logging.info(
    "Slack event received: type=%s event_type=%s event_id=%s channel=%s",
    payload.get("type"),
    inner_event.get("type"),
    payload.get("event_id"),
    inner_event.get("channel"),
)
```

Only routing metadata is logged. The previous version logged the **entire
payload**, which meant message text and Slack user IDs landed in
`journalctl` — user content in logs that get retained and shipped elsewhere.
Now: event type, event id, channel. No text, no user id.

Note `payload.get("event") or {}` rather than `.get("event", {})` — the former
also handles an explicit `null`.

### Step 2 — URL verification (before signature check)

```python
if payload.get("type") == "url_verification":
    return JSONResponse(content={"challenge": payload["challenge"]})
```

When you register the endpoint, Slack POSTs a challenge and expects it echoed.

> **Finding.** This branch sits **before** signature verification, so this one
> payload type is processed unauthenticated. The impact is bounded — it only
> echoes a caller-supplied string, with no state change and no data
> disclosure — but it makes the endpoint an unauthenticated echo service, and
> `payload["challenge"]` uses direct indexing, so a `url_verification` body
> without that key raises `KeyError` → 500. Verifying the signature first, then
> branching, is strictly better and costs nothing. Appendix B.

### Step 3 — verify, then dedupe

As described in §3. Invalid signature → `403`.

### Step 4 — filter to real mentions

```python
if payload.get("type") == "event_callback":
    event = payload.get("event", {})

    if event.get("subtype") == "bot_message":
        return {"ok": True}

    if event.get("type") == "app_mention":
```

The `bot_message` check prevents an **infinite loop**: the bot posts a
message, Slack delivers that as an event, the bot responds to itself, forever.
Essential, and a classic bug when omitted.

### Step 5 — clean the mention text

```python
text = event.get("text", "")
channel = event.get("channel")
user_id = event.get("user")

cleaned_text = re.sub(r"<@[^>]+>\s*", "", text).strip()
cleaned_text_lower = cleaned_text.lower()

if not cleaned_text:
    slack_client.chat_postMessage(
        channel=channel,
        text="Please include a request, e.g. 'generate weekly KPI report'",
    )
    return {"ok": True}
```

Slack delivers mentions as `<@U123ABC> generate weekly report`. The regex
strips **all** mention tokens, so a message mentioning several users is
cleaned too. A bare mention gets a helpful prompt rather than silence.

### Step 6 — the approval branch

```python
if cleaned_text_lower == "approve":
    if channel not in pending_reports:
        slack_client.chat_postMessage(channel=channel, text="There is no pending report to approve.")
        return {"ok": True}

    if pending_report_users.get(channel) != user_id:
        slack_client.chat_postMessage(
            channel=channel,
            text="Only the user who requested the report can approve it.",
        )
        return {"ok": True}

    paths = pending_reports.pop(channel)
    pending_report_users.pop(channel, None)
    report_label = pending_report_labels.pop(channel, "Weekly KPI Report")

    slack_client.files_upload_v2(
        file=paths["pdf_path"],
        title=report_label,
        channel=channel,
        initial_comment=(
            f"Approved {report_label.lower()} upload.\n"
            f"Markdown: {paths['markdown_path']}"
        ),
    )
    return {"ok": True}
```

Three authorization checks, in order:

1. **Something is pending** for this channel
2. **The approver is the requester** — `pending_report_users[channel] == user_id`
3. **`pop()`, not `get()`** — the approval is consumed atomically, so a second
   `approve` finds nothing pending. Single-use by construction.

The requester-only rule is the interesting one. It prevents a bystander
rubber-stamping someone else's report. But think about what it *doesn't*
provide: the requester approving their own request is **self-approval**, which
in a real control framework is not separation of duties at all. It stops
accidents and confusion, not a determined actor. §7 unpacks this.

### Step 7 — the report-request branch

```python
if "generate" in cleaned_text_lower and "weekly" in cleaned_text_lower and "report" in cleaned_text_lower:
    if "operations" in cleaned_text_lower or "procurement" in cleaned_text_lower:
        paths = build_operations_report()
        report_label = "Weekly Operations Report"
    else:
        paths = build_sales_report()
        report_label = "Weekly KPI Report"

    pending_reports[channel] = paths
    pending_report_users[channel] = user_id
    pending_report_labels[channel] = report_label

    slack_client.chat_postMessage(
        channel=channel,
        text=(
            f"{report_label} is ready.\n"
            f"Markdown: {paths['markdown_path']}\n"
            "Reply with approve to upload the PDF."
        ),
    )
    return {"ok": True}
```

**Keyword matching, not the agent.** All three of `generate`, `weekly`, and
`report` must appear. Then `operations`/`procurement` selects which report.

Consequences worth naming:

- `"generate the operations report"` (no "weekly") → falls through to the
  agent. Until Phase 2 the agent could then call `generate_operations_report`
  **with no approval gate** — the same action on two paths, one gated. That
  is now closed: the Slack agent gets the read-only tool scope (step 8), so
  it explains the keyword command instead of generating anything.
- `"generate weekly report"` → sales report, because neither keyword matched.
  The default is implicit rather than stated.
- The channel is the key, so **one pending report per channel**. A second
  request overwrites the first — the original generated files are orphaned on
  disk and silently unapprovable.

### Step 8 — everything else goes to the agent

```python
# Always the read-only scope: Slack has no role mapping, and
# the write tools would let the agent generate a report
# without the requester-approval gate above.
agent = get_agent(read_only=True, read_only_notice=SLACK_READ_ONLY_NOTICE)
result = await Runner.run(agent, cleaned_text)
slack_client.chat_postMessage(channel=channel, text=result.final_output)
```

> **Fixed in Phase 2 (was: the agent bypass).** This line used to be
> `get_agent()` with no argument → `read_only=False` → the **full** tool set,
> including the three write tools. Any Slack user who could mention the bot
> could reach `generate_operations_report` **through the agent**, skipping the
> approval gate the keyword path enforces. The gate was a convention on one
> path rather than a control on the action.
>
> Now the Slack agent uses the same filtered MCP connection as the demo role,
> so the write tools are absent from its `tools/list`. `SLACK_READ_ONLY_NOTICE`
> in `app/agent.py` tells the model to point users at the keyword command
> rather than claim it can't help. The keyword path is the only way a Slack
> user can produce a report, and it is gated.
>
> `tests/test_slack_events.py::test_slack_agent_requests_use_the_read_only_mcp_connection`
> runs the real `get_agent()` and asserts *which connection object* it picked —
> reverting the line makes it fail.
>
> What is still true: there is no mapping from Slack identity to app roles.
> Workspace membership is the implicit credential for asking questions, and
> the requester is the only approver (self-approval, §7).

### Step 9 — error handling

```python
except Exception:
    logging.exception("Slack event error")

    if event.get("channel"):
        slack_client.chat_postMessage(
            channel=event["channel"],
            text="Sorry, something went wrong handling that request. The error has been logged.",
        )
```

The full traceback goes to the server log; Slack gets a generic message.
Previously it posted `f"Error: {str(e)}"` into the channel — exception text
can carry connection strings, SQL fragments, or payload data, and a Slack
channel is a wider audience than a server log. Generic to the channel,
detailed to the log, is the right split.

### The whole flow

```mermaid
sequenceDiagram
    participant U as Slack user
    participant S as Slack
    participant API as POST /slack/events
    participant ST as in-memory state
    participant B as build_*_report
    participant A as agent

    U->>S: @bot generate weekly operations report
    S->>API: event_callback (signed)
    API->>API: verify HMAC + timestamp
    API->>API: dedupe by event_id
    API->>B: build_operations_report()
    B-->>API: {markdown_path, pdf_path}
    API->>ST: pending_reports[channel] = paths<br/>pending_report_users[channel] = user
    API->>S: "ready - reply approve to upload"
    S->>U: message

    U->>S: @bot approve
    S->>API: event_callback (signed)
    API->>ST: check pending + requester, then pop
    API->>S: files_upload_v2(pdf)
    S->>U: PDF in channel

    Note over U,A: Any other text → Runner.run(full-tool agent) → reply
```

---

## 5. The cron path — the same action, no gate

```python
# app/run_weekly_operations_report.py
if __name__ == "__main__":
    paths = build_operations_report()
    client.files_upload_v2(
        file=paths["pdf_path"],
        title="Weekly Operations Report",
        channel="C0ALWKNQ3PV",
        initial_comment=f"Weekly operations report generated.\nMarkdown: {paths['markdown_path']}",
    )
```

Run by cron:

```
0 9 * * MON cd /home/ubuntu/ai-operations-automation-agent && venv/bin/python -m app.run_weekly_operations_report >> cron.log 2>&1
```

No HTTP, no FastAPI, no auth, no approval. It imports the service layer
directly and uploads.

**Is that inconsistent?** Both sides have a case:

*For no gate:* a scheduled report is a standing, pre-authorised decision —
someone approved "send this every Monday" when they set up the cron. Requiring
a human at 09:00 Monday would defeat automation.

*Against:* the same artefact reaches the same channel by two paths with
different controls, and the hard-coded channel id means the destination isn't
reviewable in config.

The honest resolution: the gate isn't protecting against *the report being
wrong* — it's protecting against *an unexpected ad-hoc publication*. Scheduled
and ad-hoc genuinely are different risk profiles. But that reasoning should be
written down, because it currently looks like an oversight.

Also note: the channel id `C0ALWKNQ3PV` is **hard-coded in both cron scripts**
rather than configured via environment. Minor, but it means changing the
destination requires a code change. Appendix B.

---

## 6. Communication

```
Slack  ──HTTPS──►  Nginx :443  ──►  FastAPI /slack/events
                                        │
         ┌──────────────────────────────┼──────────────────────────┐
         ▼                              ▼                          ▼
  verify_slack_signature       build_*_report()            get_agent() → Runner.run
   (HMAC + timestamp)           (4 queries, files)          (read-only tool set)
                                        │
                                in-memory dicts
                                (pending_reports, …)
                                        │
                              slack_client.files_upload_v2
                                        │
                                   Slack channel
```

**Outbound** uses `slack_client = WebClient(token=os.getenv("SLACK_BOT_TOKEN"))`
— a module-level singleton created at import. Note the token's scopes are the
real authorization boundary for what the bot can do in Slack
(`chat:write`, `files:write`).

**State** is four module-level dicts keyed by channel id (chapter 5 §4).

---

## 7. Engineering decisions & trade-offs

### Keyword matching for report requests instead of the agent

**Why it's defensible:** the gated action must be deterministic. If the LLM
decided when to enter the approval flow, the gate's trigger would be
probabilistic — sometimes a report request would go through the gate,
sometimes straight to the tool. Keyword matching makes "did this request the
gated flow?" a yes/no question you can read in one line.

**Why it's brittle:** requires all three of `generate`/`weekly`/`report`, so
natural phrasings miss. And the ones that miss fall through to the agent,
which can do it *ungated* — so brittleness converts into a control gap rather
than a polite failure. That's the real problem.

**The fix:** gate the *action*, not the *path*. Make report generation always
go through a pending-approval step regardless of trigger — e.g. have the Slack
agent use a tool-filtered connection that excludes the write tools, so the
agent cannot generate at all from Slack, and only the deterministic keyword
path (or an explicit approval tool) can. The mechanism already exists; it's
the `read_only=True` connection.

### Self-approval by the requester

**What it gives:** prevents a bystander approving someone else's report;
makes the flow legible in a shared channel.

**What it doesn't:** separation of duties. The requester approving their own
request is a confirmation step — "are you sure?" — not a second-party control.
In a regulated environment you'd need a *different* authorised approver, an
approver allowlist, and an audit trail.

**Honest framing for an interview:** "it's a confirmation gate with
accountability, not separation of duties — and I'd say so rather than
overclaim it."

### In-memory pending state

| Property | Consequence |
|---|---|
| Lost on restart | A deploy between request and approval silently drops the pending report |
| Per process | Breaks with >1 uvicorn worker — approval may hit a worker with no pending state |
| No expiry | A pending report sits forever until overwritten or approved |
| One per channel | A second request orphans the first's files |
| No audit trail | Who approved what, when, is only in ephemeral logs |

For a single-process demo this is acceptable and documented. The fix is a
small table — `pending_approvals(channel, requester, paths, label, created_at,
approved_by, approved_at)` — which simultaneously solves persistence,
multi-worker, expiry, *and* the audit trail. That's the single highest-value
improvement in this chapter.

**The database-backed version now exists — for risk review actions, not yet
for Slack reports.** Phase 2's `agent_actions` table and
`app/services/action_service.py` implement exactly this pattern: the
approval is a persisted row, the claim is a conditional
`UPDATE … WHERE status = 'proposed'` that survives restarts and works across
workers, and every decision lands in the append-only `agent_audit_events`
table. Chapter 17 §4.3 walks through it. The Slack report flow described in
this chapter still uses the in-memory dicts above; moving it onto the same
tables is the obvious next step and is tracked in appendix B (2.8, 3.2).

**Slack's role in the risk review is notify-only.** A completed review that
proposed actions posts one message to `SLACK_OPS_CHANNEL` with counts only,
and approval happens in the dashboard. That was a deliberate choice: this
chapter's approval gate works because the *requester* approves their own
request, but a risk review's actions weren't requested by anyone in Slack,
and Slack identity maps to no app role — so a Slack "approve" would let
anyone in the channel act as the operator. Chapter 17 §4.7.

The only other risk-review message is an approved
`notify_operations_channel` action, which posts the risk's title and
summary — built by code, escaped, never model-written. The live validation
caught the model's own drafts announcing actions that hadn't been approved,
so the parameter carrying them was removed (chapter 17 §4.3).

### No rate limiting on `/slack/events`

Deliberate: Slack retries non-2xx, so a `429` would amplify load rather than
shed it. Authentication is the signature instead. The residual risk is that an
attacker holding the signing secret faces no throttle — so the secret is the
entire defence, and rotating it is the incident response.

---

## 8. Security summary

| Control | Status |
|---|---|
| HMAC signature over raw body | ✅ correct, constant-time compare |
| 5-minute replay window | ✅ `abs()` rejects future timestamps too |
| Fails closed on missing config | ✅ |
| Duplicate suppression | ✅ but unbounded set, lost on restart |
| Bot-loop prevention | ✅ `bot_message` subtype check |
| Payload content kept out of logs | ✅ metadata only |
| Generic errors to the channel | ✅ tracebacks to log only |
| `url_verification` processed unsigned | ⚠️ finding (§4 step 2) |
| Slack agent gets read-only tool set | ✅ fixed in Phase 2 (§4 step 8) |
| Approval = self-approval | ⚠️ by design; don't overclaim |
| No Slack-identity → app-role mapping | ⚠️ workspace membership is the credential |
| Hard-coded channel id in cron scripts | ⚠️ config smell |

**Testing status.** `tests/test_slack_signature.py` covers the signature
helper (5 tests). `tests/test_slack_events.py` (8 tests) covers the handler
through the real route with correctly signed requests, replacing only the
edges — `slack_client`, the two report builders, and `Runner.run`:

- the agent path uses the **read-only** MCP connection (the real `get_agent()`
  runs; the test checks the connection object it picked)
- a free-text report request never reaches a report builder
- a keyword report request is held, not uploaded
- `approve` from another user uploads nothing
- the requester's `approve` uploads **once**; a second `approve` finds nothing
  pending
- a redelivered `event_id` is processed once
- an unsigned request gets 403 and posts nothing

Still untested: `url_verification`, the `bot_message` filter, the
error-handling branch, and the one-pending-report-per-channel overwrite.
Exercise 4.

---

## 9. Exercises

1. **Forge a signature.** Write a script that signs a fake `app_mention`
   payload with your `SLACK_SIGNING_SECRET` and POSTs it to a local server
   (mirror `_sign` in `tests/test_slack_signature.py`). Then tamper with one
   byte of the body and confirm `403`. Then set the timestamp 10 minutes back
   and confirm `403`.

2. **Prove the replay window.** Capture a valid signed request and replay it
   twice immediately — the second should be suppressed by `event_id` dedupe,
   not the signature. Then replay after 6 minutes and confirm the signature
   check rejects it. Explain which control fired in each case.

3. **Walk the approval gate.** In a Slack workspace (or via forged signed
   requests), run the full flow: request → "ready" → `approve` → upload. Then
   try: approving twice; approving from a different user id; approving with
   nothing pending. Confirm all three messages.

4. **Read, then extend, the handler tests.** `tests/test_slack_events.py`
   `monkeypatch`es `app.main.slack_client` with a recorder object and asserts:
   an unsigned request gives 403; a duplicate `event_id` is processed once; a
   report request stores pending state and posts "reply approve"; `approve`
   from a different user does **not** upload; `approve` from the requester
   uploads exactly once, and a second `approve` uploads nothing. Extend it:
   add a test for the "one pending report per channel" overwrite, and decide
   whether the test should pass or fail.

5. **Fix the unbounded set.** Replace `processed_event_ids` with a bounded
   structure and show that memory stops growing. Then explain what new bug a
   too-small bound introduces.

6. **Re-break the agent bypass, on purpose.** Change the Slack handler's
   `get_agent(read_only=True, …)` call back to `get_agent()`, run
   `pytest tests/test_slack_events.py`, and read which tests fail and why.
   Restore it. Then argue whether a read-only scope is the right fix or
   whether Slack users should map to app roles instead.

7. **Make the gate an action gate.** Design (on paper) a `pending_approvals`
   table and describe how the flow changes for persistence, multi-worker
   safety, expiry, and audit. Name the columns. Then compare your design with
   `agent_actions` in `schema.sql` (chapter 17 §4.3): what did you include
   that it lacks (expiry?), and what does it have that you missed?

---

## 10. Interview questions

**Q: How do you authenticate Slack, and why not an API key?**

A: HMAC-SHA256 over `v0:{timestamp}:{raw_body}` with a shared signing secret,
compared in constant time, plus a five-minute timestamp window. A bearer token
would only prove the sender knows a secret; the signature additionally proves
the *body* wasn't modified in transit and, because the timestamp is inside the
signed string, that it's fresh. The implementation detail that matters is
using the raw bytes — I read `await request.body()` for the signature and
`await request.json()` for the logic, because re-serialising parsed JSON
changes key order and whitespace and the signature would never match. That's
the classic bug in webhook verification.

**Q: Explain your human-in-the-loop design.**

A: I split the work into prepare and commit. A Slack request generates the
report immediately — Markdown and PDF on disk — and stores the paths as
pending for that channel, then posts "ready, reply approve." Nothing reaches
the channel until the requester replies `approve`, at which point the PDF is
uploaded and the pending entry is popped so it's single-use. The split is
deliberate: generating a file nobody has seen is reversible, but publishing to
a shared channel isn't, so the gate goes on the irreversible half while the
expensive half runs eagerly so approval is instant.

**Q: Only the requester can approve. Is that real separation of duties?**

A: No, and I'd be careful not to claim it is. It's a confirmation step with
accountability — it stops a bystander rubber-stamping someone else's report,
and it's legible in a shared channel. But the requester approving their own
request is self-approval. Real separation of duties needs a different
authorised approver, an approver allowlist, and a persisted audit trail of who
approved what and when. The in-memory state is what blocks that today; a
`pending_approvals` table would give me the audit trail and the multi-approver
model at the same time.

**Q: What's the biggest flaw in the Slack integration?**

A: The approval gate guards one path, not the action. Report generation is
triggered by keyword matching — all of "generate", "weekly", and "report" must
appear — and anything that doesn't match falls through to the agent, which is
was originally built with `get_agent()` and therefore had the full tool set
including `generate_operations_report`. So "generate the operations report"
without the word "weekly" produced a report through the agent with no
approval at all. I fixed it by giving the Slack agent the read-only MCP
connection, leaving the deterministic keyword path as the only way in, and
added a test that checks which connection object the real `get_agent()`
returns. What remains is that the gate still guards a route, not the action
itself, and the requester approves their own request.

**Q: Why isn't the Slack webhook rate limited when everything else is?**

A: Because Slack treats a non-2xx as a failure and retries, so a 429 would
increase traffic rather than reduce it — I'd be fighting the retry policy.
It's authenticated by signature instead, and duplicates are suppressed by
`event_id`. The residual risk I'd name is that an attacker holding the signing
secret would face no throttle, so the secret is the entire defence there and
rotation is the incident response.

**Q: How do you handle Slack delivering the same event twice?**

A: A set of processed `event_id`s, checked before doing any work, returning
`{"ok": true}` for duplicates so Slack stops retrying. Two caveats I'd raise
unprompted: the set is unbounded, so it's a slow memory leak that a bounded
deque or TTL cache would fix; and it's in process memory, so a restart loses
it and a retry arriving afterwards is processed twice. Both are symptoms of
the same root issue — webhook state that should be persisted isn't.

---

## 11. Checklist

- [ ] I can explain why a webhook needs a signature rather than session auth
- [ ] I can name all five properties of `verify_slack_signature`
- [ ] I can explain why the raw body is required and what breaks otherwise
- [ ] I can explain the `event_id` dedupe and both of its weaknesses
- [ ] I know why the `bot_message` check prevents an infinite loop
- [ ] I can draw the prepare → gate → commit pattern and say why the gate is where it is
- [ ] I can name all three checks in the approval branch, including the `pop()`
- [ ] I can explain why self-approval isn't separation of duties
- [ ] I can explain the agent bypass of the approval gate, how it was fixed, and how the test proves it
- [ ] I can argue both sides of the ungated cron path
- [ ] I know what `tests/test_slack_events.py` covers and what it still doesn't

**Next:** [Chapter 11 — Security Architecture](11-security.md)
