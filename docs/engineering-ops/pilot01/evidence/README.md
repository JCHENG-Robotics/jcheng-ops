# Governance Pilot 01 — 证据索引

> 原始证据位于 Ops 状态根
> `~/.local/state/jcheng/engineering/`，不在本仓库内；本目录只提交
> `summary.json`（可机读汇总）与文档。原因：原始 scan/target 树较大，
> 且状态根是 Ops 自己的输出目录，不应进入业务仓库。

## 原始证据位置

| 证据 | 路径 | SHA-256 |
|---|---|---|
| 扫描结果 | `~/.local/state/jcheng/engineering/pilot01-audit/scan.json` | `sha256:6d1ea3e8bc590a087d2002720e3cffc2dd4f1a62eb8492533598149044670f08` |
| Audit Manifest | `~/.local/state/jcheng/engineering/pilot01-audit/audit-manifest.json` | `sha256:2dc7a9ee53c5628873a0e82cfcab403288b0869969a085de5f1892a2390d2803` |
| Finding 原始行 | `~/.local/state/jcheng/engineering/pilot01-audit/findings.jsonl` | `sha256:d25524069e35b5ef9603909d5e30b991cb17619f827d51ec2e29930747b168f6` |
| Health snapshot | `~/.local/state/jcheng/engineering/pilot01-health-source/health.json` | `sha256:51e76ab19ed0147806f0fd7ceea248a441eef741c0703b57e23f85517b352e55` |
| Architecture | `~/.local/state/jcheng/engineering/pilot01-architecture/architecture.json` | `sha256:620ea1d55f8aea16589aebb47e542f0834ceafddd51c1e55d1ffaed732876a99` |
| Contracts | `~/.local/state/jcheng/engineering/pilot01-contracts/contracts.json` | `sha256:2ab56aaa0de90ac0afd382850d2f453f3f3c1c78a6f6278afb3f9fb174866777` |
| Debt import/revalidation | `~/.local/state/jcheng/engineering/pilot01-revalidation/debt-import.json` | `sha256:c883a339fecd81c2626ee151e76afb0f33452b1d4cfb9b0fc2e4d445ba2a8cf4` |
| Discovery inventory | `~/.local/state/jcheng/engineering/pilot01-discover/inventory.json` | `sha256:0eb24c20e36e73b6c46be030e7a58330eafd73c26df2246377cd680a1c0836bf` |
| Worktree CSV（原始） | `~/.local/state/jcheng/engineering/pilot01-worktrees.csv` | `sha256:59f745d3aaac8196ab104f29b2502e51d836bb893a5c21b4944c2499b39347d3` |

## 本目录文件

| 文件 | 用途 |
|---|---|
| `summary.json` | 基线、计数、债务、worktree、开放 PR、限制、raw 证据哈希 |
| `worktree-summary.json` | worktree 分诊计数（由 CSV 生成） |

## 验证命令

```bash
cd jcheng-ops
python3 -m pytest -q -p no:cacheprovider tests_engineering   # 97 passed
bash scripts/check_engineering_gate.sh                        # gate OK
```

## 注意

- 原始证据是只读分析的输出，不是业务仓库内容；不要把它复制进
  `jcheng-ops` 的扫描根，否则 `.github` boundary checker 会把 target
  副本当成 Ops 源码（M1.1 QA-01 的教训）。
- `summary.json` 中的 `verification` 记录本轮测试结果；后续重跑会改变
  原始 JSON 哈希，需同步更新本表。
