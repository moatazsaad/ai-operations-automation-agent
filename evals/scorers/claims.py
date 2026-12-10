"""The claim checker, re-exported for the eval harness.

The implementation lives in app/services/claim_check_service.py, because
the live risk review uses it too (ch 17: "unverified figure" warnings).
There is one copy, so the eval scores exactly the check approvers see.

Freeze: until stage 6 the scorer was frozen as the sha256 of
evals/scorers/*.py + evals/facts.py (8b4be3189bbda37f). The logic moved
here unchanged, and re-scoring every baseline run gave byte-identical
scores.json (ch 18 §8.1), so the freeze now covers the two service files
as well - see the recipe in ch 18.
"""

from app.services.claim_check_service import *  # noqa: F401,F403
