# Stage gate and permission review

> Date: 2026-12-03. This document records what is implemented, what is enabled,
> and what still requires the Owner. It is an approval request, not an approval.

## 1. Where the programme actually is

| Gate | Evidence | Status |
|---|---|---|
| M0 decisions D1–D7 | `M0-DECISIONS.md` | Approved 2026-12-01 |
| M1 / M1.1 / M1.2 implementation | `M1-REPORT.md`, `M1.1-QA-REPORT.md`, `M1.2-QA-REPORT.md` | Implemented and merged |
| M1.2 independent final review | `ROADMAP.md` "M2 does not start before that review" | **Pending** |
| Governance Pilot 01 | `pilot01/` | Complete offline; no debt closed |
| Release Governance Phase F | `RELEASE-GOVERNANCE.md` | Read-only, merged |
| M2 | `ROADMAP.md`, `BOUNDARIES.md` §8 | **Not started; requires a new approval** |

Consequence: IG-01 is delivered as **design + read-only offline prototype +
live read-only evidence + approval material**. It does not declare M2 started,
does not enable dispatch and does not merge anything.

## 2. Capability status

| Capability | Implemented | Enabled by default | Write side |
|---|---|---|---|
| Live read-only observation (`scan --online`) | Yes | No (needs `--online`) | none |
| Snapshot replay | Yes | Yes | none |
| Diagnosis (19 problem types) | Yes | Yes | none |
| Isolated conflict analysis | Yes | Yes | temp dir only |
| Dependency graph / planner | Yes | Yes | none |
| Dispatch handoff | Yes (dry-run) | Yes (dry-run only) | **none**; `--execute` rejected |
| Verification evidence | Yes | Yes | none |
| Health metrics | Yes | Yes | none |
| Scheduling / webhooks | No | No | n/a |
| Auto-merge / queue mutation | No | No | n/a |
| Writing to a business repository | No | No | prohibited |

## 3. Permission matrix

| Action | IG-01 | Requires |
|---|---|---|
| Read GitHub PR/check/review metadata | allowed (read-only `GET`) | token at `~/.config/jcheng/github-token` |
| Read local Git objects with `show/log/merge-base/merge-tree` | allowed | none |
| Write reports under `~/.local/state/jcheng/engineering/` | allowed | owned run directory |
| Create a branch/worktree/PR in a business repo | not implemented | IG-02 Owner authorization |
| Push, force-push, rebase, cherry-pick, amend | prohibited | Board |
| Merge a PR / enable auto-merge | prohibited | Board |
| Change branch protection, approvals, checks | prohibited | Board |
| Scheduled or event-driven run | not implemented | IG-03 approval; D6 currently “not approved” |
| Robot/device/DDS/motion | prohibited | never in Ops |
| Tag or release | prohibited | Board |

## 4. Trust caveat

The transition-06 report records `OPS-01 / M2.1 Operational Trust Pending`: a
same-user agent could alter the environment that runs the tool. IG-01 therefore
does not claim that a production run is executed by an Owner-controlled runner.
It reports; it does not act on a write surface. Any future write dispatch must
solve runner trust first.

## 5. Approval request

The Owner is asked to decide, explicitly and separately:

| ID | Request | Not covered by this request |
|---|---|---|
| **IG-01** | Accept the read-only design, prototype, tests and live read-only evidence; permit read-only monitoring to be run manually | no writes, no schedule, no merge |
| **IG-02** | Authorize Owner-approved remediation orchestration (create isolated worktree/branch/PR in the responsible repository) | no auto-merge, no force-push |
| **IG-03** | Authorize event-driven monitoring (webhook or schedule) | no write dispatch |
| **IG-04** | Authorize a policy-controlled integration queue | no bypass of branch protection |
| **IG-05** | Authorize continuous ecosystem integration governance as a standing service | no expansion of authority beyond the above |

Recommended sequencing: accept IG-01 now; close the M1.2 independent review;
then decide IG-02. Do not combine IG-01 acceptance with write authority.

## 6. Exit criteria for IG-01 acceptance

- Independent QA report with no open BLOCKING finding.
- `python3 -m pytest -q tests_engineering` passes.
- `bash scripts/check_engineering_gate.sh` and `bash scripts/check_repo_gate.sh` pass.
- The 2026-12-03 replay fixture reproduces the conflict, missing-CI, lock-drift
  and ordering findings deterministically.
- The live read-only scan is recorded with its observation timestamp and SHAs.
- No target repository was modified by the run.
