# Chapter 16 — Interview Preparation

> For a worked procurement example and measured outcomes, use the [portfolio notes](../PORTFOLIO.md) and [case study](../CASE_STUDY.md). See the [December evaluation](../../evals/reports/stage-6.md).

**Study time:** ~3 hours
**Prerequisites:** all chapters

---

## 1. How to use this chapter

Cover the answers and work through the questions aloud. Speaking them is the
point — fluency under light pressure is what you're training, not recall.

The questions are grouped by what an interviewer is actually probing. Each
answer is written the way you'd *say* it, not the way you'd write a doc.

**The single most important habit:** volunteer your own limitations before
you're asked. "Here's what I'd fix next" converts a weakness into evidence of
judgement. A candidate who says "no eval harness, and that's the biggest gap"
reads as senior; one who waits to be caught reads as junior.

---

## 2. The 90-second project pitch

Rehearse this until it's automatic.

> It's an AI operations control tower for procurement. It sits on top of
> operational data — the kind that would live in SAP or Coupa — and adds an
> intelligence layer: managers ask questions in plain English and get real
> numbers back, plus automated weekly reports delivered to Slack.
>
> Architecturally there are two paths to the same business logic. The
> deterministic path is six read-only REST endpoints that a Next.js dashboard
> renders — KPIs, five charts, six tables. The agentic path is an LLM that
> answers open-ended questions by calling MCP tools. Both call the *same*
> service-layer functions, so the agent and the dashboard can never disagree
> about a number, because the service layer is the only place SQL lives.
>
> The agent has no database access at all. It can only call tools the MCP
> server exposes, which makes its capability set an explicit list I can audit
> and filter per role — the read-only demo account connects through a second
> MCP connection whose tool list physically excludes the write tools.
>
> Auth is a role-scoped HttpOnly JWT cookie, because the frontend is a static
> export and can't hold a secret. It deploys on a single EC2 instance behind
> Nginx with TLS, FastAPI under systemd, 292 tests running against a real
> Postgres in CI.
>
> The honest gap is that the agent has no evaluation harness — I can't yet
> prove it picks the right tool — and that's what I'd build next.

---

## 3. Architecture

**Q: Why two paths to the same data instead of just using the agent for everything?**

Because most questions are known in advance. The dashboard answers the six
things a procurement manager asks every morning — what's overdue, what's
running out, who's worst — and for those, a REST endpoint is faster, cheaper,
deterministic, and chartable. The agent is for the long tail: a question
nobody wrote a query for. Running "count the overdue POs" through an LLM would
add seconds of latency, cost money, and introduce hallucination risk to
replace a `COUNT(*)`. Use a model where you need interpretation, not where you
need arithmetic.

**Q: How do you guarantee the agent and the dashboard agree?**

They call the same functions. `app/services/procurement_metrics_service.py` is
the only place the procurement SQL exists; `routers/metrics.py` and
`mcp_server.py` are both one-line wrappers over it. So "delayed" is defined
once — no actual delivery date and expected date in the past — and both
surfaces inherit it. If I'd let the agent generate SQL, it would re-derive
that definition per query and get it subtly wrong, which is the fastest way to
destroy trust in the tool.

**Q: Walk me through the layers.**

Edge is Nginx: TLS, static files, reverse proxy. The API layer is FastAPI —
HTTP contracts, auth enforcement via dependency injection, serialisation; no
SQL. Security is isolated in one module that knows about identity and roles
but nothing about procurement. The agent layer owns model choice,
instructions, and tool scope, and has no database handle. MCP declares the
capability surface. The service layer owns all business logic and SQL. The data
layer hands out connections. Dependencies point inward toward services — a
service never imports a router.

---

## 4. AI agent and MCP

**Q: What is MCP and why use it here?**

An open protocol where a server advertises tools and a client discovers and
invokes them over JSON-RPC — here over stdio to a subprocess. I used it so the
agent's capabilities are an explicit list rather than whatever happens to be
importable. The payoff is role scoping: the demo role's agent connects through
a second connection created with a static tool filter, so the three write tools
never appear in the tool list the model is shown. It can't call a tool it was
never offered. Secondary benefit — `mcp_server.py` is a two-minute read, so the
AI's entire capability surface is auditable in a security review.

**Q: Isn't MCP over-engineering for one app?**

For a single app, yes, in-process `@function_tool` decorators would be simpler
and faster, and I'd concede the point. What justifies it is that capability
scoping becomes structural rather than conditional. If I filtered the tool list
in application code, enforcement would live in the same layer as the thing
being enforced; with MCP the model simply never learns the tool exists. The
costs are real: two subprocesses each importing psycopg2 and reportlab,
serialisation per call, and debugging across a process boundary.

**Q: How does the tool-calling loop actually work?**

The runner sends the model my instructions, the user's question, and sixteen
tool schemas. The model replies with either prose or a structured tool call —
it executes nothing itself. If it's a tool call, my process dispatches it over
MCP to the subprocess, which runs the service function and returns JSON. That
result goes back into the conversation and the model is called again, now with
data. So one answered question is two model calls minimum, which is why latency
is seconds rather than milliseconds. The loop lives in the `openai-agents`
SDK; I configure it rather than write it.

**Q: How do you prevent hallucinated numbers?**

Three layers at different strengths. Architecturally, the agent has no
database connection — the only numbers available to it are literal tool
results, so there's nothing to hallucinate from. Structurally, its tool list is
fixed. And in the prompt it's told never to guess, invent, estimate, or
*recalculate* — that last word matters, because the realistic failure isn't
inventing from nothing, it's helpfully re-deriving an on-time rate from counts
and producing a number that disagrees with the dashboard. I'd stress the prompt
is the weakest layer and I don't rely on it for anything that matters. And I
can't currently *prove* faithfulness, which is what an eval harness would
measure.

**Q: Why not text-to-SQL?**

The business rules are non-obvious. "Delayed" is a two-predicate derivation,
and the on-time rate uses delivered POs as its denominator, not all POs. A
text-to-SQL model would re-invent those definitions on every query. With fixed
tools the SQL is written once, tested against known seed values, and reused —
and I never have to defend against generated DDL or runaway scans. The cost is
a real ceiling: a question outside my sixteen tools can't be answered, and
extending means writing code.

**Q: Could a prompt make the demo agent generate a report?**

No, and not because the model refuses. The tool list is chosen before any user
text is processed — the demo role resolves to a separate MCP connection whose
`tools/list` omits the write tools. There's no capability to invoke and no
refusal to argue with. On top of that, the HTTP endpoint independently returns
403 for a demo principal. The prompt append explaining read-only mode exists
only so the model gives a sensible answer rather than improvising when it
can't find a matching tool.

---

## 5. Security

**Q: Walk me through your auth architecture and why you changed it.**

The constraint is that the frontend is a Next.js static export — no Node
server, so anything it holds is compiled into public JavaScript. The original
design put `APP_API_KEY` into `NEXT_PUBLIC_API_KEY` and sent it as a header,
which was theatre: readable in DevTools, and worse, it was the *same* key
guarding server-side automation, so reading the bundle granted full access. The
fix was to stop giving the browser a credential. Login verifies a PBKDF2 hash
and returns a short-lived HS256 JWT in an `HttpOnly; Secure; SameSite=Strict`
cookie — the browser holds it, JavaScript can't read it, nothing is in the
bundle. `APP_API_KEY` survives as a genuine server-side-only credential for
cron, and there are two cookie roles.

**Q: How do you handle CSRF?**

`SameSite=Strict`, so the browser never sends the cookie on a cross-site
request. Reinforced by a JSON-only API — a cross-origin `fetch` needs a CORS
preflight — and an explicit origin allowlist, which `allow_credentials=True`
requires anyway since it forbids wildcards. So no CSRF token is needed. The
cost of `Strict` is that someone clicking a link from email arrives logged
out; `Lax` would fix that but would reintroduce the need for a token.

**Q: What's wrong with JWT sessions?**

No revocation. The token is self-contained, so logout only deletes the
browser's copy — a copied token stays valid until it expires, up to eight hours
here. I mitigate with a bounded TTL rather than solve it. If revocation
mattered I'd add a `jti` claim and a denylist, or move to opaque server-side
session ids, which gives full control at the cost of the statelessness that
made JWTs attractive in the first place.

**Q: Why PBKDF2 at 390,000 iterations?**

Password hashing should be slow; SHA-256 is designed to be fast, so a GPU does
billions of guesses a second. PBKDF2 at that work factor makes each guess cost
about 100 ms, which combined with a 10-per-minute login limit makes brute force
impractical. Per-password random salt so identical passwords differ, and the
iteration count is stored in the hash so I can raise it later without
invalidating existing hashes. I used stdlib `hashlib` to avoid a crypto
dependency; Argon2id is the modern recommendation because it's memory-hard, and
the stored format already names its scheme so migration means verify-old,
re-hash-on-login.

**Q: Your login doesn't short-circuit on unknown username. Why?**

To avoid a timing oracle. The natural implementation returns immediately on a
username mismatch but runs 390,000 PBKDF2 iterations when it matches — about
100 ms, trivially measurable, and enough to enumerate valid usernames. So I
check every configured account unconditionally and return an identical error
either way, with a test asserting the messages match. I'd be honest it isn't
perfectly constant-time — `verify_password` returns early on a malformed
scheme — but the dominant cost is paid for every input.

**Q: The demo role is blocked twice. Isn't once enough?**

No, they defend different things. `require_operator` at the HTTP layer stops a
demo user POSTing to the report endpoint — a code-path control. The MCP tool
filter stops the *model* being talked into a write by never showing it those
tools — a capability control. The filter is client-side, so it wouldn't help if
my own code passed `read_only=False` for a demo principal; the HTTP check
wouldn't help if the agent were coaxed into a write through the agent endpoint,
which legitimately returns 200 for both roles.

---

## 6. Human-in-the-loop

**Q: Explain your approval workflow.**

I split the work into prepare and commit. A Slack request generates the report
immediately — Markdown and PDF on disk — stores the paths as pending for that
channel, and posts "ready, reply approve." Nothing reaches the channel until
the requester replies `approve`, at which point the PDF is uploaded and the
pending entry is popped so it's single-use. The split is deliberate:
generating a file nobody has seen is reversible; publishing to a shared channel
isn't. So the gate goes on the irreversible half, while the expensive half runs
eagerly so approval is instant.

**Q: Is requester-only approval real separation of duties?**

No, and I wouldn't claim it. It stops a bystander rubber-stamping someone
else's report and it's legible in a shared channel, but the requester
approving their own request is self-approval — a confirmation step, not a
second-party control. Real separation of duties needs a different authorised
approver, an allowlist, and a persisted audit trail. The in-memory state is
what blocks that; a `pending_approvals` table would give me the audit trail
and multi-approver model at once.

**Q: What was the flaw in it, and how did you fix it?**

The gate guarded one path, not the action. Report generation from Slack is
triggered by keyword matching — all of "generate", "weekly", and "report" must
appear — and anything that didn't match fell through to the agent, which was
built with the full tool set including `generate_operations_report`. So
"generate the operations report" without "weekly" produced a report with no
approval. I fixed it by giving the Slack agent the read-only MCP connection,
so the deterministic keyword path is the only way in, and wrote a test that
lets the real `get_agent()` run and checks which connection object it picked —
reverting the fix fails it. What remains: the gate still guards a route rather
than the action, and the requester approves their own request.

---

### Phase 2: the risk review

Chapter 17 §8 has the full set. The three most likely:

**Q: Why not let the model decide which risks matter most?** Ranking is the
part someone acts on, so it must be reproducible and explainable: SQL rules
give the same register for the same data, match the dashboard, and can be
re-derived from an audit record. The model reads evidence around one risk
and proposes from a closed catalog that code validates.

**Q: How do you stop a double-click executing an action twice?** A
conditional `UPDATE … WHERE status = 'proposed'` committed before execution;
Postgres serialises updates to the row, so one caller wins and the rest get
409. Tested with four threads behind a barrier: one execution, one Slack call.

**Q: What happens if the model provider is down?** The review completes with
the full deterministic register, reasoning `unavailable`, and no proposals —
which is exactly what happened during the build, when the provider account
was out of credits. A transient 429 is retried twice; a sustained one fails
that risk's analysis and the review moves on.

**Q: Did you run it against the real model?** Yes — 19 live reviews on
synthetic data, measured: about 40 s, 18–25K tokens and under $0.001 per
review, every reply parsing first time. Code-checked parts were always right
(no invented entity, every quantity correct). The model's draft text had
slips — a wrong PO count, invented deadlines — which a human reads before
anything is sent. It also exposed six real problems, all fixed structurally
(chapter 17 §4.8). Be plain that accuracy was judged by reading, not by a
scored eval.

---

## 7. Engineering practice

**Q: Why test against a real database instead of mocks?**

Because the SQL *is* the business logic here. Mocking the cursor would verify
that Python maps tuple indices to dict keys while leaving the queries
unverified. Change `<=` to `<` in the low-stock predicate and every mock test
still passes; the real test fails immediately because the boundary item —
`Safety Gloves`, which exists in the seed data for exactly this purpose —
drops out. `conftest.py` derives a separate `ai_ops_test` database from my
credentials and never touches the configured one. Costs: Postgres in CI, and
about three seconds.

**Q: How are the database tests deterministic?**

Seed data designed as fixtures with dates relative to `CURRENT_DATE`. Since
"delayed" is defined against today, fixed dates would make derived metrics
drift daily — with relative dates Acme Robotics always has an average delay of
7.5 days and a max of 10. That lets me assert exact values including whole
ordered lists, which pins the supplier-ranking `ORDER BY` as a tested
contract rather than an accident.

**Q: Tell me about a hard bug.**

Twenty-one tests failed in a full run but passed individually, with 401s and
429s in tests unrelated to rate limiting. The cause was that `tests/` had no
`__init__.py`, so pytest loaded `conftest.py` as top-level `conftest` while the
test modules imported it as `tests.conftest` — the same file as two module
objects, with its setup running twice. The second run called `importlib.reload`
on my security module, creating a second `Limiter` while the route decorators
still held the first, so my reset fixture cleared the wrong one. Adding
`__init__.py` fixed the symptom; the real fix was removing the `reload`
entirely by making security config read the environment lazily instead of
binding at import. The lesson: "passes alone, fails in the suite" means shared
state — and the shared state might be a duplicate module.

**Q: What breaks in production that tests can't catch?**

The rate-limiter keying. It uses `request.client.host`, which behind Nginx is
`127.0.0.1` for every request unless uvicorn runs with `--proxy-headers
--forwarded-allow-ips=127.0.0.1`. Without those flags all visitors share one
bucket — the dashboard starts 429ing under light multi-user load and rate
limiting stops being a real control. `TestClient` talks to the app directly
with no proxy, so no test can see it. It's in the README and the Nginx example,
and it belongs in a post-deploy smoke check rather than documentation alone.

**Q: How would you scale this?**

Scaling is blocked by state, not compute. Rate-limit counters, Slack's
processed-event set, and the pending-approval dictionaries are all in process
memory, so a second worker gives everyone double the rate limit and makes the
approval gate fail intermittently — `approve` might land on a worker with no
pending entry. Reports are on local disk, so a second instance couldn't serve
a PDF the first generated. The order is Redis for rate limits, a
`pending_approvals` table, a bounded structure for event ids, S3 for reports —
and only then more workers. Adding instances first would add bugs, not
capacity.

---

## 8. The weaknesses — rehearse these

Interviewers reward candidates who know their own system's limits. Lead with
these.

**1. No agent evaluation.** I can't prove tool-selection accuracy. If the
model answers a delay-ranking question with the supplier scorecard, the answer
is confident and wrong and nothing notices. First thing I'd build: 20–30
question-to-expected-tool pairs, scheduled rather than per-commit, scored as a
pass rate.

**2. No observability on the agent.** Nothing logs which tool was called, how
long it took, or what it cost. One structured log line per run would close
most of the gap.

**3. In-memory state.** Rate limits, Slack dedupe, pending approvals. Resets on
restart, breaks with two workers. Also: `processed_event_ids` grows without
bound — a slow memory leak.

**4. Slack approval is self-approval** — the requester approves their own report, and Slack identity maps to no app role. (The agent-path bypass of the gate is fixed; §6.)

**5. Contract duplication.** The same data shape in the service dict, the
Pydantic model, and `types.ts`, with nothing linking them — a Pydantic rename
compiles fine and silently yields `undefined`. Fix: generate types from
OpenAPI.

**6. No token revocation.** Up to an 8-hour window on a stolen session.

**7. Untested areas.** Agent behaviour, report generation, and the frontend
(lint and build only). The Slack handler is now covered for routing, the
approval gate and dedupe, but not its error branch.

**8. No connection pooling, no pagination.** One connection per query; list
endpoints return everything.

**9. The briefing used to be labelled "AI Insights".** It's deterministic
derivation — the right engineering call, but the old label overstated it. The
redesign renamed it "Briefing — rule-derived" (appendix B 7.1).

---

## 9. Questions to ask them

Signals that you think about systems, not just code.

- How do you evaluate LLM features before shipping? Do you have an eval
  harness, or is it manual review?
- Where do you draw the line between a deterministic query and an agent?
- How do you handle human approval for AI-initiated actions — is there a
  standard pattern, or per-feature?
- What's your observability story for LLM calls specifically — tool selection,
  token spend, latency?
- How do you manage data governance when prompts go to a third-party inference
  provider?
- What does "forward deployed" mean day to day here — how much time with
  customers versus in the codebase?

---

## 10. Final self-test

Answer aloud, without notes. If you stumble, go back to the chapter.

| # | Question | Chapter |
|---|---|---|
| 1 | Draw the architecture, both paths to the service layer | 0 |
| 2 | State the low-stock, delayed-PO, and reorder rules exactly | 2 |
| 3 | Why is `date - date` an integer, and why are seed dates relative? | 2 |
| 4 | Explain the three PO populations and why they don't sum to the total | 3 |
| 5 | Why is the on-time denominator *delivered* POs? | 3 |
| 6 | Why is `recommended_order_quantity` computed in SQL? | 3 |
| 7 | Why `def` not `async def` on metrics routes? | 1, 5 |
| 8 | Explain the three-level auth dependency chain | 5, 11 |
| 9 | What does the lifespan handler create, and why `sys.executable`? | 5 |
| 10 | Why does `/auth/session` return 200 when nobody's logged in? | 6 |
| 11 | Name MCP's three calls; which one is the permission set? | 8 |
| 12 | How do two connections to one module yield two tool scopes? | 8 |
| 13 | What does the tool filter defend against — and not? | 8 |
| 14 | Why is a blocklist weaker than an allowlist here? | 8 |
| 15 | Trace a `/run-agent` request through all nine layers | 9 |
| 16 | Why can a tool failure produce a 200? | 9 |
| 17 | Which failure modes have no detection? | 9 |
| 18 | Name the five properties of `verify_slack_signature` | 10 |
| 19 | Why must the raw body be used for the signature? | 10 |
| 20 | Explain prepare → gate → commit and why the gate sits there | 10 |
| 21 | Why can't a static export hold a secret? | 11, 12 |
| 22 | Name each cookie attribute and the threat it addresses | 11 |
| 23 | Why validate JWT claims *after* signature verification? | 11 |
| 24 | Why is security config read lazily? | 11, 13 |
| 25 | Why `queryClient.clear()` on logout? | 12 |
| 26 | Why does the PDF need a blob URL? | 12 |
| 27 | Why a real database instead of mocks? | 13 |
| 28 | Explain the `tests/__init__.py` bug | 13 |
| 29 | What breaks with two uvicorn workers? | 14 |
| 30 | What's the most dangerous misconfiguration, and why can't tests catch it? | 14 |
| 31 | Add a metric end to end — name every file | 15 |
| 32 | What must change when adding a write tool? | 15 |
| 33 | Why does a third role force `is_operator` to split? | 15 |
| 34 | Name your three biggest weaknesses and the fix for each | 16 |

---

## 11. Checklist

- [ ] I can deliver the 90-second pitch without notes
- [ ] I can answer every question in §10 aloud
- [ ] I volunteer limitations before being asked
- [ ] I can defend MCP *and* name its costs in the same breath
- [ ] I can explain the auth change as a reasoned fix, not a tutorial follow
- [ ] I can describe the eval harness I'd build and justify each design choice
- [ ] I have questions prepared for them

**Back to:** [Study Guide Index](README.md) ·
[Glossary](appendix-a-glossary.md) ·
[Known Limitations](appendix-b-limitations.md)
