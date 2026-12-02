# Technical debt lifecycle

> Status: M1 (2026-12-02).

## 1. Finding vs debt

- A **finding** is an observation from one scan. It has a stable fingerprint,
  evidence, severity, confidence and `triage_status` (`candidate`,
  `confirmed`, `rejected`, `needs_review`).
- A **debt item** is a curated record with a stable `TD-####` id. Only
  confirmed findings become debt candidates. Raw findings are never
  auto-registered.
- A finding's fingerprint excludes line/column numbers. A re-scan after a line
  shift updates the location but keeps the same fingerprint.
- M1.1 uses fingerprint **v2**: enclosing symbol + normalized line context +
  ordinal among identical diagnostics. This keeps two identical findings in one
  file separate. v1 is retained only for the imported audit debt; a gate
  baseline with a different fingerprint version is `Unknown`. There is no
  silent v1→v2 migration: a new scan produces v2 identities.
- Multiple findings can link to one debt item through `fingerprints` and
  `debt_key`.

## 2. States and transitions

```text
Discovered ──► Confirmed ──► Planned ──► In Progress ──► Verification ──► Resolved
     │             │             │             │               │
     ├──► False Positive          ├──► Deferred ───────────────┘
     └──► Accepted Risk ◄─────────┘
```

| Transition | Requirement |
|---|---|
| `Discovered → Confirmed` | Human review or a reproducible test |
| `Confirmed → Planned` | A milestone or remediation plan |
| `Planned → In Progress` | Owner and branch/PR |
| `In Progress → Verification` | A fix commit exists |
| `Verification → Resolved` | Target-commit scan no longer shows it, or linked regression evidence |
| Any → `False Positive` | Evidence that the analyzer was wrong |
| Any → `Accepted Risk` | Owner/Board acceptance with a review date |
| Any → `Deferred` | Explicit prerequisite |

A single scan that no longer shows a finding moves it to `Verification`, never
directly to `Resolved`. `Resolved` requires evidence. `TD-*` ids are never
reused.

## 3. Revalidation of imported historical findings

The 11 independently verified audit findings are imported with:

- `audit_source.id`, source path, audit baseline commit and target commit;
- original locations and reproduction-test list;
- one of four revalidation states:

| State | Meaning |
|---|---|
| `Historical Confirmed` | Confirmed at the historical audit baseline; no current claim |
| `Currently Confirmed` | Reproduction evidence still passes on the frozen target |
| `Fixed` | A valid, explicit reproduction or independent review proves the fix; a missing file alone is **not** `Fixed` |
| `Needs Revalidation` | Target unavailable, reproduction failed/errored, or evidence is ambiguous |

Rules:

- An old confirmation is never treated as a current defect without revalidation.
- A missing evidence file is `Needs Revalidation`, not `Fixed`.
- A failing reproduction test is `Needs Revalidation`, not `Fixed`.
- Without any current isolated reproduction, an imported item is
  `Historical Confirmed`: the old audit verdict is preserved, but no current
  claim is made.
- The 2 Critical and 7 High items are `P0`/`P1` in the priority queue.
- The raw 1,191 (M0) / 1,240 (M1 import) findings are kept as statistics and
  provenance; they are not auto-registered. The count difference and the
  `AUDIT_PROGRESS.md` value (962) are recorded with a batch-set hash.

## 4. Closure evidence

`Resolved` requires `closed_evidence`; the CLI rejects the transition without
it. Registry writes are restricted to the Ops root, reject another git
repository or symlink escape, and serialize concurrent read-modify-write
updates with a file lock. A `Resolved` item records at least one of:

- the target `repo@commit` and scan id where the finding is absent;
- a linked PR/commit plus a regression test or acceptance evidence;
- for an imported audit finding, a revalidation result on the current target.

A waiver, if any, records owner, reason, expiry and closure criteria. An expired
waiver fails the gate.

## 5. Commands

```bash
python3 -m engineering debt import-audit --online
python3 -m engineering debt list
python3 -m engineering debt show TD-0001
python3 -m engineering debt set-status TD-0001 Planned --note "scheduled"
```

The registry is `engineering/technical_debt/registry.yaml` (committed,
human-reviewed). It is not a scan cache.
