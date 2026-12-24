import hashlib
import hmac
import time

from app.main import verify_slack_signature

SECRET = "test-signing-secret"  # matches conftest's SLACK_SIGNING_SECRET
BODY = b'{"type":"event_callback"}'


def _sign(secret: str, timestamp: str, body: bytes) -> str:
    basestring = f"v0:{timestamp}:{body.decode('utf-8')}"
    return "v0=" + hmac.new(secret.encode("utf-8"), basestring.encode("utf-8"), hashlib.sha256).hexdigest()


def test_valid_signature_is_accepted():
    timestamp = str(int(time.time()))
    signature = _sign(SECRET, timestamp, BODY)

    assert verify_slack_signature(BODY, timestamp, signature) is True


def test_wrong_signature_is_rejected():
    timestamp = str(int(time.time()))
    signature = _sign(SECRET, timestamp, BODY)[:-4] + "0000"

    assert verify_slack_signature(BODY, timestamp, signature) is False


def test_signature_for_different_secret_is_rejected():
    timestamp = str(int(time.time()))
    signature = _sign("some-other-secret", timestamp, BODY)

    assert verify_slack_signature(BODY, timestamp, signature) is False


def test_stale_timestamp_is_rejected():
    timestamp = str(int(time.time()) - 60 * 10)  # 10 minutes old
    signature = _sign(SECRET, timestamp, BODY)

    assert verify_slack_signature(BODY, timestamp, signature) is False


def test_missing_signature_is_rejected():
    timestamp = str(int(time.time()))

    assert verify_slack_signature(BODY, timestamp, None) is False


def test_malformed_headers_are_rejected():
    assert not verify_slack_signature(BODY, "invalid", "v0=abc")
    assert not verify_slack_signature(BODY, str(int(time.time())), "v0=é")
