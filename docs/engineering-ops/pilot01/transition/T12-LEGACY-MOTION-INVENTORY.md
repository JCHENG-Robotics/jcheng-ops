# T12 — B4 Legacy Motion Inventory (read-only)

Baseline: `jcheng-studio` main `bbf8a2317be2a89bd942dc60a34a82f89d3bb409`
(Studio #37). Waiver: `.github/boundary-waivers.yaml` W-2026-11-27-01, rule B4,
expires **2026-12-31**.

No code, route, adapter, waiver or worktree was changed.

## 1. Reference inventory

| Area | Reference | Category | Notes |
|---|---|---|---|
| HTTP routes | `backend/app/api/routes.py`: `_legacy_motion_gate`, `_LEGACY_MOTION_ROUTES`, dependencies on execute/stop/chassis routes | **B — compatibility rejection** | Default path returns 410 `LEGACY_MOTION_DISABLED` before body validation |
| Policy helper | `backend/app/legacy_motion.py`: paths, `legacy_motion_error`, hints | **B** | Contains the only `/motion/dispatch` string in the backend; static test enforces this |
| Application ops | `backend/app/application/motion_ops.py`: `_require_legacy_motion`, execute/stop/chassis pulse | **B** | Guarded; no normal-path caller without double switch |
| Adapter | `backend/app/adapters/hardware.py`: `legacy_motion` flag, `_legacy_motion_guard`, `_dispatch_checks`, `_post_dispatch`, `chassis_pulse`, legacy `stop` | **B** | Adapter motion transport is directly callable only with both switches |
| Config | `backend/app/config.py`: `legacy_motion_enabled`, `ARMPI_MODE=legacy` + `ARMPI_ENABLE_LEGACY_MOTION=1` validation | **B** | Double switch; switch alone warns and stays disabled |
| Console config | `backend/app/console_config.py` / `configs/consoles.yaml`: `legacy_gateway` flag | **B / D** | Selects a legacy read-only console gateway; not the `/motion/dispatch` route. Must not be removed blindly with motion paths |
| Frontend | `frontend/src/api/types.ts`: `legacy_gateway: boolean` | **D — type only** | No frontend call to `/api/motion/execute`, `/api/motion/stop` or `/chassis/pulse` |
| Tests | `backend/tests/test_legacy_motion_disabled.py` | **B — compatibility** | 410 default, empty lease, no adapter call, double-switch behavior, static path scan |
| Tests | `backend/tests/test_hardware_motion.py`, `test_api.py`, `test_task.py`, `test_pose_takeover.py` | **B — test coverage** | Some enable legacy explicitly to cover the deprecated branch |
| Docs | `docs/INTEGRATION.md`, `docs/legacy/*`, `docs/MIGRATION.md`, `ACCEPTANCE.md`, `ROADMAP.md`, `CHANGELOG.md` | **B — documented compatibility** | Keep deprecation/migration record; do not delete docs to hide the finding |
| CLI/tools | No legacy motion caller found in Studio scripts/tools | **D — none** | No offline tool depends on dispatch |
| Other repos | No `ARMPI_ENABLE_LEGACY_MOTION`, `legacy_motion` or `/api/motion/execute` references in applications/teleop/system/learning/interfaces/.github | **D — none** | No cross-repo caller found; `E` only for future unknown external operators |
| Boundary waiver | `.github/boundary-waivers.yaml` B4 | **B — governance** | Waiver must remain until B4 finding and `/motion/dispatch` are gone |

**A — normal runtime dependency: none found.** Default startup cannot expose
legacy motion without both switches, and the 410 gate runs first.

**E — cannot confirm:** external operators may still use the deprecated
double-switch mode during the migration window; no live deployment evidence was
available.

## 2. Minimal removal plan (not executed)

1. Split `legacy_motion_error`/hints into a non-motion compatibility module so
   the default backend no longer imports a module that itself owns the
   `/motion/dispatch` vocabulary.
2. Keep the three HTTP paths as unconditional 410 stubs for one deprecation
   window; remove the `legacy_motion_enabled` branch, so the double switch can
   no longer enable motion.
3. Remove `MotionOperations` legacy execute/stop/chassis implementations and the
   `HardwareAdapter` dispatch/stop/chassis-pulse methods and
   `LEGACY_*_PATH` constants.
4. Keep the read-only `legacy_gateway` console flag only if a separate read-only
   use is proven; otherwise remove it in a follow-up, not mixed into B4.
5. Remove the B4 waiver only after a fresh boundary scan shows no
   `/motion/dispatch` and no B4 violation.

## 3. Compatibility and rollback

- Compatibility: double-switch operators lose legacy motion at the planned
  retirement; default 410 behavior and system-authorized intent/stop paths are
  unchanged.
- Rollback: revert the removal PR as a unit; the deprecation stub and waiver
  return. No data migration.
- Do not remove `test_legacy_motion_disabled.py`; rewrite it to assert the
  permanent 410 stubs.
- `test_hardware_motion.py` legacy-enabled cases must be deleted or converted to
  assert the new 410/no-adapter behavior, not silently skipped.

## 4. Exit criteria

- `POST /api/motion/execute`, `/api/motion/stop`, `/api/chassis/pulse` remain 410
  by default (and after the double switch is removed).
- No `/motion/dispatch` string outside the compatibility module/docs.
- Boundary gate/B4 scan clean; B4 waiver removed only after that.
- Full Studio backend suite and repository gate green; CI 3/3.
