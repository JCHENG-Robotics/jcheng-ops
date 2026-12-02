"""Shared documentation metadata extraction.

Version drift is only evaluated against an explicit repository version
declaration (``Version: v1.2.3``), never against dependency versions, quoted
history or arbitrary semver-looking text.
"""

from __future__ import annotations

import re

_VERSION_DECL = re.compile(
    r"^\s*(?:>\s*)?(?:[-*]\s*)?\*{0,2}(?:Version|version)\*{0,2}\s*[:：]\s*\*{0,2}\s*v?(\d+\.\d+\.\d+)\b",
    re.MULTILINE,
)


def declared_version(text: str) -> str | None:
    """Return the first explicit ``Version:`` declaration, if any."""
    match = _VERSION_DECL.search(text)
    return match.group(1) if match else None
