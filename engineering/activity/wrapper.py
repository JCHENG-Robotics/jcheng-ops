"""Command wrapper for Codex, Zcode, Antigravity and human-driven shells.

The wrapper registers a run, keeps a *local* heartbeat while the child is alive,
and records the child's real exit code. It deliberately does **not**:

* capture stdout/stderr (raw logs stay wherever the agent already writes them),
* use a shell, or execute any string read back from a record,
* impose a business timeout that would kill training or a long experiment,
* treat exit code 0 as task acceptance,
* clean up any process it did not create.
"""

from __future__ import annotations

import os
import signal
import subprocess
import threading
import time
from pathlib import Path
from typing import Any

from .clock import now_iso
from .store import EventStore


class WrapperResult:
    def __init__(self, exit_code: int, interrupted_by: int | None, heartbeats: int) -> None:
        self.exit_code = exit_code
        self.interrupted_by = interrupted_by
        self.heartbeats = heartbeats

    def as_dict(self) -> dict[str, Any]:
        return {
            "exit_code": self.exit_code,
            "interrupted_by": self.interrupted_by,
            "heartbeats": self.heartbeats,
            "acceptance_asserted": False,
        }


def run_wrapped(
    command: list[str],
    *,
    store: EventStore,
    run_id: str,
    heartbeat_interval_s: int = 15,
    env: dict[str, str] | None = None,
) -> WrapperResult:
    """Run ``command`` (argv, no shell) and return its real exit code."""
    if not command:
        raise ValueError("a command is required after --")
    if heartbeat_interval_s < 1:
        raise ValueError("heartbeat interval must be >= 1 second")

    stop = threading.Event()
    beats = {"count": 0}

    def heartbeat() -> None:
        while not stop.is_set():
            store.write_heartbeat(
                run_id,
                {
                    "run_id": run_id,
                    "heartbeat_at": now_iso(),
                    "wrapper_pid": os.getpid(),
                    "child_pid": process.pid,
                },
            )
            beats["count"] += 1
            stop.wait(heartbeat_interval_s)

    received: dict[str, int] = {}

    def forward(signum: int, _frame: Any) -> None:
        received["signal"] = signum
        try:
            os.killpg(process.pid, signum)
        except (ProcessLookupError, PermissionError):
            pass

    previous: dict[int, Any] = {}
    for signum in (signal.SIGINT, signal.SIGTERM):
        try:
            previous[signum] = signal.signal(signum, forward)
        except (ValueError, OSError):  # pragma: no cover - non-main thread
            pass

    process = subprocess.Popen(
        command,
        start_new_session=True,
        env=env,
        close_fds=True,
    )
    thread = threading.Thread(target=heartbeat, name="agent-activity-heartbeat", daemon=True)
    thread.start()
    try:
        while True:
            try:
                exit_code = process.wait(timeout=1.0)
                break
            except KeyboardInterrupt:  # pragma: no cover - signal handler normally fires
                forward(signal.SIGINT, None)
    finally:
        for signum, handler in previous.items():
            try:
                signal.signal(signum, handler)
            except (ValueError, OSError):  # pragma: no cover
                pass
        stop.set()
        thread.join(timeout=2.0)
        store.write_heartbeat(
            run_id,
            {
                "run_id": run_id,
                "heartbeat_at": now_iso(),
                "wrapper_pid": os.getpid(),
                "child_pid": process.pid,
                "child_exit_code": process.returncode,
            },
        )

    if exit_code < 0:
        exit_code = 128 + (-exit_code)
    return WrapperResult(exit_code, received.get("signal"), beats["count"])


def record_command(command: list[str]) -> dict[str, Any]:
    """Describe a command without persisting arguments (they may hold secrets)."""
    return {
        "command_name": Path(command[0]).name if command else "",
        "argument_count": max(0, len(command) - 1),
        "executed_via": "argv",
        "shell": False,
        "stdout_recorded": False,
        "stderr_recorded": False,
        "arguments_recorded": False,
    }


def elapsed(started: float) -> int:
    return max(0, int(time.monotonic() - started))
