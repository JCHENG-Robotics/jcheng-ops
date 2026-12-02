# M0 review decisions and M1 authorization

> Recorded: 2026-12-01. Approver: repository owner (JerichoCheng).
> Status: **approved with binding revisions.** M1 may start after this
> docs-only change; M1 stops before M2 for independent QA and human approval.

This document records the review outcome of
[`M0-ASSESSMENT.md`](M0-ASSESSMENT.md). It is the governing record for the M1
scope. If this file and the M0 assessment differ, this file wins.

## 1. Decision summary

| ID | Decision | Outcome |
|---|---|---|
| D1 | Default audit target | **Approved with constraints** (see §2) |
| D2 | Reuse the existing boundary checker | **Approved**; `.github` remains the architecture-rule authority |
| D3 | Import the independent audit | **Approved with constraints** (see §4) |
| D4 | Host-only package/CLI | **Approved**; the robot does not install it |
| D5 | Read-only scans of five pilot repositories | **Approved** (see §7) |
| D6 | Scheduled workflows | **Not approved** in M1–M3; a separate M4 proposal is required |
| D7 | License/vulnerability conclusions | **Keep `pending`/`Unknown`** until evidence and tools exist |

## 2. Audit baseline model (binding)

Remote-default, local cached `origin/main`, the locked ecosystem combination and
the current worktree are **different baselines** and must never be presented as
one. M1 must implement four explicit modes:

| Mode | Definition | Data source | Freshness |
|---|---|---|---|
| `remote-default` | The confirmed commit SHA of the remote default branch | GitHub API (read-only) | Fetch time recorded; default mode |
| `cached-default` | The locally cached remote-tracking ref | `refs/remotes/origin/main` (or configured ref) | Last fetch time + stale flag |
| `locked-baseline` | The cross-repository compatible combination named by the ecosystem lock | `jcheng-system/locks/ecosystem.lock.yaml` | Lock release + per-repo commit |
| `worktree` | The explicitly selected local working tree, including uncommitted state | Local filesystem | Working-tree state recorded |

Binding rules:

1. `remote-default` is the default.
2. If the remote is unreachable, `cached-default` is allowed, but the report
   must state the source, the last fetch time, the freshness and the degradation
   reason. A cached ref must never be described as the latest remote state.
3. Contract compatibility checks use `locked-baseline` first. The independent
   latest version of each repository is not assumed to be a compatible set.
4. Every audit starts by freezing all target commit SHAs and writing an **Audit
   Manifest**. The manifest records mode, repository, ref, commit, dirty state,
   source, retrieval time and freshness.
5. A branch update during a scan must not change the audit target. Findings,
   evidence and reports reference the frozen SHAs.
6. Engineering Ops must not `checkout`, `reset`, `stash`, `clean`, `rebase` or
   otherwise change another repository's current branch in order to obtain a
   baseline. `remote-default` may be read through the GitHub API or a tarball;
   `cached-default` uses existing Git objects; `locked-baseline` uses existing
   objects and reports `unavailable` if an object is missing.

## 3. Worktree and development-workspace governance (binding)

M1 asset discovery includes research-workspace health. It records at least:

- repository and worktree path;
- current branch and commit SHA;
- upstream tracking branch;
- ahead/behind counts;
- dirty state;
- detached-HEAD state;
- number of uncommitted changes;
- last activity time;
- duplicate-worktree detection;
- residual-worktree candidates for branches already merged;
- state: active, historical, suspected abandoned, unknown.

Rules:

1. Default is a read-only report.
2. Engineering Ops must not delete worktrees, branches or uncommitted changes.
3. Long inactivity alone is not sufficient to classify a workspace as
   disposable. A merged branch plus clean state plus inactivity is required for
   a residual candidate; the report still only recommends.
4. `jcheng-design`, `jcheng-system-r5`, `jcheng-system-v020`, nested
   `.worktrees/` and the private `261201_labpick` copy are handled explicitly:
   they are either deduplicated or excluded, never double-counted.

## 4. Import of the independent audit (binding)

The 11 independently verified findings in
`~/JCHENG-AUDIT/2026-11-30/reproduction/phase3_independent_verification.json`
are approved for import. Engineering Ops must:

1. Preserve the original audit source, evidence index, repository, audit
   baseline commit, file locations and reproduction evidence.
2. Assign a stable technical-debt ID.
3. Check whether the finding still exists on the current audit target baseline.
4. Classify each item as `Historical Confirmed`, `Currently Confirmed`,
   `Fixed` or `Needs Revalidation`.
5. Keep the statistics and provenance of the 1,191 raw findings, but do not
   automatically register them as confirmed debt.
6. Reconcile the 962 vs 1,191 count difference and state the counting basis.
7. Never treat a finding confirmed on an old version as still present on the
   latest version without revalidation.
8. Put the 2 Critical and 7 High items in the priority review queue, but do not
   modify the affected repositories without separate authorization.

A finding whose target file is gone may be `Fixed`; a finding that cannot be
revalidated (missing commit, import failure, ambiguous evidence) is
`Needs Revalidation`, not `Fixed`. A passing reproduction test on the frozen
target supports `Currently Confirmed`; a failing or erroring reproduction test
supports `Needs Revalidation` until reviewed.

## 5. Authority and separation (binding)

| Area | Authority | Engineering Ops role |
|---|---|---|
| Ecosystem governance, architecture rules, responsibility boundaries | `.github` | Consume and execute; no second rule set |
| Public contracts and versions | `jcheng-interfaces` | Read; never recompute or redefine |
| Source, tests, acceptance, remediation | Each business repository | Read-only discovery and reporting |
| Asset discovery, rule-execution coordination, evidence standardisation, debt tracking, trends, reports | `jcheng-ops` | Implement |

Engineering Ops must not maintain a duplicate architecture rule set, public
contract or version declaration. If a rule or schema needs to change, the
change goes through the owning repository.

## 6. M1 scope (binding)

M1 follows the E1–E6 task list in
[`M0-ASSESSMENT.md`](M0-ASSESSMENT.md#12-交付物-7m1-具体实施任务清单) plus
the revisions in this document. M1 must deliver:

1. M0 design and decision records.
2. Ecosystem repository and worktree asset discovery.
3. A reproducible Audit Manifest.
4. Basic static-analysis tool adapters.
5. A unified Finding and Technical Debt data model.
6. Import and revalidation status for the verified historical audit.
7. JSON and Markdown ecosystem-health reports.
8. A unified CLI.
9. Unit tests and offline integration tests.
10. Real audit baselines for five pilot repositories.

Preferred tools are the ones already installed. Missing analyzers must not
block M1. Missing tools, failed scans and insufficient evidence are recorded
separately and are never reported as a pass.

M1 explicitly does **not** include a composite health score, a full web
dashboard, a database service or an automatic remediation system.

## 7. Safety and operation limits (binding)

Approved for M1:

- implement M1 inside `jcheng-ops`;
- run read-only scans against the five pilot repositories
  (`jcheng-studio`, `jcheng-applications`, `jcheng-learning`, `jcheng-system`,
  `jcheng-interfaces`);
- read the existing independent-audit evidence;
- run safe, offline static analysis and controlled tests;
- produce Engineering Ops design, implementation, tests and reports.

Not approved:

- modifying another business repository;
- deleting worktrees or branches;
- automatically remediating findings;
- modifying public interface contracts;
- automatically upgrading dependencies;
- enabling scheduled workflows;
- operating a real robot or device;
- automatically merging a pull request.

Runtime Ops behaviour and deployment stay unchanged.

## 8. Quality and delivery (binding)

Engineering Ops is subject to the same quality standards it defines. New code
must avoid purposeless abstraction layers, empty modules, duplication of
existing tools, oversized functions, speculative frameworks and tests written
only to increase a count. Every finding distinguishes severity, confidence,
evidence state and remediation priority. File length, function length and a
static-analysis warning are not, by themselves, proof of a defect.

Delivery sequence:

1. This docs-only change records M0 and the decisions.
2. M1 is implemented on a separate branch with traceable commits.
3. M1 ends with a pull request for independent review; it is not auto-merged.
4. M1 stops after the review package; M2 does not start without a new approval.

The final M1 report must state: delivered capabilities, files added/changed,
design-vs-implementation differences, real test commands/results, five-repo
coverage, per-analyzer status, worktree health, imported/revalidated findings,
current debt baseline, known limitations, Runtime Ops non-regression evidence
and M2 recommendations. It must distinguish implementation complete, tests
passing, scan successful, evidence confirmed and acceptance complete.
