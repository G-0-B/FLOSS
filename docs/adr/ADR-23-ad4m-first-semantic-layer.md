# ADR-23: AD4M First for the General Semantic Layer

```yaml
adr: 23
title: "AD4M first for shipped primitives — compose the general agent/data layer, build only what it does not enforce"
decision_status: "Proposed, revision 2 (operator asked for the revision 2026-12-18; not accepted)"
truth_status: "Specified; per-claim labels below"
friction: "High (architecture-class; retires components, adds a blocking rule)"
date: "2026-12-18"
generator: "claude-opus-5-5, session f4f1e0a0"
supersedes: []
relates_to: ["ADR-2 (Holochain)", "ADR-7 (AGPL)", "ADR-10 (local node)", "ADR-12 (consent gate)", "ADR-14 (ObjectGraph)", "ADR-17 (KnowledgeTriple)", "ADR-18 (reuse gate)", "ADR-20 (provenance)"]
evidence: "docs/research/2026-05-09-ad4m-coasys-audit-delta.md (2026-12-18 section; the 2026-11-15 section it builds on is another session's edit, not yet committed)"
review: "Revision 1 reviewed 2026-12-18 by Codex, OpenCode and Antigravity; all three: hold, keep the direction. Dispositions: .toilet/2026-12-18_ADR-23-review/DISPOSITION.md (local only)"
```

**Number.** 21 is claimed twice: by the session-control draft on `feat/coordination-room-rebased`, and by Gate 7 of the Holochain 0.7.1 plan (M14). That plan names 22 for the CAL-1.0 licence question. 23 was the first number nobody had claimed.

## Context

Coasys builds AD4M, an agent-centric layer with identities, signed links, shared spaces, schemas, co-signed flows and an MCP server. It covers much of the general-purpose layer this project has been writing by hand. Coasys also plans a UI layer (WE), agent interfaces (Eve) and a value layer (Synergy). Those three have not shipped.

The overlap is not news. The 2026-05-09 audit named it, and the 2026-05-22 check called for a freeze on custom source-chain, memory, graph and neighbourhood code. By 2026-11-15 five overlapping stacks existed anyway: `packages/source_chain`, `packages/activity_log`, `packages/coordination_room`, `scripts/epistemic` with ObjectGraph, and the receipt and return envelopes in `.toilet/`.

**ADR-18 existed and did not stop it.** Checked 2026-12-18 at FLOSS `4ba67c0`:

1. `spec_gate.py` does not watch `packages/`.
2. Nothing runs `--check` automatically: no CI job, no git hook, and the post-write hook only prints advice.
3. AD4M was not in the risk register. `0f007b3` adds it, unmerged.
4. `scripts/epistemic/` was in a watched folder and still got through, because it was never committed and nothing checks uncommitted files.
5. 71 of 158 registry entries are `tier_exempt`, which skips the reuse question.

### What we actually run

Harnesses do not talk to stock AD4M. They go through our own bridge and waker in `C:/Users/kalis/.floss_agent/ad4m/`, which add session identity, refuse one harness posing as another, wake harnesses on mentions and honour the STOP file. **That code is not in git.** The executor is a local build of `0.13.1-staging.11` (`0b83308`) with a Windows linker patch and an external ONNX library.

### What AD4M does not do

Read from source at our pin `0b83308` unless a row says otherwise.

| Gap | Evidence | Status |
|---|---|---|
| The default sync network does not check shared data against the community's schema | `perspective_diff_sync_integrity/src/lib.rs`, `validate()` checks only that dependencies exist. Same at upstream `dev` `edaeb4760` | Verified (source) |
| Any peer can remove almost any shared link, and the removal names no remover. Only a fixed table of built-in predicates is protected. An app cannot mark its own, so our `HandoffNote` links are removable | `monotonic.rs` 150-177; `ingest.rs` checks proofs on additions only | Verified (source) |
| `READ` / `WRITABLE_BY` on fields are stored, not applied | `coasys/ad4m-spec`, `packages/adapter-ad4m/GAPS.md`, written against `dev` `942b05b` | Verified (upstream statement) |
| Writing a single-value field removes every author's value | `perspective_instance.rs`, `SetSingleTarget`, queries with no author filter | Verified (source) |
| No general strict lease. AD4M has an expiring claim for its own background processor, and its comments accept that two peers can both proceed | `auto_processor/claim.rs` header. Audit closeout 2026-11-19, B2: six of six overlapping flow starts made duplicates | Verified (source; B2 run) |
| A valid signature shows who wrote a claim, not that it is true | `proof.valid` covers the signature. Audit item A05 lists signed false claims as still open | Verified (source); not shown by a run |
| `ConsensusRule` counts distinct signers. It has no weights, dissent or conflict state | `shacl_parser.rs`, `ConsensusRule { n, fromRole }` | Verified (source) |

## Decision

### D1. Default

For agent identity, messaging, shared spaces, semantic links, schemas and co-signed flows, AD4M is the default under ADR-18's adopt, extend, compose, build ladder, **where the pinned build meets the stated requirement**. Building our own needs a recorded probe showing which requirement it fails.

Features AD4M has not shipped are not a default. For those, the normal ladder applies to whatever exists.

### D2. Replace

Each component keeps running until its replacement passes its exit test. Accepting this ADR deletes nothing.

| Component | Replacement | Exit test before retirement |
|---|---|---|
| `packages/coordination_room/`, messaging | `HandoffNote` in `flossi0ullk-handoffs-v1` | Broadcast, threaded reply and evidence-reference checks work for two harnesses. A local append-only mirror of every note exists and survives a peer removing one. Draft ADR-21's request format no longer depends on room sequence numbers, or ADR-21 is settled first |
| `packages/coordination_room/`, file claims (its main use: about 170 claims against 48 messages since 2026-11-01) | `scripts/coord_claim.py` | Claim, release, conflict and restart recovery match the room's behaviour, and no caller still uses `room_claim` |
| `scripts/epistemic/graph_schema.py`, `event_ledger.py` | Local-only AD4M Perspective with SHACL classes | `belief_policy.py`, `claim_candidate.py`, `extract_pipeline_cli.py` and `run_fastino_eval.py` no longer import them. An existing ledger replays with the same event IDs, order and resulting graph. Readback shows no dropped fields |
| `identity_*` zomes | Holochain agent keys and AD4M `did:key` | The operator confirms that KERI key rotation, witnesses and cross-system proofs are dropped or deferred. The zomes are outside the current build but still in the main tree; `feat/reuse-hc07-cleanup-2026-12-16` deletes them |
| Handoffs sent only as `.toilet/open_items/` files | `HandoffNote` linking to the evidence file | Two weeks with none sent only as a file. Open-items records stay |

### D3. Do not start

No project-owned UI framework, social or chat application, or general-purpose link store.

This does not cover rose_forest. Shared links belong in AD4M. Entries that the network must validate, such as knowledge triples and consent decisions, and vector search stay in rose_forest.

### D4. Keep and build

1. **Consent rules (ADR-12)** and the rose_forest integrity rules, as Holochain validation.
2. **Fact checks**: `receipt_verifier.py`, and the ADR-17 confidence rules where they live, in `rose_forest` integrity and `claim_candidate.py`. `belief_policy.py` does not contain them.
3. **Leases**: `scripts/coord_claim.py`.
4. **Our consensus rules**: analog votes, conflict before quorum, blast-radius thresholds and edit witnessing.
5. **The AD4M bridge and waker.**
6. **Outbound privacy checks** (`rights_envelope.py`), because AD4M does not enforce field reads.
7. **Cross-harness tooling** (hooks, materializers, skills) and the manual review protocol.

`receipt_verifier.py` exists only in `.toilet/2026-11-14-provenance-and-anti-sycophancy-gating/`, the bridge only in `.floss_agent/`, and several `scripts/` files above are untracked. **Each must be committed to a repository before anything is retired in its favour.**

### D4a. Feature freeze on `source_chain` and `activity_log`

**Operator decision, 2026-12-18, in force now and not dependent on this ADR being accepted.** No new features in `packages/source_chain/` or `packages/activity_log/`. Bug fixes, security fixes and changes needed to migrate off them are allowed. Live hooks and the gateway keep using both.

The freeze ends when an ADR decides their migration, after M14. Until D6 is built, nothing enforces it except reviewers and agents reading this.

### D5. Join point

The target is to package our Holochain DNA as an AD4M **Language**, since a Language brings its own validation and storage. That would give AD4M data network-enforced rules. Status: **Specified, untested.** Upstream's `acorn-ad4m` is a comparable spike, marked not production.

It needs, in order:

1. the Holochain 0.7.1 migration (M14);
2. the CAL-1.0 and AGPL-3.0 licence review, because a Language runs inside AD4M's own process;
3. a spike in which an invalid entry written by one peer is refused by another.

Until then:

- No governed record (consent decisions, votes, provenance) relies on a Neighbourhood for enforcement.
- No Neighbourhood admits peers outside the operator's control. That is a runtime condition, not a promise. All six isolation flags in `flossi0ullk-ad4m-local-ops` section 2 must be set, and a socket check must show no outside connections. `--hc-use-bootstrap false` alone still contacts `bootstrap.ad4m.dev` at our pin.

### D6. The gate

Extend ADR-18's gate. No new tool. **None of this is built.**

1. **Go green first.** Merge `0f007b3`, then `fix/adr18-harness-review-rule`, which is based on it. `0f007b3` passes the gate on its own, so the zome deletions on the cleanup branch are a separate decision. The registry needs a three-way reconcile: 158 entries in the main tree, 138 on the branch.
2. **Watch the right places.** Port `fe871d2` and `ff58215`, which add `packages`, `ARF/dnas`, workflows and manifests. Port only those two; their branch carries about 40,000 other lines, and `fe871d2` conflicts in `spec-gate.spec.md`.
3. **Ask every time.** Every new registry entry carries `ad4m_overlap`, **including `tier_exempt` entries**: a list from `identity`, `messaging`, `shared-space`, `semantic-graph`, `schema`, `flow`, or `"none"` with a reason. A missing field fails. `spec_gate.py --add` and `reuse-gate.schema.json` gain the field.
4. **Require the answer.** With any overlap listed, every verdict except `adopt` needs an AD4M probe recording the command and its result. `build` also needs `exception_adr` naming an accepted ADR that covers that overlap.
5. **Freeze the retiring paths.** New files under `packages/coordination_room/`, `scripts/epistemic/`, `packages/source_chain/` or `packages/activity_log/` fail. For the last two, a new test file or a migration step named in an accepted ADR passes. Once the zome deletions land, so do new `identity_*`, `hrea_*` and `infinity_bridge` zomes.
6. **Put it where agents work.** `hook_pre_write.py` refuses new files in frozen paths and names the replacement. `spec_gate.py --check` joins the commit-time checks in `hook_session_guards.py`, which can already stop a commit. CI comes from `d7febf9` and `e65eb5f`; it covers `main` only, and the operator must make it a required check in the repository settings.
7. **See uncommitted work.** Session start lists untracked code files in watched folders.
8. **Expire emergencies.** `"emergency": true` lapses to a failure after 14 days.

| Harness | New-file refusal (`hook_pre_write`) | Commit-time check |
|---|---|---|
| Claude Code | wired | wired |
| Codex | wired | not wired |
| Antigravity | wired; fix for its other write tools unmerged (`de9eba6`) | not wired |
| Hermes, Grok | wired | not wired |
| OpenCode | set in the hook manifest, not confirmed in its plugin | not wired |

"Wired" means present in that harness's configuration. Acceptance tests 5 and 6 are what show it works.

## Not decided here

- **Where `source_chain` and `activity_log` go.** They are frozen (D4a). Their migration needs its own ADR after M14. Proposed owner: the operator, reviewed by 2027-03-31.
- **ObjectGraph (ADR-14)** and the unassessed packages: `memory`, `orchestrator`, `metacoordinator_mcp`, `reasoning_ensemble`, `computer_use_gateway`, `preservation_spine`, `workers/`.
- **`ontology_integrity`.** Port it or move it to SHACL: Gate 2b of the M14 plan.
- **Synergy and hREA.** Synergy is unbuilt, and its Synergy Fuel is released at the discretion of the Coasys DAO. Compare both against this project's values first.

## Consequences

- **Gains:** less code to maintain, a path to a shared network, and effort moved to consent and verification, which AD4M lacks.
- **Costs:** dependence on a small team and a pre-beta project. The last stable release is v0.12.0 (2026-03-22), and AD4M changed its query engine, API and executor within a year. There is no official Windows build, so each upgrade means rebuilding with our own patch.
- **Mitigations:** pin an exact build, keep AD4M out of process, keep the local note mirror, and test restore before each upgrade.
- **Contribute back:** the gaps above are candidates for upstream issues. Posting them needs the operator's go-ahead.

## Acceptance tests for the gate

Each must be seen live, not read from configuration.

1. A new file in `packages/` with no registry entry fails `--check`.
2. A new entry without `ad4m_overlap` fails, **and so does a new `tier_exempt` entry without it**.
3. `messaging` with a prose-only probe fails; with a recorded command and result, it passes.
4. `compose` with an overlap and no probe fails. `build` without a matching `exception_adr` fails.
5. A new file under `packages/coordination_room/` and one under `packages/source_chain/` are refused in every harness marked wired above.
6. A commit that fails the gate is stopped in every harness marked wired for it.
7. A 15-day-old emergency entry fails.
8. An entry created by `--add` passes unchanged.
9. Adjacent negatives: editing an existing file in a frozen folder, adding a test for `activity_log`, and a new unrelated script with `"none"` and a reason, both pass.

### Known limits

- The gate checks that the question was answered, not that the answer is honest. Only review catches a wrong `"none"`.
- A large new feature added inside an existing file passes, including in the frozen packages. Reviewers are asked to look for it.
- Shell writes can miss the pre-write hook, and `git commit --no-verify` skips git hooks. CI is the backstop, for `main` only.
- `.toilet/`, `.floss_agent/` and `.opencode/` stay ungated because they are intake and local runtime. The gate applies when something moves from them into a repository.

It would therefore have caught three of the five stacks at commit time, not all five.

## Reconsider if

- AD4M has no stable release or beta by 2027-06-30, or upstream activity stops for 60 days.
- An upgrade loses or corrupts data that the mirror cannot restore.
- The Language spike (D5) shows our validation cannot run inside AD4M.
- The licence review finds the composition is not allowed.
- The gate fires on fewer than five entries in six months, or never changes a verdict (ADR-18's own falsifier).

## Before acceptance

1. One adversarial pass on this revision (Lane B of the manual review protocol), on a harness other than Claude Code.
2. The review record is added to the registry, and this entry becomes tier 2 with a reuse block.
3. This file, its evidence section, the index and the registry entry are committed together.
4. The operator decides.
