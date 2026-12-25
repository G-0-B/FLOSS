# ADR Index — FLOSSI0ULLK / ARF Ecosystem

**Version:** 2.4.0
**Updated:** 2026-12-24
**Truth Status:** Specified
**What this is:** the live overview of every ADR. Each ADR file holds the decision itself.
**Older overview:** `FLOSSI0ULLK-ADR-Suite-v2.0.md` is a snapshot of ADR-0 to ADR-11, compiled by Perplexity AI on 2026-04-26 and checked and approved by the operator. It is frozen. For anything later, use this index and the ADR files.

---

## Numbering Convention

ADRs use sequential integers. Sub-ADRs (e.g., ADR-0.1) extend a parent without replacing it. Supersession is explicit via `supersedes` field.

Permanent numbers assigned in v2.0:
- `ADR-MCP-ORCHESTRATOR` → **ADR-10**, file `ADR-10-local-agent-node.md`. The rename has happened; the old
  filename no longer exists. Prose that cites the historical identifier alongside the number is accurate and
  intentional, but any *link* to `ADR-MCP-ORCHESTRATOR.md` is dead and should be repointed.
- `ADR-N` (IPFS) → **ADR-11**, file `ADR-11-ipfs-large-file-integration.md`. Same: renamed, old filename gone.

**Namespace separation — FLOSSI U curriculum ADRs:** the FLOSSI U Founding Kit defines a *separate* curriculum-ADR series using the zero-padded `001`–`019` namespace (containing-scope / curriculum layer). These do **not** share numbering with the repo's integer `ADR-0 … ADR-N` engineering ADRs indexed below; the two series are intentionally distinct and must not be cross-numbered.

---

## At a Glance

What each ADR decides, in one line. Status is in the next table.

**Foundations**

- **ADR-0:** The conversation between humans and AI systems is itself the coordination protocol.
- **ADR-0.1:** Records the test that showed a new AI system could pick up the project in under an hour.
- **ADR-1:** Information, energy and trust are treated as flows that go bad when hoarded. A design principle.
- **ADR-3:** Keep the master prompt as a small mandatory kernel, with everything else optional.
- **ADR-4:** Written specs are the source of truth. Code implements them.
- **ADR-5:** The project spreads like a meme. Say so openly, and do not build self-modification until the base is proven.
- **ADR-7:** Everything is AGPL-3.0-or-later. Exceptions need a steward vote.

**Substrate and data**

- **ADR-2:** Holochain is the runtime. The file still names the old pins (hdi 0.5.1, hdk 0.4.1); `ARF/Cargo.toml` has hdi 0.7.1 and hdk 0.6.1.
- **ADR-8:** Radicle is the intended home for code later. GitHub is the home now.
- **ADR-11:** Large files go through IPFS with verified hashes. Scripts and an adapter exist in `ARF/`.
- **ADR-15:** The network must refuse entries whose named author is not the real author.
- **ADR-17:** One contract for knowledge triples: confidence from 0 to 1, and below 1 for claims a model extracted (changed by RFC-002, 2026-12-20).
- **ADR-23:** Test AD4M first for the general semantic layer. Our own room and activity log stay the record.

**Agents, consent and review**

- **ADR-6:** Connect to three other agent systems through five small, reversible joins.
- **ADR-9:** Agents write down a continuity note that the next session can pick up. A schema exists; no code uses it.
- **ADR-10:** Expose the consensus gate over MCP. **Switched off in every harness since 2026-11-28, because it is broken.**
- **ADR-12:** Governed patterns spread only with recorded consent. This blocks formal ratification of ADR-19.
- **ADR-16:** Use Omnigent to run agents, and keep validation in our own code. No code here uses it.
- **ADR-18:** Search for existing work before building. A note is printed after some writes; nothing enforces the check.
- **ADR-19:** One shared inference route and shared MCP servers instead of copies per session. The two servers it covers are the ones switched off on 2026-11-28.
- **ADR-20:** Fixes the provenance checker so that claims can be submitted again.

**Edges and tools**

- **ADR-13:** The Yumeichan watch is a thin sensor and client, with no AI on the device. No hardware yet.
- **ADR-14:** Retrieve documents by section instead of whole. One pilot corpus only.

---

## Active ADRs

| ADR | Title | Decision Status | Truth Status | Friction | Date | File |
|-----|-------|-----------------|--------------|----------|------|------|
| **ADR-0** | Recognition Protocol | Validated | Verified | — | 2025-11-01 | `ADR-0-recognition-protocol.md` |
| **ADR-0.1** | Cross-AI Transmission Validation | Validated | Verified | — | 2025-11-02 | `ADR-0.1-cross-ai-validation.md` |
| **ADR-1** | Carrier Equivalence Principle | Accepted (through the suite, operator-approved; the ADR file still says Proposed) | Specified | Low | 2026-01-05 | `ADR-1-carrier-equivalence.md` |
| **ADR-2** | Holochain as Runtime Substrate | Accepted (through the suite, operator-approved; the ADR file still says Proposed) | Specified (evidence patch pending) | High | 2026-03-05 | `ADR-2-holochain-substrate.md` |
| **ADR-3** | Metaprompt Kernelization | Accepted | None given (removed from the ADR 2026-11-24) | Low | 2026-01-12, amended 2026-05-21 | `ADR-3-metaprompt-kernelization.md` |
| **ADR-4** | Specification-Driven Development | Accepted | Specified (CI pending) | Low | 2025-12-15 | `ADR-4-spec-driven-development.md` |
| **ADR-5** | Cognitive Virology as Architectural Pattern | Accepted | Specified (consent gate now backed by ADR-12) | High | 2026-03-21 | `ADR-5-cognitive-virology-pattern.md` |
| **ADR-6** | Four-System Meta-Orchestration Integration | Accepted | Specified (Seam 1 partial) | Medium | 2026-04-04 | `ADR-6-four-system-integration.md` |
| **ADR-7** | Embracing AGPL-3.0 Copyleft Cascade | Accepted | Verified | Low | 2026-04-15 | `ADR-7-agpl-cascade.md` |
| **ADR-8** | Radicle as Dev-Plane Code Substrate | Accepted as target; GitHub is canonical now (operator 2026-12-16) | Specified (bridge unproven) | Medium | 2026-04-16 | `ADR-8-radicle-dev-substrate.md` |
| **ADR-9** | Self-Perceptual Evolution (n+1) | Proposed | Specified | Medium | 2026-04-17 | `ADR-9-self-perceptual-evolution.md` |
| **ADR-10** | Local Agent Node (Passive-Router MCP Consensus Gateway) | Accepted | Verified when built (32/32 tests); switched off as broken since 2026-11-28 | Medium | 2026-04-14 | `ADR-10-local-agent-node.md` |
| **ADR-11** | IPFS Large File Integration for VVS-Compliant Git | Accepted | Specified | Medium | 2025-11-11 | `ADR-11-ipfs-large-file-integration.md` |
| **ADR-12** | Consent Gate Protocol | Draft (implementation-backed) | Specified (substrate verified locally; action-time gating + DID hardening + cross-frame validation pending) | High (OVERRIDE FORBIDDEN; APPROVE ≥ 0.85) | 2026-05-19 | `ADR-12-consent-gate-protocol.md` |
| **ADR-13** | Yumeichan Watch Architecture (Affective Edge Node) | Accepted | Specified | High | 2026-06-13 | `ADR-13-yumeichan-watch-architecture.md` |
| **ADR-14** | ObjectGraph Projection over Corpus | Accepted (pilot; expansion later) | Verified on landing, for the pilot corpus only | Low | 2026-06-13 | `ADR-14-objectgraph-projection.md` |
| **ADR-15** | Enforce Author–Provenance Binding in Integrity Zome | Accepted | Verified in unit tests (R2 to R4); Specified (two-agent enforcement, R5) | High (security / core invariant) | 2026-06-13 | `ADR-15-provenance-validation-enforcement.md` |
| **ADR-16** | Omnigent as Execution/Governance Surface; Gateway + Holochain as Validation Substrate | Proposed | Specified (upstream capability + fork state Verified; integration seam Specified; validation fit Blocked) | High (execution/governance seam) | 2026-06-17 | `ADR-16-omnigent-execution-surface.md` |
| **ADR-17** | KnowledgeTriple Contract Reconciliation (signed-gradient confidence; enum-now/URI-later predicates) | Proposed | Specified (divergence Verified; D1 settled by RFC-002, D2 pending gate acceptance) | High (Phase 1 primary-deliverable contract) | 2026-07-04 | `ADR-17-knowledge-triple-contract-reconciliation.md` |
| **ADR-18** | Prior-Art & Reuse Gate (before_build_check enforced via spec_gate + reuse-review voters) | Accepted (operator 2026-07-16; review rule amended 2026-12-18; measure amended 2026-12-24 by RFC-004) | Specified (--check enforcement Verified on landing) | Low (T1) / Medium (T2 review) | 2026-07-16 | `ADR-18-prior-art-reuse-gate.md` |
| **ADR-19** | OmniRoute Inference Plane + MCP Daemon Migration | Accepted (operator-consented 2026-07-17; consensus ratification deferred until ADR-12 defines consent records) | Verified when built (Stages 0 to 3.5; equivalence run closed 2026-07-26) | Medium (System blast radius; transport-plane change) | 2026-07-17 | `ADR-19-omniroute-inference-plane.md` |
| **ADR-20** | Provenance Validator Reconciliation (evidence-vocabulary drift, p-ancestor over-validation, unbuilt supersession view) | Accepted (operator 2026-08-24; D-A1 + D-B3 landed, D-B1 unbuilt; identity rotation added 2026-10-14) | Verified (defects reproduced then fixed; 267 tests; hook lands claims end-to-end) / Specified (D-B1 unimplemented) | **Substrate** (reclassified 2026-08-25 by external meta-audit; override forbidden) | 2026-08-23 | `ADR-20-provenance-validator-reconciliation.md` |
| **ADR-23** | AD4M First for the General Semantic Layer (test it first; the local room and log stay the record) | Proposed, revision 8, one page (eighteen reviews of earlier revisions: all hold, none against the direction; waiting for the operator) | Specified (AD4M findings run on one machine or read from source, marked per row) | High | 2026-12-18 | `ADR-23-ad4m-first-semantic-layer.md` |

---

## Numbers Already Claimed

Do not reuse these. No ADR file exists for either yet.

| Number | Claimed by |
|---|---|
| 21 | Twice: a draft on session control (`feat/coordination-room-rebased`, `docs/research/2026-10-14-session-control/`), and Gate 7 of the Holochain 0.7.1 plan (M14). One needs a new number |
| 22 | The CAL-1.0 licence question, named in the same Holochain plan |

## Operator Decisions in Force

| Date | Decision | Until |
|---|---|---|
| 2026-12-18 | No new features in `packages/source_chain/` or `packages/activity_log/`. Bug fixes, security fixes and migration work are allowed. Does not depend on ADR-23 being accepted; details in ADR-23 D5. Nothing enforces it yet | Both packages are out of use |
| 2026-12-20 | Changes that bind others start as an RFC: `docs/RFCs/README.md` says which, and how they are discussed. Nothing enforces it yet | It is reduced or replaced under its own stop rule |
| 2026-12-18 | File claims may expire. When `scripts/coord_claim.py` replaces the coordination room's claims, another agent may take over a claim that was not renewed in time. The room stays in use until its own replacement is proposed and tested (ADR-23 D2) | Changed by the operator |

## Numbering History

Previous documents used inconsistent numbering. This index resolves conflicts:

| Old Reference | New Canonical ID | Reason |
|---------------|-----------------|--------|
| `ADR-003` | ADR-3 | Renumbered for consistency |
| `ADR-N` (SDD) | ADR-4 | Assigned permanent number |
| `ADR-N` (IPFS) | **ADR-11** | Promoted to permanent in v2.0 suite |
| `ADR-MCP-ORCHESTRATOR` | **ADR-10** | Promoted to permanent in v2.0 suite |
| `docs/ADRs/ADR-2-Holochain-Integration-Stack.md` | *(none — archived)* | **Shadow-directory collision, resolved 2026-08-12.** Self-declared SUPERSEDED by `ADR-2-holochain-substrate.md`; retained only as a record of a methodology violation. Archived to `archive/adr-versions/ADR-2-Holochain-Integration-Stack_shadow-collision_2025-11-17.md`. |
| `docs/ADRs/ADR-3-Documentation-Consolidation.md` | *(none — archived)* | **Shadow-directory collision, resolved 2026-08-12.** Number already held by `ADR-3-metaprompt-kernelization.md`. Its subject (doc consolidation, 2025-12-11) has been superseded by the 2026-05 doc-cull triage and the 2026-08 consolidation passes. Archived to `archive/adr-versions/ADR-3-Documentation-Consolidation_shadow-collision_2025-12-11.md`. |

**`docs/ADRs/` and `docs/specifications/` no longer exist.** They were unindexed, ungated shadows of `docs/adr/` and `docs/specs/`. The Codex repository atlas classified both shadow ADRs as `canon-governance` at read-priority **L1**, meaning any agent trusting that map would have loaded them as governance material without any signal that both numbers were already taken. `docs/specifications/keri-identity-bridge.yaml` (marked RETROACTIVE, no `docs/specs/` counterpart) was archived alongside them to `archive/spec-versions/`.

**Rule going forward:** ADRs live in `docs/adr/` and specs in `docs/specs/` — the two surfaces `spec_gate.py` actually walks. A document outside a gated surface is invisible to `--check` and will drift silently, which is exactly how these two survived a numbering reconciliation.

Corrected 2026-12-18: ADR-9 was listed as Accepted from 2026-05-25, citing the suite. The suite and the ADR file both say Proposed.

---

## Rules

Per Project Spine v0.5 §6 plus ADR-Suite v2.0:
- ADRs document decisions + rationale + supersession chain.
- `Decision Status` captures the ADR lifecycle (`Proposed`, `Accepted`, `Validated`, `Rejected`, `Superseded`, `Draft (implementation-backed)`).
- `Truth Status` captures evidence level (`Verified`, `Specified`, `Aspirational`, `Unverified`) on every load-bearing claim — no claim presented as `Verified` without traceable repo artifacts.
- `Friction Tier` captures change cost (`Low`, `Medium`, `High`). Substrate-touching ADRs (e.g. ADR-12) carry override-forbidden semantics and elevated APPROVE thresholds.
- New ADRs reference this index and update it: the table row and the one-line summary.
- The status here follows the ADR file. Where they differ, the row says why.
