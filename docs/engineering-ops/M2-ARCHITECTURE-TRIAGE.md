# M2 architecture triage

> Independent, read-only triage of the 27 report-only findings emitted by
> `.github/scripts/check_boundaries.py` on 2026-12-04. The checker was re-run
> and reproduced the same set. Full census, not a sample.

## 1. Result

| Class | Count |
|---|---:|
| confirmed | 21 |
| false_positive | 2 |
| needs_review | 4 |
| **total** | **27** |
| waived | 0 |

**False-positive rate: 2 / (21 + 2) = 8.70%** (denominator = confirmed +
false_positive, excludes the 4 undecided). This is the rate for the 27 emitted
findings; it is **not** a repository-compliance rate (see §4).

By rule (checker numbering): B3 1 (NR), B5 5 confirmed, B6 3 confirmed + 1 NR,
B7 3 confirmed, B8 7 confirmed, B10 3 confirmed + 2 NR, B11 2 FP.

## 2. Findings

| ID | Repo | Rule | Class | Reason |
|---|---|---|---|---|
| F-b9eb86d3623ea1d7 | jcheng-interfaces | B5 | confirmed | No `capability.yaml`; L1 schema owner has no manifest |
| F-bceffc4d3ad60db1 | jcheng-interfaces | B7 | confirmed | 8 schemas, no `SCHEMA_OWNERSHIP.md`; `robot-profile.v2` unregistered |
| F-6004d55154dc0aee | jcheng-system | B5 | confirmed | No `capability.yaml` in the L2 authority |
| F-fa555f7e429195b4 | jcheng-system | B6 | needs_review | deployed `contract.json` 0.1.0 vs dev 0.5.0; deployment drift, both released tags, frozen evidence |
| F-479aaa4296adc048 | jcheng-manipulation | B11 | false_positive | merge inside frozen v1.0.0 lineage; checker scans inherited history |
| F-156c912526e3eae3 | jcheng-mobile | B11 | false_positive | merge ancestor of `origin/main`; sanctioned PR flow |
| F-69642023a4fc2f91 | jcheng-perception | B5 | confirmed | legacy manifest dialect (DEV-05/MIG-05) |
| F-f1086516089e4884 | jcheng-perception | B7 | confirmed | 3 schemas, no ownership record |
| F-22cfde86b576723c | jcheng-perception | B8 | confirmed | `Phase` semantics outside scenarios; no `scenario_id` |
| F-8cc214fdf654f8c3 | jcheng-learning | B7 | confirmed | 2 schemas, no ownership record |
| F-868dcf8d381d2f8b | jcheng-learning | B8 | confirmed | profile repeats system joint limits without `device_id`/hash |
| F-e2135d52ce4c82dc | jcheng-learning | B10 | confirmed | same file has no provenance token |
| F-197d1e732ca41191 | jcheng-teleop | B3 | needs_review | test-only ROS node but installed as console script; carve-out ambiguous |
| F-e813bb9bcfd9ae1b | jcheng-teleop | B6 | confirmed | manifest 0.3.x valid; lock still 0.5.x (stale lock) |
| F-6a9bc5bb79caf187 | jcheng-teleop | B8 | confirmed | example profile duplicates joint limits, no provenance |
| F-e5fe5a3d5edf0c1c | jcheng-teleop | B10 | confirmed | same file has no provenance marker |
| F-2aa6f6526f310970 | jcheng-simulation | B8 | confirmed | robot.yaml duplicates limits and claims device ownership |
| F-6a59ebc5514830f7 | jcheng-simulation | B10 | confirmed | same file has no provenance |
| F-1d601cac880a4210 | jcheng-studio | B6 | confirmed | manifest 0.8.x valid; lock still 0.5.x |
| F-eef205f9f244c3bb | jcheng-studio | B6 | confirmed | manifest/VERSION 0.11.0 vs lock 0.10.0 |
| F-e3cdd4302598b2a7 | jcheng-studio | B8 | confirmed | joint mapping copies servo bounds without devices provenance |
| F-fa893e881ece3eb8 | jcheng-studio | B8 | confirmed | takeover config holds measured device facts outside devices/system |
| F-b7dee22033e24eae | jcheng-studio | B10 | needs_review | has `source:` prose but no `repo@version#sha256`; checker message is inaccurate |
| F-4577eb28c6a029e4 | jcheng-studio | B10 | needs_review | same shape; has `source:` per block |
| F-101f8a4722a27fba | jcheng-applications | B8 | confirmed | hardcoded 2.22 gripper bound duplicates the devices range |
| F-87f7bb7d84dbedce | jcheng-benchmark | B5 | confirmed | legacy manifest dialect |
| F-8587c17be9c52bd8 | jcheng-ops | B5 | confirmed | legacy manifest dialect |

## 3. Frozen / legacy treatment

- `jcheng-manipulation` is frozen; its B11 finding is a checker artefact of
  inherited history and must not be "fixed" by rewriting tags/history.
  Recommended checker change: skip B11 for `LAYERS == FROZEN`.
- `jcheng-system` deployed `contract.json` is a frozen L5 record of what ran
  (interfaces 0.1.0). Do not edit it; record the deployed baseline explicitly.
- perception/benchmark/ops legacy manifests are live migration debt; design
  §3/§5 asks for time-boxed B5 waivers (owner + expiry) or a v1 migration.
- studio `joint_mapping.yaml`/`takeover.yaml` are measured pre-devices facts;
  the truthful closure is a generated snapshot citing
  `hiwonder.armpi-ultra…@version#sha256`, not a hand edit.
- teleop `examples/.../profile.yaml` is a legacy fixture; low materiality.

## 4. Why M2 exit criterion 1 is NOT met

The triage is complete for the emitted set, but three BLOCKING issues remain:

1. **Rule-ID semantics drift.** `.github/docs/boundary-consolidation/08` and
   `repo-boundaries.md` define B9=eval claims, B10=frozen refs, B11=asset
   provenance; `check_boundaries.py` implements B9=frozen refs, B10=device
   provenance, B11=git audit. Five findings carry IDs that mean something else
   in the governing catalog. Reconcile or renumber before sign-off.
2. **Findings are not tree-bound.** All 27 have `repo_commit=null`; twelve
   producing repos were on feature branches and three were dirty. A prior run's
   mobile B11 evidence changed without a repo change. The triage is of mutable
   checkouts, not `repo@commit`, so it is not reproducible as evidence.
3. **"No finding" is not compliance.** B5 compares only top-level keys (the
   simulation manifest has two real schema violations and is B5-clean); B6
   checks only the 3 modules present in the lock; B7 only globs schemas; B8
   never compares values. The 8.70% rate is valid for the 27 emitted findings
   only, never as "12 repos are compliant".

Consequence: **M2 exit criterion 1 remains open.** Remediation is prepared in
`.github#59` (commit binding, rule-catalog mapping, explicit coverage gaps,
frozen B11 skip); criterion 1 becomes met only after that PR merges and the
triage is re-run against the merged checker on a frozen baseline.

## 5. Non-blocking observations

- `boundary-waivers.yaml` has no B5/B6 migration entries although design §3/§5
  asks for them; the five B5 findings are unwaived, not migration-tracked.
- The only existing waiver (B4/studio) matches none of these findings and is
  stale; its own removal criterion is unmet.
- The intended B8 remediation is currently circular for ArmPi Ultra: the
  devices registry cites the system profile as its source, so provenance cannot
  be truthfully closed until MIG-01 fixes the direction.

## 6. Observed checkout state

Triage was performed on these working trees; the checker itself does not emit
`repo_commit`, so the exact HEADs are recorded here for reproducibility.

| Repository | Branch | HEAD | Dirty |
| --- | --- | --- | --- |
| .github | feat/controlled-git-20261127 | `847f7c53c159` | yes |
| jcheng-applications | chore/interfaces-0.5.0-20261130 | `75167513a9d2` | no |
| jcheng-benchmark | chore/jazzy-default-20261128 | `fba447611969` | no |
| jcheng-devices | feat/jcr-identity-standard-v020-20261203 | `862e05de7cad` | no |
| jcheng-interfaces | docs/absorb-piper-dual-adapter-20261203 | `eb26fb56b2ef` | no |
| jcheng-learning | feat/k27-annot-cli-20261204 | `e5d130bb9dc4` | no |
| jcheng-manipulation | fix/vision-boot-20261124 | `8cb3fe3c152e` | no |
| jcheng-mobile | chore/jazzy-default-20261128 | `dbefe19a3a79` | no |
| jcheng-ops | docs/wave-b1-td0003-verification-20261202 | `4b36fef9f8aa` | yes |
| jcheng-perception | docs/k27-bottle-brand-20261203 | `0527c466839d` | no |
| jcheng-research | docs/piper-replay-scene-variant-20261204 | `c175b81f08d0` | no |
| jcheng-scenarios | docs/reagent-pick-place-evidence-20261201 | `30e8e7f89b31` | yes |
| jcheng-simulation | feat/piper-replay-scene-variant-20261204 | `b7d2eb723dd0` | no |
| jcheng-studio | fix/remove-piper-preview-20261203 | `17a61aef6689` | yes |
| jcheng-system | docs/tcp-probe-20261201 | `a49972ca2538` | yes |
| jcheng-teleop | docs/capture-media-proposal-20261130 | `ed92142cde7d` | no |

A dirty tree means its local content may differ from the recorded HEAD; findings
on dirty repos are not attributable to a commit without a clean checkout.
