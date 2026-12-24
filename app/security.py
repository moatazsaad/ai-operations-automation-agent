"""Authentication, authorization, and rate limiting.

Why it's built this way
-----------------------
The dashboard is a Next.js **static export** (no Node server - see
frontend/next.config.ts). A static browser bundle cannot hold a secret:
anything handed to it ships in the public JavaScript. The earlier design
put APP_API_KEY into NEXT_PUBLIC_API_KEY, which looked like auth but was
readable in DevTools - and it was the *same* key guarding server-side
automation, so reading the bundle granted full access.

The fix is to never give the browser a credential it has to store. On
login the server sets a short-lived signed JWT in an **HttpOnly** cookie:
the browser sends it automatically, JavaScript can never read it, and no
secret is baked into the bundle. Cookies need no Node server, so the
static-export + Nginx + systemd topology is unchanged.

Three ways to authenticate, in descending privilege:

1. ``X-API-Key`` service credential (APP_API_KEY) - for server-to-server
   callers like cron. Treated as operator-level. A true server-side-only
   secret, never sent to a browser.
2. Session cookie with ``role=operator`` - the real operator account.
3. Session cookie with ``role=demo`` - read-only. May read metrics and
   view already-generated reports, and may ask the agent, but cannot
   trigger report generation or reach any agent tool that writes
   (see app.read_only_mcp.READ_ONLY_TOOLS).

CSRF: the session cookie is ``SameSite=Strict``, so a third-party site
cannot make the browser send it, and the API only accepts JSON bodies.
"""

import base64
import datetime as dt
import hashlib
import hmac
import logging
import os
import secrets
from dataclasses import dataclass

import jwt
from fastapi import Cookie, Depends, HTTPException, Request, Response, Security
from fastapi.responses import JSONResponse
from fastapi.security import APIKeyHeader
from slowapi import Limiter
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address

logger = logging.getLogger(__name__)

# --- Roles -------------------------------------------------------------------

ROLE_OPERATOR = "operator"
ROLE_DEMO = "demo"

# Write-tool inventory for drift tests. ReadOnlyMCPServer independently
# restricts discovery and invocation to explicitly classified reads.
READ_ONLY_BLOCKED_MCP_TOOLS = [
    "generate_operations_report",
    "generate_sales_report",
    "draft_sales_report_email",
]


@dataclass(frozen=True)
class Principal:
    """Who is making the request, once authenticated."""

    subject: str
    role: str

    @property
    def is_operator(self) -> bool:
        return self.role == ROLE_OPERATOR


# --- Configuration -----------------------------------------------------------
# Read from the environment at call time rather than bound to module-level
# constants at import time. Import-time binding makes the module's
# behaviour depend on whether it was imported before or after the
# environment was configured, which is a trap for tests and for any code
# that loads .env late.

SESSION_COOKIE_NAME = "aiops_session"
JWT_ALGORITHM = "HS256"
# Tolerance on iat/exp when verifying. Without it, a wall clock stepped back
# by a fraction of a second (WSL2 and NTP both do this) makes a token issued
# a moment ago "not yet valid", and a user who just signed in gets a 401.
# This made two API tests fail about 1 run in 10. It also adds the same 10
# seconds to every session's lifetime.
JWT_CLOCK_LEEWAY = dt.timedelta(seconds=10)


def jwt_secret() -> str | None:
    return os.getenv("JWT_SECRET")


# Subject of the passwordless session PUBLIC_DEMO hands out.
GUEST_SUBJECT = "guest"


def public_demo_enabled() -> bool:
    """PUBLIC_DEMO=true opens the dashboard to anyone, as a read-only guest.

    For a public portfolio demo on synthetic data. A visitor gets a demo-role
    session without a password (POST /auth/guest), and that role may also
    generate the operations report. Everything else the demo role can't do
    stays blocked: starting a risk review, deciding actions, the sales report
    and every write tool behind the agent. Off unless set.
    """
    return os.getenv("PUBLIC_DEMO", "false").strip().lower() == "true"


def session_ttl_minutes() -> int:
    return int(os.getenv("SESSION_TTL_MINUTES", "480"))


def service_api_key() -> str | None:
    """Server-to-server credential (APP_API_KEY)."""
    return os.getenv("APP_API_KEY")


def _configured_accounts() -> list[tuple[str | None, str | None, str]]:
    """(username, password hash, role) for every configured account.

    The operator account has full access; the optional demo account is
    read-only, for sharing the live demo.
    """
    return [
        (os.getenv("AUTH_USERNAME"), os.getenv("AUTH_PASSWORD_HASH"), ROLE_OPERATOR),
        (os.getenv("DEMO_USERNAME"), os.getenv("DEMO_PASSWORD_HASH"), ROLE_DEMO),
    ]


def cookie_secure() -> bool:
    """Cookies are HTTPS-only unless explicitly relaxed for local HTTP
    development. Production must leave this at its default.
    """
    return os.getenv("COOKIE_SECURE", "true").lower() != "false"


_api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def session_cookie_kwargs(max_age_seconds: int | None = None) -> dict:
    """Cookie flags used for both setting and deleting the session cookie."""
    return {
        "key": SESSION_COOKIE_NAME,
        "httponly": True,
        "secure": cookie_secure(),
        "samesite": "strict",
        "path": "/",
        **({"max_age": max_age_seconds} if max_age_seconds is not None else {}),
    }


# --- Password hashing --------------------------------------------------------
# PBKDF2-HMAC-SHA256 from the standard library - no extra crypto
# dependency, and a tunable work factor. Stored as:
#   pbkdf2_sha256$<iterations>$<base64 salt>$<base64 hash>

_HASH_SCHEME = "pbkdf2_sha256"
_DEFAULT_ITERATIONS = 390_000


def hash_password(password: str, iterations: int = _DEFAULT_ITERATIONS) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return "{}${}${}${}".format(
        _HASH_SCHEME,
        iterations,
        base64.b64encode(salt).decode("ascii"),
        base64.b64encode(digest).decode("ascii"),
    )


def verify_password(password: str, stored_hash: str) -> bool:
    """Constant-time password check against a stored PBKDF2 hash."""
    try:
        scheme, raw_iterations, raw_salt, raw_digest = stored_hash.split("$")
        if scheme != _HASH_SCHEME:
            return False
        expected = base64.b64decode(raw_digest)
        candidate = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            base64.b64decode(raw_salt),
            int(raw_iterations),
        )
    except (ValueError, TypeError):
        # Malformed hash in config - fail closed rather than crash.
        logger.warning("AUTH password hash is malformed; rejecting login")
        return False

    return hmac.compare_digest(candidate, expected)


# --- Credential checking -----------------------------------------------------


def authenticate_credentials(username: str, password: str) -> Principal | None:
    """Resolve a username/password pair to a Principal, or None.

    Every configured account is checked even after a username mismatch,
    so the response time doesn't reveal which usernames exist.
    """
    matched: Principal | None = None
    for account_username, account_hash, role in _configured_accounts():
        if not account_username or not account_hash:
            continue
        username_ok = hmac.compare_digest(username, account_username)
        password_ok = verify_password(password, account_hash)
        if username_ok and password_ok and matched is None:
            matched = Principal(subject=account_username, role=role)

    return matched


def _is_service_caller(provided_key: str | None) -> bool:
    configured_key = service_api_key()
    if not configured_key or not provided_key:
        return False
    return hmac.compare_digest(provided_key, configured_key)


# --- Session tokens ----------------------------------------------------------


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
    return jwt.encode(payload, secret, algorithm=JWT_ALGORITHM)


def principal_from_token(token: str) -> Principal | None:
    secret = jwt_secret()
    if not secret or not token:
        return None

    try:
        claims = jwt.decode(token, secret, algorithms=[JWT_ALGORITHM], leeway=JWT_CLOCK_LEEWAY)
    except jwt.PyJWTError:
        # Expired, tampered with, or signed by a different secret.
        return None

    role = claims.get("role")
    subject = claims.get("sub")
    if role not in (ROLE_OPERATOR, ROLE_DEMO) or not subject:
        return None

    return Principal(subject=subject, role=role)


# --- FastAPI dependencies ----------------------------------------------------


def optional_principal(
    session: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
    provided_key: str | None = Security(_api_key_header),
) -> Principal | None:
    """Resolve the caller without requiring them to be authenticated."""
    if _is_service_caller(provided_key):
        return Principal(subject="service", role=ROLE_OPERATOR)
    if session:
        return principal_from_token(session)
    return None


def require_authenticated(
    principal: Principal | None = Depends(optional_principal),
) -> Principal:
    """Any authenticated caller: operator, demo, or service."""
    # A 401 means we could not identify the caller.
    if principal is None:
        raise HTTPException(status_code=401, detail="Authentication required")
    return principal


def require_operator(
    principal: Principal = Depends(require_authenticated),
) -> Principal:
    """Operator-only: anything that writes or triggers an operation."""
    # A 403 means we know the caller but this role cannot do that.
    if not principal.is_operator:
        raise HTTPException(
            status_code=403,
            detail="This action is not available to the read-only demo account",
        )
    return principal


def can_generate_reports(principal: Principal | None) -> bool:
    """Operators always; the demo role too while PUBLIC_DEMO is on."""
    if principal is None:
        return False
    return principal.is_operator or (principal.role == ROLE_DEMO and public_demo_enabled())


def require_report_generation(
    principal: Principal = Depends(require_authenticated),
) -> Principal:
    """For /generate-operations-report: see can_generate_reports."""
    if not can_generate_reports(principal):
        raise HTTPException(
            status_code=403,
            detail="This action is not available to the read-only demo account",
        )
    return principal


# --- Rate limits -------------------------------------------------------------
# Keyed on client IP. Behind Nginx that is the proxied address, so the
# reverse proxy must forward the real client IP (proxy_set_header
# X-Forwarded-For) for these to be per-visitor rather than per-proxy -
# see deploy/nginx.conf.example.
#
# Limits are applied per endpoint rather than globally, so the
# HMAC-verified Slack webhook is never throttled into Slack's retry loop.

limiter = Limiter(key_func=get_remote_address)


def rate_limit_exceeded_handler(request: Request, exc: RateLimitExceeded) -> Response:
    """429 handler that tells the client when to retry.

    slowapi's built-in handler omits Retry-After unless headers_enabled
    is set, which in turn requires every rate-limited endpoint to accept
    a `response` parameter. Setting the one header that matters here
    keeps the endpoint signatures clean.
    """
    retry_after = 60
    try:
        retry_after = int(exc.limit.limit.get_expiry())
    except (AttributeError, TypeError, ValueError):
        # Limit internals vary by version; a sane default beats failing
        # the request handler.
        pass

    return JSONResponse(
        status_code=429,
        content={"detail": "Rate limit exceeded. Please wait and try again."},
        headers={"Retry-After": str(retry_after)},
    )

# One dashboard page load fans out to ~6 metric requests, so this stays
# generous - it only stops scripted hammering.
METRICS_READ_LIMIT = "120/minute"

# Every call costs an LLM round trip, so this is tight, with a daily
# ceiling to cap total spend from any single address.
AGENT_LIMIT = "10/minute;300/day"

# Report generation runs several queries and renders a PDF.
REPORT_LIMIT = "6/minute;100/day"

# Serving an already-generated file is cheap; this only bounds abuse.
REPORT_FILE_LIMIT = "60/minute"

# Deliberately strict: this is the brute-force surface.
LOGIN_LIMIT = "10/minute;100/day"

# A risk review makes up to RISK_REVIEW_MAX_RISKS model analyses (each with
# tool calls and possibly a repair turn), so it is the most expensive call
# in the API - tighter than the chat agent.
RISK_REVIEW_LIMIT = "3/minute;40/day"

# Approve/reject. Cheap, but each approval can execute an action.
ACTION_DECISION_LIMIT = "30/minute"
