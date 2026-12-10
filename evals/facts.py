"""The fact base, re-exported for the eval harness.

The implementation lives in app/services/fact_base_service.py, because
the live risk review uses it too. It still computes everything with its
own SQL, not through the metric or risk services, so the eval cannot
agree with a bug in them. See that module's docstring and ch 18 §6.1.
"""

from app.services.fact_base_service import *  # noqa: F401,F403
