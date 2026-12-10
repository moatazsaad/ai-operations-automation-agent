# Chapter 11 — Security Architecture

**Study time:** ~5 hours
**Prerequisites:** Chapters 5, 6; HTTP cookies; basic crypto vocabulary

---

## 1. Purpose

This chapter covers the authentication and authorization system in
`app/security.py` and `app/routers/auth.py` — and, more usefully, **why the
previous design was wrong**, because that reasoning is the most transferable
thing in the project.

### The problem, stated precisely

The dashboard is a Next.js **static export**:

```ts
// frontend/next.config.ts
output: "export"
```

That means a folder of HTML/CSS/JS served by Nginx, with **no Node server at
runtime**. From that single fact, everything follows:

> A static browser bundle cannot hold a secret. Anything the frontend needs is
> compiled into public JavaScript at build time and is readable in DevTools.

The earlier design did this:

```ts
// the OLD api.ts — removed
const API_KEY = process.env.NEXT_PUBLIC_API_KEY ?? "";
headers: { "X-API-Key": API_KEY }
```

Two distinct failures:

1. **It wasn't a secret.** `NEXT_PUBLIC_*` is inlined at build time. Anyone
   could read it from the Network tab or the bundle. It provided the
   *appearance* of authentication.
2. **It was the same key that guarded server-side automation.** `APP_API_KEY`
   protected the cron/service path *and* was shipped to browsers — so reading
   the bundle granted operator-level access to everything.

### The fix

**Never give the browser a credential it has to store.** Instead, give it a
cookie the browser holds and JavaScript cannot read:

```
POST /auth/login  →  Set-Cookie: aiops_session=<JWT>; HttpOnly; Secure; SameSite=Strict
```

The token is in the cookie jar, not in the bundle, not in `localStorage`, not
reachable by script. And it requires no Node server — so the static-export +
Nginx + systemd topology is unchanged.

---

## 2. Prerequisite knowledge

- Cookies and their attributes: `HttpOnly`, `Secure`, `SameSite`, `Max-Age`
- JWT structure: `header.payload.signature` — **signed, not encrypted**
- Password hashing: salt, work factor, why not SHA-256 alone
- Timing attacks and constant-time comparison
- CSRF and XSS, and which one `HttpOnly` addresses
- 401 vs 403 (chapter 6)

---

## 3. The trust model

Four tiers, in descending privilege:

| Tier | Credential | May do | Where enforced |
|---|---|---|---|
| **Service** | `X-API-Key: $APP_API_KEY` | everything an operator can | `optional_principal` |
| **Operator** | session cookie, `role=operator` | all reads + report generation | `require_operator` |
| **Demo** | session cookie, `role=demo` | reads, view reports, ask the agent (read-only tools) | `require_operator` rejects writes |
| **Anonymous** | none | `GET /`, `POST /auth/login`, `/auth/session`, `/docs` | — |

Plus a **separate, orthogonal** path: Slack, authenticated by HMAC signature
(chapter 10). Slack identity does not map onto these roles.

```mermaid
graph TB
    R[Incoming request] --> K{X-API-Key valid?}
    K -->|yes| SVC[Principal subject=service<br/>role=operator]
    K -->|no| C{session cookie present<br/>and JWT verifies?}
    C -->|no| ANON[Principal = None]
    C -->|yes| ROLE[Principal from JWT claims<br/>role = operator or demo]

    SVC --> AUTHD[require_authenticated: pass]
    ROLE --> AUTHD
    ANON --> R401[401 Authentication required]

    AUTHD --> OP{require_operator?}
    OP -->|role == operator| PASS[proceed]
    OP -->|role == demo| R403[403 not available to<br/>the read-only demo account]
```

### The dependency chain

```python
# app/security.py
def optional_principal(
    session: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
    provided_key: str | None = Security(_api_key_header),
) -> Principal | None:
    if _is_service_caller(provided_key):
        return Principal(subject="service", role=ROLE_OPERATOR)
    if session:
        return principal_from_token(session)
    return None


def require_authenticated(principal: Principal | None = Depends(optional_principal)) -> Principal:
    if principal is None:
        raise HTTPException(status_code=401, detail="Authentication required")
    return principal


def require_operator(principal: Principal = Depends(require_authenticated)) -> Principal:
    if not principal.is_operator:
        raise HTTPException(
            status_code=403,
            detail="This action is not available to the read-only demo account",
        )
    return principal
```

Three functions, composed. Note the ordering inside `optional_principal`: the
**service key is checked first**, so a service caller never needs a cookie.
And note `optional_principal` returns `None` rather than raising — that's what
lets `GET /auth/session` answer "not logged in" with a 200 (chapter 6).

`Principal` is a frozen dataclass — immutable, so a handler can't mutate its
own authorization:

```python
@dataclass(frozen=True)
class Principal:
    subject: str
    role: str

    @property
    def is_operator(self) -> bool:
        return self.role == ROLE_OPERATOR
```

---

## 4. Password hashing

```python
_HASH_SCHEME = "pbkdf2_sha256"
_DEFAULT_ITERATIONS = 390_000

def hash_password(password: str, iterations: int = _DEFAULT_ITERATIONS) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return "{}${}${}${}".format(
        _HASH_SCHEME, iterations,
        base64.b64encode(salt).decode("ascii"),
        base64.b64encode(digest).decode("ascii"),
    )
```

Stored format: `pbkdf2_sha256$390000$<b64 salt>$<b64 hash>`.

Four properties:

| Property | Why |
|---|---|
| **PBKDF2-HMAC-SHA256** | Deliberately slow key derivation, not a fast hash |
| **390,000 iterations** | Work factor — each guess costs ~100 ms of CPU |
| **16-byte random salt per password** | Defeats rainbow tables; identical passwords hash differently |
| **Iterations stored in the hash** | The work factor can be raised later without invalidating old hashes |

**Why not plain SHA-256?** It's designed to be *fast* — billions of guesses
per second on a GPU. Password hashing wants the opposite.

**Why stdlib `hashlib` rather than bcrypt/argon2?** No extra dependency, and
PBKDF2 is FIPS-approved and well understood. Argon2id is the modern
recommendation (memory-hard, so it resists GPU/ASIC attacks better), and that
would be the upgrade if adding a dependency were acceptable. The stored format
already carries its scheme name, so a migration is straightforward: verify
against the old scheme, re-hash on successful login.

### Verification fails closed

```python
def verify_password(password: str, stored_hash: str) -> bool:
    try:
        scheme, raw_iterations, raw_salt, raw_digest = stored_hash.split("$")
        if scheme != _HASH_SCHEME:
            return False
        expected = base64.b64decode(raw_digest)
        candidate = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"),
            base64.b64decode(raw_salt), int(raw_iterations),
        )
    except (ValueError, TypeError):
        logger.warning("AUTH password hash is malformed; rejecting login")
        return False

    return hmac.compare_digest(candidate, expected)
```

A malformed hash in config → `False`, not a crash and never a pass. Four
parametrised tests cover empty string, garbage, a non-numeric iteration count,
and an unknown scheme. `hmac.compare_digest` is constant-time.

### Generating a hash

```bash
python -m scripts.hash_password
```

Reads the password via `getpass` (so it never enters shell history), confirms
it, prints the hash. The plaintext is never written anywhere.

---

## 5. Credential checking, and the timing question

```python
def authenticate_credentials(username: str, password: str) -> Principal | None:
    matched: Principal | None = None
    for account_username, account_hash, role in _configured_accounts():
        if not account_username or not account_hash:
            continue
        username_ok = hmac.compare_digest(username, account_username)
        password_ok = verify_password(password, account_hash)
        if username_ok and password_ok and matched is None:
            matched = Principal(subject=account_username, role=role)

    return matched
```

The unusual bit: it **does not short-circuit**. Even after a username
mismatch, `verify_password` still runs. The docstring says why:

> Every configured account is checked even after a username mismatch, so the
> response time doesn't reveal which usernames exist.

A naive implementation returns immediately on unknown username (fast) but
performs 390,000 PBKDF2 iterations for a known one (slow ~100 ms) — a
trivially measurable oracle for enumerating valid usernames. Running both
hashes unconditionally flattens that.

**Is it perfectly constant-time?** No — `verify_password` returns early if
the scheme doesn't match, and loop cost scales with the number of configured
accounts. But the dominant cost (two PBKDF2 derivations) is incurred
regardless of input, which closes the practically exploitable gap. Being able
to state both the intent *and* the residual imprecision is the right level of
honesty.

Paired with identical error messages:

```python
raise HTTPException(status_code=401, detail="Invalid username or password")
```

and a test asserting it:

```python
def test_login_error_does_not_reveal_whether_the_user_exists(client):
    wrong_password = _login(client, OPERATOR_USERNAME, "not-the-password")
    unknown_user = _login(client, "nobody", "not-the-password")
    assert wrong_password.json()["detail"] == unknown_user.json()["detail"]
```

---

## 6. Session tokens

```python
def issue_session_token(principal: Principal) -> str:
    secret = jwt_secret()
    if not secret:
        raise RuntimeError("JWT_SECRET is not configured; cannot issue sessions")

    now = dt.datetime.now(dt.timezone.utc)
    payload = {
        "sub": principal.subject,
        "role": principal.role,
        "iat": now,
        "exp": now + dt.timedelta(minutes=session_ttl_minutes()),
    }
    return jwt.encode(payload, secret, algorithm=JWT_ALGORITHM)   # HS256
```

HS256 (HMAC-SHA256) — symmetric, since one service both issues and verifies.
RS256 would matter only if a separate service needed to verify without being
able to mint.

### Verification is where the care goes

```python
def principal_from_token(token: str) -> Principal | None:
    secret = jwt_secret()
    if not secret or not token:
        return None

    try:
        claims = jwt.decode(token, secret, algorithms=[JWT_ALGORITHM], leeway=JWT_CLOCK_LEEWAY)
    except jwt.PyJWTError:
        return None

    role = claims.get("role")
    subject = claims.get("sub")
    if role not in (ROLE_OPERATOR, ROLE_DEMO) or not subject:
        return None

    return Principal(subject=subject, role=role)
```

Three defences:

1. **`algorithms=[JWT_ALGORITHM]`** — an explicit allowlist. Without it, a
   library may honour the token's own `alg` header, enabling the classic
   `alg: none` forgery and RS256→HS256 confusion attacks. **This is the single
   most important line in JWT verification.**
2. **`jwt.decode` validates `exp`** (and `iat`) automatically; expiry →
   `PyJWTError` → `None`. `JWT_CLOCK_LEEWAY` (10 s) tolerates a wall clock
   that steps backwards. Without it, a token issued a moment ago could have
   an `iat` slightly in the future and be rejected as "not yet valid", so a
   user who had just signed in got a 401. WSL2 and NTP corrections both
   step clocks like this. It showed up as two API tests failing about 1 run
   in 10, and was reproduced (`ImmatureSignatureError` at login cycle 263)
   before the fix and not after (0 in 1,500). The cost: every session lives
   up to 10 s longer than `SESSION_TTL_MINUTES`.
3. **Claims are validated after decoding.** A correctly-signed token with
   `role: "superadmin"` is rejected. This matters: signature validity only
   proves *we* issued it, not that its contents are sane. A test covers it:

```python
def test_token_with_an_unknown_role_is_rejected():
    sneaky = jwt.encode({"sub": ..., "role": "superadmin", "exp": ...},
                        security.jwt_secret(), algorithm=JWT_ALGORITHM)
    assert principal_from_token(sneaky) is None
```

**JWTs are signed, not encrypted.** Anyone with the cookie can base64-decode
it and read `sub`, `role`, `iat`, `exp`. That's fine — there's nothing
sensitive in there — but never put secrets in a JWT payload.

---

## 7. The cookie

```python
def session_cookie_kwargs(max_age_seconds: int | None = None) -> dict:
    return {
        "key": SESSION_COOKIE_NAME,     # "aiops_session"
        "httponly": True,
        "secure": cookie_secure(),
        "samesite": "strict",
        "path": "/",
        **({"max_age": max_age_seconds} if max_age_seconds is not None else {}),
    }
```

| Attribute | Protects against |
|---|---|
| `HttpOnly` | **XSS exfiltration** — `document.cookie` cannot read it |
| `Secure` | Network interception — HTTPS only |
| `SameSite=Strict` | **CSRF** — third-party sites can't make the browser send it |
| `Path=/` | Scope: sent to all endpoints |
| `Max-Age` | Bounded lifetime (default 480 min = 8 h) |

**One function, used for both set and delete.** That's not tidiness — it's
correctness:

```python
response.delete_cookie(**session_cookie_kwargs())
```

A browser matches a deletion against name + domain + path. Delete with
different flags and the original cookie **survives**, so logout would silently
fail. Sharing the builder makes that impossible.

### `COOKIE_SECURE=false` for local development

```python
def cookie_secure() -> bool:
    return os.getenv("COOKIE_SECURE", "true").lower() != "false"
```

Defaults to `true`; must be explicitly `"false"` to relax. Needed for local
HTTP, since a `Secure` cookie is never sent over `http://`. The dangerous
case — forgetting it in production — fails *safe*: the default is secure, and
a misconfiguration would break login rather than silently downgrade it.
`tests/conftest.py` sets it false because `TestClient` speaks plain HTTP.

### CSRF: why `SameSite=Strict` is sufficient here

The classic cookie-auth vulnerability: `evil.com` submits a form to your API;
the browser attaches your cookie; the action executes.

`SameSite=Strict` instructs the browser not to send the cookie on *any*
cross-site request, which closes it. Two reinforcing factors:

- The API accepts JSON bodies; a cross-origin `fetch` with
  `Content-Type: application/json` requires a CORS preflight, and
  `ALLOWED_ORIGINS` doesn't include attacker origins.
- `allow_credentials=True` forbids a wildcard origin, so the allowlist must be
  explicit (chapter 5).

**What `Strict` costs:** the cookie isn't sent when following a link from
another site, so a user clicking a link to the dashboard from email or Slack
arrives logged out and must sign in again. `Lax` would fix that for top-level
GET navigations while still blocking cross-site POSTs. For a dashboard with no
deep-link flows, `Strict` is the right trade; it's worth knowing it *is* a
trade.

**No CSRF token.** Correct given `SameSite=Strict` plus a JSON-only API. If
`Lax` were adopted, or form-encoded bodies accepted, a token would become
necessary.

---

## 8. Rate limiting

```python
limiter = Limiter(key_func=get_remote_address)

METRICS_READ_LIMIT = "120/minute"
AGENT_LIMIT        = "10/minute;300/day"
REPORT_LIMIT       = "6/minute;100/day"
REPORT_FILE_LIMIT  = "60/minute"
LOGIN_LIMIT        = "10/minute;100/day"
RISK_REVIEW_LIMIT  = "3/minute;40/day"     # Phase 2
ACTION_DECISION_LIMIT = "30/minute"        # Phase 2
```

Limits scale with **cost**, not uniformly:

- 120/min reads — one dashboard load is ~6 requests, so this allows ~20
  refreshes per minute; it only stops scripted hammering.
- 10/min + 300/day agent — every call is an LLM round trip that costs money.
  The daily ceiling is the spend cap.
- 6/min + 100/day reports — four queries plus a PDF render.
- 10/min + 100/day login — **the brute-force surface**.
- 3/min + 40/day risk review — the most expensive call in the API: up to
  `RISK_REVIEW_MAX_RISKS` model analyses, each with tool calls and possibly a
  repair turn. Tighter than the chat agent for that reason. Operator only.
- 30/min approve/reject — cheap, but each approval can execute an action.

### The login limit is the one that matters

Combined with 390k-iteration PBKDF2, an attacker gets 10 guesses/minute from
one IP and 100/day. Against a decent password that's hopeless. Note it counts
*all* attempts, not just failures, so it also bounds credential-stuffing.

A test proves it:

```python
def test_repeated_failed_logins_are_eventually_throttled():
    statuses = [client.post("/auth/login", json={...}).status_code for _ in range(15)]
    assert 429 in statuses
    assert statuses[0] == 401   # the limit kicks in after real attempts, not immediately
```

### `Retry-After`, and why a custom handler

```python
def rate_limit_exceeded_handler(request: Request, exc: RateLimitExceeded) -> Response:
    retry_after = 60
    try:
        retry_after = int(exc.limit.limit.get_expiry())
    except (AttributeError, TypeError, ValueError):
        pass

    return JSONResponse(
        status_code=429,
        content={"detail": "Rate limit exceeded. Please wait and try again."},
        headers={"Retry-After": str(retry_after)},
    )
```

slowapi's built-in handler omits `Retry-After` unless `headers_enabled=True`,
which in turn requires adding a `response: Response` parameter to **all ten**
rate-limited endpoints. Writing one handler was the cheaper route to the one
header clients actually need. The `try/except` guards against slowapi version
differences in the exception's internals — a sane default beats a crash in an
error handler.

### Two real limitations

**1. Keyed on client IP, which requires proxy configuration.**

```python
limiter = Limiter(key_func=get_remote_address)
```

`get_remote_address` reads `request.client.host`. Behind Nginx that is
`127.0.0.1` for **every** request unless uvicorn trusts the forwarded
headers:

```ini
ExecStart=... -m uvicorn app.main:app --host 127.0.0.1 --port 8000 \
    --proxy-headers --forwarded-allow-ips=127.0.0.1
```

Without those flags all visitors share one bucket — the dashboard would 429
under light multi-user load, and rate limiting would be effectively useless as
a security control. This is documented in the README and
`deploy/nginx.conf.example`, and it's a great "what breaks in production that
tests can't catch" answer.

**2. In-memory counters.** Reset on restart and not shared across processes.
So a deploy clears all limits, and with two uvicorn workers an attacker gets
2× the budget. `tests/conftest.py` has an autouse fixture resetting them
between tests precisely because they're process-global. Redis-backed storage
is the fix.

Also: the agent's daily cap is **per IP**, so N addresses each get 300/day.
There is no global spend ceiling.

---

## 9. Lazy configuration — a lesson learned the hard way

```python
def jwt_secret() -> str | None:
    return os.getenv("JWT_SECRET")

def service_api_key() -> str | None:
    return os.getenv("APP_API_KEY")

def _configured_accounts() -> list[tuple[str | None, str | None, str]]:
    return [
        (os.getenv("AUTH_USERNAME"), os.getenv("AUTH_PASSWORD_HASH"), ROLE_OPERATOR),
        (os.getenv("DEMO_USERNAME"), os.getenv("DEMO_PASSWORD_HASH"), ROLE_DEMO),
    ]
```

Functions, not module-level constants. The file explains:

> Read from the environment at call time rather than bound to module-level
> constants at import time. Import-time binding makes the module's behaviour
> depend on whether it was imported before or after the environment was
> configured, which is a trap for tests and for any code that loads .env late.

This was a **real bug**, worth recounting because it's instructive. The first
version had `AUTH_USERNAME = os.getenv("AUTH_USERNAME")` at module level.
`tests/conftest.py` set the env vars, but by then `app.security` had already
been imported and captured `None`. The workaround was `importlib.reload()` —
which then created a *second* `Limiter` object while the route decorators still
held the first, so the test fixture reset the wrong limiter and 21 tests failed
with confusing 401s and 429s.

Three lessons:

1. Import-time config binding couples behaviour to import order.
2. `importlib.reload()` as a fix creates object-identity bugs — anything that
   did `from module import thing` keeps the old object.
3. `app/database/db.py` **still** binds `DATABASE_URL` at import time, which
   is why `conftest.py` must set it before importing anything. Inconsistent;
   noted in appendix B.

---

## 10. Defence in depth: the demo role

Two independent layers, different failure modes:

```
┌────────────────────────────────────────────────────────────┐
│ HTTP layer    require_operator → 403                       │
│   defends against: a demo user calling the endpoint        │
├────────────────────────────────────────────────────────────┤
│ MCP layer     tool filter removes 3 write tools            │
│   defends against: the MODEL being talked into a write    │
└────────────────────────────────────────────────────────────┘
```

Neither subsumes the other. Without the HTTP check, a demo user could POST
`/generate-operations-report` directly. Without the tool filter, a prompt
might coax the agent into calling the tool. Chapter 8 §3 covers the precise
limits of the filter (client-side, defends against the model not against buggy
code) — which is exactly why both exist.

### The public demo: a guest is the demo role (`PUBLIC_DEMO`)

The live site is a public portfolio demo on synthetic data, so
`PUBLIC_DEMO=true` lets anyone in without a password: `POST /auth/guest`
issues an ordinary session cookie for the subject `guest` with
`role=demo`. Nothing new is trusted, because both layers above key on the
role, not the account. A guest gets the same 403s and the same read-only MCP
connection as the demo account.

There is one widening, and it's deliberate: `require_report_generation`
lets the demo role call `/generate-operations-report` while the flag is on,
so visitors can download the report. The report is built by code from the
same service functions as the dashboard, and its rate limit (6/min, 100/day
per IP) bounds the disk it can fill. The sales report, the risk review and
every action decision stay operator-only.

The cost of opening the site is the LLM: anyone can ask the agent, bounded
only by the per-IP limit on `/run-agent` (10/min, 300/day). Appendix B 7.11.

### The same layers, applied to the risk review (Phase 2)

The risk review adds the riskiest capability in the system — a model whose
output can lead to actions — so it gets the most layers:

```
┌──────────────────────────────────────────────────────────────────────┐
│ HTTP       require_operator on POST /runs, /approve, /reject → 403   │
│            demo can read runs, actions, audit — never start/decide   │
├──────────────────────────────────────────────────────────────────────┤
│ MCP        risk analyst always gets the READ-ONLY connection,        │
│            whoever triggered the review                              │
├──────────────────────────────────────────────────────────────────────┤
│ Catalog    model picks an action TYPE from 5; unknown → rejected     │
├──────────────────────────────────────────────────────────────────────┤
│ Validator  entities checked against THIS risk and current data;      │
│            quantity recomputed; unqualified supplier rejected        │
├──────────────────────────────────────────────────────────────────────┤
│ Human      operator approves each action; exactly-once claim         │
├──────────────────────────────────────────────────────────────────────┤
│ Execution  re-validated against fresh data; documents + Slack only;  │
│            Slack text escaped; errors stored generically             │
├──────────────────────────────────────────────────────────────────────┤
│ Audit      append-only, same transaction as each state change        │
└──────────────────────────────────────────────────────────────────────┘
```

A prompt injection hidden in a supplier name could, at most, make the model
*propose* something odd. It can't invent an action type, retarget an
escalation to another supplier's PO, change a quantity, ping `@channel`, or
skip the human. Chapter 17 §4.3 walks through each check.

The Slack agent path got the same treatment in Phase 2: it now uses the
read-only MCP connection, closing the approval-gate bypass (chapter 10).

---

## 11. Threat model

| Threat | Control | Residual risk |
|---|---|---|
| Credential in public bundle | No credential in the browser at all | — |
| XSS steals the session | `HttpOnly` | XSS could still *act* as the user in-page |
| CSRF | `SameSite=Strict` + JSON-only + explicit CORS origins | — |
| Password brute force | PBKDF2 390k + 10/min, 100/day | In-memory counters reset on restart |
| Username enumeration | Non-short-circuit auth + identical errors | Timing not perfectly flat |
| Stolen JWT | 8-hour expiry | **No revocation** — logout only clears the cookie |
| Token forgery | HS256 + explicit `algorithms=[...]` + claim validation | Secret compromise = full forgery |
| Privilege escalation (demo→operator) | Two independent layers | — |
| Prompt injection → write | Tool not in the model's list | Misleading prose about legitimate data |
| Prompt injection → risk action | Closed catalog + per-risk validator + human approval | An odd *proposal* an operator might approve; self-approval (appendix B 2.16) |
| Double-approval / replay | Conditional-`UPDATE` claim → `409` | A crash after the claim strands the action as `approved` (appendix B 3.12) |
| Slack mention / link injection | `escape_slack_text` | — |
| SQL injection | Parameterised queries throughout | — |
| Path traversal (reports) | Regex + resolved-path containment | — |
| Slack spoofing | HMAC + 5-min window | Signing-secret compromise, unthrottled |
| LLM cost abuse | Per-IP daily cap | No global cap; N IPs × 300/day |
| Data egress to LLM provider | — | **Prompts and tool results leave the box** |

### The gaps worth stating unprompted

1. **No token revocation.** Logout deletes the cookie client-side, but the JWT
   remains cryptographically valid until `exp`. A copied token works for up to
   8 hours. Fixes: shorten the TTL, add a `jti` denylist, or move to opaque
   server-side sessions. The last is what you'd do if revocation mattered —
   and it trades statelessness for control.
2. **Single operator account, env-configured.** No user table, no rotation
   flow, no MFA, no lockout. Fine for one operator; not a multi-user system.
3. **In-memory rate limits.** §8.
4. **Partial audit log.** Phase 2 added an append-only audit trail for the
   risk review — every run, proposal, decision and execution, with actor and
   role. Logins and the Slack report flow still aren't in it: successful
   logins log `role` only, and there is no record of who approved which
   Slack report.
5. **Database runs as a privileged role.** Every query is a `SELECT`; a
   read-only role would be strictly better (chapter 2).
6. **Secrets in `.env` on disk.** Appropriate for one EC2 box; a secrets
   manager is the next step.

---

## 12. The login flow, end to end

```mermaid
sequenceDiagram
    participant B as Browser
    participant A as POST /auth/login
    participant S as security.py

    B->>A: {"username": "...", "password": "..."}
    A->>A: Pydantic validation (length bounds) → 422 if bad
    A->>A: rate limit 10/min → 429 if exceeded
    A->>S: jwt_secret() configured? → 503 if not
    A->>S: authenticate_credentials(u, p)
    S->>S: for EVERY account: compare_digest(username) + verify_password
    S-->>A: Principal | None
    A->>A: None → 401 "Invalid username or password"
    A->>S: issue_session_token(principal)
    S-->>A: JWT (HS256, exp = now + 8h)
    A-->>B: 200 {"authenticated": true, "username", "role"}<br/>Set-Cookie: aiops_session=...; HttpOnly; Secure; SameSite=Strict
```

Then every later request:

```
Browser automatically attaches the cookie
  └─ optional_principal: no X-API-Key → decode cookie → Principal(role)
       └─ require_authenticated / require_operator
```

The frontend sends no credential header at all. It only needs
`credentials: "include"` so the browser attaches the cookie cross-origin in
development:

```ts
const CREDENTIALS: RequestCredentials = "include";
```

---

## 13. Testing

**74 security tests** across two files (53 + 21) — the best-covered area of the codebase.

`tests/test_auth.py` (HTTP behaviour):
- Every protected path returns 401 unauthenticated (parametrised over all eight
  metrics endpoints and the risk-review reads, plus reports, the agent and both
  report endpoints)
- Login sets an `HttpOnly`, `SameSite=Strict` cookie
- **The token never appears in the response body**
- Wrong password, unknown username, and cross-account password all rejected
- Identical error text for unknown-user vs wrong-password
- Both roles can read; only operator can generate
- Service key works without a cookie; wrong and **truncated** keys rejected
- Logout invalidates the session

`tests/test_security_primitives.py` (unit level):
- Hash round-trip; wrong password rejected; plaintext never stored
- Same password twice → different hashes (salt works)
- Malformed hashes fail closed (4 parametrised cases)
- Token round-trip; **wrong secret rejected**; **expired rejected**;
  **unknown role rejected**; garbage rejected
- The write-tool blocklist matches the MCP server (drift test)

Two tests worth singling out as the ones that encode a *security property*
rather than a behaviour:

```python
def test_login_response_body_never_contains_the_token(client):
    response = _login(client, OPERATOR_USERNAME, OPERATOR_PASSWORD)
    assert "token" not in response.text.lower()
    assert client.cookies.get(SESSION_COOKIE_NAME) not in response.text

def test_truncated_service_key_is_rejected(client):
    """Guards against a prefix-accepting comparison."""
    response = client.get("/api/metrics/low-stock-items",
                          headers={"X-API-Key": SERVICE_KEY[:-1]})
    assert response.status_code == 401
```

The first prevents a future refactor from leaking the JWT into JavaScript's
reach. The second would catch someone replacing `compare_digest` with
`startswith` or a prefix match.

**Test credentials never touch real secrets** — `conftest.py` overwrites them:

```python
# These deliberately *overwrite* anything load_dotenv() pulled in
# from a local .env, so the suite asserts against known test values and
# never exercises (or risks logging) a real secret.
os.environ["APP_API_KEY"] = "test-api-key"
os.environ["JWT_SECRET"] = "test-jwt-secret-not-used-anywhere-real"
```

with hashes generated at 1,000 iterations so the suite stays fast.

---

## 14. Exercises

1. **Prove no secret ships.** Build the frontend and grep the output:
   ```bash
   cd frontend && npm run build
   grep -rl "X-API-Key\|NEXT_PUBLIC_API_KEY" out/ || echo "clean"
   grep -rho "/auth/[a-z]*" out/_next/static/chunks/*.js | sort -u
   ```
   Confirm no credential, and that the auth endpoints are present.

2. **Inspect your own session.** Log in, then in DevTools: Application →
   Cookies. Confirm `HttpOnly`, `Secure`, `SameSite`. Run
   `document.cookie` in the console — the session must not appear. Then
   base64-decode the JWT payload (copy it from the cookie panel) and read the
   claims. Explain why readable claims are acceptable.

3. **Walk all four tiers with curl.** For `/generate-operations-report`,
   produce 401 (nothing), 403 (demo cookie), 200 (operator cookie), and 200
   (service key). Keep separate cookie jars.

4. **Forge a token.** Mint a JWT with `role: "superadmin"` signed with the
   real `JWT_SECRET`, set it as the cookie, and call a protected endpoint.
   Explain why it's rejected and which line rejects it.

5. **Test the `alg` defence.** Remove `algorithms=[JWT_ALGORITHM]` from
   `jwt.decode`, then research whether your PyJWT version still rejects
   `alg: none`. Write down why pinning the algorithm is non-negotiable
   regardless. **Revert.**

6. **Measure the timing oracle.** Time 20 logins with a valid username + wrong
   password versus 20 with an unknown username. Compare the distributions.
   Then add an early `return` on username mismatch and re-measure — you should
   see a clear separation. **Revert**, and explain what you measured.

7. **Break logout deliberately.** Change `delete_cookie` to pass only
   `key=SESSION_COOKIE_NAME`. Log in, log out, then call a protected endpoint.
   Does the session survive? Which test catches it? **Revert.**

8. **Demonstrate the proxy-header problem.** Run uvicorn *without*
   `--proxy-headers` behind a local Nginx, and hit the API from two different
   client IPs. Show that they share one rate-limit bucket. Then add the flags
   and show they don't.

9. **Add revocation.** Design and implement a minimal `jti` denylist: add
   `jti` to the token, store revoked ids (in memory is fine for the exercise),
   check it in `principal_from_token`, and populate it on logout. Then explain
   what you gave up.

---

## 15. Interview questions

**Q: Walk me through your authentication architecture and why it's built that way.**

A: The driving constraint is that the frontend is a Next.js static export —
there's no Node server at runtime, so anything the frontend holds is compiled
into public JavaScript. The original design put `APP_API_KEY` in
`NEXT_PUBLIC_API_KEY` and sent it as a header, which was authentication
theatre: readable in DevTools, and worse, it was the same key guarding
server-side automation, so reading the bundle granted full access. The fix was
to stop giving the browser a credential at all. Login verifies a PBKDF2 hash
and returns a short-lived HS256 JWT in an `HttpOnly; Secure; SameSite=Strict`
cookie — the browser holds it, JavaScript can't read it, nothing is baked into
the bundle. It needs no server-side rendering, so the deployment topology
didn't change. `APP_API_KEY` survives as a genuine server-side-only credential
for cron, and there are two cookie roles: operator and read-only demo.

**Q: Why PBKDF2 and 390,000 iterations?**

A: Password hashing wants to be slow — SHA-256 is designed to be fast, so it's
the wrong tool; a GPU does billions of guesses a second. PBKDF2 with a high
iteration count makes each guess cost around 100 ms of CPU, which combined
with a 10-per-minute login rate limit makes brute force impractical. Each
password gets a 16-byte random salt so identical passwords hash differently
and rainbow tables don't apply, and the iteration count is stored in the hash
string so I can raise the work factor later without invalidating existing
hashes. I used stdlib `hashlib` to avoid a crypto dependency; Argon2id is the
modern recommendation because it's memory-hard, and the stored format already
names its scheme so migrating means verifying old hashes and re-hashing on
successful login.

**Q: How do you handle CSRF?**

A: `SameSite=Strict` on the session cookie, which tells the browser never to
send it on a cross-site request — that closes the classic attack where
`evil.com` POSTs to my API and the browser helpfully attaches the cookie. Two
things reinforce it: the API only accepts JSON bodies, so a cross-origin
`fetch` needs a CORS preflight, and `ALLOWED_ORIGINS` is an explicit
allowlist with no wildcard — which `allow_credentials=True` actually forbids
anyway. So no CSRF token is needed. The cost of `Strict` is that someone
clicking a link to the dashboard from email arrives logged out; `Lax` would fix
that but would reintroduce the need for a token on state-changing requests.

**Q: What's the weakness of JWT sessions, and how do you handle it?**

A: No revocation. The token is self-contained, so logout only deletes the
browser's copy — a token that's been copied stays cryptographically valid
until it expires, up to eight hours here. I mitigate with a bounded TTL rather
than solve it. If revocation mattered I'd add a `jti` claim and a denylist
checked on each request, or move to opaque server-side session ids, which
gives full control at the cost of the statelessness that made JWTs attractive.
For a single-operator dashboard the eight-hour window is a reasonable trade;
for anything handling real money I'd want revocation.

**Q: Your login doesn't short-circuit on an unknown username. Why?**

A: To avoid a timing oracle. The natural implementation returns immediately
when the username doesn't match, which is fast, but performs 390,000 PBKDF2
iterations when it does — about 100 ms. That difference is trivially
measurable and lets an attacker enumerate valid usernames before attacking a
password. So I check every configured account unconditionally, incurring the
hash cost regardless, and return an identical error message either way with a
test asserting the messages match. I'd be honest that it isn't perfectly
constant-time — `verify_password` can return early on a malformed scheme, and
loop cost scales with account count — but the dominant cost is paid for every
input, which closes the practically exploitable gap.

**Q: The demo role is blocked in two places. Isn't one enough?**

A: No, because they defend against different things. `require_operator` at the
HTTP layer stops a demo user POSTing to the report endpoint directly — that's
a code-path control. The MCP tool filter stops the *model* being talked into
calling the write tool, by never showing it those tools — that's a capability
control. The filter is applied client-side, so it wouldn't help if my own code
passed `read_only=False` for a demo principal; conversely the HTTP check
wouldn't help if the agent were coaxed into a write through the agent
endpoint, which legitimately returns 200 for both roles. Two layers, two
failure modes.

**Q: What breaks in production that your tests can't catch?**

A: The rate limiter keying. It uses `request.client.host`, and behind Nginx
every request appears to come from 127.0.0.1 unless uvicorn runs with
`--proxy-headers --forwarded-allow-ips=127.0.0.1`. Without those flags all
visitors share one bucket — the dashboard starts returning 429 under light
multi-user load and rate limiting stops being a real control. Tests use
`TestClient`, which talks to the app directly with no proxy, so they can't
catch it. It's documented in the README and the Nginx example, and it's the
kind of thing I'd put in a post-deploy smoke check rather than trust to
documentation.

---

## 16. Checklist

- [ ] I can explain why a static export cannot hold a secret
- [ ] I can explain both failures of the old `NEXT_PUBLIC_API_KEY` design
- [ ] I can draw the four trust tiers and the three-function dependency chain
- [ ] I can explain PBKDF2, the salt, the work factor, and why not SHA-256
- [ ] I can explain the non-short-circuiting login and its residual imprecision
- [ ] I can name all three JWT verification defences, especially `algorithms=[...]`
- [ ] I can explain why claims are validated after signature verification
- [ ] I can name each cookie attribute and the threat it addresses
- [ ] I can explain why set and delete share one kwargs builder
- [ ] I can explain why `SameSite=Strict` removes the need for a CSRF token, and its cost
- [ ] I can explain the proxy-header requirement for rate limiting
- [ ] I can explain why security config is read lazily, and the bug that taught it
- [ ] I can state the no-revocation gap and three ways to close it
- [ ] I can name six residual risks without prompting

**Next:** [Chapter 12 — The Frontend](12-frontend.md)
