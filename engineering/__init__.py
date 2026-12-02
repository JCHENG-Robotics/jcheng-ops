"""Engineering Ops: a host-side, read-only engineering governance plane.

This package is intentionally independent of ``robot/`` and ``studio/``. It
never imports the Runtime Ops code, never joins DDS, never opens a device and
never sends a motion command.
"""

__version__ = "0.1.0"

ENGINEERING_SCHEMA_VERSION = 1
RULES_VERSION = "m1.2"
