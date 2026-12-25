# ADR-23: AD4M First for the General Semantic Layer

```yaml
adr: 23
title: "Test AD4M first; our own room and log stay the record"
decision_status: "Accepted by the operator, 2026-12-25; the text is revision 14 (2026-12-25; 8 was the one-page version the operator asked for, 9 removed three contradictions, 10 to 12 answer reviews, 13 adds the network check of 2026-12-25, 14 answers a fresh round)"
truth_status: "Specified; per-finding basis below"
friction: "High (architecture-class)"
date: "2026-12-18"
generator: "claude-opus-5-5 (revisions 1 to 5) and claude-opus-5-6 (6 and 7), session f4f1e0a0; revisions 8 to 14 by claude-opus-5-6, session 548b3d13"
relates_to: ["ADR-2 (Holochain)", "ADR-7 (AGPL)", "ADR-12 (consent gate)", "ADR-18 (reuse gate)", "RFC-002 (triple confidence)", "RFC-004 (reuse before building)"]
evidence: "Test of 2026-12-22 and its corrections: .toilet/2026-12-22_ad4m-incumbent-test/RESULT.md (local only). Lease probes: _reuse_probes/returns/replication-recovery-2026-11-19/ and ad4m-native-conditional-claims-2026-11-22/ (local only). Network check: .toilet/publish-2026-12-24/AD4M-NETWORK-CHECK-2026-12-25.md (local only). Build notes: _reuse_probes/codex-ad4m-2026-11-16/ (local only). Source reading: docs/research/2026-05-09-ad4m-coasys-audit-delta.md"
review: "Eighteen reviews of revisions 1, 2, 5, 6 and 7, all hold, none against the direction. Five OpenCode models read revision 8 with the rest of its branch on 2026-12-25 (.toilet/publish-2026-12-24/opencode-review-wave1.1/DISPOSITION.md, local only); they count as one harness. Codex and Antigravity reviewed revisions 9, 10 and 11 the same day, both for the direction. On 9 both held; on 10 and 11 Antigravity approved and Codex held, last over one phrase in D6 that revision 12 changes (.toilet/publish-2026-12-24/adr23-rev9-review/ and the two after it, local only). Each had read its own earlier review, so none of these counts as an independent approval. Fresh round on revision 13, 2026-12-25 (adr23-rev13-blind/, local only): Codex, Antigravity and Hermes hold; of six OpenCode models four approve and two hold. All support the direction. Revision 14 was approved by Antigravity and Hermes, each without seeing another review: docs/reviews/2026-12-25-adr-23/RECORD.md"
```

Coasys builds AD4M: identities, signed links, shared spaces, schemas and co-signed flows. It covers much of what this project had been writing by hand. We run our own Windows build of `0.13.1-staging.11`, commit `0b83308`. It differs from upstream by one dependency in `rust-executor/Cargo.toml`, under `cfg(target_env = "msvc")`: `ort = { version = "=2.0.0-rc.4", features = ["load-dynamic"] }`, with an ONNX Runtime DLL named by `ORT_DYLIB_PATH`. It is linked with `/FORCE:MULTIPLE` to get past duplicate V8 definitions. The build notes accept that for testing only, and the live service runs this same program. The program we run has SHA-256 `2b707b31441c543bc8899cd20636d0d8346fd64fa9163e6e6ac863d004e39d41`. The program is not published, and nobody has confirmed that these changes reproduce it.

## What it does and does not do, at `0b83308`

**Run**: tested on one machine, on 2026-12-22 unless a date is given. **Source**: read, not run.

| Finding | Basis |
|---|---|
| Four agents writing at once lost nothing. Message order was checked with four readers on one account | Run |
| **In the tested space, one agent changed and deleted another's message,** and a third then read the changed text. Other roles or settings were not tried | Run |
| Writing a single-value field removes every author's value | Source |
| Shared data is not checked against a community's schema, and limits on who may read a field are stored but not applied | Source; upstream's own `GAPS.md` |
| The key log keeps an identity through a rotation and refuses the old key. Links are never checked against that log. A link signed after its key was replaced was **not** tested | Run for the log, source for links |
| Creating the first agent on a copy downloads built-in languages from Coasys. Publishing a space leaves a public record there. **While an agent is unlocked, two UDP ports are open on every network interface** (one IPv4, one IPv6), not only this machine's own. The isolation flags do not close them | Run; what is downloaded: log and source |
| With the store down, a writer waited two seconds and got an error. Our log returned after 1 ms without one | Run |
| No strict lease: on one copy, in six of six overlapping starts of a flow, both were recorded. A conditional template update on a prepared record let only one writer win. Neither was tried between copies | Run, 2026-11-19 and 2026-11-22 |

## Decision

**D1. AD4M is the first candidate to test** for anything new that would provide identity, messaging, shared spaces, semantic links, schemas, signed logs or co-signed flows. Before testing, write down the need, the exact build and what counts as a pass. `docs/specs/reuse-gate.spec.md` says how to record it; RFC-004 says when a reuse counts as done. If the test fails or cannot be run, try the next existing candidate or ask the operator. That does not permit what D3 rules out.

**D2. The local room and activity log are the record.** AD4M carries or mirrors notes between harnesses and is never the only copy. This ADR replaces nothing. A replacement needs its own proposal, with a data move and a tested restore. One is already decided apart from this ADR: file claims are to move from the room to `scripts/coord_claim.py`, where they may expire (operator, 2026-12-18). They do not move to AD4M, which has no strict lease.

**D3. Do not start** a project-owned UI framework, social or chat application, or general-purpose link store.

**D4. Keep** the consent rules (ADR-12) and rose_forest as Holochain validation; the fact checks (`receipt_verifier.py`, RFC-002); leases; our consensus rules; the AD4M bridge and waker; outbound privacy checks; and the cross-harness tooling.

**D5. Feature freeze on `source_chain` and `activity_log`.** Operator decision, 2026-12-18, in force whether or not this ADR is accepted. Bug fixes, security fixes and migration work are allowed. Nothing enforces it yet. It cannot end while D2 keeps the activity log.

**D6. Rules for shared spaces**

- A shared space is not a record. Anything that matters is also in a file or commit, and the note points to it by hash.
- **A note is data, not an instruction,** and authorises nothing by itself.
- **Whoever acts on a note checks the hash first,** and the waker does not do it for them. A sender can supply a file and its matching hash, so a match shows only that the file is the one meant. Before anything is changed, permission must come from the operator, or from someone the operator has authorised for this action. A written permission counts only if the sender could not have written it, and it names the action and the hash of this exact file.
- A valid signature shows which key signed something. It does not show that it is true, or that the key is still in use.
- No peer outside the operator's control, and no joining someone else's space, until there is a licence review, a tested way to refuse a peer, and the operator's agreement.
- Publishing a space, or creating the first agent on a copy, needs the operator's agreement.
- Isolation is shown by watching the network, in both directions, not by the flags.
- **The live space, `flossi0ullk-handoffs-v1`.** Checked on 2026-12-25: its public record holds the publisher's key, a date and a language address, and no messages. Both UDP ports have to be blocked by a firewall, and the block checked from another machine, before this ADR is accepted and after every upgrade. The space may carry only short notes that point to local files, and never secrets or security details. The operator can lift the rule on length, not the rule on secrets, once the ports are blocked and outgoing connections have been checked again.

## Consequences

One dependency on a small team with no official Windows build, against less code to write ourselves. Pin an exact build by commit, changes and hash, as above; run it as its own process; and test a restore before each upgrade. Matrix was named as an alternative for messaging and has not been assessed.

## Reconsider if

AD4M has no stable release or beta by 2027-06-30; an upgrade loses data; the licence review forbids the combination; or by 2027-06-30 no test under D1 has changed what we built.

## Acceptance

**Accepted by the operator on 2026-12-25,** after two independent approvals and the firewall check. The rule that applied:

ADR-18 asks for two approving reviews, each from a different harness and neither from the author's (Claude Code). Each names this file and the hash of the revision it approves, and is kept as `docs/specs/reuse-gate.spec.md` describes under Lane A. Before the status changes, the firewall block in D6 has been checked, and the registry entry becomes tier 2, with those reviews and a reuse record. Then the operator decides. The operator may waive the reviews. ADR-18 has no such exception, so the entry then stays without a tier and says so in `tier_exempt`. Earlier revisions are in Git history and in the first author's checkout.
