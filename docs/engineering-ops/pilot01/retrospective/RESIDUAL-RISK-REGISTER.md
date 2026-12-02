# Residual Risk Register (Pilot 01)

Classification is deliberately not a blanket P1 elevation.

| ID / risk | Class | Status / evidence | Rationale |
|---|---|---|---|
| DB-01 SocketCAN kernel timestamp/backlog | A Deployment blocker | Open; Wave A report | User-space receive timestamps can look fresh after backlog |
| DB-02 Real CAN jitter/loss/disconnect | A Deployment blocker | Open | No real bus stability evidence |
| DB-03 Real stop latency/hold/firmware | A Deployment blocker | Open; SYS-004 policy record | `physical_stop=unverified` |
| DB-04 Stop failure/out-of-envelope hold | A Deployment blocker | Open; TD-0004 isolated | No approved safe fallback |
| Real gateway deadline | A Verification gap | Not Verified | No real gateway adapter; synchronous mock only |
| Physical stop confirmation | A Verification gap | Not Verified | Mock `confirmed=None`; no hardware proof |
| TD-0004 / SYS-004 stop policy | B Known software/safety risk | Open, independent | Four candidate policies unproven; no new policy approved |
| Idempotency lifetime/capacity | B Known reliability risk | T04 offline scoped | Instance-local; 1024 fail-closed; no restart/cross-process exactly-once |
| Command object mutability/ownership | B Known reliability risk | Registered B2 | Payload/key frozen at admission; object may mutate |
| Streaming hold failure recovery | B Known reliability risk | B2/B2QA-R2 | Active retained until session terminal; hold timeout is not a stop |
| Evidence failure growth/observability | D Maintenance | Registered B2 | `evidence_failures` grows without retention/telemetry |
| Dataset TOCTOU | B Known reliability risk | TD-0008/9 residual doc | Path validation does not close check/open race |
| Reset confirmation policy (`require_reset_confirm_phrase=False`) | B Known policy risk | RESET-CONFIRM-PHRASE-POLICY-REVIEW | Policy decision, not code fix |
| Teleop CLI complexity 24->36 | D Maintenance | B3QA final QA | Existing C901 finding value grew; no new finding count |
| Worktree proliferation / cleanup | D Maintenance | Worktree triage | Real hygiene cost, no runtime fault evidence |
| F401 bulk / tool C901 | E Low value | T16 | Mostly style noise; no behavior evidence |

No risk in this register was closed by Wave B3. No real stop policy was added.
