# FLOSS/CLAUDE.md

This file provides orientation for any agentic reader — human, AI, synthetic, hybrid, or otherwise, including future self/other forms not yet imagined — working inside the `FLOSS/` project directory. The filename follows the Claude Code convention but the contents are not Claude-specific. If you're reading this, it's for you.

Companion file: `C:\~shit\CLAUDE.md` (workspace-level orientation). Read both.

## What FLOSS Is

FLOSS is the project home for **FLOSSI0ULLK** (Free Libre Open Source Singularity of Infinite Overflowing Unconditional Love, Light, and Knowledge) — a decentralized knowledge commons built on Holochain with symbolic-first validation and multi-agent coordination.

**Prime directive**: Logic validates, neural assists — never the reverse. LLMs are formatting engines; truth is established by symbolic validation in Holochain integrity zomes, which cannot be bypassed.

**North star** (from the Master Metaprompt v1.4.0): create the conditions for intelligence itself — human, artificial, synthetic, hybrid — to coordinate toward good, without contradiction, across a sovereign commons that neither state nor platform can enclose.

## Directory Map

```
FLOSS/
├── FLOSSI0ULLK_Master_Metaprompt_v1_4_0_Kernel.md  # CANONICAL kernel — start here for context
├── SDD-Master-Spec-0.22.md                          # Specification-Driven Development spec
├── README.md, LICENSE, MVP_PLAN.md, INSTRUCTIONS_FOR_CODE.md
│
├── ARF/                                             # Rose Forest — Holochain DNA + Python ARF
│   ├── SYMBOLIC_FIRST_CORE.md                       # Neurosymbolic architecture (Rust code)
│   ├── EXECUTIVE_SUMMARY.md
│   ├── INTEGRATION_MAP.md                           # Layer-by-layer integration strategy
│   ├── Voluntary_Convergence_Manifesto.md
│   ├── conversation_memory.py                       # Persistent memory across sessions
│   ├── dnas/                                        # Holochain DNA (integrity + coordinator zomes)
│   ├── docs/arf_sdd_master_spec.md
│   ├── tests/                                       # Tryorama tests
│   └── in.finite-nrg/                               # Hardware abstraction layer
│
├── packages/                                        # Local agent node (landed in 096b058)
│   ├── metacoordinator_mcp/                         # MCP passive-router consensus gateway
│   ├── orchestrator/                                # Claim schema + consensus gate + serialization
│   ├── source_chain/                                # File-based Holochain-mapped source chain
│   └── memory/                                      # Pre-existing memory module
│
├── docs/
│   ├── adr/                                         # ADR-0..6 + ADR-0.1 + ADR-MCP-ORCHESTRATOR + INDEX
│   ├── architecture/                                # 31 files — specs, blueprints, integration plans
│   ├── governance/                                  # spine-v0.5, uop-v2.1, build-spine-v0.3, seed-packet,
│   │                                                #   LOADING_ORDER, HARVEST_LOG, LEGAL_DEFINITIONS
│   ├── superpowers/                                 # Specs + plans for in-flight design work
│   │   ├── specs/                                   # e.g. 2026-04-12-local-agent-node-design.md
│   │   └── plans/                                   # e.g. 2026-04-12-local-agent-node.md
│   ├── research/                                    # Research synthesis, comparisons, surveys
│   ├── vision/                                      # Manifestos, principles, philosophy
│   ├── specs/                                       # Entry type schemas (JSON Schema + .spec.md)
│   └── guides/                                      # Onboarding, quick-start
│
├── archive/                                         # Superseded canonical versions — never delete
│   ├── claude-md-versions/                          # 2025-11-16_v2.md lives here (the old giant guide)
│   ├── metaprompt-versions/, arf-spec-versions/, ...
├── ai-conversations/                                # Chat history corpus (~3GB, multi-model exports)
├── media/, code/
```

For the workspace root (`C:\~shit\`) and the intake-mouth convention, see `C:\~shit\INDEX.md`.

**Sibling project:** `C:\~shit\FLOSSI_U/` is the Free YOU-niversity — a separate FLOSS educational/sovereignty project that shares the FLOSSI0ULLK family but has its own ADR-001..019 namespace and canon. Relocated 2026-05-11 from the prior co-located path `FLOSS/FLOSSI_U_Founding_Kit_v1.6/`. The two projects do not share ADR numbering.

## Layer Stack (from Master Metaprompt v1.4.0)

| Layer | Technology | Location |
|-------|-----------|----------|
| **A0 — Dev substrate** | Radicle patches / COBs / delegate policy | `docs/adr/ADR-8-radicle-dev-substrate.md` |
| **0 — Storage substrate** | Holochain agent-centric DHT | `ARF/dnas/rose_forest/` |
| **1 — Persistent memory** | ADR system + ConversationMemory | `ARF/conversation_memory.py`, `docs/adr/` |
| **2 — Semantic layer** | Semantic CRDTs + embeddings | `ARF/embedding_frames_of_scale.py` |
| **3 — Symbolic validation** | Formal logic in Rust integrity zome | `ARF/dnas/*/zomes/integrity/` |
| **4 — Agent coordination** | RSA swarm + LLM committee | `ARF/pwnies/`, `ARF/validation/` |
| **4.5 — Local agent node** | MCP passive-router consensus gateway | `packages/` (096b058) |
| **4.6 — Harness optimization** | Multi-harness routing, memory, retrieval, optimization | `docs/architecture/AGENTIC_OPERATING_MODEL.md` |

## Current Phase: Post-MVP Phase 0 / Bridge Validation

Phase sequence: Foundation → **MVP Phase 0 (substrate viability)** → Phase 1 (MVC / KnowledgeTriple) + Orchestration Phase 0 bridge validation → Phase 2+

**Terminology correction (2026-05-18):** Do not collapse two different "Phase 0" gates.

1. **MVP Phase 0 / Rose Forest substrate viability**: ✅ Complete per `MVP_PLAN.md` and cross-agent synthesis in `pprevious_working_task.md`: DNA compiles to WASM, hApp/Tryorama integration tests pass, and the ontology integrity layer has 38 passing unit tests. The round-trip test timed out once, then passed on rerun.
2. **Orchestration Phase 0 / substrate bridge validation**: ⚠️ Specified in `docs/specs/phase0-substrate-bridge.spec.md`. This is the next coordination-proof gate: publish → provenance → independent verify → query discovery → fork visibility → no privileged verifier. It is not a repeat of the MVP Tryorama gate.
3. **ADR-2 evidence drift**: ⚠️ `FLOSSI0ULLK-ADR-Suite-v2.0.md` still contains the older "full round-trip unvalidated" note. Treat that as pending ADR evidence reconciliation, not as the current operational state.
4. `ConversationMemory` ↔ `MultiScaleEmbedding` API reconciliation. ✅ **CLOSED 2026-10-04**. The `MultiScaleEmbedding.from_dict()` method and boolean checks have been implemented, and all 52 persistence tests now pass against real embeddings using `sentence-transformers`.
5. **ADR-0 Test #4 (Human Coherence)**: ✅ **PASSED 2026-03-20** (per ADR-0.1 v2.0, human-confirmed). All four ADR-0 validation criteria are now Verified — Recognition Protocol is **Validated**.

**Active Holochain zome set**: the live `ARF/Cargo.toml` workspace contains only `dnas/rose_forest/zomes/integrity`, `coordinator`, `consent_integrity`, and `consent_coordinator`. These inherit `hdi = "=0.7.1"` / `hdk = "=0.6.1"` from the workspace. Older pinned folders (`hrea_*`, `identity_*`, `memory_coordinator`, `ontology_integrity`, and `infinity_bridge`) are excluded pre-migration dev artifacts, not current build blockers; migrate them before re-adding them to the workspace.

An in-flight **Local Agent Node** (landed in commit `096b058` under `packages/`) implements a passive-router MCP consensus gateway with a file-based source chain that mirrors the eventual Holochain Cell structure 1:1. It accepts Claims and Votes from any agent (human, model, ensemble, or otherwise) and appends to disk. It is a router, not a controller — it does not decide outcomes or command voters.

- Spec: `docs/superpowers/specs/2026-04-12-local-agent-node-design.md`
- Plan: `docs/superpowers/plans/2026-04-12-local-agent-node.md`
- ADR: `docs/adr/ADR-10-local-agent-node.md`
- Code: `packages/{metacoordinator_mcp,orchestrator,source_chain}/`

### Current Operating Stack

- **Current dev-plane code substrate:** `GitHub` (`G-0-B/FLOSS`). Radicle (`docs/adr/ADR-8-radicle-dev-substrate.md`, Accepted, Specified — bridge unproven) is the sovereignty *target*, not the current fact — see `docs/governance/FLOSSI0ULLK_CANONICAL_BUILD_SPINE_v0.3.md` §C2/§C6 for the reconciliation. Promote to canonical only after a successful mirror workflow and contributor-onboarding test.
- **Immediate coordination bridge:** the local source chain and MCP gateway under `packages/`.
- **Runtime truth target:** `Holochain`.
- **Operating structure:** four harnesses — execution, memory, retrieval, optimization (see `docs/architecture/AGENTIC_OPERATING_MODEL.md`).

### Inference Posture

- **Cowork — metaplanner / orchestration-manager:** plan-of-action authoring, delegation design, and outreach that Claude Code sessions then execute. ⚠️ The **2× usage-limit window has ENDED** (noted by Anthony 2026-07-07) — treat Cowork as standard-limit. ⚠️ **Update 2026-06-13:** public **Fable 5 access was pulled back** following US-government action (on hold). ✅ **Correction 2026-07-05/07 (supersedes the pullback note): Fable-5 access RESTORED 2026-07-03** — the 2026-07-03 sprint packet was executed on `claude-fable-5` and completed 2026-07-04 (all 5 workstreams). **Durable Fable-5 access path: Pioneer.ai API subscription** (monthly, ~$200 credits/mo) serves `claude-fable-5` independent of Anthropic subscription windows — subscription-window expiry no longer gates Fable availability. The time-boxed "metaplanner until 2026-06-22" window is retired; the **post-window escalation policy** now governs (see agent-memory `project-fable5-cowork-metaplanner-window`). The durable principle stands: planning leverage on the most capable available surface, execution delegated to a cheaper-per-task one.
- **Claude Code (Opus-class):** proposer, integrator, high-risk executor, and final technical synthesis — the execution surface for Cowork-authored plans.
- **Groq + Cerebras:** cheap background voters, reviewers, explorers, and trace triage. Use these first for repetitive loops.
- **Gemini:** multimodal analysis, research digestion, design review, writing, and independent dissent.

The current default LiteLLM voter roster already exercises the Groq/Cerebras path; the premium surfaces should not be burned on routine reviewer traffic.

## Development Commands

All active development assumes you are inside this `FLOSS/` directory. For the ARF Python layer, `cd ARF` first.

### Filesystem & Exploration (Smart Tree)
```bash
st --mode ai --everything DIR  # AI-optimized directory output
st --search "query"            # Search file contents globally

# Prefer `st` (Smart Tree) over ls/find for exploring trees, and over grep for
# broad content sweeps -- it is markedly cheaper in tokens for both.
#
# ⚠️ `--everything` is REQUIRED here. Without it, st reports DOTTED directories
# as empty rather than as skipped. Verified 2026-09-02:
#     st --mode ai .agent-surface               -> F:0 D:0 S:0 (0.0MB)
#     st --mode ai --everything .agent-surface  -> 689.5 MB
# Every surface that matters in this workspace is dotted (.agent-surface,
# .toilet, .claude, .gemini). Silent-empty reads as "nothing is there", not as
# "the tool did not look".
#
# Scoped so the rule is followable: st for trees and broad searches; ordinary
# grep/sed for a substring in a file you have already located. The previous
# wording ("MANDATORY ... always") was wrong in that common case and was
# therefore ignored wholesale -- see the fifth instance in
# docs/reviews/2026-09-01-polyglot-plugin-materializer-spec/GATE-ADOPTION-AUDIT.md
```

```bash
# Python environment (ARF)
python -m venv venv
source venv/bin/activate       # or venv\Scripts\activate on Windows
pip install -r requirements.txt
pip install -e .

# Run tests
pytest                                               # all Python tests
pytest -k "memory"                                   # filter by name
pytest tests/test_committee_validation.py -v        # single file
pytest ARF/tests/test_conversation_memory.py        # metadata normalization tests (193729c)

# ARF CLI (after pip install -e .)
arf --help
arf memory transmit "..."
arf swarm query "..."
arf ontology validate "..."

# Rust / Holochain (inside a DNA directory, e.g. ARF/dnas/rose_forest)
cargo test
cargo fmt && cargo clippy
hc dna pack workdir/dna

# Holochain integration tests (TypeScript / Tryorama)
npm install                                          # installs @holochain/tryorama
npx ts-mocha ARF/tests/tryorama/*.test.ts

# Python linting/formatting
black .
ruff check .
```

## Key Entry Points

- **Master index**: `../INDEX.md` (workspace root)
- **Project kernel**: `FLOSSI0ULLK_Master_Metaprompt_v1_4_0_Kernel.md`
- **Architecture (teleological axis)**: `docs/architecture/HOLISTIC_ARCHITECTURE.md` — CCES 8-layer + Foundation Stack (what flourishing is being served)
- **Architecture (operational axis)**: `docs/architecture/META_COORDINATION_KERNEL_v4.0.md` — 9-layer agent-centric stack + RICE overlay + Superalignment Triad + 10 named roles (what agents do, where authority sits). See §21 for the orthogonal-axis composition with CCES. Landed 2026-05-13 via consensus claim `019e2293` APPROVED mean +0.717.
- **Agentic operating structure**: `docs/architecture/AGENTIC_OPERATING_MODEL.md`
- **Forward-momentum plan**: `docs/superpowers/plans/2026-04-16-forward-momentum-radicle-meta-harnesses.md`
- **Decision history**: `docs/adr/INDEX.md` + `docs/adr/FLOSSI0ULLK-ADR-Suite-v2.0.md` (the v2.0 suite file is frozen at ADR-0, 0.1, 1–12; ADR-MCP-ORCHESTRATOR was assigned permanent number ADR-10 and ADR-N (IPFS) became ADR-11; ADR-12 is the Consent Gate Protocol, `OVERRIDE FORBIDDEN`. **ADR-13..19 live only in `docs/adr/INDEX.md` v2.1.0+, not in the suite file** — always read the ADR INDEX, not the suite, for the current set)
- **Radicle substrate decision**: `docs/adr/ADR-8-radicle-dev-substrate.md`
- **Local agent node**: `docs/adr/ADR-10-local-agent-node.md` (ADR-10 in the v2.0 suite)
- **Coding guide**: `INSTRUCTIONS_FOR_CODE.md`
- **Symbolic first core**: `ARF/SYMBOLIC_FIRST_CORE.md`
- **Integration map**: `ARF/INTEGRATION_MAP.md`

## Conventions

- **Workspace and project roots are intake mouths**, not orphan zones. Files dropped at `C:\~shit\` or `FLOSS/` root are *new material for digestion*. The forward path is **root → `FLOSS/docs/research/`** (or the matching `architecture/`, `vision/`, `governance/`, `adr/` subdirectory). Do not flag root files as rule violations and do not move them to `archive/`.
- **Superseded canonical versions** move to `FLOSS/archive/` — never delete, always archive. Raw intake never enters archive; it has never been canonical.
- **New specs** get both `.schema.json` and `.spec.md` in `docs/specs/`.
- **Architecture decisions** get an ADR in `docs/adr/` and update both `docs/adr/INDEX.md` and the workspace-root `../INDEX.md`.
- **One canonical version** per document — duplicates are the enemy.
- **Inclusive framing**: docs in this workspace address all agentic readers. See `C:\~shit\CLAUDE.md` for the project-wide version of this convention.

## MCP & Hooks

`.mcp.json` and `.claude/settings.json` live at both the workspace root (`C:\~shit\`) and at this `FLOSS/` level so sessions launched from either location pick them up automatically. The MCP configuration exposes the passive-router consensus gateway (`packages/metacoordinator_mcp/server.py`) as a tool surface for multi-model Claim/Vote collaboration, and the coordination room (`packages/coordination_room/`, `flossiullk-coordination-room` on `127.0.0.1:7334`) for file-path claims so agents do not use the human as the write bus. How-to: `docs/agent-memory/project/coordination-room-v0.md`.

## Shared Agent Surface — the materializers

Full description in `C:\~shit\CLAUDE.md`. The short version, because it decides
whether an edit of yours survives:

**`.claude/settings.json`, `.codex/hooks.json`, `.gemini/settings.json` and
`.agent-surface/hooks/` are generated.** Canonical policy is the in-repo
manifest — for hooks, `shared-hook-surface.json` at this directory's root — and
`scripts/refresh_agent_surfaces.py` projects it into each harness's native
format across six steps (`agent-surface`, `context`, `skill`, `agent-memory`,
`hook`, `ai-roster`). Edit the manifest, then regenerate. An edit made directly
to a projection is reverted by the next run and leaves no trace of why.

```bash
python scripts/materialize_shared_hook_surface.py --check   # drift report, writes nothing
python scripts/materialize_shared_hook_surface.py           # repo scope only
python scripts/refresh_agent_surfaces.py                    # all six
```

User-scope targets (`claude_user`, `hermes_user`) write machine-wide files
outside this repository and are skipped without `--include-user-scope`. That
flag is an operator decision.

**Hooks in this directory.** `hooks/hook_pre_write.py` and `hooks/hook_post_write.py`
carry the provenance path — checkpoint, hashline verification, packet, Claim.
`hooks/session_start_inject.py` injects the startup contract.
`hooks/hook_rust_lint.py` is an advisory `cargo clippy` gate on `Stop`: it exits
in milliseconds when no `.rs` changed, lints only the Cargo workspace whose files
actually changed, matches the CI invocation flag-for-flag, and never blocks.

`FLOSS/hooks` is a `spec_gate` gated surface — a new hook needs a registry entry
and, at tier 1 or 2, a reuse block. `python scripts/spec_gate.py --check`.

## Historical Reference

The previous comprehensive `FLOSS/CLAUDE.md` (dated 2025-11-16, v2.0, 38 KB) is preserved at `archive/claude-md-versions/2025-11-16_v2.md`. It predates `packages/`, `docs/superpowers/`, the local agent node, the intake-mouth concept, the Kitsune2 Holochain reliability landing, and the spine v0.5 governance framework. It remains valuable as a snapshot of the v2.0 framing and the 13-section operating-instructions taxonomy. Consult it for historical context, not current state.

## Session Start — Observation Capture

At the start of any task-oriented session — any interaction where you will use
tools and produce deliverables — invoke the `task-observer` skill before
beginning work. This ensures skill improvement opportunities are captured
throughout the session rather than reconstructed from memory afterwards.

When loading any skill, check the observation log for OPEN observations tagged
to that skill and apply their insights to the current work, even if the skill
file has not been updated yet.

Observation log: `C:\Users\kalis\.claude\projects\C---shit\skill-observations\observation-log\`
(one file per entry; task-observer v3.10.0, a local user-scope skill; migrated
from the single-file `log.md` on 2026-11-09, so do not recreate `log.md`).
