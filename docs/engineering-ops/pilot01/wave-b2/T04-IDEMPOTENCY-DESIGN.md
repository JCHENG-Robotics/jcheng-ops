# T04 / SYS-005 Idempotency Design

Date: 2026-12-02. Baseline: `d12bab6336ccb1217e14b7f98f79a1f73ed99c67`.

## State model

Per executor instance and raw `idempotency_key`:

```
Absent -> In Progress -> Terminal
```

- `In Progress` is written under the executor's admission lock before any
  validation/write; it carries the payload hash.
- `Terminal` is written exactly once by the existing terminal-result path.
- A duplicate while In Progress is rejected `MOTION_BUSY`; it does not execute
  and does not block Stop.
- A terminal duplicate with the same payload returns the first result.
- A different payload for the same key is `IDEMPOTENCY_CONFLICT`.
- A failed validation/rejection before a physical write cancels the entry, so
  a corrected new intent can use a new key (not the same key with a different
  payload).

## Capacity and retention

- Bounded by `max_entries` (default 1024), process-local.
- No TTL eviction and no LRU eviction. Evicting a terminal key would allow a
  late retry to execute the physical action again.
- At capacity, new keys are rejected before execution with `MOTION_BUSY`
  ("capacity exhausted; existing keys remain queryable, new keys unavailable
  until executor restart"). In-progress and terminal entries are never evicted.
  Waiting for a completion or changing to a new key does not restore capacity
  once all entries are terminal; only replacing the executor/process does.
- Terminal entries persist for the executor instance lifetime (including
  safety reset). Reset does not re-enable an old key; use a new key for a new
  intent.

## Linearization and Stop

- Admission (`admit`) and the active check happen under the executor's short
  admission/active lock; no motion execution is under the cache lock.
- The cache lock is never held across a bridge write or settle wait, so Stop
  and holds do not wait on it.
- Existing stop/abort/unknown terminal paths write the terminal cache entry.
- UNKNOWN is a terminal state; a retry returns the same UNKNOWN result rather
  than re-executing.
- Unexpected exceptions after admission write an UNKNOWN terminal where the
  executor has a report; if that fails, the in-progress entry remains and
  blocks retries rather than allowing a duplicate.

## Scope and limitations

- This guarantee is limited to the executor instance lifetime; it is not
  cross-process exactly-once or restart-persistent.
- A new executor/process starts with an empty cache. Restart is not a proven
  safe idempotency recovery mechanism; callers must not reuse a key for a new
  intent.
- The cache key is the raw idempotency key within one executor instance; lease
  generation/reset does not clear terminal entries. An old terminal key
  returns its old result without a new physical action.
- At capacity the executor fails closed for new keys until the executor/process
  is replaced. Existing terminal keys remain queryable; this is deliberate,
  because eviction would be unsafe.
- Long-term persistence and safe session lifecycle are separate future design;
  no database/distributed cache is introduced.

## B2QA-01/02 terminal and exception ordering

- Terminal cache/active state is committed before EvidenceStore.record_motion.
  Evidence failure leaves a terminal result with an empty evidence_id, records
  `evidence_failures`, and best-effort records an `evidence_write_failed`
  event; it cannot leave In Progress or rewrite the outcome.
- Admission/validation exceptions cancel only before any protected write.
  Post-write or unknown exceptions produce a terminal UNKNOWN (with a
  last-resort MotionResult if UNKNOWN handling also fails); they are never
  cancelled back to Absent.
- Payload identity is captured at admission and used for complete/cancel; a
  mutable MotionCommand changed during execution cannot strand the entry.
- Terminal writes use safe state positions; a bridge.state failure yields an
  empty measurement list rather than leaving In Progress.

## B2QA-02R / 04R / 05 exception, identity and safety closure

- Handler-internal exceptions: `_StopAbort.action`, `_aborted`,
  `MotionRejected` handling run inside an outer execution handler. If a handler
  itself raises, execution falls back to a terminal UNKNOWN (or a last-resort
  terminal MotionResult) instead of escaping with the entry In Progress or
  cancelling after a possible protected write.
- Lifecycle exceptions: `MotionArbiter.tick` catches hardware.tick and
  streaming.poll failures, terminalizes the active motion via `_fail_active`
  (UNKNOWN, safety latched) and only then re-raises. start_streaming and other
  lifecycle entries use the same fail-active path. `bridge.state` read failure
  yields empty state positions rather than a stranded active entry.
- Identity freeze: admission captures both `payload_hash` and the raw
  `idempotency_key` into active state; complete/cancel/in-progress always use
  the captured values. Mutating either field on the live MotionCommand can no
  longer strand an entry, make a terminal key unreachable, or allow a second
  execute under the same key. A dedicated idempotency_key mutation test covers
  this alongside the payload mutation test.
- UNKNOWN safety consistency: fail-before-terminal ordering is preserved with
  the stop hold guard; the latch happens before the terminal write; a terminal
  is never overwritten by a later duplicate. UNKNOWN results remain
  non-retryable, and Reset/Arm/Execute do not clear the terminal cache.
- `evidence_failures` growth, failure-evidence observability and cache lifetime
  are registered as future runtime governance items; no logging/persistence is
  added here, and no TTL/LRU/eviction is introduced.

## B2QA-R2 lifecycle consistency

- A streaming terminal in the idempotency cache/safety latch is not proof that
  the physical executor stopped. On `streaming.poll` failure the arbiter keeps
  the active slot, terminalizes UNKNOWN, and requests the existing
  `StreamingSession.hold("SAFETY")` path. `tick` releases the active slot only
  after the session reports its own terminal (hold ack or hold timeout), using
  the normal `_complete_streaming` cleanup. A new key stays `MOTION_BUSY` while
  that physical outcome is unresolved; operator `stop()` remains reachable
  because it does not depend on `active.terminal`.
- `PiperTrajectoryExecutor._terminalize_unhandled` re-establishes the Wave A
  stop-hold guard around the fallback latch and terminal commit when `_unknown`
  itself fails. Reset/Arm observe `SAFETY_STOP_LATCHED` (stop hold in progress)
  throughout that window instead of clearing or arming early; the guard is
  balanced afterwards and the terminal is committed before release.
- Tests use the real `StreamingSession` with a fake executor port plus a
  one-shot poll fault, and a blocking latch barrier for the Piper fallback.
  They assert idempotent terminal, safety latch, lifecycle release, operator
  hold reachability, no extra plan/write for the same key, and admission of a
  new key only after session terminal + explicit reset/re-arm.
