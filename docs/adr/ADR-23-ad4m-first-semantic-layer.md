# ADR-23: AD4M First for the General Semantic Layer

```yaml
adr: 23
title: "Try AD4M first, and build only what it is shown not to do"
decision_status: "Proposed, revision 6 (2026-12-22; not accepted)"
truth_status: "Specified; per-claim labels below"
friction: "High (architecture-class)"
date: "2026-12-18"
generator: "claude-opus-5-5 (revisions 1 to 5) and claude-opus-5-6 (revision 6), session f4f1e0a0"
supersedes: []
relates_to: ["ADR-2 (Holochain)", "ADR-7 (AGPL)", "ADR-12 (consent gate)", "ADR-14 (ObjectGraph)", "ADR-18 (reuse gate)", "ADR-20 (provenance)", "RFC-002 (triple confidence)"]
evidence: "Test: .toilet/2026-12-22_ad4m-incumbent-test/RESULT.md (local only). Source reading: docs/research/2026-05-09-ad4m-coasys-audit-delta.md (2026-12-18 section)"
review: "Ten reviews of revisions 1, 2 and 5, all hold; none disputes the direction. Revision 6 is shorter (operator, 2026-12-22) and not reviewed yet"
```

**What changed in revision 6.** The design of the reuse gate moved out, to an RFC. Exit tests for each replacement are written when that work starts. The AD4M table now includes test results, and corrects two rows.

## Context

Coasys builds AD4M, an agent-centric layer with identities, signed links, shared spaces, schemas, co-signed flows and an MCP server. It covers much of the general-purpose layer this project has been writing by hand.

We knew. A 2026-05-09 audit named the overlap, and by 2026-11-15 five overlapping stacks existed anyway: `packages/source_chain`, `packages/activity_log`, `packages/coordination_room`, `scripts/epistemic` with ObjectGraph, and the receipt and return envelopes in `.toilet/`.

We run a local build of AD4M `0.13.1-staging.11` (`0b83308`) with a Windows linker patch and an external ONNX library. Harnesses reach it through our own bridge and waker in `C:/Users/kalis/.floss_agent/ad4m/`. Neither the patch nor that code is in a repository, so **nobody else can rebuild what we run.**

### What AD4M does and does not do

At our pin `0b83308`. **Run** means tested on a throwaway copy on 2026-12-22: one machine, one executor, tests written and judged by the author. **Source** means read, not run.

| Finding | Basis |
|---|---|
| Four agents writing at once lost nothing, and 4096-byte messages came back intact | Run |
| **Any agent in a shared space can change or delete another agent's message.** The removal names nobody. Only a fixed set of built-in predicates is protected, and an app cannot add its own | Run; `monotonic.rs`, `ingest.rs` |
| Writing a single-value field removes every author's value | Source: `SetSingleTarget` in `perspective_instance.rs` |
| The default sync network does not check shared data against a community's schema | Source: `perspective_diff_sync_integrity`, `validate()` |
| Limits on who may read or write a field are stored, not applied | Upstream's own statement: `coasys/ad4m-spec`, `GAPS.md`, `dev` `942b05b` |
| **Key rotation works in AD4M's key log, and does not reach links.** The log keeps the identity and refuses the old key. A link signed with a replaced key was still marked valid. A device key stays valid after a rotation unless the rotation names it. The format is marked draft | Run, for a plain key; a registered identity was not tried. Source: links are never checked against the log |
| `ad4m-hash-chain` refuses a wrong key, a changed entry and a missing predecessor. Its storage part checks none of that itself, and its SQLite store is optional | Run; `store.rs` |
| **Publishing a space sends a record to a public Coasys server,** whatever our isolation flags say. It holds the publisher's DID, a time and an address. No messages | Run |
| No strict lease. Two peers can both believe they hold one | Source: `auto_processor/claim.rs`; audit closeout 2026-11-19, B2 |
| A valid signature shows who wrote a claim, not that it is true | Source |
| `ConsensusRule` counts signers. It has no weights, dissent or conflict state | Source: `shacl_parser.rs` |

## Decision

### D1. Try AD4M first

Before building anything for identity, messaging, shared spaces, semantic links, schemas, signed logs or co-signed flows:

1. Write down what it has to do, in terms that can pass or fail.
2. Run our pinned AD4M against that.
3. **If it passes, use it. If it fails, the failing test is the reason to build,** and only the failing part gets built.

The test and its result are the record. This does not apply to features AD4M has not shipped, to bug fixes, or to work on something we already keep (D4).

### D2. Direction for what exists

This sets direction. It retires nothing.

| Component | Direction | Why |
|---|---|---|
| Room messages | AD4M notes, plus a local copy that AD4M cannot change | Meets the requirements except that messages can be altered |
| Room file claims | `scripts/coord_claim.py`. Claims may expire (operator, 2026-12-18) | AD4M has no strict lease. Today any caller can set its own expiry with `--ttl`; that needs a limit |
| `packages/activity_log`, the log | Keep | Must be local, unchangeable through AD4M, and never hold up its caller. AD4M failed two of five requirements, and closing them means writing this log again |
| `packages/activity_log`, signed packets | Try `ad4m-hash-chain` with our real packets | It passed the three signature requirements. It is Rust, and our code is Python |
| `identity_*` zomes | Do not finish them. AD4M's key log is the candidate | Their signature check was never written. AD4M's works, except on links |
| `scripts/epistemic/` ledger and graph; `packages/source_chain` | Undecided. Apply D1 | Not tested |
| Receipt and return envelopes in `.toilet/` | Undecided. Apply D1 | Not tested |

**Before any of these is retired:** its replacement passes tests for the requirements it was built for, every harness that uses it has switched, whatever replaces it is committed to a repository, and the operator agrees.

### D3. Do not start

No project-owned UI framework, social or chat application, or general-purpose link store.

This does not cover rose_forest. Entries that the network must validate, such as knowledge triples and consent decisions, and vector search stay there.

### D4. Keep

1. **Consent rules (ADR-12)** and the rose_forest integrity rules, as Holochain validation.
2. **Fact checks:** `receipt_verifier.py`, and the confidence rules as settled by RFC-002.
3. **Leases:** `scripts/coord_claim.py`.
4. **Our consensus rules:** analog votes, conflict before quorum, blast-radius thresholds.
5. **The AD4M bridge and waker.**
6. **Outbound privacy checks** (`rights_envelope.py`), because AD4M does not enforce field reads.
7. **Cross-harness tooling** and the review protocol.

`receipt_verifier.py`, the bridge and waker, the AD4M build patch and several `scripts/` files are not committed anywhere. Commit code only: never `.floss_agent/ad4m/secrets/`, keys, tokens, databases or logs.

### D5. Feature freeze on `source_chain` and `activity_log`

**Operator decision, 2026-12-18, in force whether or not this ADR is accepted.** No new features in either package. Bug fixes, security fixes and migration work are allowed, including new files they need. Nothing enforces it yet.

### D6. Rules for shared spaces

- **No governed record** (consent decisions, votes, provenance) relies on a shared AD4M space for its protection. Links in one can be removed by any peer.
- **No peer outside the operator's control** is admitted until a licence review covers it, an admission rule has been shown to refuse someone, and the operator agrees.
- **Publishing a space needs the operator's agreement,** because it leaves a public record we cannot withdraw. A space that need not be shared stays unpublished.
- **Isolation is checked while the work runs,** not only when AD4M is idle.

Running our own validation inside AD4M, as a Language, could give entries network-enforced rules. It would not protect links. It waits for the Holochain 0.7.1 migration and the licence review, and then needs its own RFC.

## Not decided here

- **The reuse gate:** what it watches, when it runs and what it asks. An RFC decides that. Until then nothing enforces D1.
- **ObjectGraph (ADR-14)** and the unassessed packages: `memory`, `orchestrator`, `metacoordinator_mcp`, `reasoning_ensemble`, `computer_use_gateway`, `preservation_spine`, `workers/`. No owner yet.
- **`ontology_integrity`:** Gate 2b of the Holochain 0.7.1 plan (M14).
- **Coasys's unshipped parts:** WE, Eve and Synergy.

## Consequences

- **Gains:** less code to maintain, a path to a shared network, and effort moved to consent and verification, which AD4M lacks.
- **Costs:** dependence on a small team and a pre-beta project. The last stable release is v0.12.0 (2026-03-22). There is no official Windows build, so each upgrade means rebuilding with our own patch. D1 costs time on every new idea it touches; the first three tests took one session.
- **Mitigations:** pin an exact build, run AD4M as its own process, keep the local copy of notes, and test a restore before each upgrade.
- **Contribute back:** the gaps above are candidates for upstream issues. Posting them needs the operator's go-ahead.

## Reconsider if

- AD4M has no stable release or beta by 2027-06-30, or upstream activity stops for 60 days.
- An upgrade loses or corrupts data that the local copy cannot restore.
- The licence review finds the combination is not allowed.
- By 2027-06-30 no D1 test has changed what we built. Then D1 is paperwork, and should go.

## Before acceptance

1. Two independent reviews of this text, on different harnesses, neither of them Claude Code nor shown any earlier review.
2. Both approve, and the record names this file, its hash and both harnesses, as `docs/specs/reuse-gate.spec.md` requires.
3. The registry entry becomes tier 2 with a reuse block.
4. The operator decides.
