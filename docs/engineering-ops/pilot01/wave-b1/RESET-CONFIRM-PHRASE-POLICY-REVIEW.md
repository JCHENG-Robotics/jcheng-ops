# Policy Review: require_reset_confirm_phrase=False

Date: 2026-12-02. Status: **Open independent safety-policy review item; no code
change in this round.**

## Change observed

Main `cfa2f60` includes #129, which adds:

```yaml
require_reset_confirm_phrase: False
```

and changes `SafetySupervisor.reset()` so the reset confirmation phrase is
optional by default. The owner comment records this as a 2026-12-02 decision;
it is not a hardware safety validation.

## Why it is a separate policy question

- The reset phrase is an operator-confirmation control, not a motion command.
- Removing it changes who can clear a stop latch and re-arm the system from a
  local/HTTP reset path.
- It does not change the hold window, quick stop, clamp or `physical_stop`
  semantics, but it can change the human confirmation barrier around recovery.
- The existing safety tests were adjusted for the new default; passing tests
  do not by themselves approve the policy change.

## Required review

1. Identify all reset entry points (gateway/HTTP, runtime, tools) and who can
   reach them without the phrase.
2. Define the threat model: local operator, remote caller, compromised service,
   accidental reset after a stop.
3. Decide whether the default-off behavior is acceptable for offline/bench use
   only or for deployment; document any per-robot overlay that restores the
   guard.
4. Require independent safety review and, if deployment-relevant, hardware
   evidence for the recovery procedure.
5. Keep `physical_stop=unverified` and the existing stop policy unchanged.

## Disposition

- Registered as an independent safety-policy review item.
- Not fixed, not waived, not closed this round.
- No code, Ruleset or configuration change was made by this record.
- TD-0003/TD-0004/TD-0008/TD-0009 statuses are unchanged.
