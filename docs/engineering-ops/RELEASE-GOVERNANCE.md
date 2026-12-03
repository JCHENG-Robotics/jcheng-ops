# Release Governance (Phase F)

> Status: **implemented, read-only, dry-run only (2026-12-03).** The
> `release` command group measures releases, plans SemVer bumps and prepares a
> candidate ecosystem manifest. It never creates a tag, a GitHub Release, a
> commit or a push, and never writes to a target repository.

Release Governance is part of the Engineering Ops evidence plane. It consumes
the committed state of the ecosystem and produces reports under the Ops state
root. It does not replace the authoritative release process in
`JCHENG-Robotics/.github`, the contract authority in `jcheng-interfaces` or the
lock in `jcheng-system`.

## 1. Commands

Run from the ecosystem workspace (or pass `--root`):

```bash
python3 -m engineering release audit
python3 -m engineering release debt
python3 -m engineering release plan
python3 -m engineering release compatibility
python3 -m engineering release manifest
python3 -m engineering release verify --manifest <file>
python3 -m engineering release status
```

| Command | Purpose | Output |
|---|---|---|
| `audit` | Per repository: default branch SHA, latest SemVer tag, version declarations, CHANGELOG state, declared contract, `version_status`. | `release-audit.{json,md}` |
| `debt` | Commits since the latest tag, Conventional Commit type counts, changed files, Unreleased CHANGELOG entries and a `release_debt` level. | `release-debt.{json,md}` |
| `plan` | Advisory `bump_type`, `recommended_next_version`, rationale and blockers. | `release-plan.{json,md}` |
| `compatibility` | Consumer range/hash matrix against released interface tags, plus `configs/contract.yaml` and `locks/ecosystem.lock.yaml` drift. | `release-compatibility.{json,md}` |
| `manifest` | Candidate ecosystem release manifest; JSON only by default, written to the run directory. | `release-manifest.{json,md}` |
| `verify` | Validate a candidate manifest against trusted Git facts. | `release-verify.{json,md}` |
| `status` | Channel summary from `<workspace>/.github/releases/*.json` and `*.md`, plus per-repository release state. | `release-status.{json,md}` |

Common options:

| Option | Meaning |
|---|---|
| `--root` | Ecosystem workspace root (default: current directory, or the parent when run inside `jcheng-ops`). |
| `--config` | Alternative `configs/engineering.yaml`. |
| `--repo` | Restrict to a discovered repository; repeatable. An unknown name is a usage error (exit 2). |
| `--out` | Run directory under the Ops reports root. |
| `--json` | Print the JSON report to stdout in addition to writing it. |
| `--stamp` | Add `generated_at` (and, for `manifest`, default `release_date` to today). Without it the report contains no timestamp. |
| `--online` | Refresh branches and tags with read-only `git ls-remote`. Off by default; offline mode is reproducible. |
| `--audit`, `--debt`, `--plan`, `--compatibility` | Reuse a previous release JSON report instead of recomputing it. |
| `--channel <name>` | Formal channels are `development`, `experimental`, `release-candidate` and `stable`; `dev` and `rc` are accepted aliases. Affects only the advisory `recommended_next_version` suffix and the manifest channel. |
| `--ecosystem-version`, `--release-date` | Manifest metadata. Both are `null` unless supplied (or `--stamp` supplies the date). |

## 2. Read-only boundary

- Facts come from committed Git objects: `git ls-remote` (only with
  `--online`), `git show <sha>:<path>`, `git rev-list`, `git log`,
  `git diff` and `git ls-tree`. Working-tree files are never read, so a dirty
  checkout cannot change a result.
- The default branch is discovered per repository from
  `refs/remotes/origin/HEAD`, then `origin/main`/`origin/master`, then the
  configured `target.default_branch`. No repository list is hard-coded;
  discovery scans `jcheng-*` directories under `workspace.root` and applies the
  configured `exclude_repos`. The workspace-root `.github` governance checkout
  (L0) is included alongside the `jcheng-*` repositories, so manifests that
  reference `.github` can be verified and `.github` appears in `status`.
- No command commits, checks out, fetches, tags, pushes, edits `VERSION`,
  `CHANGELOG.md`, `capability.yaml`, `configs/contract.yaml` or the ecosystem
  lock, and no command creates a GitHub Release.
- Candidate manifests and all reports are written only to an owned run
  directory under `~/.local/state/jcheng/engineering/`.

## 3. Repository version policy

A repository may declare that a version source is intentionally distinct from
`VERSION` by adding `release-policy.yaml` at its root:

```yaml
schema_version: 1
version_sources:
  exclude:
    - pyproject.toml
```

`release audit` then treats that source as an artifact/package declaration, not
as a repository version, and records a `RELEASE-BASELINE-NOTE` instead of a
`RELEASE-VERSION-DRIFT`. The file is read from the committed tree. Current use:
`jcheng-learning`, whose installed package version deliberately trails the
repository version.

## 3. Exit codes

| Code | Meaning |
|---:|---|
| 0 | Report produced. Data inconsistencies are listed in `findings` and do not fail the command. |
| 2 | Usage or configuration error: bad flag, unknown `--repo`, unreadable input JSON. |
| 3 | Missing trusted baseline or network failure (`--online`), or `verify` found a hard mismatch. |
| 4 | Internal error. |

`release verify` treats a `.github` commit mismatch as a warning
(`VERIFY-GOVERNANCE-SELF-REFERENCE`), because the governance repository cannot
record the merge commit of the manifest that records it. Every runtime
repository still fails on a commit mismatch.

`release verify` returns 0 for pass, 3 for any `Error` finding (schema, commit,
tag, contract hash or evidence mismatch) and 2 for an unreadable manifest.

## 4. Version and bump policy

`audit` compares only repository-scope declarations: `VERSION`,
`capability.yaml` `version`, `interface_manifest.json` `version` and a single
project version from `pyproject.toml`. `package.xml` versions and
`configs/contract.yaml` interface versions are artifact-scoped: they are
reported under `artifact_versions` but not mixed into `version_status`.

`plan` uses these fixed rules:

1. No commits since the baseline → `none`.
2. Only `docs`, `chore`, `test`, `style`, `ci`, `build` → `none`.
3. A `fix` → at least `patch`.
4. A `feat` → at least `minor`.
5. A breaking change (Conventional `!` or `BREAKING CHANGE:`) or a changed
   contract hash → `major` when the current major is `>= 1.0`, otherwise
   `minor` under the 0.x policy.
6. Other release-relevant types (`refactor`, `perf`, `revert`, ...) → `patch`.

The base version is the latest SemVer tag, else the declared repository
version, else `0.0.0`. `recommended_next_version` is advisory. A `development`,
`experimental` or `release-candidate` channel appends `-dev.1`,
`-experimental.1` or `-rc.1` for display only; nothing is written back. The
short inputs `dev` and `rc` are normalised to `development` and
`release-candidate` before they reach a report.

## 5. Release-debt rules

The baseline is the newest SemVer tag (annotated and lightweight tags are both
supported). A repository without a tag uses the empty tree, so every commit and
file is unreleased. Tags that are not SemVer (for example
`panda-baseline-v1`) are ignored for the baseline.

| Level | Deterministic rule |
|---|---|
| `none` | No commits since the baseline. |
| `low` | Only `docs`/`chore`/`test`/`style`/`ci`/`build` commits and fewer than 50 changed files. |
| `high` | At least one breaking change, a changed contract hash, at least 30 commits, or at least 200 changed files. |
| `medium` | Anything else (for example a `feat`/`fix`, or 10–29 commits, or 50–199 files). |

The reasons and thresholds that produced the level are included in every JSON
record. Contract-hash change is only evaluated when both the tag and the
default branch expose a contract hash; otherwise it is `null`, never guessed.

## 6. Compatibility rules

The contract authority is the repository with the `contracts` registry role
(falling back to `jcheng-interfaces`). Its SemVer tags are mapped to
`interface_manifest.json` `contract_hash` and `version`.

| Status | Rule | Finding |
|---|---|---|
| `compatible` | The declared hash equals the latest interface tag's hash and the range accepts that version. | none |
| `range-ok-hash-stale` | The declared hash matches an older released tag, and the consumer's range accepts that pinned version. This is an intentional pin, not an incompatibility. | `COMPAT-PINNED-BEHIND` (Medium) |
| `incompatible` | The range excludes the version that its declared hash belongs to, or the hash matches no released tag. | `COMPAT-INCOMPATIBLE` (High) |
| `no-contract` | No `capability.yaml` contract block (intentional for offline or non-consumer repositories). | `COMPAT-NO-CONTRACT` (Info) |
| `unknown` | The contract block lacks an interfaces range or a contract hash. | `COMPAT-UNKNOWN` (Medium) |

Consumers are not forced to upgrade together. A repository pinned to an older
released contract stays `range-ok-hash-stale` as long as its own range accepts
the pinned version; only a self-inconsistent range or an unknown hash is
`incompatible`. Every consumer also gets `behind_latest_interfaces_tag`.

Lock drift checks the pin itself, not the default branch. For
`jcheng-system/configs/contract.yaml` and the interfaces entry in
`locks/ecosystem.lock.yaml`, the recorded `version`/`tag` must resolve to a
released interface tag and the recorded `contract_hash` must equal that tag's
`interface_manifest.json` hash. A tag commit that is an ancestor of the
interfaces default branch is correct and is not drift. Locked module entries
(`modules.*`) are still compared with each module repository's default branch
version and commit; commit drift there is a real `LOCK-DRIFT` finding
(Medium).

## 7. Manifest and verification

A candidate manifest contains `schema_version`, `ecosystem_version`,
`release_date`, `channel`, `generated_from`, `repositories[]`,
`validation_summary`, `known_limitations` and `evidence_references`. The
authoritative schema name is `jcheng.ecosystem-release.v1` (matching
`.github/releases/schema/ecosystem-release.v1.schema.json`); the old
`release-manifest.v1` name is accepted as a deprecated alias. Formal channel
values are `development`, `experimental`, `release-candidate` and `stable`. Each
repository record contains `repository`, `repository_version`, `git_tag`,
`commit_sha`, `contract_version`, `contract_hash`, `dependency_constraints`,
`validation_status`, `supported_devices`, `supported_scenarios`,
`known_limitations`, `evidence_references`, `deployment_readiness` and
`rollback_reference`.

`validation_status` is derived only from an existing `ACCEPTANCE.md` status
line (`pass`, `complete`, `verified`, `partial`, `inconclusive`, `fail`,
`in progress`, `unverified`). Evidence references must exist in the committed
tree. Missing data is `null`; the builder never infers devices, scenarios,
readiness or rollback.

`verify` re-checks a manifest without network access: schema fields and types,
`commit_sha` equals the default branch or a tag commit, `git_tag` exists,
`contract_hash` matches `interface_manifest.json` (or the committed
`capability.yaml` contract hash), and each evidence path exists at the commit.
A tag that does not point at `commit_sha` is a warning, not a failure, because
the manifest may intentionally reference the default branch.

## 8. Determinism and offline tests

- JSON uses sorted keys and stable list ordering; identical input produces
  byte-identical output.
- No timestamps are written unless `--stamp` is passed. Run-directory names may
  contain a timestamp, but report content does not.
- `tests_engineering/test_release.py` builds four local Git repositories from
  `tests_engineering/fixtures/release/workspace.json` and runs every command
  offline. No test contacts a network and no test writes to a target
  repository.
