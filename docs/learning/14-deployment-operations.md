# Chapter 14 — Deployment & Operations

**Study time:** ~3 hours
**Prerequisites:** Chapters 5, 11, 13

---

## 1. Purpose

Everything so far assumed the code runs. This chapter covers **how it runs in
production**, why that topology was chosen, the two configuration details that
break things silently, and a debugging runbook.

> **Scope note.** This describes the deployment as documented in
> `docs/REFERENCE.md` and `deploy/nginx.conf.example`. Nothing in this chapter should
> be executed against a live server as part of studying it — the exercises are
> explicitly local.

---

## 2. The topology

```
                    ┌──────────────┐
   User browser ───►│ Cloudflare   │  DNS (aiops.moatazai.com)
                    └──────┬───────┘
                           ▼
                    ┌──────────────┐
                    │ Elastic IP   │  stable public address
                    └──────┬───────┘
                           ▼
   ┌───────────────────────────────────────────────────────┐
   │  AWS EC2 (Ubuntu)                                     │
   │                                                       │
   │   ┌─────────────────────────────────────────┐          │
   │   │ Nginx  :80 → :443                       │          │
   │   │  • TLS termination (Let's Encrypt)      │          │
   │   │  • serves frontend/out as static files  │          │
   │   │  • reverse proxy → 127.0.0.1:8000       │          │
   │   └──────────────┬──────────────────────────┘          │
   │                  ▼                                     │
   │   ┌─────────────────────────────────────────┐          │
   │   │ uvicorn (systemd: fastapi.service)      │          │
   │   │   127.0.0.1:8000  — NOT public          │          │
   │   │   ├── MCP subprocess (full tools)       │          │
   │   │   └── MCP subprocess (read-only tools)  │          │
   │   └──────────────┬──────────────────────────┘          │
   │                  ▼                                     │
   │   ┌─────────────────────────────────────────┐          │
   │   │ PostgreSQL  127.0.0.1:5432              │          │
   │   └─────────────────────────────────────────┘          │
   │                                                       │
   │   cron → run_weekly_operations_report.py → Slack      │
   │   reports/ on local disk                              │
   └───────────────────────────────────────────────────────┘
```

**A single box running everything.** Worth defending rather than apologising
for: one instance, no orchestration, no service mesh, a deploy you can reason
about completely. For a system with one operator and synthetic data, that is
the correct amount of infrastructure. The limits are real and named in §7.

### The process tree

```bash
pstree -p $(pgrep -f "uvicorn app.main" | head -1)
```

```
uvicorn(1234)
├── python(1235)   # app.mcp_server — full tool set
└── python(1236)   # app.mcp_server — read-only tool set
```

Both spawned by the lifespan handler (chapter 5), both dying with the parent.

---

## 3. Nginx

From `deploy/nginx.conf.example`:

```nginx
server {
    listen 443 ssl http2;
    server_name aiops.example.com;

    ssl_certificate     /etc/letsencrypt/live/aiops.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/aiops.example.com/privkey.pem;

    root /var/www/aiops;      # the Next.js static export
    index index.html;

    location /_next/static/ {
        add_header Cache-Control "public, max-age=31536000, immutable";
    }

    location / {
        try_files $uri $uri/ /index.html;
        add_header Cache-Control "no-cache";
    }

    location ~ ^/(api/|auth/|run-agent|generate-report|generate-operations-report|reports/|slack/events|docs|openapi.json) {
        proxy_pass http://127.0.0.1:8000;

        proxy_set_header Host              $host;
        proxy_set_header X-Real-IP         $remote_addr;
        proxy_set_header X-Forwarded-For   $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        proxy_read_timeout 120s;    # the agent calls an LLM
    }
}
```

Five things doing real work (the fifth is at the end):

**1. Same origin for frontend and API.** This is what makes
`SameSite=Strict` cookies work with no CORS exception, and why
`ALLOWED_ORIGINS` can be empty in production. If the API lived on
`api.aiops.…`, it would be a *different site* and the Strict cookie wouldn't
be sent.

**2. `X-Forwarded-For` / `X-Real-IP`.** Without these, the backend sees only
Nginx. Necessary but **not sufficient** — see §4.

**3. `proxy_read_timeout 120s`.** Default is 60s. Agent requests make one or
more LLM round trips (chapter 9); a slow one would otherwise be cut off as a
504.

**4. Port 8000 is never exposed.** The security group permits 80/443 only.
uvicorn binds `127.0.0.1`, so even a misconfigured firewall wouldn't expose
it. Two layers.

**5. Cache headers.** Without any, browsers cache by guesswork. On the
redesign's deploy day that kept visitors on the old page, and one browser
even answered `/auth/session` with a cached HTML page, which left the
dashboard looping (appendix B 7.12). Now HTML is `no-cache` (always
revalidated), hashed build files under `/_next/static/` are cached for a
year, and every API response carries `Cache-Control: no-store` from FastAPI.

---

## 4. The two configuration details that silently break things

These are the "works locally, broken in production" class — the most valuable
thing in this chapter.

### 4.1 uvicorn proxy flags

```ini
# /etc/systemd/system/fastapi.service
ExecStart=/home/ubuntu/ai-operations-automation-agent/venv/bin/python -m uvicorn app.main:app \
    --host 127.0.0.1 --port 8000 \
    --proxy-headers --forwarded-allow-ips=127.0.0.1
```

**Why it matters.** `slowapi`'s `get_remote_address` reads
`request.client.host`. Behind Nginx that is `127.0.0.1` for **every request**
unless uvicorn is told to trust the forwarded headers.

**Symptom if missing:** all visitors share one rate-limit bucket. Three people
loading the dashboard (6 requests each) plus a few agent calls starts
returning `429` to everyone, and rate limiting is useless as a security
control because one attacker and all legitimate users are the same key.

**Why tests can't catch it:** `TestClient` talks to the app directly with no
proxy. This is a deployment-shaped bug, which is exactly why it belongs in a
post-deploy smoke check rather than in documentation alone.

`--forwarded-allow-ips=127.0.0.1` is the security half: only trust forwarded
headers from the local proxy. Trusting them from anywhere would let a client
spoof `X-Forwarded-For` and bypass rate limits entirely.

### 4.2 `COOKIE_SECURE`

```python
def cookie_secure() -> bool:
    return os.getenv("COOKIE_SECURE", "true").lower() != "false"
```

Must be `true` (or unset) in production, `false` only for local HTTP.

**The good news:** it fails *safe*. Forgetting it in production leaves the
default `true`, which is correct. The failure mode is the reverse — setting
`false` in production would let the session cookie travel over plain HTTP.

**Symptom if wrongly `true` locally:** login appears to succeed (200, cookie
set) but every subsequent request is 401, because the browser won't send a
`Secure` cookie over `http://localhost`. Confusing, and a very common
first-run problem.

---

## 5. Environment and secrets

`.env` on the server, read by `load_dotenv()`, never committed:

| Variable | Purpose | Consequence if wrong |
|---|---|---|
| `DATABASE_URL` | Postgres connection; passed explicitly to both MCP subprocesses | `ValueError` at first query |
| `JWT_SECRET` | Session signing | Login returns `503`; changing it invalidates all sessions |
| `AUTH_USERNAME` / `AUTH_PASSWORD_HASH` | Operator account | Cannot log in |
| `DEMO_USERNAME` / `DEMO_PASSWORD_HASH` | Read-only account | Demo disabled (blank = off) |
| `PUBLIC_DEMO` | `true` = passwordless read-only guest, who may also generate the operations report | Default `false`: visitors see the login screen |
| `SESSION_TTL_MINUTES` | Session lifetime (480) | — |
| `COOKIE_SECURE` | HTTPS-only cookie | §4.2 |
| `APP_API_KEY` | Service credential | Cron/scripts get 401 |
| `ALLOWED_ORIGINS` | CORS allowlist | Cross-origin dev blocked |
| `SLACK_BOT_TOKEN` / `SLACK_SIGNING_SECRET` | Slack | Webhook 403s; uploads fail |
| `HF_TOKEN` / `OPENAI_API_KEY` | LLM provider | Agent 500s; risk reviews complete with reasoning `unavailable` |
| `LLM_MODEL` | LiteLLM model id for both agents (blank = `huggingface/openai/gpt-oss-20b`, router-chosen provider) | A bad id fails every model call with a 400, which is not retried |
| `SLACK_OPS_CHANNEL` *(Phase 2)* | Channel for risk review notifications | Blank = off: no notification action is ever proposed |
| `RISK_REVIEW_MAX_RISKS` *(Phase 2)* | Risks the model analyses per review (5) | — |
| `RISK_REVIEW_TIMEOUT_SECONDS` *(Phase 2)* | Review time budget (90) | Above Nginx's 120 s, the browser gets a 504 while the review keeps running |

`.env.example` is the committed, commented reference — it contains no values.

**Rotation consequences worth knowing:**

- `JWT_SECRET` → every active session is invalidated immediately (there's no
  key-rotation window, so this is a hard logout for everyone)
- `APP_API_KEY` → cron scripts fail until updated
- `SLACK_SIGNING_SECRET` → all Slack events 403 until updated in both places

**Secrets live in a file on disk.** Appropriate for one instance; AWS Secrets
Manager or SSM Parameter Store is the next step, and would also give rotation
and an audit trail.

---

## 6. systemd and the deploy sequence

```bash
sudo systemctl status fastapi
sudo systemctl restart fastapi
sudo journalctl -u fastapi -f
```

What systemd buys: restart on crash, start on boot, centralised logs via
journald, and a single place for the environment.

### Deploy order matters

```
1. git pull
2. pip install -r requirements.txt          (if changed)
3. psql -f app/database/schema.sql          ← ONLY on a fresh DB. Destructive.
   psql -f app/database/migrations/001_agent_tables.sql   ← existing DB: adds the
                                               Phase 2 tables, non-destructive, idempotent
4. cd frontend && npm ci && npm run build
5. copy frontend/out → /var/www/aiops
6. sudo systemctl restart fastapi           ← respawns both MCP subprocesses
7. sudo nginx -t && sudo systemctl reload nginx   (only if config changed)
8. smoke test (§8)
```

Step 3 is flagged because `schema.sql` **drops and recreates** every table —
since Phase 2, nine of them, including the audit trail. It belongs in initial
provisioning, not in a routine deploy.

**Upgrading an existing database to Phase 2** uses the migration instead:

```bash
pg_dump "$DATABASE_URL" > backup_before_phase2.sql      # always, first
psql "$DATABASE_URL" -v ON_ERROR_STOP=1 -f app/database/migrations/001_agent_tables.sql
```

`001_agent_tables.sql` only creates what's missing (`CREATE TABLE IF NOT
EXISTS`, `CREATE INDEX IF NOT EXISTS`), never drops or alters a table, runs in
one transaction, and needs PostgreSQL 11+. `tests/test_migrations.py` applies
it into a throwaway schema and asserts it produces **exactly** the agent tables
`schema.sql` does — columns, constraints, indexes, trigger — so the two can't
drift; it also checks it's idempotent and keeps existing rows. Breaking one
CHECK constraint in the migration fails that test (verified).

What it isn't: a migration *system*. There's no version table recording what
has been applied and no runner — the operator applies the file by hand. One
file doesn't justify Alembic; the second schema change probably does.

Step 6 causes a brief outage: uvicorn stops, both MCP subprocesses die, the new
process starts and re-handshakes. Seconds, and acceptable for a single
instance. Zero-downtime would need two instances behind a load balancer, which
in turn requires fixing the in-memory state (§7).

### CI stops before deploy

`.github/workflows/tests.yml` runs backend tests and a frontend lint/build. It
does **not** deploy — deployment is manual. For a single-instance portfolio
project that's a reasonable boundary; the honest next step is a workflow that
builds the frontend, rsyncs it, and restarts the service on a tagged release.

---

## 7. Scaling limits — know these precisely

The system is correct on **one instance, one worker**. Here's exactly what
breaks beyond that, and why.

### What breaks with more than one uvicorn worker

| State | File | Failure |
|---|---|---|
| Rate-limit counters | `security.py` (in-memory) | Each worker has its own → N× the limit |
| `processed_event_ids` | `main.py` | Slack duplicates processed once per worker |
| `pending_reports` + friends | `main.py` | `approve` may hit a worker with no pending state → "nothing to approve" |

That third row is the user-visible one: the approval gate would fail
intermittently and inexplicably.

### What breaks with more than one instance

Everything above, plus:

- **`reports/` is local disk** — instance A can't serve a PDF instance B
  generated (chapter 4)
- **Two instances = four MCP subprocesses** — fine, just memory
- **Cron would run twice** unless pinned to one instance

### The fix order, if scaling were needed

1. Redis-backed rate limiting (slowapi supports it — a config change)
2. `pending_approvals` table in Postgres (also fixes persistence, expiry, and
   the audit trail — chapter 10 §7)
3. Bounded/TTL structure or Redis for `processed_event_ids`
4. S3 for reports
5. Then, and only then, multiple workers or instances

**The right answer to "how would you scale this?"** is that scaling is
blocked by in-memory state, not by compute — and fixing the state is the
prerequisite, not adding instances.

### Other operational gaps

- **Nothing prunes `reports/`.** It grows indefinitely.
- **`processed_event_ids` grows indefinitely** — slow memory leak.
- **No backups mentioned** in the deployment docs. For synthetic demo data
  that's survivable; it would not be otherwise.
- **The health check is shallow** — `GET /` proves the process answers, not
  that Postgres or the MCP subprocesses are alive. A `/health` doing
  `SELECT 1` plus an MCP liveness check would be genuinely useful for
  monitoring.
- **CloudWatch covers infrastructure** (CPU, network, instance health) but
  there is **no application-level monitoring**: no error rate, no latency
  percentiles, no agent tool-call metrics (chapter 9 §6).

---

## 8. Post-deploy smoke test

This is the sequence that was actually run to verify the auth refactor
locally, and it's the right shape for a post-deploy check. Run it against a
**local** server when studying.

```bash
B=http://127.0.0.1:8000

# 1. process is up
curl -s -o /dev/null -w "%{http_code}\n" $B/                      # expect 200

# 2. protected endpoints are protected
curl -s -o /dev/null -w "%{http_code}\n" $B/api/metrics/low-stock-items   # expect 401

# 3. anonymous session probe works
curl -s $B/auth/session                                            # {"authenticated":false,...}

# 4. wrong password rejected
curl -s -o /dev/null -w "%{http_code}\n" -X POST $B/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"operator","password":"wrong"}'                  # expect 401

# 5. login works and sets a cookie
curl -s -c /tmp/cj.txt -X POST $B/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"username":"operator","password":"REDACTED"}'

# 6. the cookie is HttpOnly
grep -i aiops_session /tmp/cj.txt                                  # line prefixed #HttpOnly_

# 7. authenticated read returns data
curl -s -b /tmp/cj.txt $B/api/metrics/top-delayed-suppliers | head -c 200

# 8. service credential works without a cookie
curl -s -H "X-API-Key: $APP_API_KEY" -o /dev/null -w "%{http_code}\n" \
  $B/api/metrics/low-stock-items                                   # expect 200

# 9. logout invalidates
curl -s -b /tmp/cj.txt -c /tmp/cj.txt -X POST $B/auth/logout > /dev/null
curl -s -b /tmp/cj.txt -o /dev/null -w "%{http_code}\n" $B/api/metrics/low-stock-items  # expect 401

# 10. rate limiting returns Retry-After
for i in $(seq 1 12); do
  curl -s -o /dev/null -w "%{http_code} " -X POST $B/auth/login \
    -H 'Content-Type: application/json' -d '{"username":"x","password":"y"}'
done; echo
curl -s -D - -o /dev/null -X POST $B/auth/login \
  -H 'Content-Type: application/json' -d '{"username":"x","password":"y"}' \
  | grep -iE "^(HTTP|retry-after)"

rm -f /tmp/cj.txt
```

Step 6 is the one people skip and shouldn't — it's the direct verification
that the session is unreachable from JavaScript.

**The step this doesn't cover:** whether rate limits are keyed per client IP
(§4.1). To check that you need two different source addresses hitting the
deployed instance. That's the gap worth closing with a real monitoring check.

---

## 9. Debugging runbook

| Symptom | Likely cause | Confirm | Fix |
|---|---|---|---|
| App won't start, `FileNotFoundError: 'python'` | MCP `command` not `sys.executable` | startup log | already fixed; verify `app/main.py` |
| App won't start, DB error | `DATABASE_URL` wrong/Postgres down | `journalctl -u fastapi -n 50` | fix env / `systemctl start postgresql` |
| Login 200 but everything 401 | `COOKIE_SECURE=true` over HTTP | DevTools → cookie not sent | `COOKIE_SECURE=false` locally only |
| Login returns 503 | `JWT_SECRET` unset | log: "JWT_SECRET is not configured" | set it |
| All users get 429 | missing `--proxy-headers` | all requests log as 127.0.0.1 | add uvicorn flags |
| Everyone logged out after deploy | `JWT_SECRET` changed | — | expected; rotate deliberately |
| Agent 500s | provider down / `HF_TOKEN` invalid | `journalctl` traceback | check provider + key |
| Agent 500s with `model_not_supported` | a pinned `:provider` no longer serves the model | the router's 400 in the traceback | clear `LLM_MODEL` or pin another provider |
| Reviews `partial`, `RateLimitError` in the log | provider throttling past the two retries | `risk_analysis_failed` audit events | wait, or change `LLM_MODEL` |
| Agent hangs then fails | MCP subprocess died | `pstree` shows <2 children | `systemctl restart fastapi` |
| Agent answers but numbers look wrong | **wrong tool selected** | nothing logs it | chapter 9 ex. 2 — add logging |
| Slack 403 | signing secret mismatch / clock skew >5 min | log + `timedatectl` | fix secret / NTP |
| Slack "no pending report" | restart between request and approve | uptime | re-request; persist state |
| Report PDF won't display | 401 on `/reports/...` or blob revoked | DevTools → Network | check session |
| Dashboard empty, no error | all six queries returned `[]` | query Postgres directly | re-seed |
| Disk filling | `reports/` never pruned | `du -sh reports/` | prune old files |

### Where to look first

```bash
sudo journalctl -u fastapi -n 100 --no-pager     # app errors, tracebacks
sudo journalctl -u fastapi -f                    # follow live
sudo tail -f /var/log/nginx/error.log            # proxy / TLS issues
pstree -p $(pgrep -f "uvicorn app.main" | head -1)   # MCP subprocesses alive?
cat cron.log                                      # weekly report job
psql "$DATABASE_URL" -c "select count(*) from purchase_orders;"
```

Since the Slack payload-logging fix (chapter 10), logs contain **metadata
only** — event type, id, channel. No message text, no Slack user ids. Good for
privacy; it does mean you can't reconstruct what a user asked from logs alone.

---

## 10. Engineering decisions & trade-offs

**Single EC2 instance.** Simple, cheap, completely comprehensible; a deploy is
`git pull` plus a restart. Costs: single point of failure, no horizontal
scaling (blocked by in-memory state anyway), brief restart outage. Correct for
the actual requirements.

**Static export served by Nginx.** No Node process to supervise, patch, or
monitor; the frontend can't crash. Forces cookie auth (chapter 11) and gives
up SSR.

**systemd rather than Docker.** Fewer moving parts on one box, direct
journald integration, no image registry. Costs: no dependency isolation, less
reproducible environment, no trivial local parity. Docker would pay off the
moment there were two services or two environments — and PostgreSQL 16 is
already pinned in CI via a container, so the parity argument is half-made.

**Cloudflare in front of an Elastic IP.** DNS, optional DDoS protection, and
the IP stays stable across instance replacement.

**Manual deploy.** Appropriate for one instance with one operator;
automation's payoff rises with deploy frequency and with the cost of a
mistake.

---

## 11. Exercises

All local. Do not touch a live server.

1. **Observe the process tree.** Start the app locally, run `pstree`, confirm
   two MCP children. Kill one (`kill <pid>`), then make an agent request and
   observe the failure. Restart.

2. **Run the smoke test.** Execute §8 against your local server. Confirm every
   expected status, especially step 6's `#HttpOnly_` prefix.

3. **Reproduce the `COOKIE_SECURE` trap.** Set `COOKIE_SECURE=true` locally,
   restart, and try logging in through the browser over `http://`. Observe
   login succeeding while subsequent requests 401. Explain exactly why.
   **Revert.**

4. **Demonstrate the proxy-header problem.** Put a local Nginx in front of the
   app and run uvicorn *without* `--proxy-headers`. Log
   `request.client.host` in a middleware and confirm every request shows
   `127.0.0.1`. Add the flags and confirm the real address appears.

5. **Prove the restart outage.** With the app running, `systemctl restart`
   (or kill and relaunch) while looping `curl /`. Measure the window of failed
   requests. Then reason about what would make it zero.

6. **Simulate the multi-worker bug.** Run
   `uvicorn app.main:app --workers 2`, then use the Slack flow (or forged
   signed requests, chapter 10) to request a report and approve it several
   times. Observe intermittent "There is no pending report to approve."
   Explain which state caused it.

7. **Write a real health check.** Add `GET /health` that runs `SELECT 1` and
   verifies `app.state.mcp_server` is set, returning `503` with a reason if
   either fails. Explain why this is more useful to a monitor than `GET /`.

8. **Build the deploy script.** Write `deploy.sh` encoding §6's order, with a
   guard that refuses to run `schema.sql` unless `--first-run` is passed, and
   the §8 smoke test at the end.

---

## 12. Interview questions

**Q: Walk me through your production deployment.**

A: A single EC2 Ubuntu instance. Cloudflare handles DNS to an Elastic IP;
Nginx terminates TLS with a Let's Encrypt certificate and does two jobs —
serving the Next.js static export directly from disk, and reverse-proxying API
paths to uvicorn on `127.0.0.1:8000`. uvicorn runs under systemd so it
restarts on crash and starts on boot, and it spawns the two MCP subprocesses
at startup via the lifespan handler. PostgreSQL is local. Port 8000 is never
exposed — uvicorn binds loopback and the security group only allows 80 and
443. Keeping the frontend and API on one origin is deliberate: it's what lets
the session cookie be `SameSite=Strict` with no CORS exception.

**Q: What's the most dangerous misconfiguration here?**

A: Running uvicorn without `--proxy-headers --forwarded-allow-ips=127.0.0.1`.
Rate limits are keyed on `request.client.host`, and behind Nginx that's
`127.0.0.1` for every request unless uvicorn is told to trust the forwarded
headers. So all visitors collapse into one bucket — the dashboard starts
throwing 429s under light multi-user load, and rate limiting stops being a
real security control because an attacker and every legitimate user share the
same key. It's especially nasty because `TestClient` talks to the app
directly, so no test can catch it. The `forwarded-allow-ips` half matters too:
trusting those headers from anywhere would let a client spoof
`X-Forwarded-For` and bypass limits entirely.

**Q: How would you scale this?**

A: The honest answer is that scaling is blocked by state, not compute. Rate
limit counters, Slack's processed-event set, and the pending-approval
dictionaries all live in process memory, so a second worker gives everyone
double the rate limit and makes the Slack approval gate fail intermittently —
`approve` might land on a worker with no pending entry. Reports are on local
disk, so a second instance couldn't serve a PDF the first one generated. So
the order is: Redis-backed rate limiting, a `pending_approvals` table in
Postgres, a bounded structure for the event ids, S3 for reports — and only
then multiple workers or instances behind a load balancer. Adding instances
first would introduce bugs, not capacity.

**Q: Your deploy has downtime. Does that matter?**

A: A few seconds while uvicorn restarts and the MCP subprocesses re-handshake.
For an internal dashboard with one operator, no. Zero-downtime would mean two
instances behind a load balancer with rolling restarts, which requires fixing
the in-memory state first — so it's not an independent change. I'd rather
name it as a known, bounded cost than build out orchestration the requirements
don't justify.

**Q: Why systemd and not Docker?**

A: Fewer moving parts on a single box — no image registry, no build step in
the deploy path, and journald integration for free. The costs are real: no
dependency isolation, a less reproducible environment, and no trivial local
parity. Docker starts paying off with a second service or a second
environment, and I'd note that CI already pins PostgreSQL 16 via a service
container, so half the parity argument is already made. If I were adding a
Redis dependency for the scaling work, I'd containerise at the same time.

**Q: What's missing operationally?**

A: Application-level monitoring. CloudWatch covers CPU, network and instance
health, but nothing tracks error rates, latency percentiles, or — most
importantly — agent behaviour: which tool was chosen, how long the LLM call
took, how many tokens were spent. There's also no real health check; `GET /`
only proves the process answers, not that Postgres or the MCP subprocesses are
alive. And nothing prunes the reports directory or the Slack event-id set, so
both grow without bound. The cheapest high-value additions are a `/health`
that checks dependencies and one structured log line per agent run.

---

## 13. Checklist

- [ ] I can draw the full production topology from memory
- [ ] I can explain why frontend and API share an origin
- [ ] I can explain the uvicorn proxy flags and the exact symptom of omitting them
- [ ] I can explain why tests can't catch that bug
- [ ] I can explain `COOKIE_SECURE` in both directions, including which fails safe
- [ ] I can state the deploy order and why `schema.sql` isn't part of it
- [ ] I can name three things that break with two workers, and which is user-visible
- [ ] I can give the correct fix order for scaling and explain why state comes first
- [ ] I can run the smoke test and say what each step verifies
- [ ] I can use the runbook to diagnose at least six symptoms
- [ ] I know what `journalctl` will and won't show me after the logging fix

**Next:** [Chapter 15 — Extending the System](15-extending.md)
