# Residual Risk: Dataset Member Path TOCTOU

Date: 2026-12-02. Linked: TD-0008 / LRN-001, TD-0009 / LRN-002, T06 PR #21
(merged `7500853`).

## Risk

The T06 fix validates a dataset member path and rejects absolute paths, `..`,
symlinks and unnormalized names before opening/hashing the member. A local
writer that can modify the dataset tree between the validation and the actual
`open()` can still replace a checked file or component with a symlink. That
race is not eliminated by the path helper.

## Applicable conditions

This residual risk applies when:

- the dataset directory is writable by a process that is not trusted by the
  reader/verifier during the verify/read window; or
- an attacker can race a path component replacement between check and open.

It is reduced or not applicable when the dataset root is immutable/read-only
for the duration of verification and reading, or when only trusted processes
can write it.

## What is and is not claimed

- The static escape cases are rejected: absolute member paths, `..`
  traversal, symlink members, and unnormalized/duplicate paths.
- The implementation is **not** a defense against all concurrent filesystem
  attacks and is not an OS-level sandbox.
- Error messages do not read or return the external target content in the
  tested static cases.

## Mitigation / future work

- Treat the dataset root as trusted and make it read-only during verification
  and reading; restrict writers by permissions/ownership.
- For stronger isolation, open members with `O_NOFOLLOW` and verify the opened
  file descriptor against the approved root (or use a sandbox such as
  Landlock/bubblewrap where available).
- Re-run verification after any dataset tree mutation.

## Status

Registered as an independent residual risk. This does not reopen T06, does not
change TD-0008/TD-0009 Confirmed/Currently Confirmed history, and does not mark
either debt Resolved.
