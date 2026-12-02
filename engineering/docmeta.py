"""Shared documentation metadata extraction.

Version drift is only evaluated against an explicit repository version
declaration (``Version: v1.2.3``), never against dependency versions, quoted
history or arbitrary semver-looking text.
"""

from __future__ import annotations

import re

_VERSION_DECL = re.compile(
    r"^\s*(?:>\s*)?(?:[-*]\s*)?\*{0,2}(?:Version|version)\*{0,2}\s*[:：]\s*\*{0,2}\s*"
    r"v?(\d+)\.(\d+)\.(\d+)(?:[-+][0-9A-Za-z.-]+)?\s*$"
)
_VERSION_CORE = re.compile(r"^\s*v?(\d+)\.(\d+)\.(\d+)(?:[-+][0-9A-Za-z.-]+)?\s*$")


def declared_version(text: str) -> str | None:
    """Return the first explicit ``Version:`` declaration outside code fences.

    Only a standalone ``Version: vX.Y.Z`` (optionally a quote/list item and
    bold markers) counts. Dependency versions, history text and fenced code
    examples are not declarations.
    """
    in_fence = False
    fence = ""
    for line in text.splitlines():
        stripped = line.lstrip()
        if stripped.startswith(("```", "~~~")):
            marker = stripped[:3]
            if not in_fence:
                in_fence, fence = True, marker
            elif marker == fence:
                in_fence, fence = False, ""
            continue
        if in_fence:
            continue
        match = _VERSION_DECL.match(line)
        if match:
            return ".".join(match.groups())
    return None


def version_matches(declared: str, actual: str) -> bool:
    """Compare version cores; build/prerelease suffixes do not change the core."""
    declared_match = _VERSION_CORE.match(declared)
    actual_match = _VERSION_CORE.match(actual)
    if declared_match and actual_match:
        return declared_match.groups() == actual_match.groups()
    return declared.strip() == actual.strip()
