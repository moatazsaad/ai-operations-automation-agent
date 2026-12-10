"""Process setup for an eval run. Import this before any app module.

app.database.db reads DATABASE_URL once, at import time, so the override
has to land first - the same reason tests/conftest.py does its work at
import time. The eval database is derived from the credentials in
DATABASE_URL but is always a separate database, ai_ops_eval (or
EVAL_DATABASE_URL): it never touches the configured database or the test
suite's ai_ops_test, and it is rebuilt for every scenario.
"""

import os
from urllib.parse import urlsplit, urlunsplit

from dotenv import load_dotenv

load_dotenv()

EVAL_DB_NAME = "ai_ops_eval"


def _with_db_name(url: str, db_name: str) -> str:
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc, f"/{db_name}", parts.query, parts.fragment))


_base_url = os.environ.get("DATABASE_URL")
if not _base_url:
    raise RuntimeError("DATABASE_URL is not set. The eval reuses its credentials for a separate ai_ops_eval database.")

EVAL_DATABASE_URL = os.environ.get("EVAL_DATABASE_URL") or _with_db_name(_base_url, EVAL_DB_NAME)
if EVAL_DATABASE_URL == _base_url:
    # Every scenario drops and recreates the tables: never on the
    # configured database, even if it happens to be called ai_ops_eval.
    raise RuntimeError("The eval database would be the configured database; set EVAL_DATABASE_URL to a separate one.")
MAINTENANCE_URL = _with_db_name(EVAL_DATABASE_URL, "postgres")

os.environ["DATABASE_URL"] = EVAL_DATABASE_URL

# A placeholder channel so notification proposals validate, as in
# scripts/live_risk_review.py. Nothing is ever posted: the harness passes a
# no-op notifier, never approves an action, and blanks the bot token.
os.environ["SLACK_OPS_CHANNEL"] = "#eval-placeholder"
os.environ["SLACK_BOT_TOKEN"] = ""
