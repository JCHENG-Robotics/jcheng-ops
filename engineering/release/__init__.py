"""Read-only ecosystem release governance (Phase F).

Commands: ``release audit``, ``release debt``, ``release plan``,
``release compatibility``, ``release manifest``, ``release verify`` and
``release status``. Every command reads committed Git objects and writes only
to an owned Ops run directory. No command creates a tag, a GitHub Release, a
commit or a push.
"""

from __future__ import annotations

from .audit import run_audit
from .compatibility import run_compatibility
from .debt import run_debt
from .manifest import run_manifest
from .plan import run_plan
from .status import run_status
from .verify import run_verify

__all__ = [
    "run_audit",
    "run_compatibility",
    "run_debt",
    "run_manifest",
    "run_plan",
    "run_status",
    "run_verify",
]
