"""Login/logout/session endpoints.

The browser never receives a token it has to store - issue_session_token
goes straight into an HttpOnly cookie. See app/security.py for the full
rationale.
"""

import logging

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app.security import (
    GUEST_SUBJECT,
    LOGIN_LIMIT,
    ROLE_DEMO,
    Principal,
    authenticate_credentials,
    can_generate_reports,
    issue_session_token,
    jwt_secret,
    limiter,
    optional_principal,
    public_demo_enabled,
    session_cookie_kwargs,
    session_ttl_minutes,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=150)
    password: str = Field(min_length=1, max_length=256)


class SessionResponse(BaseModel):
    authenticated: bool
    username: str | None = None
    role: str | None = None
    # True for the passwordless PUBLIC_DEMO session.
    guest: bool = False
    # Whether this caller may generate the operations report.
    can_generate_reports: bool = False
    # Tells a signed-out browser it can start a guest session instead of
    # showing the login screen.
    guest_available: bool = False


def _session_for(principal: Principal) -> SessionResponse:
    return SessionResponse(
        authenticated=True,
        username=principal.subject,
        role=principal.role,
        guest=principal.role == ROLE_DEMO and principal.subject == GUEST_SUBJECT,
        can_generate_reports=can_generate_reports(principal),
        guest_available=public_demo_enabled(),
    )


def _set_session_cookie(response: Response, principal: Principal) -> None:
    response.set_cookie(
        value=issue_session_token(principal),
        **session_cookie_kwargs(max_age_seconds=session_ttl_minutes() * 60),
    )


@router.post("/login", response_model=SessionResponse)
@limiter.limit(LOGIN_LIMIT)
def login(request: Request, response: Response, credentials: LoginRequest):
    if not jwt_secret():
        # Misconfiguration, not a client error - don't imply bad credentials.
        logger.error("JWT_SECRET is not configured; login is unavailable")
        raise HTTPException(status_code=503, detail="Authentication is not configured")

    principal = authenticate_credentials(credentials.username, credentials.password)
    if principal is None:
        # Deliberately identical for unknown user and wrong password.
        logger.info("Failed login attempt")
        raise HTTPException(status_code=401, detail="Invalid username or password")

    _set_session_cookie(response, principal)
    logger.info("Login succeeded for role=%s", principal.role)

    return _session_for(principal)


@router.post("/guest", response_model=SessionResponse)
@limiter.limit(LOGIN_LIMIT)
def guest(request: Request, response: Response):
    """Start a read-only guest session, without a password.

    Only while PUBLIC_DEMO is on (a public demo on synthetic data);
    otherwise this route doesn't exist as far as callers can tell. The
    session is the demo role, so everything it can't do stays blocked.
    """
    if not public_demo_enabled():
        raise HTTPException(status_code=404, detail="Not Found")
    if not jwt_secret():
        logger.error("JWT_SECRET is not configured; guest sessions are unavailable")
        raise HTTPException(status_code=503, detail="Authentication is not configured")

    # The server chooses the guest role. The browser cannot request extra permissions.
    principal = Principal(subject=GUEST_SUBJECT, role=ROLE_DEMO)
    _set_session_cookie(response, principal)
    return _session_for(principal)


@router.post("/logout", response_model=SessionResponse)
def logout(response: Response):
    # Flags must match the ones used to set it, or the browser keeps it.
    response.delete_cookie(**session_cookie_kwargs())
    return SessionResponse(authenticated=False, guest_available=public_demo_enabled())


@router.get("/session", response_model=SessionResponse)
def read_session(principal: Principal | None = Depends(optional_principal)):
    """Lets the dashboard decide whether to show the login screen.

    Returns 200 either way - "not logged in" is a normal answer here, not
    an error, so first page load doesn't surface a console error.
    """
    if principal is None:
        return SessionResponse(authenticated=False, guest_available=public_demo_enabled())
    return _session_for(principal)
