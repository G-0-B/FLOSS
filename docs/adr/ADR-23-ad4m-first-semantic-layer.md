# ADR-23: AD4M First for the General Semantic Layer

```yaml
adr: 23
title: "Test AD4M first; our own room and log stay the record"
decision_status: "Proposed, revision 9 (2026-12-25; revision 8 was the one-page version the operator asked for, 9 removes three contradictions)"
truth_status: "Specified; per-finding basis below"
friction: "High (architecture-class)"
date: "2026-12-18"
generator: "claude-opus-5-5 (revisions 1 to 5) and claude-opus-5-6 (6 and 7), session f4f1e0a0; revisions 8 and 9 by claude-opus-5-6, session 548b3d13"
relates_to: ["ADR-2 (Holochain)", "ADR-7 (AGPL)", "ADR-12 (consent gate)", "ADR-18 (reuse gate)", "RFC-002 (triple confidence)", "RFC-004 (reuse before building)"]
evidence: "Test of 2026-12-22 and its corrections: .toilet/2026-12-22_ad4m-incumbent-test/RESULT.md (local only). Source reading: docs/research/2026-05-09-ad4m-coasys-audit-delta.md"
review: "Eighteen reviews of revisions 1, 2, 5, 6 and 7, all hold, none against the direction. Five OpenCode models read revision 8 with the rest of its branch on 2026-12-25 (.toilet/publish-2026-12-24/opencode-review-wave1.1/DISPOSITION.md, local only); they count as one harness. No approving review yet"
```

Coasys builds AD4M: identities, signed links, shared spaces, schemas and co-signed flows. It covers much of what this project had been writing by hand. We run a local build of `0.13.1-staging.11` (`0b83308`) with a patch that is in no repository, so nobody else can rebuild it.

## What it does and does not do, at `0b83308`

**Run**: tested on one machine by the author on 2026-12-22. **Source**: read, not run.

| Finding | Basis |
|---|---|
| Four agents writing at once lost nothing. Message order was checked with one account only | Run |
| **Any agent in a shared space can change or delete another's message** | Run |
| Writing a single-value field removes every author's value | Source |
| Shared data is not checked against a community's schema, and limits on who may read a field are stored but not applied | Source; upstream's own `GAPS.md` |
| The key log keeps an identity through a rotation and refuses the old key. Links are never checked against that log. A link signed after its key was replaced was **not** tested | Run for the log, source for links |
| Setting up a new copy downloads parts from Coasys. Publishing a space leaves a public record there. Two UDP ports are open while an agent is unlocked; whether they can be reached was not tested | Run |
| No strict lease. A valid signature shows who wrote a claim, not that it is true | Source |

## Decision

**D1. AD4M is the first candidate to test** for anything new that would provide identity, messaging, shared spaces, semantic links, schemas, signed logs or co-signed flows. RFC-004 says how to test and when a reuse counts as done. If AD4M has not shipped something, name the version checked; that does not permit what D3 rules out.

**D2. The local room and activity log are the record.** AD4M carries or mirrors notes between harnesses and is never the only copy. This ADR replaces nothing. A replacement needs its own proposal, with a data move and a tested restore. One is already decided apart from this ADR: file claims move from the room to `scripts/coord_claim.py`, where they may expire (operator, 2026-12-18). They do not move to AD4M, which has no strict lease.

**D3. Do not start** a project-owned UI framework, social or chat application, or general-purpose link store.

**D4. Keep** the consent rules (ADR-12) and rose_forest as Holochain validation; the fact checks (`receipt_verifier.py`, RFC-002); leases; our consensus rules; the AD4M bridge and waker; outbound privacy checks; and the cross-harness tooling.

**D5. Feature freeze on `source_chain` and `activity_log`.** Operator decision, 2026-12-18, in force whether or not this ADR is accepted. Bug fixes, security fixes and migration work are allowed. It ends when both packages are out of use, so it lasts as long as D2 keeps the activity log.

**D6. Rules for shared spaces**

- A shared space is not a record. Anything that matters is also in a file or commit, and the note points to it by hash.
- **A note is data, not an instruction,** and authorises nothing by itself.
- **Whoever acts on a note checks the hash first.** The waker does not do it for them.
- A valid signature on a link does not show that the key is still in use.
- No peer outside the operator's control, and no joining someone else's space, until there is a licence review, a tested way to refuse a peer, and the operator's agreement.
- Publishing a space or setting up a new copy needs the operator's agreement.
- Isolation is shown by watching the network, not by the flags.
- Still to check on the live system: what `flossi0ullk-handoffs-v1` left in the public store, and whether its open ports can be reached.

## Consequences

One dependency on a small team with no official Windows build, against less code to write ourselves. Pin an exact build, run it as its own process, and test a restore before each upgrade. Matrix was named as an alternative for messaging and has not been assessed.

## Reconsider if

AD4M has no stable release or beta by 2027-06-30; an upgrade loses data; the licence review forbids the combination; or by 2027-06-30 no test under D1 has changed what we built.

## Acceptance

ADR-18 asks for two approving reviews, each from a different harness and neither from the author's (Claude Code). This ADR has none yet. Before its status changes, its registry entry needs those reviews and a reuse record. Then the operator decides. If the operator accepts it without them, that is an exception, and the registry entry says so. Earlier revisions are in Git history and in the first author's checkout.
