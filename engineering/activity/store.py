"""Append-only event storage.

Each event is its own immutable JSON file, so two agents never overwrite one
another. Writes are content-addressed and idempotent: re-writing the same
``event_id`` with the same bytes is a no-op, while a different body under an
existing id is a hard conflict and is never silently replaced.

Local state (heartbeats, quarantine, caches) and the Git-shared event directory
use the same store class; only the quarantine behaviour differs. A corrupt
record is isolated and reported, never dropped, and never hides the rest of the
directory.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Any, Iterable

from .models import validate_event


class EventConflict(RuntimeError):
    """The same event_id already exists with different content."""

    def __init__(self, event_id: str, path: Path) -> None:
        super().__init__(
            f"event {event_id} already exists at {path} with different content; "
            "events are immutable and were not overwritten"
        )
        self.event_id = event_id
        self.path = path


class CorruptEvent(RuntimeError):
    """A stored event that cannot be parsed or validated."""

    def __init__(self, path: Path, reason: str) -> None:
        super().__init__(f"{path}: {reason}")
        self.path = path
        self.reason = reason


def canonical_json(payload: Any) -> str:
    return json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True) + "\n"


def event_digest(event: dict[str, Any]) -> str:
    body = {key: value for key, value in event.items() if key not in ("digest", "redaction")}
    encoded = json.dumps(body, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return "sha256:" + hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def _atomic_create(path: Path, text: str) -> bool:
    """Create ``path`` atomically and exclusively.

    Returns True when this call created the file, False when it already existed.
    The temporary file is written in the same directory and linked into place
    with ``os.link`` so a crash can never leave a half-written event.
    """
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        newline="\n",
        prefix=f".tmp-{path.name}.",
        dir=str(path.parent),
        delete=False,
    )
    try:
        with handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        try:
            os.link(handle.name, path)
            return True
        except FileExistsError:
            return False
    finally:
        try:
            os.unlink(handle.name)
        except FileNotFoundError:
            pass


def atomic_replace(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix=f".tmp-{path.name}.", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)


class EventStore:
    def __init__(self, root: Path, *, shared: bool = False) -> None:
        self.root = Path(root)
        self.shared = shared
        self.events_dir = self.root / "events"
        self.heartbeat_dir = self.root / "heartbeats"
        self.quarantine_dir = self.root / "quarantine"
        self.problems: list[dict[str, Any]] = []

    # -- writing -----------------------------------------------------------
    def write(self, event: dict[str, Any], *, validate: bool = True) -> tuple[Path, bool]:
        if validate:
            errors = validate_event(event)
            if errors:
                raise ValueError("invalid event: " + "; ".join(errors))
        event = dict(event)
        event.setdefault("digest", event_digest(event))
        path = self.events_dir / f"{event['event_id']}.json"
        text = canonical_json(event)
        if _atomic_create(path, text):
            return path, True
        existing = self._read_exact(path)
        if existing == event:
            return path, False
        raise EventConflict(str(event["event_id"]), path)

    def write_heartbeat(self, run_id: str, payload: dict[str, Any]) -> Path:
        path = self.heartbeat_dir / f"{run_id}.json"
        atomic_replace(path, canonical_json(payload))
        return path

    def read_heartbeat(self, run_id: str) -> dict[str, Any] | None:
        path = self.heartbeat_dir / f"{run_id}.json"
        if not path.is_file():
            return None
        try:
            return json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return None

    # -- reading -----------------------------------------------------------
    def _read_exact(self, path: Path) -> dict[str, Any]:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise CorruptEvent(path, f"cannot parse JSON: {exc}") from exc
        if not isinstance(data, dict):
            raise CorruptEvent(path, "event file is not a JSON object")
        return data

    def read_events(self, *, strict: bool = False) -> list[dict[str, Any]]:
        events: list[dict[str, Any]] = []
        self.problems = []
        if not self.events_dir.is_dir():
            return events
        for path in sorted(self.events_dir.glob("*.json")):
            try:
                event = self._read_exact(path)
                errors = validate_event(event)
                if errors:
                    raise CorruptEvent(path, "; ".join(errors))
            except CorruptEvent as exc:
                self.problems.append(self._isolate(exc))
                if strict:
                    raise
                continue
            events.append(event)
        return events

    def _isolate(self, error: CorruptEvent) -> dict[str, Any]:
        problem = {"path": str(error.path), "reason": error.reason}
        if self.shared:
            # Committed records are never rewritten by a reader; report loudly.
            problem["action"] = "reported (shared record left in place)"
            return problem
        self.quarantine_dir.mkdir(parents=True, exist_ok=True)
        target = self.quarantine_dir / error.path.name
        if target.exists():
            target = self.quarantine_dir / f"{error.path.stem}.{os.getpid()}.json"
        try:
            os.replace(error.path, target)
            problem["action"] = f"moved to {target.name}"
            problem["quarantined"] = str(target)
        except OSError as exc:  # pragma: no cover - filesystem failure
            problem["action"] = f"quarantine failed: {exc}"
        return problem

    def find(self, event_id: str) -> dict[str, Any] | None:
        path = self.events_dir / f"{event_id}.json"
        if not path.is_file():
            return None
        return self._read_exact(path)


def load_events(directories: Iterable[Path]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Load several stores, de-duplicating identical event ids.

    A shared directory and a local directory may contain the same event after an
    export. Identical duplicates collapse. When the local record and the shared
    redacted record share an ``event_id``, the redacted/shared representation is
    kept so a published event does not look like a conflict on every read.
    Genuinely different records under one id are reported instead of picking a
    winner.
    """
    events: dict[str, dict[str, Any]] = {}
    problems: list[dict[str, Any]] = []
    for directory in directories:
        store = EventStore(Path(directory), shared=True)
        for event in store.read_events():
            event_id = str(event.get("event_id"))
            existing = events.get(event_id)
            if existing is None:
                events[event_id] = event
            elif existing == event:
                continue
            elif bool(existing.get("redaction")) != bool(event.get("redaction")):
                # Prefer the redacted published view over the local original.
                events[event_id] = event if event.get("redaction") else existing
            else:
                problems.append(
                    {
                        "path": str(Path(directory) / f"{event_id}.json"),
                        "reason": "conflicting duplicate event_id across directories",
                        "action": "both records kept out of the merged view",
                    }
                )
                events.pop(event_id, None)
        problems.extend(store.problems)
    return [events[key] for key in sorted(events)], problems
