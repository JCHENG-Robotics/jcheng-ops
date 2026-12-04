# IG-01 capability gap audit

> Date: 2026-12-03. Scope: `jcheng-ops`, `JCHENG-Robotics/.github`, Engineering
> Ops M0/M1/M1.1/M1.2, Release Governance Phase F, Governance Pilot 01 and the
> live pull-request state of the ecosystem. Read-only audit; no target
> repository was modified.

## 1. Live event state (re-fetched, not inherited)

| PR | State | Mergeable | Merge state | Behind | CI | Review | Observation |
|---|---|---|---|---:|---|---|---|
| `jcheng-perception#82` | open | conflicting | dirty | 33 | **missing** (`m1-gate` never ran on the head) | approved | 2026-12-03 |
| `jcheng-system#150` | open | conflicting | dirty | 15 | passing (6 checks) | approved | 2026-12-03 |
| `jcheng-system#151` | open | conflicting | dirty | 15 | passing (6 checks) | approved | 2026-12-03 |
| `jcheng-interfaces#36` | **merged** 2026-12-03T14:26:32Z | — | — | — | — | — | history, not an open blocker |

The only textual conflict in all three open PRs is `CHANGELOG.md`. `#150` and
`#151` also carry a **silent ecosystem-lock regression** that Git auto-merges:
their branch lock pins `jcheng-applications 0.1.0`, `jcheng-studio 0.10.0`,
`jcheng-teleop 0.3.0`, `created_at 2026-12-02`, while current `main` pins
`0.2.0`, `0.11.0`, `0.4.0`, `created_at 2026-12-03`. Branch protection on all
three repositories is `strict=false`, 1 approval, code-owner review,
`dismiss_stale_reviews=true`, required checks as listed in
`docs/engineering-ops/integration-governance/PILOT-01-JAZZY-VMR.md`.

## 2. Already implemented and reusable

| Capability | Where | Reuse in IG-01 |
|---|---|---|
| Repository discovery and registry metadata | `engineering/discovery.py`, `configs/engineering.yaml` | Repository scope, roles, exclusions |
| Read-only Git access | `engineering/workspace.py` | `git show`, `rev-parse`, `merge-base`; no fetch/checkout |
| Canonical `Finding` and fingerprints | `engineering/models.py`, `engineering/fingerprint.py` | `IntegrationFinding.to_finding()` projects onto it |
| Canonical `Metric` | `engineering/models.py` | `IntegrationHealth` carries `Metric` objects |
| Debt registry and transitions | `engineering/debt.py` | Future import of integration findings; no auto-close |
| Health snapshot and gate semantics | `engineering/health.py`, `engineering/gate.py` | `known/partial/unknown`, "unknown is not pass" |
| Release compatibility and lock drift | `engineering/release/compatibility.py` | Read-only precedent and contract authority handling |
| Run-directory ownership and path safety | `engineering/run_dir.py` | All IG output goes to an owned run directory |
| Deterministic JSON/Markdown | `engineering/util.py`, `engineering/reporting.py` | Sorted keys, stable ordering |
| Read-only GitHub metadata client | `engineering/workspace.py` (`GITHUB_API`, token, tarball) | Extended with pagination, checks, reviews, protection |

## 3. Implemented but not enabled / not merged

| Item | State | Consequence |
|---|---|---|
| Engineering Ops M1.2 | Implementation merged; **independent final review pending** (`M1.2-QA-REPORT.md`; `ROADMAP.md`) | M2 cannot be declared started |
| Release Governance Phase F | Implemented read-only and merged (`RELEASE-GOVERNANCE.md`) | Reusable precedent, not a stage authorization |
| Architecture/contracts checks | Report-only / worktree diagnostics; freezing is M2 | IG does not duplicate them |
| OPS-01 runtime trust | `Operational Trust Pending` (transition-06) | IG does not claim end-to-end trust isolation |
| M2 readiness | "A read-only multi-repo change-set view (PRs, heads, merge order, dependencies) without auto-merge" is the minimum viable M2 (`M2-READINESS-ASSESSMENT.md`) | IG-01 is exactly that scope, delivered as a prototype pending approval |

## 4. Missing before this round

- Organisation-wide PR inventory (heads, bases, merge base, ahead/behind,
  mergeability, draft, review decision, required checks, CI, files, freshness,
  dependencies, target baseline, evidence source, timestamp).
- Integration problem taxonomy and diagnosis.
- Isolated three-way conflict verification with file and line regions.
- PR dependency graph, cycle detection, serialization and critical path.
- Integration planner with waves and rationale.
- Structured remediation handoff (dry-run).
- Head-SHA-bound verification evidence.
- Integration health metrics.

All of the above now exist as a **read-only offline prototype** under
`engineering/integration/`. None of them changes a target repository.

## 5. Explicitly prohibited behaviours (existing rules)

From `docs/engineering-ops/BOUNDARIES.md`, `M0-DECISIONS.md` and
`docs/engineering-ops/README.md`:

- No write to any target repository; no `checkout`, `reset`, `stash`, `clean`,
  `rebase`, `pull`, `fetch` or `push`.
- No auto-remediation, auto-merge, dependency upgrade or scheduled workflow.
- No `ExecuteMotion`, servo path, DDS, device, robot IP or SSH.
- No second architecture rule set, contract authority or version declaration.
- No deleting worktrees or branches.
- No hardware claim from an offline test.

`engineering/integration/` complies: it issues only `GET` requests and read-only
Git verbs; conflict analysis runs `git merge-tree` / `git merge-file` in a
private temporary directory.

## 6. Requires Owner/Board approval (not granted here)

| Change | Why it needs approval |
|---|---|
| Starting M2 | `BOUNDARIES.md` §8: "M2 requires a new approval" |
| IG-02 write dispatch / remediation orchestration | Writes branches/PRs in business repositories |
| IG-03 scheduled/event-driven monitoring | Scheduled workflows are not approved (D6) |
| IG-04 policy-controlled queue | Changes merge ordering and potentially branch protection |
| Any merge, tag, release, force-push, rebase | Controlled Git Operations: Board authority |
| Changing the IG thresholds to gate merges | Measurement thresholds must not become merge authority without review |

## 7. Stage-gate conclusion

| State | Result |
|---|---|
| DESIGN READY | **Yes** |
| IMPLEMENTATION COMPLETE (IG-01 read-only prototype) | **Yes, within the declared read-only scope** |
| OFFLINE VERIFIED | **Yes** (207 engineering tests, 66 integration tests; both repository gates pass; deterministic replay fixture) |
| ONLINE READ-ONLY VERIFIED | **Yes, for this observation** (live GitHub read-only scan of the four PRs; no write) |
| INDEPENDENT QA PASS | **Yes** — re-verification found no BLOCKING defect; two non-blocking truthfulness/determinism gaps were fixed and tested (`QA-REPORT.md`) |
| REMEDIATION AUTHORIZED | **No** |
| CONTINUOUS MONITORING ENABLED | **No** |

M1.2 independent review remains open, so this round does **not** declare M2
started. It delivers the design, the offline prototype, the live read-only
evidence and the approval material requested by the IG-01 brief.
