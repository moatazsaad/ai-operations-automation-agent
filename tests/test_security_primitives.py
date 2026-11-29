"""Unit tests for the auth primitives in app/security.py - password
hashing, session token issue/verify, and the read-only tool scope.
"""

import datetime as dt

import jwt
import pytest

from app import security
from app.security import (
    JWT_ALGORITHM,
    READ_ONLY_BLOCKED_MCP_TOOLS,
    ROLE_DEMO,
    ROLE_OPERATOR,
    Principal,
    authenticate_credentials,
    hash_password,
    issue_session_token,
    principal_from_token,
    verify_password,
)
from tests.conftest import (
    DEMO_PASSWORD,
    DEMO_USERNAME,
    OPERATOR_PASSWORD,
    OPERATOR_USERNAME,
)

# --- Password hashing --------------------------------------------------------


def test_hash_password_verifies_against_the_original():
    stored = hash_password("correct horse battery staple", iterations=1_000)
    assert verify_password("correct horse battery staple", stored) is True


def test_hash_password_rejects_a_wrong_password():
    stored = hash_password("real-password", iterations=1_000)
    assert verify_password("wrong-password", stored) is False


def test_hash_password_never_stores_the_plaintext():
    stored = hash_password("super-secret-value", iterations=1_000)
    assert "super-secret-value" not in stored


def test_hashing_the_same_password_twice_gives_different_hashes():
    """A per-hash random salt means identical passwords don't collide."""
    first = hash_password("same-password", iterations=1_000)
    second = hash_password("same-password", iterations=1_000)

    assert first != second
    assert verify_password("same-password", first)
    assert verify_password("same-password", second)


@pytest.mark.parametrize(
    "malformed",
    ["", "not-a-hash", "pbkdf2_sha256$notanumber$c2FsdA==$aGFzaA==", "sha1$1000$a$b"],
)
def test_verify_password_fails_closed_on_a_malformed_hash(malformed):
    assert verify_password("anything", malformed) is False


# --- Credential resolution ---------------------------------------------------


def test_operator_credentials_resolve_to_the_operator_role():
    principal = authenticate_credentials(OPERATOR_USERNAME, OPERATOR_PASSWORD)
    assert principal == Principal(subject=OPERATOR_USERNAME, role=ROLE_OPERATOR)
    assert principal.is_operator is True


def test_demo_credentials_resolve_to_the_demo_role():
    principal = authenticate_credentials(DEMO_USERNAME, DEMO_PASSWORD)
    assert principal == Principal(subject=DEMO_USERNAME, role=ROLE_DEMO)
    assert principal.is_operator is False


def test_bad_credentials_resolve_to_nothing():
    assert authenticate_credentials(OPERATOR_USERNAME, "nope") is None
    assert authenticate_credentials("nobody", OPERATOR_PASSWORD) is None
    assert authenticate_credentials("", "") is None


# --- Session tokens ----------------------------------------------------------


def test_issued_token_round_trips_to_the_same_principal():
    principal = Principal(subject="someone", role=ROLE_DEMO)
    assert principal_from_token(issue_session_token(principal)) == principal


def test_token_signed_with_another_secret_is_rejected():
    forged = jwt.encode(
        {
            "sub": OPERATOR_USERNAME,
            "role": ROLE_OPERATOR,
            "exp": dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=1),
        },
        "a-different-secret-long-enough-for-hs256",
        algorithm=JWT_ALGORITHM,
    )

    assert principal_from_token(forged) is None


def test_expired_token_is_rejected():
    now = dt.datetime.now(dt.timezone.utc)
    expired = jwt.encode(
        {
            "sub": OPERATOR_USERNAME,
            "role": ROLE_OPERATOR,
            "iat": now - dt.timedelta(hours=2),
            "exp": now - dt.timedelta(hours=1),
        },
        security.jwt_secret(),
        algorithm=JWT_ALGORITHM,
    )

    assert principal_from_token(expired) is None


def _token_issued(offset: dt.timedelta) -> str:
    issued = dt.datetime.now(dt.timezone.utc) + offset
    return jwt.encode(
        {"sub": OPERATOR_USERNAME, "role": ROLE_OPERATOR, "iat": issued, "exp": issued + dt.timedelta(hours=1)},
        security.jwt_secret(),
        algorithm=JWT_ALGORITHM,
    )


def test_token_survives_the_clock_stepping_back():
    # What a backwards clock step looks like to the verifier: the token's
    # iat is slightly in the future. Without the leeway this was rejected,
    # and two API tests failed intermittently with a 401 right after login.
    assert principal_from_token(_token_issued(dt.timedelta(seconds=2))) is not None


def test_token_issued_well_in_the_future_is_still_rejected():
    assert principal_from_token(_token_issued(security.JWT_CLOCK_LEEWAY + dt.timedelta(seconds=30))) is None


def test_token_with_an_unknown_role_is_rejected():
    """A tampered-but-correctly-signed role must not be honoured."""
    sneaky = jwt.encode(
        {
            "sub": OPERATOR_USERNAME,
            "role": "superadmin",
            "exp": dt.datetime.now(dt.timezone.utc) + dt.timedelta(hours=1),
        },
        security.jwt_secret(),
        algorithm=JWT_ALGORITHM,
    )

    assert principal_from_token(sneaky) is None


@pytest.mark.parametrize("garbage", ["", "not.a.jwt", "a.b.c"])
def test_garbage_tokens_are_rejected(garbage):
    assert principal_from_token(garbage) is None


# --- Read-only tool scope ----------------------------------------------------


def test_every_write_mcp_tool_is_blocked_for_the_demo_role():
    """If a new write tool is added to the MCP server, this should fail."""
    import app.mcp_server as mcp_server

    write_tool_names = {
        "generate_operations_report",
        "generate_sales_report",
        "draft_sales_report_email",
    }

    # Confirms the tools actually exist under these names, so the block
    # list can't silently drift from the MCP server.
    for name in write_tool_names:
        assert hasattr(mcp_server, name), f"{name} is missing from the MCP server"

    assert write_tool_names == set(READ_ONLY_BLOCKED_MCP_TOOLS)
