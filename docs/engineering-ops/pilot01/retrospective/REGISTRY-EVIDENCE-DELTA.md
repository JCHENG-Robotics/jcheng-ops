# Registry Evidence Delta

Appended `remediation_verification` records (no status or history rewrite):

| Debt | Wave/Task | PR(s) | QA head | Merge commit(s) | Final main |
|---|---|---|---|---|---|
| TD-0001 | A/T01 | #97, #101, #106, #111 | `9ca3219` | `102b3ce`, `ecf0386`, `9ba176c`, `c077ea0` | `45fbb64` |
| TD-0002 | A/T02 | #100, #102, #108 | `8b8fca3` | `dcd923a`, `1effed0`, `45fbb64` | `45fbb64` |
| TD-0006 | B3/T05 | #37 | `f4a82fa` | `bbf8a23` | `bbf8a23` |
| TD-0007 | B3/T05 | #37 | `f4a82fa` | `bbf8a23` | `bbf8a23` |
| TD-0010 | B3/T07 | #21 | `c0d8142` | `e02cdc6` | `e02cdc6` |
| TD-0011 | B3/T07 | #21 | `c0d8142` | `e02cdc6` | `e02cdc6` |

No Evidence Gap was declared for these six: the cited red/green, CI and scan
evidence exists in the Pilot 01 state archives. TD-0004 remains independent.

TD-0001/TD-0002 final main is the Wave A acceptance main `45fbb64`; later
system main advances do not retroactively re-scope that evidence.
