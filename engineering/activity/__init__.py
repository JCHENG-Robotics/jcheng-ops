"""Agent Activity Registry: record, observe, verify and share agent work.

This package records *what happened*; it never assigns work, never executes a
command read from a record and never merges a pull request. Execution status,
delivery status and verification are separate facts, and an agent's own claim
of completion is never promoted to acceptance without evidence.
"""

from __future__ import annotations

__all__ = ["activity"]
