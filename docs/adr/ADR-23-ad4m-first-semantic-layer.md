# ADR-23: AD4M First for the General Semantic Layer

```yaml
adr: 23
title: "AD4M first for shipped primitives — compose the general agent/data layer, build only what it does not enforce"
decision_status: "Proposed, revision 4 (2026-12-19; not accepted)"
truth_status: "Specified; per-claim labels below"
friction: "High (architecture-class; retires components, adds a blocking rule)"
date: "2026-12-18"
generator: "claude-opus-5-5, session f4f1e0a0"
supersedes: []
relates_to: ["ADR-2 (Holochain)", "ADR-7 (AGPL)", "ADR-10 (local node)", "ADR-12 (consent gate)", "ADR-14 (ObjectGraph)", "ADR-17 (KnowledgeTriple)", "ADR-18 (reuse gate)", "ADR-20 (provenance)"]
evidence: "docs/research/2026-05-09-ad4m-coasys-audit-delta.md (2026-12-18 section; the 2026-11-15 section it builds on is another session's edit, not yet committed)"
review: "Revision 1: Codex, OpenCode, Antigravity. Revision 2: Hermes, OpenCode, Codex. All six: hold, keep the direction. Dispositions (local only): .toilet/2026-12-18_ADR-23-review/ and .toilet/2026-12-18_ADR-23-review-2/. Revision 4 moves the commit check into one git hook (operator, 2026-12-19); not reviewed yet"
```

**Number.** 21 is claimed twice: by the session-control draft on `feat/coordination-room-rebased`, and by Gate 7 of the Holochain 0.7.1 plan (M14). That plan names 22 for the CAL-1.0 licence question. 23 was the first number nobody had claimed.

## Context

Coasys builds AD4M, an agent-centric layer with identities, signed links, shared spaces, schemas, co-signed flows and an MCP server. It covers much of the general-purpose layer this project has been writing by hand. Coasys also plans a UI layer (WE), agent interfaces (Eve) and a value layer (Synergy). Those three have not shipped.

The overlap is not news. The 2026-05-09 audit named it, and the 2026-05-22 check called for a freeze on custom source-chain, memory, graph and neighbourhood code. By 2026-11-15 five overlapping stacks existed anyway: `packages/source_chain`, `packages/activity_log`, `packages/coordination_room`, `scripts/epistemic` with ObjectGraph, and the receipt and return envelopes in `.toilet/`.

**ADR-18 existed and did not stop it.** Checked 2026-12-18 at FLOSS `4ba67c0`:

1. `spec_gate.py` does not watch `packages/`.
2. Nothing runs `--check` automatically: no CI job, no git hook, and the post-write hook only prints advice.
3. AD4M was not in the risk register. `0f007b3` adds it, merged later that day.
4. `scripts/epistemic/` was in a watched folder and still got through, because it was never committed and nothing checks uncommitted files.
5. 67 of 138 registry entries are `tier_exempt`, which skips the reuse question.

### What we actually run

Harnesses do not talk to stock AD4M. They go through our own bridge and waker in `C:/Users/kalis/.floss_agent/ad4m/`, which add session identity, refuse one harness posing as another, wake harnesses on mentions and honour the STOP file. **That code is not in git.** The executor is a local build of `0.13.1-staging.11` (`0b83308`) with a Windows linker patch and an external ONNX library.

### What AD4M does and does not do

Read from source at our pin `0b83308` unless a row says otherwise.

| Finding | Evidence | Status |
|---|---|---|
| The default sync network does not check shared data against the community's schema | `perspective_diff_sync_integrity/src/lib.rs`, `validate()` checks only that dependencies exist. Same at upstream `dev` `edaeb4760` | Verified (source) |
| Any peer can remove almost any shared link, and the removal names no remover. Only a fixed table of built-in predicates is protected. An app cannot mark its own, so our `HandoffNote` links are removable | `monotonic.rs` 150-177; `ingest.rs` checks proofs on additions only | Verified (source) |
| `READ` / `WRITABLE_BY` on fields are stored, not applied | `coasys/ad4m-spec`, `packages/adapter-ad4m/GAPS.md`, written against `dev` `942b05b` | Verified (upstream statement) |
| Writing a single-value field removes every author's value | `perspective_instance.rs`, `SetSingleTarget`, queries with no author filter | Verified (source) |
| No general strict lease. AD4M has an expiring claim for its own background processor, and its comments accept that two peers can both proceed | `auto_processor/claim.rs` header. Audit closeout 2026-11-19, B2: six of six overlapping flow starts made duplicates | Verified (source; B2 run) |
| A valid signature shows who wrote a claim, not that it is true | `proof.valid` covers the signature. Audit item A05 lists signed false claims as still open | Verified (source); not shown by a run |
| **Not a gap: key rotation.** The pinned executor includes an identity key log, `did:scid:coasys:1`: a current key plus a committed next key, and device keys, without witnesses. Its specification is marked draft | `ad4m-identity-core`, used by `rust-executor/src/identity/` | Verified (source); not run by us |
| **Not a gap: a signed append-only log.** Linear chains of signed entries with fork evidence and an SQLite store | `ad4m-hash-chain` | Verified (source); not run by us |
| `ConsensusRule` counts distinct signers. It has no weights, dissent or conflict state | `shacl_parser.rs`, `ConsensusRule { n, fromRole }` | Verified (source) |

## Decision

### D1. Default

For agent identity, messaging, shared spaces, semantic links, schemas and co-signed flows, AD4M is the default under ADR-18's adopt, extend, compose, build ladder, **where the pinned build meets the stated requirement**. Building our own needs a recorded probe showing which requirement it fails.

Features AD4M has not shipped are not a default. For those, the normal ladder applies to whatever exists.

### D2. Replace

Each component keeps running until its replacement passes its exit test. Accepting this ADR deletes nothing.

| Component | Replacement | Exit test before retirement |
|---|---|---|
| `packages/coordination_room/`, messaging | `HandoffNote` in `flossi0ullk-handoffs-v1` | Broadcast, threaded reply and evidence-reference checks work for two harnesses. Every note is also written to a local append-only copy, **and agents read from that copy**: a note is still found after a peer removes it, after its text is overwritten, and when it was removed before the copy ran. Draft ADR-21's request format no longer uses room sequence numbers. The room's entry in `.mcp.json`, its daemon start and stop scripts, its hook text and its skill references are gone, and its log is archived |
| `packages/coordination_room/`, file claims (its main use: about 170 claims against 48 messages since 2026-11-01) | `scripts/coord_claim.py` | Claims will expire (operator decision, 2026-12-18). A room claim never does; `coord_claim.py` lets another agent take a path after two hours without renewal, and a branch or worktree after eight. Conflict, release, renewal, restart and takeover are each tested, and no caller still uses `room_claim` |
| `scripts/epistemic/graph_schema.py`, `event_ledger.py` | Local-only AD4M Perspective with SHACL classes | `belief_policy.py`, `claim_candidate.py`, `extract_pipeline_cli.py` and `run_fastino_eval.py` no longer import them. An existing ledger replays with the same event IDs, order and resulting graph, and `belief_policy.py` still emits equivalent events. Readback shows no dropped fields |
| `identity_*` zomes | Holochain agent keys, plus AD4M's identity key log where rotation is needed | A probe rotates a key in `did:scid:coasys:1` and shows the old key is refused. The operator confirms that KERI witnesses and cross-system proofs are dropped. The zomes are outside the current build but still in the main tree; `feat/reuse-hc07-cleanup-2026-12-16` deletes them |
| Handoffs sent only as `.toilet/open_items/` files | `HandoffNote` linking to the evidence file | Two weeks with none sent only as a file. Open-items records stay |

### D3. Do not start

No project-owned UI framework, social or chat application, or general-purpose link store.

This does not cover rose_forest. Shared links belong in AD4M. Entries that the network must validate, such as knowledge triples and consent decisions, and vector search stay in rose_forest.

### D4. Keep and build

1. **Consent rules (ADR-12)** and the rose_forest integrity rules, as Holochain validation.
2. **Fact checks**: `receipt_verifier.py` and the ADR-17 confidence rules. Only the general range is enforced today, in `ARF/dnas/rose_forest/zomes/integrity/src/lib.rs` (line 229). The stricter rule for model-extracted claims, at least 0 and below 1, exists only in a spike's test script. `digest_worker.py` labels claims as extracted without checking it. **That check has to be built.** RFC-002 (open) may change the range; build whichever rule is accepted.
3. **Leases**: `scripts/coord_claim.py`.
4. **Our consensus rules**: analog votes, conflict before quorum, blast-radius thresholds and edit witnessing.
5. **The AD4M bridge and waker**, with the running copy matching a committed one.
6. **Outbound privacy checks** (`rights_envelope.py`), because AD4M does not enforce field reads.
7. **Cross-harness tooling** (hooks, materializers, skills) and the manual review protocol.

`receipt_verifier.py` exists only in `.toilet/2026-11-14-provenance-and-anti-sycophancy-gating/`, the bridge only in `.floss_agent/`, and several `scripts/` files above are untracked. **Each must be committed to a repository before anything is retired in its favour.**

### D4a. Feature freeze on `source_chain` and `activity_log`

**Operator decision, 2026-12-18, in force now and not dependent on this ADR being accepted.** No new features in `packages/source_chain/` or `packages/activity_log/`. Bug fixes, security fixes and changes needed to migrate off them are allowed, including new files when the fix or migration needs one. Live hooks and the gateway keep using both.

The freeze lasts until both packages are out of use, not until a migration is approved. AD4M's signed log (`ad4m-hash-chain`) is the first candidate to probe for that migration. Until D6 is built, nothing enforces the freeze except reviewers and agents who read it.

### D5. Join point

The target is to package our Holochain DNA as an AD4M **Language**, since a Language brings its own validation and storage. That would give AD4M data network-enforced rules. Status: **Specified, untested.** Upstream's `acorn-ad4m` is a comparable spike, marked not production.

It needs, in order:

1. the Holochain 0.7.1 migration (M14);
2. the CAL-1.0 and AGPL-3.0 licence review, because a Language runs inside AD4M's own process;
3. a spike between two controlled peers in which a valid entry propagates, and an invalid one is refused **by our validation rule** over the same connection. A refusal caused by a lost connection proves nothing.

**Standing rules. A successful spike does not lift them:**

- No governed record (consent decisions, votes, provenance) relies on a Neighbourhood for enforcement until the spike has passed for that record type.
- No Neighbourhood admits peers outside the operator's control until three things exist: a finished licence review covering that use, an admission rule shown to refuse an unauthorised peer, and an operator decision.
- Until then, isolation is checked, not assumed. All six flags in `flossi0ullk-ad4m-local-ops` section 2 are set, and a socket check shows no outside connections. `--hc-use-bootstrap false` alone still contacts `bootstrap.ad4m.dev` at our pin. The socket check shows isolation at that moment; it is not admission control.

### D6. The gate

Extend ADR-18's gate. No new tool. **Only step 1 is done.**

1. **Go green first.** Done 2026-12-18: `e8f7de2` merges the hardened review rule and `0f007b3`. The zome deletions on the cleanup branch are a separate decision. 21 registry entries from other sessions are still uncommitted in the main tree; their owners need to commit or drop them.
2. **Watch the right places.** Port `fe871d2`, which adds `packages`, `ARF/dnas`, workflows and manifests. It conflicts in `spec-gate.spec.md`. Do not port `ff58215` with it: that commit makes any edit to a grandfathered file fail until the file is reviewed, and fails all 114 of them from 2027-03-16. That is worth deciding on its own.
3. **Ask every time.** Every new registry entry carries `ad4m_overlap`: a list from `identity`, `messaging`, `shared-space`, `semantic-graph`, `schema`, `flow`, `signed-log`, or `"none"` with a reason. A missing field fails. This needs a new check over all entries, beside `tier_decision_problems`, because the reuse check returns early for `tier_exempt` entries. An exempt entry that lists an overlap fails: it needs a tier. `--add` takes the field.
4. **Require the answer.** With any overlap listed, every verdict except `adopt` needs an AD4M probe as an object with `command`, `result` and `date`. Today the gate accepts any text that starts with `probed:`, so this needs a stricter format for new entries. `build` also needs `exception_adr`, naming an accepted ADR whose text names that overlap.
5. **Freeze paths against a fixed baseline.** The baseline is the file list on the day this is built, including the three uncommitted `scripts/epistemic/` files, so committing those for the first time is not mistaken for new work. After that, new files fail in `packages/coordination_room/`, `scripts/epistemic/`, and under any `identity_*`, `hrea_*` or `infinity_bridge` zome. In `packages/source_chain/` and `packages/activity_log/`, a new file needs `freeze_exception` set to `bugfix`, `security`, `migration` or `test`, with a reason a reviewer can check.
6. **Refuse the file, then refuse the commit.**
   - **On write:** `hook_pre_write.py` refuses new files in frozen paths and names the replacement. It is already in the configuration of all six harnesses: Claude Code, Codex, Antigravity, Hermes, Grok and OpenCode.
   - **On commit: one git hook, not one per harness.** Git's `pre-commit` and `pre-merge-commit` hooks run `spec_gate.py --check`. Git runs them for every harness and for the operator, and all FLOSS worktrees share one hooks folder. The gate takes under a second. Claude Code's own commit checks stay, because they check other things.
   - **In CI:** `d7febf9`. It covers `main` only, and the operator must make it a required check in the repository settings.

   The git hook has to meet four conditions:
   1. **It judges what is being committed, not the working folder.** The gate reads the working folder today. Run as it is, one session's unfinished edits would block everyone else's commits, and a problem in the staged version could go unseen.
   2. It runs the gate from the branch being committed. A branch that has no gate passes with a notice.
   3. If the gate cannot run, the commit is refused and the reason is shown.
   4. Git does not copy hooks with a repository. The hook is kept in FLOSS, installed by a script once the operator agrees, and session start warns if it is missing or out of date.

7. **See uncommitted work.** Session start lists untracked code files in watched folders.
8. **Expire emergencies.** An emergency entry carries `emergency_since`. Fourteen days after that date it fails. Moving the date needs the operator.

## Not decided here

- **Where `source_chain` and `activity_log` go.** They are frozen (D4a). Their migration needs its own ADR after M14, starting from a probe of `ad4m-hash-chain`. Proposed owner: the operator, reviewed by 2027-03-31.
- **ObjectGraph (ADR-14)** and the unassessed packages, with no owner yet: `memory`, `orchestrator`, `metacoordinator_mcp`, `reasoning_ensemble`, `computer_use_gateway`, `preservation_spine`, `workers/`.
- **`ontology_integrity`.** Port it or move it to SHACL: Gate 2b of the M14 plan.
- **Synergy and hREA.** Synergy is unbuilt, and its Synergy Fuel is released at the discretion of the Coasys DAO. Compare both against this project's values first.

## Consequences

- **Gains:** less code to maintain, a path to a shared network, and effort moved to consent and verification, which AD4M lacks.
- **Costs:** dependence on a small team and a pre-beta project. The last stable release is v0.12.0 (2026-03-22), and AD4M changed its query engine, API and executor within a year. There is no official Windows build, so each upgrade means rebuilding with our own patch.
- **Mitigations:** pin an exact build, keep AD4M out of process, keep the local note copy, and test restore before each upgrade.
- **Contribute back:** the gaps above are candidates for upstream issues. Posting them needs the operator's go-ahead.

## Acceptance tests for the gate

Each must be seen live, not read from configuration.

1. A new file in `packages/` with no registry entry fails `--check`.
2. A new entry without `ad4m_overlap` fails, and so does one with `"none"` and no reason, and a `tier_exempt` entry that lists an overlap.
3. `messaging` with a prose-only probe fails. With a command, result and date, it passes.
4. `extend` and `compose` with an overlap and no probe fail. `build` fails without an `exception_adr` whose text names the overlap.
5. A new file under `packages/coordination_room/`, and one under `packages/source_chain/` with no `freeze_exception`, are refused in **all six** harnesses.
6. A commit that fails the gate is stopped in **all six** harnesses, from a linked worktree, and when it is a merge without conflicts.
7. An emergency entry whose `emergency_since` is 15 days old fails, even if its `search_date` was changed yesterday.
8. An entry created by `--add` passes unchanged.
9. Session start names a new untracked script in a watched folder.
10. Once CI is a required check, a pull request to `main` that fails the gate cannot merge.
11. A staged file that fails is refused even when the working copy has been fixed.
12. Adjacent negatives, which must all pass: a clean commit while another session has a failing, unstaged edit in the same folder; the first commit of the baseline `scripts/epistemic/` files; an edit to an existing file in a frozen folder; a new security-fix file in `activity_log` with its exception; a new unrelated script with `"none"` and a reason.

### Known limits

- The gate checks that the question was answered, not that the answer is honest. Only review catches a wrong `"none"`.
- A large new feature added inside an existing file passes, including in the frozen packages. The review prompt in `reuse-gate.spec.md` asks about it.
- `freeze_exception` is self-declared. A feature can be labelled a bug fix, and only review catches that.
- Shell writes can miss the pre-write hook. `git commit --no-verify` skips the commit hook, and rebases and clean cherry-picks never run it. CI is the backstop, for `main` only.
- `.toilet/`, `.floss_agent/` and `.opencode/` stay ungated because they are intake and local runtime. The gate applies when something moves from them into a repository.

It would therefore have caught three of the five stacks at commit time, not all five.

## Reconsider if

- AD4M has no stable release or beta by 2027-06-30, or upstream activity stops for 60 days.
- An upgrade loses or corrupts data that the local copy cannot restore.
- The Language spike (D5) shows our validation cannot run inside AD4M.
- The licence review finds the composition is not allowed.
- The gate fires on fewer than five entries in six months, or never changes a verdict (ADR-18's own falsifier).

## Before acceptance

1. Two independent reviews of the final text, each on a different harness, neither Claude Code nor shown any other review (Lane A). The reviews so far do not count: revision 1's covered a different text, and revision 2's reviewers had read the earlier ones.
2. Both must approve. The record names this file, its hash and both harnesses, as `reuse-gate.spec.md` requires.
3. This entry becomes tier 2 with a reuse block, and the record is added to the registry.
4. The operator decides.
