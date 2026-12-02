# Wave C/D Candidate Reprioritization (read-only)

Frozen mains used: system `1347735`, learning `f7dc69e`, studio `bbf8a23`,
teleop `e02cdc6`, applications `3d3821d`, ops `a7f6f20`.

No production code, worktree or schedule was changed.

| Task | Evidence on current main | Decision | Rationale / precondition |
|---|---|---|---|
| T08 quick defects/F821 | F821 fixes for system/studio merged in B2; teleop/learning not in scope | **Done** | No remaining F821 target listed for this task |
| T09 Studio validation/config split | Router/settings/pose helpers remain large; no new fault evidence | **Defer** | Refactor-only; needs characterization and a feature-driven reason |
| T10 Studio task/visual split | Same | **Defer** | golden plan/frame and e2e required first |
| T11 ExperimentLab frontend split | Frontend build/gate green; no defect evidence | **Defer** | Maintenance-only; do after feature freeze |
| T12 Studio B4 legacy motion removal | Boundary waiver deadline 2026-12-31; legacy entry points still need inventory | **Proceed (time-boxed)** | Governance deadline; must prove no live references and 410 behavior |
| T13 Applications script/model split | No active defect; golden report risk | **Defer** | Characterization/golden first |
| T14 Learning validator split | `Validator._check_episode` C901 82 and `_check_provenance` 22 remain | **Needs Evidence** | Requires table-driven characterization; high regression risk |
| T15 System safety/executor split | `SafetySupervisor.validate` C901 59; `HardwareExecutor.execute` 22; `PiperTrajectoryExecutor._run` 18 | **Defer** | Safety behavior frozen; only after characterization and no behavior delta |
| T16 F401 bulk/tool C901 | Mostly style noise; 44 F401 across repos | **Drop for now** | Low fault probability; batch churn risks review fatigue |
| T17 Docs/rule corrections | DOC-VERSION-DRIFT rules and acceptance vocabulary | **Proceed** | Low risk; improves evidence clarity |
| Worktree cleanup | ~174 worktrees incl. /tmp; triage candidates only | **Needs Evidence** | Requires owner/PR occupancy proof and manual approval |
| Ops OPS-01 closure evidence | Caller-supplied hash is a real governance hole | **Proceed (M2 minimum)** | Verify registry-owned evidence hash/review |
| Ops OPS-03 architecture/contracts binding | Still worktree diagnostics | **Proceed (M2 minimum)** | Bind to manifest before gating |
| Ops OPS-06 audit drift | Frozen batch hash exists | **Proceed** | Report drift explicitly |
| Ops OPS-02/08 runner | Studio/Teleop runners now exist; image reproducibility remains | **Needs Evidence** | Freeze image/venv identity; keep Unknown/Partial where unavailable |
| Ops OPS-05 worktree occupancy | No `/proc`/PR association | **Defer** | Manual snapshot remains a lead, not proof |

## Suggested order

1. T17 docs/rule corrections (low risk).
2. OPS-01/OPS-03/OPS-06 M2-minimum governance fixes.
3. T12 B4 removal before 2026-12-31, with inventory and boundary-gate proof.
4. T14/T15 only with characterization and explicit behavior-freeze approval.
5. Everything else remains Defer/Drop until a real defect or feature need.

No C901 "zero" target is proposed. Complexity work is justified only by
measurable fault/review risk, not by finding-count reduction.
