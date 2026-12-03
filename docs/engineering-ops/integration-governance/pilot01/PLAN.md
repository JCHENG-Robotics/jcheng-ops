# Integration plan

> Run `IG-1fe946a6ad9e5957` · nodes **3** · rescan required **true**

## Merge order

1. `jcheng-perception#82` — has no ordering dependency, but must be remediated before it can merge: merge-conflict, missing-ci
2. `jcheng-system#150` — has no ordering dependency, but must be remediated before it can merge: ecosystem-lock-drift, merge-conflict
3. `jcheng-system#151` — waits for jcheng-system#150 (shared-file, candidate)

## Waves

- Wave 1: `jcheng-perception#82`, `jcheng-system#150`
- Wave 2: `jcheng-system#151`

## Critical path

`jcheng-system#150` → `jcheng-system#151`

## Blocked

- `jcheng-perception#82`: merge-conflict, missing-ci
- `jcheng-system#150`: ecosystem-lock-drift, merge-conflict
- `jcheng-system#151`: ecosystem-lock-drift, merge-conflict

## Cycles

- none

> Same-repository PRs are placed in different waves even without an explicit edge. Re-scan after every merge; the plan is not a merge authorization.
