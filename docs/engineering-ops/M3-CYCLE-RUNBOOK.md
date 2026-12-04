# M3 trend-cycle runbook

> Manual, read-only cycle collection. **No schedule, no cron, no GitHub Action.**
> Every run is an explicit operator action; D6 still forbids M1–M3 schedules.

## Purpose

M3 exit criterion 1 requires **three comparable audit cycles**. This script
creates one cycle per run and indexes its health snapshot. Three runs over time
produce a known trend. A repeated scan of one baseline is still one cycle, not
three.

## Command

From the `jcheng-ops` checkout:

```bash
bash scripts/run_trend_cycle.sh
```

Optional environment:

| Variable | Default | Meaning |
|---|---|---|
| `JCHENG_ROOT` | `$HOME/jcheng` | Ecosystem workspace root |
| `JCHENG_TREND_REPOS` | `jcheng-interfaces jcheng-system jcheng-applications jcheng-learning` | Complete repositories for one cycle; `jcheng-studio` is excluded because its frozen TypeScript analyzer is unavailable |

The script:

1. runs `engineering audit --target cached-default` for the repository set;
2. builds a health snapshot from the frozen scan;
3. appends the snapshot ID to the owned trend index;
4. tries `engineering trends` (it exits 3 until three comparable cycles exist).

Outputs live under the owned state root:
`<reports_dir>/trend-cycles/<UTC>-<pid>/`.

## Comparable series

A snapshot is comparable only when these are identical across cycles:

- mode (`cached-default`), target ref (`origin/main`) and the repository set;
- config hash and policy hash;
- rules version and fingerprint version.

Changing the config, analyzer set, rules or fingerprint version starts a new
series. Do not edit a snapshot or the index to force comparability.

## Three-cycle procedure

1. Run the script once. Confirm the health snapshot exists and the index grew.
2. Repeat on two later occasions under the same config/policy. Each run must be
   a separate operator action; do not loop or schedule it.
3. After the third run, check the `trends` report in the newest run directory.
   It should be `known` (or `partial` if a metric is not known in every cycle).
4. Record the three snapshot IDs and the trend report in an M3 acceptance
   update; independent review and Owner merge still apply.

## Failure handling

| Situation | Meaning | Action |
|---|---|---|
| health exits 3 | at least one repository is partial/failed | inspect the scan; do not count the cycle |
| trends exits 3 with `insufficient-history` | fewer than three comparable cycles | continue later; do not fabricate |
| metrics are `unknown`/`partial` | a metric was not known in every cycle | keep it unknown; no zero trend |
| config/policy changed | new comparability series | start a new three-cycle series |

No target repository is written by this script; `cached-default` reads the
committed `origin/main` objects through `git archive`.
