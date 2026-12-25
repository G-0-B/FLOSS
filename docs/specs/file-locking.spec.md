# File Locking — Capability Spec

```yaml
id: "flossi0ullk-file-locking"
version: "0.2.0"
date: "2026-12-24"
status: "Four locks use filelock in code; not live until every writer is stopped and restarted on it"
truth_status: "Verified for the four locks by the tests named below; the live switch is Specified"
governed_by: "ADR-18 Prior-Art & Reuse Gate"
relates_to: ["RFC-004 point 3 (accepted 2026-12-24)", "ADR-20 (provenance validator reconciliation)", "ADR-12 (consent gate)"]
canonical_promotion: false
```

## The answer for each lock (RFC-004, point 3)

The operator approved these on 2026-12-24, without the consensus round this spec
used to ask for: the gateway that would have held it is switched off.

| Lock | Where | Answer | What changes |
|---|---|---|---|
| `.identity.lock` | `provenance.py` | Use the library | A crashed writer's lock ends with it. Before, others waited 60 seconds and then guessed |
| `.sequence.lock` | `provenance.py` | Use the library | The same |
| `.anchor-scan.lock` | `anchor.py` | Use the library | The same. Still only advisory: a scan goes ahead without it |
| `.anchor-publish.lock` | `anchor_lock.py` | Use the library | It already ended with its process. On Windows the file may now be removed on release |
| `activity.jsonl.lock` | `anchor_lock.py`, used by `schema.py` | **Stays ours for now** | Not one of the four. Every running hook holds it, so a switch needs all of them stopped. Open for the operator |
| Git claims | `scripts/coord_claim.py` | Stays ours | A claim must outlive the process that took it |

**Going live.** Old and new code do not exclude each other. For the first three
locks the old lock was the file's existence and the new one is a held handle. For
`.anchor-publish.lock` both hold a handle, but on Windows they lock different
bytes of the file. On Windows the new code also empties the lock file and may
remove it on release, so it can take the old code's lock away while it is held. Stop every process that writes
packets or anchors, update, then start them again. Going back works the same way;
the old code clears a leftover file of the first three after 60 seconds.

**Done when** (RFC-004, point 2): `test_a_lock_is_held_by_a_live_writer_and_ends_with_a_crashed_one`,
`test_a_file_left_by_the_old_lock_does_not_block`,
`test_the_real_writers_wait_for_a_held_lock_and_ignore_a_left_file` and
`test_anchor_writer_lock.py` pass. They call the library for the need written here. Checked with `filelock`
3.18.0 and 4.7.0. Owner: the operator, for the live switch, by 2027-01-31.

## Why this spec exists

`filelock` adoption was **accepted** on 2026-08-25 — ADR-20, *"Accepted but not
implemented here"* — after a four-auditor external meta-audit, and was still
undone eight days later while the hand-rolled lock accrued review rounds and
`py-filelock` 3.18.0 sat installed on the development machine, declared nowhere.

ADR-18's reuse gate did not catch it, and could not have: the gate reads
`docs/specs/spec-registry.json`, and the registry's `gated_surfaces` are
`FLOSS/scripts`, `FLOSS/hooks`, `FLOSS/docs/specs`, `FLOSS/docs/adr`.
**`FLOSS/packages/` — the product code, where every lock in this system lives —
is not a gated surface.** This spec exists in `docs/specs/` because that is
where the gate can see it.

## The capability, split by lifetime

The single most important thing in this document: **these are two different
capabilities and one library answers only one of them.** An undifferentiated
"adopt py-filelock" breaks the second.

### Surface A — process-lifetime locks. Verdict: **adopt**

A lock held for the duration of a running operation, released when that
operation ends *or when the process dies*. Current sites:

The table above lists them. Three of the four went through a hand-rolled
`_acquire_lock`, removed on 2026-12-24, whose stale-reclamation defect ADR-20
names as a likely cause of the holes and doubled origin in identity
`DkuYPguG98HM2nyR`.

`py-filelock` provides exactly these semantics — `msvcrt` on Windows, `fcntl`
on POSIX, a context manager, a timeout, and release-on-process-death for free
from the OS. There is no irreducible delta here. **Adopt.**

### Surface B — the daemon claim. Verdict: **build**, and the reason is load-bearing

A daemon's claim on a slot must **outlive the process that took it** — that is
the entire point of the claim. An OS advisory lock is released by the kernel on
process death **by definition**, so `py-filelock` cannot express this, and no
amount of configuration makes it able to.

This surface keeps the pid-file + `.identity` sidecar + compare-and-swap-remove
design. The irreducible delta is stated precisely: *a claim whose lifetime is
independent of any holding process*.

**A reviewer who reads only the verdict line will adopt the library for both
surfaces and silently break the daemon claim.** That is why this spec is
organised by lifetime rather than by call site.

## The transition, which is separate from the lifetime

Reclaiming a stale lock is not a matter of *checking harder*. Identity content —
pid, host, start time, command, source commit — narrows the window; it does not
close it. Between inspecting a lock and unlinking it, another process can create
a fresh one, and the reclaimer then deletes a live claim.

The transition must be a **compare-and-swap**: remove only if the file is still
the exact instance that was inspected, identified by `(st_dev, st_ino)` rather
than by path or content. Creation is `O_CREAT | O_EXCL`. This applies to
Surface B regardless of what Surface A adopts, and it is the correction that
closed three findings at once on the PR41 lineage after a review round had
concluded — wrongly — that no primitive existed beneath the claim.

## Sequencing

The daemon claim (Surface B) is not changed here. It needs its own design, and
the live coordination room depends on the present protocol.

## Acceptance criteria

- Every process-lifetime lock site goes through one adopted library, not a
  bespoke implementation.
- The daemon claim retains a lifetime independent of any holding process, and
  a test asserts a claim survives the death of the process that took it.
- Stale reclamation is a compare-and-swap against the inspected instance; a
  test asserts that a lock replaced between inspection and removal is not
  deleted.
- `filelock` appears in `requirements-ci.txt` in the same commit as the first
  `import filelock`, and not before.
- No claim of adoption is recorded until a logged invocation produced project
  value — see `docs/agent-memory/project/installation-not-adoption.md`.

## Evidence

- `packages/activity_log/provenance.py` `_file_lock`, used by `anchor.py`, and `anchor_lock.py` `hold_anchor_writer`.
- `requirements-ci.txt` declares `filelock>=3.18,<5`, added with the first import.
- ADR-20, *"Accepted but not implemented here"* (2026-08-25), and its section on the live chain.
- `docs/reviews/2026-09-01-polyglot-plugin-materializer-spec/GATE-ADOPTION-AUDIT.md`: how the gate missed it.
