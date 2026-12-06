from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

from engineering.activity.store import EventStore
from engineering.activity.wrapper import elapsed, record_command, run_wrapped


def test_wrapper_preserves_exit_code_and_writes_local_heartbeat(tmp_path: Path) -> None:
    store = EventStore(tmp_path / "state")
    result = run_wrapped(
        [sys.executable, "-c", "import sys; sys.exit(7)"],
        store=store,
        run_id="run-20261207T020000Z-wrapper",
        heartbeat_interval_s=1,
    )
    assert result.exit_code == 7
    assert result.interrupted_by is None
    heartbeat = store.read_heartbeat("run-20261207T020000Z-wrapper")
    assert heartbeat is not None
    assert heartbeat["run_id"] == "run-20261207T020000Z-wrapper"
    assert result.as_dict()["acceptance_asserted"] is False


def test_wrapper_does_not_capture_or_record_arguments() -> None:
    description = record_command(["tool", "--token", "secret-value"])
    assert description["command_name"] == "tool"
    assert description["argument_count"] == 2
    assert description["arguments_recorded"] is False
    assert description["stdout_recorded"] is False


def test_wrapper_does_not_touch_unrelated_processes(tmp_path: Path) -> None:
    unrelated = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    try:
        store = EventStore(tmp_path / "state")
        result = run_wrapped(
            [sys.executable, "-c", "import sys; sys.exit(0)"],
            store=store,
            run_id="run-20261207T020000Z-wrapper",
            heartbeat_interval_s=1,
        )
        assert result.exit_code == 0
        assert unrelated.poll() is None
    finally:
        unrelated.kill()
        unrelated.wait(timeout=5)


def test_wrapper_forwards_sigterm_to_its_own_child(tmp_path: Path) -> None:
    """A helper process runs the wrapper; SIGTERM must reach only its child."""
    repo_root = Path(__file__).resolve().parents[1]
    script = (
        "from engineering.activity.store import EventStore\n"
        "from engineering.activity.wrapper import run_wrapped\n"
        f"store = EventStore({str(tmp_path / 'state')!r})\n"
        "result = run_wrapped(['bash', '-c', 'sleep 30'], store=store, "
        "run_id='run-20261207T020000Z-signal', heartbeat_interval_s=1)\n"
        "print(result.exit_code, result.interrupted_by, flush=True)\n"
    )
    helper = subprocess.Popen(
        [sys.executable, "-c", script],
        cwd=str(repo_root),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        heartbeat = tmp_path / "state" / "heartbeats" / "run-20261207T020000Z-signal.json"
        deadline = time.monotonic() + 10
        while not heartbeat.is_file() and time.monotonic() < deadline:
            if helper.poll() is not None:
                break
            time.sleep(0.05)
        assert heartbeat.is_file()
        helper.terminate()
        out, err = helper.communicate(timeout=15)
    finally:
        if helper.poll() is None:
            helper.kill()
            helper.wait(timeout=5)
    assert helper.returncode == 0, err
    exit_code, interrupted_by = out.split()
    assert interrupted_by == "15"
    assert exit_code in ("143", "130")


def test_elapsed_is_non_negative() -> None:
    assert elapsed(time.monotonic()) == 0
