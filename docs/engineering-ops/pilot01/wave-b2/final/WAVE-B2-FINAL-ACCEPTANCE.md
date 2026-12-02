# Wave B2 Final Acceptance

- Generated: 2026-12-02T10:29:05Z
- Wave: B2 (authorized offline scope)
- System final main: `1347735ba8890ba722d3affeb42f5512925350db`
- Studio final main: `a7be87ff30a35fca7c103d88fd50291f9fb63e5c`
- Debt closure: none; TD-0005 stays `Confirmed` / `Currently Confirmed`
- Deployment Ready: **No**
- DB-01/02/03/04: **Open**

## 1. Merge record

| PR | Repo | QA head | Merge commit | Final main | State |
|---|---|---|---|---|---|
| #135 T04/SYS-005 | jcheng-system | `ad29738e73189f54c39c0c06b3cd026ad1c9d0f1` | `ffbd20ebf6627c641afc191de915a558c02da3eb` | `1347735ba8890ba722d3affeb42f5512925350db` | Merged |
| #136 T08/F821 | jcheng-system | `730c21645298f61166a1f1494a881a58c20a7c02` | `1347735ba8890ba722d3affeb42f5512925350db` | `1347735ba8890ba722d3affeb42f5512925350db` | Merged |
| #36 T08/F821 | jcheng-studio | `365821855fa76c96bdcf2b3112dee7dbcea11529` | `a7be87ff30a35fca7c103d88fd50291f9fb63e5c` | `a7be87ff30a35fca7c103d88fd50291f9fb63e5c` | Merged |

Both PR branches had merged the then-current system main (`5e583ed`) before
merge. Approved-source diff across those main syncs was empty; the only
additional content was #137 under `deploy/piper-cell/` and docs/evidence, with
no overlap with the approved T04/F821 files. Effective content:

- #135 merge tree equals approved head `b3b5a51` (tree diff empty).
- #136 effective diff is exactly `sim_bridge.py` + `tests_ros/test_sim_bridge_annotations.py`.
- #36 merge main `a7be87f` contains only the approved adapter F821 change.

## 2. System final verification

Independent detached worktree at `1347735ba8890ba722d3affeb42f5512925350db`.

| Check | Result | Evidence |
|---|---|---|
| Full tests | **589 passed**, exit 0 | `SYSTEM-full.txt` |
| T04 idempotency targeted | **29 passed**, exit 0 | `SYSTEM-t04-targeted.txt` |
| Wave A/B1 targeted regression | **83 passed**, exit 0 | `SYSTEM-waveA-B1-regression.txt` |
| Streaming lifecycle + UNKNOWN guard | **3 passed**, exit 0 | `SYSTEM-streaming-unknown-guard.txt` |
| F821 annotation test (local) | **Unknown** (no `builtin_interfaces`/ROS env), collection error recorded | `SYSTEM-f821-annotations.txt` |
| F821 static (`flake8 --select=F821`) | clean, exit 0 | `SYSTEM-f821-static.txt` |
| Repository gate | OK | `SYSTEM-repo-gate.txt` |
| Ops same-scope scan | complete, **36 findings = baseline 36**, no F821; commit `1347735`, clean/non-degraded; scan `sha256:7ada2493ad8ec1ce9304349fd` | `wave-b2-final-system-audit/` |
| CI, final main | **success 6/6** incl. m5 ROS jobs (run 46861138176) | GitHub run |

The F821 annotation regression test executes in CI's ROS jobs (`tests_ros` is
run by the m5 workflows); the final-main run passed. Local execution is
reported Unknown, not passed.

## 3. Studio final verification

Independent detached worktree at `a7be87ff30a35fca7c103d88fd50291f9fb63e5c`.

| Check | Result | Evidence |
|---|---|---|
| F821 actual call path (base adapter) | static clean: pyflakes exit 0, compileall exit 0 | `STUDIO-pyflakes-base.txt`, `STUDIO-compileall.txt` |
| Backend tests (local) | **Unknown** (`fastapi` missing), exit 4 | `STUDIO-backend-f821.txt` |
| Frontend build (local) | **Unknown** (`tsc` missing), exit 127 | `STUDIO-frontend-build.txt` |
| Repository gate | OK | `STUDIO-repo-gate.txt` |
| Ops same-scope scan | **partial**, 34 findings (tsc unavailable), no F821; commit `a7be87f`, clean/non-degraded; scan `sha256:3b3a6af4c1bea0b5b32a4abff` | `wave-b2-final-studio-audit/` |
| CI, final main | **success** (run 46860477518: studio-gate, backend tests, frontend build) | GitHub run |

Local backend/frontend limitations are recorded as Unknown/Partial; CI is the
trusted runner evidence for those checks.

## 4. Red/green record

- Initial red on d12bab6: two concurrent same-key requests produced
  `enable_calls=2`.
- B2QA red on `a3758bc`: 5 failed / 1 passed.
- B2QA-R red on `1975835`: 6 failed / 21 deselected.
- B2QA-R2 red on `9e96ddc`: 2 failed / 27 deselected (streaming hold/release,
  fallback Reset/Arm guard).
- Final green: system 589 full / 29 targeted / 83 Wave A/B1; studio CI 3/3;
  Ops 36=36 system, 34 partial studio.

## 5. Formal status

- SYS-005 Offline Remediation: **Passed within declared executor-local scope**.
- System F821: **Verified on final main** (CI ROS run + static clean).
- Studio F821: **Verified on final main within available runner scope**
  (CI backend/frontend/gate passed; local backend/tsc Unknown).
- Wave B2 Authorized Offline Scope: **Complete**.
- Deployment Ready: **No**.
- DB-01/02/03/04: **Open**.
- SYS-004 independent safety policy item: retained separately.

## 6. Residual risks (registered, not implemented)

1. Idempotency is guaranteed only for the lifetime of an executor instance.
2. The 1024-entry capacity bound fails closed for new keys; after exhaustion new
   keys are unavailable until executor restart (availability limit).
3. No cross-process or restart exactly-once guarantee.
4. `evidence_failures` growth, observability and retention are unresolved
   runtime governance items.
5. Command objects remain mutable; execution content ownership is not frozen
   beyond the captured payload hash/idempotency key.
6. Streaming hold request failure or persistent communication faults limit
   automatic recovery; the active slot remains until session terminal.
7. Hold timeout does not represent a verified physical stop.
8. Recovery of the real device after UNKNOWN still requires independent
   hardware safety verification.

## 7. Boundaries

No additional production remediation, no debt closure, no robot access, no
deployment, no motion commands, no worktree cleanup, no schedule. Wave B3
requires independent authorization.
