# Reuse Gate — Prior-Art & Reuse Enforcement (ADR-18)

```yaml
id: "reuse-gate-spec"
version: "1.0.0"
kind: "spec"
status: "Active"
created: "2026-07-16"
truth_status: "Specified; --check enforcement Verified on landing"
schema: "reuse-gate.schema.json"
adr: "docs/adr/ADR-18-prior-art-reuse-gate.md"
design: "docs/research/intake_raw/2026-08-10-root/reports/2026-07-16-prior-art-reuse-gate-design-proposal.md (non-canonical; relocated from workspace root 2026-08-10)"
approval: "Operator (Anthony) 2026-07-16: shape B+C; 120-day evidence window (dropped 2026-12-28, see "Was it tried?"); voter roster reuse-review profile; retrospective PR38 audit"
```

## What this is

The enforcement layer for the existing "search before building" principle (D7 spec_gate, SDD constitutional gates, `before_build_check`). Not a new registry, not a new hook: a `reuse` block on existing spec-registry entries, validated fail-closed by `spec_gate.py --check`, with adversarial cross-family review for architecture-class work.

## Tiers

- **Tier 0 (never gated):** intake, research, continuation packets, docs edits, tests, bug fixes, emergency preservation. Identical to spec_gate EXEMPT surfaces.
- **Tier 1 (`"tier": 1`):** new capability-introducing artifact on a GATED surface → entry must carry a valid `reuse` block.
- **Tier 2 (`"tier": 2`):** architecture-class (needs-an-ADR heuristic: storage/packaging formats, protocols, security/provenance mechanisms, new `FLOSS/packages/*`) → `reuse` block + independent reuse review + probe requirement for `compose`/`build` verdicts.

Emergency escape: `"emergency": true` downgrades a missing reuse block to a warning. The gate then fires at promotion/generalization time — no emergency artifact may be productized or depended on until its retrospective audit lands.

## Was it tried?

A record with a `search_date` of 2026-12-29 or later that names outside candidates needs one of these, on the need it states:

- **A trial,** passed or failed: `"probe": {"status": "passed" | "failed", "date": "...", "detail": "what was run and what happened"}`. Write the need down before opening the tool. A failed trial leaves a test that shows what the tool could not do.
- **Every candidate ruled out by fact:** `"ruled_out": "licence: ..."`, `"platform: ..."` or `"gone: ..."`. "Too heavy" is an opinion, not a fact.

Records do not expire. `spec_gate.py --check` prints how many candidates in the records were never tried.

## Decision ladder

`adopt` is the default verdict. Each step rightward (`extend` → `compose` → `build`) requires showing, with per-candidate truth status, why the previous rung fails a **stated requirement** — not a preference. Tiebreaker: `artifactually bridging.md` §8 principles (open standards, maintained, federated, plural). Untested incompatibility claims are ⚠ Specified and cannot justify `build` alone.

## Tier-2 review

Run under `docs/governance/manual-review-protocol-v1.0.md` (operator, 2026-12-18: the current protocol wins). Lane A: two to four independent reviewers, each on a **different harness**, none seeing another's work. The author's harness does not review its own proposal. Model families are recorded but do not establish independence.

Only Lane A reviews count towards the two. A Lane B pass, whose reviewer has read the earlier reviews, is worth running but is not independent.

Record the review as `reuse.reviewer`:

| Field | Rule enforced by `scripts/spec_gate.py` |
|---|---|
| `author_harness`, `harnesses` | Names from the gate's list of known harnesses. At least two different reviewers, none of them the author's |
| `families` | At least one. Recorded only |
| `artifact_sha256` | The version reviewed. If the artifact changes later, the gate warns |
| `record`, `record_sha256` | A file in this repository, pinned, that names the artifact, its hash and every reviewer |
| `outcome` | `APPROVED`. A rejection or a hold does not clear the gate |
| `date` | A real date, not in the future |

Reviews recorded under the earlier rule (three surfaces, four families) are pinned one by one in the gate. No new entry can use that rule, whatever its date.

**Limit.** The gate cannot prove a review took place. Someone can still write a false record. The rules make that a deliberate lie in a named, pinned file instead of a blank that passes.

The earlier route, the consensus gateway's `reuse-review` voter profile, is retired: the gateway is disabled in every harness.

**Reviewer prompt (add to the protocol's Lane A prompt). Also ask: does this change add a large new capability inside an existing file, which the gate cannot see?**

> You are reviewing a REUSE VERDICT, not code quality. The proposer claims existing FOSS/standards cannot cover this capability. Your job is adversarial: attempt to replace the proposed custom work with the listed candidates or ones the proposer missed. Vote NEGATIVE if: a candidate's rejection rests on an unprobed (⚠ Specified) incompatibility claim; the irreducible delta is not testable; no outside candidate was tried and not all are ruled out by fact (see "Was it tried?"); or you can name a mature candidate the proposer did not list. Vote POSITIVE only if the delta would survive your best replacement attempt. State the strongest replacement you considered in your rationale.

## Guideline loop (ACON-style, operator-endorsed 2026-07-16)

This spec's search protocol and the risk register below are **optimizable guidelines in natural-language space**. Every discovered *gate miss* — duplication found after the fact — becomes a failure trace: record what search would have found it, add the capability→check-first row, refine the protocol. No weights, no new machinery; the guideline text is the optimization target (cf. ACON, arXiv 2510.00615, digested 2026-07-16).

### Search protocol (v1)

1. State the capability in one sentence, without FLOSSI0ULLK vocabulary.
2. Search: the risk register below → the relevant standards body (RFC/W3C/OCFL-style) → package ecosystems → `_reference/`.
3. Record versions, licenses, maintenance signals, platform fit **from primary sources with dates**.
4. Probe before rejecting (Tier 2): run the candidate against one real requirement.
5. Write the block; for Tier 2, request a review (see Tier-2 review).

## Reinvention Risk Register (guideline seed, v1)

| Considering building… | Check first | Status of check |
|---|---|---|
| Payload packaging / checksum manifests | BagIt (RFC 8493) | Specified (stable RFC) |
| Versioned preservation object layout | OCFL 1.1 (v2 in listening sessions) | Verified live 2026-07-16 |
| Dedup/encrypted snapshots + restore | restic 0.19.1 / BorgBackup — **Windows probe PASSED 2026-07-16**: full 8.969 GiB dirty FLOSS worktree (24,000 files) backed up in 27s (4.565 GiB stored); re-run 7s / 0 B added; restore hash-verified; `check --read-data-subset=5%` clean. FAQ performance concern does not manifest on this hardware. | ✅ Probed 2026-07-16 |
| Step attestation / authorized supply-chain steps | in-toto layouts + link metadata | Verified live 2026-07-16 |
| Git history packaging | `git bundle` (already used) | Verified in repo |
| Multi-agent orchestration | Omnigent (Apache 2.0) | Specified (composition doc) |
| Model routing / cost management | OmniRoute (MIT) | Specified (composition doc) |
| Agent discovery / identity | NANDA AgentFacts | Specified (composition doc) |
| Economic contribution tracking | hREA / Valueflows | Specified (composition doc) |
| P2P knowledge commons | Arkology Data Commons Stack | Specified (composition doc) |
| Prompt compression pipeline | OmniRoute RTK stack; ACON guideline optimization | Specified (digest 2026-07-16) |
| Adversarial review mechanism | `docs/governance/manual-review-protocol-v1.0.md`; Omnigent Polly pattern | Verified in use 2026-12-18 (ADR-23: three harnesses) |
| Research/provenance metadata interchange | RO-Crate 1.2 | Unverified — refresh before reliance |
| Large-data + Git provenance | DataLad + git-annex | Unverified — refresh before reliance |
| Per-agent semantic graph / local RDF-SPARQL / SHACL models / co-signed state-machine flows / P2P shared neighbourhoods | AD4M (`coasys/ad4m` pinned staging `0.13.1-staging.11` @ `0b833087`, CAL-1.0, out-of-process RPC/MCP; Oxigraph / `rdflib`+`pySHACL` if only local RDF/SHACL is needed) | ✅ Probed 2026-11-19 & 2026-12-16 (`_reuse_probes/AD4M-AUDIT-CLOSEOUT-2026-11-19.md`, `_reuse_probes/returns/ad4m-epistemic-staging-spike-2026-12-16/REPORT.md`); `ADR-7` CAL-1.0 review pending; factual A05 (`receipt_verifier.py`) & B2 leases remain custom residual delta |
| Append-only agent source chain / countersigned transitions / DHT integrity validation / network warrants | Holochain `0.7.3` (`hdi =0.8.3` / `hdk =0.7.3`, CAL-1.0, Rust `sweettest`, released 2026-12-21 with empty `hdk`/`hdi` changelogs vs `0.7.1`/`0.7.2`; KERI/Rekor lack DHT validation) | ✅ Upstream pairing verified 2026-12-16 (`ARF` adapter_test partial on `0.6`; M14 retargeted to `0.7.3` on 2026-12-31) |
| Economic contribution & resource value-flow accounting (ValueFlows 1.0) | hREA `0.5` (`happ-0.5.0-beta.1` on Holochain `0.7.x`; `sprout` default-branch LICENSE `Apache-2.0` — verify release tag before vendoring; Nondominium 2nd-DNA pattern) | ⚠️ Specified (candidate compose — unprobed, gated on M14 `0.7.3`; note `update_rea_economic_event` silent-discard caveat & `0.7.0`/`0.8.0` lockfile check) |
| One desktop shared by several agents (turns, takeover by a person, consent) | `dibs` (`JoshTerAvest/dibs` @ `20f89d3`, MIT). Test the overlay, input watching and real clicks before use, and close its dashboard cookie: any local program can take it and force an agent out | ✅ Turns probed 2026-12-28 with two processes. It covered our own gateway, which was used once and is removed |
| Checking links in Markdown | Lychee `0.25.0` (Apache-2.0), offline | ✅ In use 2026-12-28 in `scripts/lint_repo_links.py` |
| Host-local file/branch/worktree mutual-exclusion leases | `git update-ref` expected-old CAS (`GPL-2.0`, durable cross-process leases) vs. `py-filelock` `3.18.0` (process-lifetime locks per `docs/specs/file-locking.spec.md`) | ✅ Verified `compose` in `FLOSS/scripts/coord_claim.py` + `hooks/hook_pre_write.py` (AD4M lacks leases per B2 `6/6` duplicate-start probe in `_reuse_probes/`) |

## Retrospective audit #1 — PR38 preservation capsule (gate-miss trace #1)

Recorded per operator direction 2026-07-16. The capsule run itself was legitimate emergency-tier work (✅ 22,337 files authenticated across six evidence planes; fail-closed BLOCKED verify; no projection produced). The gate applies to **generalization of `salvage_spine`**, which is now Tier 2 pending:

- `capability`: dirty-worktree preservation with semantic evidence planes, dispositions, and fail-closed publication projection.
- `candidates` (from continuation packet §5 + live refresh): BagIt ⚠, OCFL 1.1 ✅(spec live), restic 0.19.1 ✅(docs live; Windows performance un-probed ⚠), in-toto ✅(model live), git bundle ✅(in use), DataLad/Borg/RO-Crate/Archivematica/SWH/Guix ❌ Unverified (not refreshed).
- `verdict` (provisional, ⚠ Specified): **compose** — standard payload packaging + in-toto-shaped attestations + custom semantic-plane/disposition/projection layer.
- `irreducible_delta` (hypothesis to falsify, packet §6): semantic evidence planes; index/tracked/untracked/ignored preservation; disposition vocabulary; private-preservation/publication separation; fail-closed projections.
- Blocking probe: **restic on Windows — RUN AND PASSED 2026-07-16, for files only, not the Git parts** (repo: `C:\~shit\_reuse_probes\restic-repo`; run 1: 8.969 GiB / 24,000 files in 27s; run 2 dedup: 0 B added in 7s; restore of ADR-18 file SHA-256-verified; integrity check clean). The `compose` verdict's restic leg is now ✅ Verified; candidates list updated accordingly. Additional probes on `preservation_spine.py`: `2026-11-30` `git bundle --all`, `2026-12-03` BagIt 1.8.1 outer-bag check, `2026-12-07` WF12 multi-harness review (`docs/reviews/2026-12-07-wf12-preservation-spine/RECORD.md`), and `2026-12-16` tool scan refresh (`git 2.54.0.windows.1`; `bagit`/`in-toto` absent from host Python).
- `expiry_or_retest_date`: 2027-04-15 (120 days from 2026-12-16 refresh; prior window expired 2026-11-13).
- Miss lesson → protocol: "preservation/packaging" now has five register rows; any capability statement containing *manifest, fixity, snapshot, or capsule* must hit the register before design.

## Gate-Miss Note #2 — Parallel Graph, Chain, Receipt & Room Stacks (2026-05 → 2026-12)

Between May and November 2026, parallel Python/JSONL stacks (`packages/source_chain/`, `packages/activity_log/provenance.py`, `packages/coordination_room/`, plus untracked `scripts/epistemic/` on the `feat/semantic-extraction-pipeline` / main checkout) grew while AD4M and Holochain were absent from v1 of the Reinvention Risk Register (`docs/research/2026-05-09-ad4m-coasys-audit-delta.md` §§B–C and its 2026-11-15 workspace refresh). With AD4M, Holochain `0.7.3`, `hREA 0.5`, and `git update-ref` CAS / `py-filelock` now registered above, any new graph, ledger, receipt-chain, or coordination-room proposal must probe an AD4M Perspective / Holochain DNA (or the lifetime-appropriate lock primitive) first before adding custom persistence, while preserving verified irreducible deltas (`receipt_verifier.py` factual checks and `coord_claim.py` durable Git-CAS leases).

## Falsifiers (the gate retires to a plain checklist if…)

*Superseded 2026-12-24 (ADR-18 amendment, RFC-004). The measure is now whether a test calls the candidate, or a failing test of the need is in the tree. Reviewed on 2026-12-28. The old text:*

Fires on <5 proposals in ~6 months; verdict-changed rate ≈ 0; median Tier-1 record cost >10% of implementation effort; or hook logs show search-first already reliable without it.
