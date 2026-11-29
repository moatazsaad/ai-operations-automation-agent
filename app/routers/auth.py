"""Login/logout/session endpoints.

The browser never receives a token it has to store - issue_session_token
goes straight into an HttpOnly cookie. See app/security.py for the full
rationale.
"""

import logging

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

from app.security import (
    LOGIN_LIMIT,
    Principal,
    authenticate_credentials,
    issue_session_token,
    jwt_secret,
    limiter,
    optional_principal,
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

    response.set_cookie(
        value=issue_session_token(principal),
        **session_cookie_kwargs(max_age_seconds=session_ttl_minutes() * 60),
    )
    logger.info("Login succeeded for role=%s", principal.role)

    return SessionResponse(authenticated=True, username=principal.subject, role=principal.role)


@router.post("/logout", response_model=SessionResponse)
def logout(response: Response):
    # Flags must match the ones used to set it, or the browser keeps it.
    response.delete_cookie(**session_cookie_kwargs())
    return SessionResponse(authenticated=False)


@router.get("/session", response_model=SessionResponse)
def read_session(principal: Principal | None = Depends(optional_principal)):
    """Lets the dashboard decide whether to show the login screen.

    Returns 200 either way - "not logged in" is a normal answer here, not
    an error, so first page load doesn't surface a console error.
    """
    if principal is None:
        return SessionResponse(authenticated=False)
    return SessionResponse(authenticated=True, username=principal.subject, role=principal.role)
