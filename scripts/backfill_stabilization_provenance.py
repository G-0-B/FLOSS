"""Backfill provenance packets for the 2026-05-25 stabilization sweep commits.

One packet per commit, signed with a session-scoped identity, capturing post-state
artifact sha256 refs (pre-state is recoverable from git history via the prior_digest
chain, since each commit's parent commit gives the pre-state).

Per ADR-12 + provenance-packet.spec.md v1.4. Commits without provenance evidence
that touch SUBSTRATE/SYSTEM blast-radius normally hard-block at the consensus
gateway; this backfill closes that gap retroactively for the 2026-05-25 sweep.

Usage: python scripts/backfill_stabilization_provenance.py
"""

from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from packages.activity_log.provenance import artifact_ref, create_packet  # noqa: E402

# Identity scoped to this session; lives under .agent-surface so it's
# shared across agents working in this workspace.
IDENTITY_DIR = REPO.parent / ".agent-surface" / "identity" / "stabilization-2026-05-25"
PROVENANCE_ROOT = REPO.parent / ".agent-surface" / "provenance"

COMMITS = [
    {
        "sha": "7e6d4e5",
        "subject": "substrate: land ADR-12 consent gate + Holochain 0.6/HDI 0.7 migration",
        "claim_type": "substrate_change",
        "blast_radius": "Substrate",
        "proposal_type": "spec_change",
        "evidence_refs": [
            {"type": "adr", "ref": "docs/adr/ADR-12-consent-gate-protocol.md"},
            {"type": "spec", "ref": "docs/specs/consent-payload.spec.md"},
            {"type": "test", "ref": "ARF/dnas/rose_forest/zomes/consent_integrity/src/lib.rs"},
            {"type": "commit", "ref": "7e6d4e5"},
        ],
        "risks": [
            "Holochain 0.6/HDI 0.7 migration may break previously-passing tests in the excluded pre-migration zomes (hrea_*, identity_*, memory_coordinator, ontology_integrity, infinity_bridge) when they are eventually re-migrated.",
            "ADR-12 claims 'locally verified' but action-time gating, DID/header hardening, and cross-frame validation remain pending before promotion to Accepted.",
        ],
        "benefits": [
            "Substrate-level consent gate now exists in version control rather than only the working tree.",
            "Holochain 0.6 line aligns with the canonical holochain-agent-skill reference.",
            "consent_integrity has 10 native unit tests covering all ADR-12 invariants.",
        ],
        "next_action": "Install hc CLI (cargo install holochain_cli --version 0.6.1) and run consent_gate.test.ts tryorama scenarios for end-to-end DHT round-trip evidence.",
    },
    {
        "sha": "8bfd4f8",
        "subject": "adr: land ADR-Suite v2.0 + reconcile INDEX (ADR-9..12, permanent numbers for 10/11)",
        "claim_type": "adr_change",
        "blast_radius": "System",
        "proposal_type": "adr_change",
        "evidence_refs": [
            {"type": "adr", "ref": "docs/adr/FLOSSI0ULLK-ADR-Suite-v2.0.md"},
            {"type": "adr", "ref": "docs/adr/INDEX.md"},
            {"type": "commit", "ref": "8bfd4f8"},
        ],
        "risks": [
            "Pending file renames flagged (ADR-10-local-agent-node.md -> ADR-10, ADR-N-IPFS -> ADR-11) leave dual references in canon.",
            "ADR-2 evidence drift preserved verbatim, not silently rewritten — must be patched as separate work.",
        ],
        "benefits": [
            "Canonical ADR set now matches v2.0 suite (ADR-0..12) with friction tier + truth status on every row.",
            "Permanent numbers assigned to MCP-ORCHESTRATOR (ADR-10) and IPFS (ADR-11).",
        ],
        "next_action": "Schedule cosmetic file renames + ADR-2 evidence patch as follow-up commits.",
    },
    {
        "sha": "1deb072",
        "subject": "provenance: land activity_log + provenance-packet spec + gateway hard-block boundary",
        "claim_type": "substrate_change",
        "blast_radius": "Substrate",
        "proposal_type": "spec_change",
        "evidence_refs": [
            {"type": "spec", "ref": "docs/specs/provenance-packet.spec.md"},
            {"type": "spec", "ref": "docs/specs/consensus-gate.spec.md"},
            {"type": "test", "ref": "packages/activity_log/tests/test_provenance.py"},
            {"type": "test", "ref": "packages/metacoordinator_mcp/tests/test_provenance_gateway.py"},
            {"type": "commit", "ref": "1deb072"},
        ],
        "risks": [
            "Gateway hard-block boundary for SYSTEM/SUBSTRATE + ADR/CONFIG/SPEC changes is enforced from now on — prior un-packeted claims fail-closed against this rule.",
        ],
        "benefits": [
            "Activity log unification (U1/U2/U3 of metaharness unification) lands; provenance packet schema v1.4 is the durable evidence layer.",
            "INV-015 in consensus-gate.spec adds provenance_packet evidence validation.",
        ],
        "next_action": "M2 (this backfill) emits packets for the 10 stabilization commits so they meet the new boundary retroactively.",
    },
    {
        "sha": "5e8f345",
        "subject": "docs: stabilize doc landscape — architecture v0.1-v4.0 + governance + 33 research + 7 specs + agent-memory",
        "claim_type": "doc_landscape_stabilization",
        "blast_radius": "System",
        "proposal_type": "spec_change",
        "evidence_refs": [
            {"type": "adr", "ref": "docs/adr/FLOSSI0ULLK-ADR-Suite-v2.0.md"},
            {"type": "spec", "ref": "docs/specs/heartbeat-runtime-budget.spec.md"},
            {"type": "spec", "ref": "docs/specs/intake-event.spec.md"},
            {"type": "commit", "ref": "5e8f345"},
        ],
        "risks": [
            "154 files landed in one commit; future blame searches will hit this bulk commit rather than the original author of each doc.",
            "Doc-explosion pattern acknowledged; doc-budget discipline applies going forward, not retroactively to canon already authored.",
        ],
        "benefits": [
            "Doc landscape no longer lives only in working tree; the 46 agent-memory files, 33 research drops, 9 architecture docs, 7 specs, and 2 governance docs all survive a working-tree reset.",
        ],
        "next_action": "Apply doc-budget discipline (default position: do not add a doc) to all future doc work.",
    },
    {
        "sha": "d649c59",
        "subject": "ops: land reasoning ensemble + operational scripts + shared surfaces + OMO Momus voter",
        "claim_type": "ops_module_addition",
        "blast_radius": "Module",
        "proposal_type": "code_change",
        "evidence_refs": [
            {"type": "spec", "ref": "docs/specs/reasoning-ensemble-router.spec.md"},
            {"type": "spec", "ref": "docs/specs/reasoning-ensemble-synthesizer.spec.md"},
            {"type": "test", "ref": "scripts/tests/test_global_activity_wiring.py"},
            {"type": "test", "ref": "scripts/tests/test_heartbeat_budget.py"},
            {"type": "commit", "ref": "d649c59"},
        ],
        "risks": [
            "Heartbeat (paused via STOP file) and autonomous synthesis (capped) are now version-controlled but still require runtime-budget verification before resume per A.1 in working-todo.",
            "Mistral + OMO Momus voters add diversity but increase per-round Groq spend.",
        ],
        "benefits": [
            "Reasoning ensemble Router + Synthesizer + MCP server now durable.",
            "Cross-harness AI roster materializer ships across Codex/Claude/Gemini/OpenCode.",
            "Five activity-log tee points wired into unified .agent-surface/activity.jsonl.",
        ],
        "next_action": "Verify heartbeat-runtime-budget.spec.md matches code before deleting .agent-surface/heartbeat/STOP (Phase 4 P4.2).",
    },
    {
        "sha": "51b56b4",
        "subject": "stabilize: catch up intake relocations, .bak cleanup, FLOSSI_U lift-out, archive preservation",
        "claim_type": "cleanup",
        "blast_radius": "Local",
        "proposal_type": "code_change",
        "evidence_refs": [
            {"type": "commit", "ref": "51b56b4"},
            {"type": "adr", "ref": "FLOSS/CLAUDE.md"},
        ],
        "risks": [],
        "benefits": [
            "FLOSSI_U lift-out, 2026-05-19 intake relocation, and stale .bak file deletions are now reflected in the version graph.",
        ],
        "next_action": "No action; cleanup commit complete.",
    },
    {
        "sha": "32535fa",
        "subject": "state: snapshot knowledge_log/staging + .claude/.serena IDE memories",
        "claim_type": "state_preservation",
        "blast_radius": "Local",
        "proposal_type": "code_change",
        "evidence_refs": [
            {"type": "commit", "ref": "32535fa"},
        ],
        "risks": [
            "112 synthesis drafts in docs/knowledge_log/staging/ are NOT canon — committing them as a snapshot does not promote them.",
        ],
        "benefits": [
            "Review queue survives a working-tree reset.",
        ],
        "next_action": "Phase 4 P4.1 triages the 178 review-queue items.",
    },
    {
        "sha": "02b1348",
        "subject": "archive: preserve 2026-04-15 session-continuation transcript",
        "claim_type": "archive",
        "blast_radius": "Local",
        "proposal_type": "code_change",
        "evidence_refs": [
            {"type": "commit", "ref": "02b1348"},
        ],
        "risks": [],
        "benefits": [
            "Loose root transcript moved to archive/intake_raw/session-transcripts/ rather than deleted.",
        ],
        "next_action": "Future session transcripts should land in archive/intake_raw/session-transcripts/ directly.",
    },
    {
        "sha": "f820fc9",
        "subject": "intake: stage 2026-05-25 root drops (7 files) + digestion map",
        "claim_type": "intake_digestion",
        "blast_radius": "Module",
        "proposal_type": "code_change",
        "evidence_refs": [
            {"type": "spec", "ref": "docs/research/2026-05-25-root-intake-digestion.md"},
            {"type": "url", "ref": ".agent-surface/intake/root-intake-moves-2026-05-25.json"},
            {"type": "commit", "ref": "f820fc9"},
        ],
        "risks": [
            "ADR-003 root-drop and Terabox upload .cfg left at root, handled separately.",
        ],
        "benefits": [
            "Levin Corpus + ODI Research Scan now under git, ready for distillation in P2.4/P2.5.",
        ],
        "next_action": "Phase 2 P2.4 distills Levin Corpus -> CCES implications; P2.5 distills ODI Scan -> landscape delta.",
    },
    # === Meta-workflow detour (M-track) commits added 2026-05-26 ===
    {
        "sha": "edad4cd",
        "subject": "plan: dump Phase 2/3/4 resumption packet for cross-session pickup",
        "claim_type": "plan_artifact",
        "blast_radius": "Local",
        "proposal_type": "spec_change",
        "evidence_refs": [
            {"type": "spec", "ref": "docs/superpowers/plans/2026-05-25-phases-2-3-4-resumption-packet.md"},
            {"type": "commit", "ref": "edad4cd"},
        ],
        "risks": [
            "Resumption packet captures Phase 2/3/4 state as of 2026-05-25; if work resumes after significant working-tree drift the packet may need refresh.",
        ],
        "benefits": [
            "Allows the active conversation to shed Phase 2/3/4 detail and any next session to reload cheaply.",
        ],
        "next_action": "M8: Reload resumption packet when continuing P2.4 Levin distillation.",
    },
    {
        "sha": "fef7a89",
        "subject": "provenance: backfill 10 stabilization-sweep packets via dedicated script",
        "claim_type": "provenance_tooling",
        "blast_radius": "Module",
        "proposal_type": "code_change",
        "evidence_refs": [
            {"type": "spec", "ref": "docs/specs/provenance-packet.spec.md"},
            {"type": "test", "ref": "packages/activity_log/tests/test_provenance.py"},
            {"type": "commit", "ref": "fef7a89"},
        ],
        "risks": [
            "Genesis-tier backfill avoided default max_depth=8; Codex's parallel _depth=_depth fix (commit 7e2a3ac) makes chaining feasible going forward, so future backfill passes can opt into chains.",
        ],
        "benefits": [
            "Re-runnable + extendable. Closes the retroactive gap at consensus-gate INV-015 for the stabilization sweep.",
        ],
        "next_action": "Extend with future bulk-sweep commit specs as needed.",
    },
    {
        "sha": "7d4cffa",
        "subject": "skills: land remember + session-report + claude-reflect into shared corpus",
        "claim_type": "skill_addition",
        "blast_radius": "Module",
        "proposal_type": "code_change",
        "evidence_refs": [
            {"type": "spec", "ref": "FLOSS/skill-corpus/remember/SKILL.md"},
            {"type": "spec", "ref": "FLOSS/skill-corpus/session-report/SKILL.md"},
            {"type": "spec", "ref": "FLOSS/skill-corpus/claude-reflect/SKILL.md"},
            {"type": "commit", "ref": "7d4cffa"},
        ],
        "risks": [
            "session-report references a Claude Code marketplace path that may move on plugin update.",
            "claude-reflect upstream plugin still owns the capture hook; this projection only documents the user-facing surface.",
        ],
        "benefits": [
            "3 cross-session/observability/learning skills now live in canon + materialized across all 4 AI surfaces.",
        ],
        "next_action": "Use remember at end of every substantive session; session-report weekly; claude-reflect when patterns emerge.",
    },
    {
        "sha": "f6b88d4",
        "subject": "contract: wire FLOSSI0ULLK Startup Contract across harness pointers",
        "claim_type": "governance_artifact",
        "blast_radius": "System",
        "proposal_type": "spec_change",
        "evidence_refs": [
            {"type": "spec", "ref": ".agent-surface/STARTUP_CONTRACT.md"},
            {"type": "adr", "ref": "FLOSS/FLOSSI0ULLK_Master_Metaprompt_v1_4_0_Kernel.md"},
            {"type": "adr", "ref": "docs/adr/ADR-12-consent-gate-protocol.md"},
            {"type": "commit", "ref": "f6b88d4"},
        ],
        "risks": [
            "Contract enforcement is observational — agents that ignore the contract still operate, just incoherently.",
            "Per-harness SessionStart-equivalents land in subsequent commit (59550dc); Gemini/Codex/OpenCode start sessions via ambient-context references rather than auto-injection.",
        ],
        "benefits": [
            "Single canonical statement of the 5 non-negotiable disciplines (kernel mode, truth labels, provenance for substrate, consent for governed patterns, activity log).",
            "Claude SessionStart hook injects 4875 bytes automatically.",
        ],
        "next_action": "Continue enforcing kernel-mode response format on substantive work; emit provenance for substrate changes; reroute decisions through reasoning ensemble where applicable.",
    },
    {
        "sha": "7e2a3ac",
        "subject": "codex: parallel materializer doctor + audit hardening + provenance _depth fix",
        "claim_type": "tooling_hardening",
        "blast_radius": "Module",
        "proposal_type": "code_change",
        "evidence_refs": [
            {"type": "test", "ref": "packages/activity_log/tests/test_provenance.py"},
            {"type": "test", "ref": "scripts/tests/test_audit_provenance_packets.py"},
            {"type": "test", "ref": "scripts/tests/test_shared_agent_surface.py"},
            {"type": "spec", "ref": "docs/specs/provenance-packet.spec.md"},
            {"type": "commit", "ref": "7e2a3ac"},
        ],
        "risks": [
            "Not authored by this session; preserved verbatim from working-tree state Codex landed in parallel.",
        ],
        "benefits": [
            "validate_packet prior-chain depth fix enables chained provenance packets beyond the default depth-8 limit.",
            "Materializer + audit doctor mode reports cross-AI surface health in one place.",
        ],
        "next_action": "Run `python scripts/materialize_shared_agent_surface.py --doctor` for a periodic health check.",
    },
    {
        "sha": "59550dc",
        "subject": "contract: wire STARTUP_CONTRACT into OpenCode startup pointers + memory regen",
        "claim_type": "governance_artifact",
        "blast_radius": "System",
        "proposal_type": "spec_change",
        "evidence_refs": [
            {"type": "spec", "ref": ".agent-surface/STARTUP_CONTRACT.md"},
            {"type": "spec", "ref": "shared-agent-surface.json"},
            {"type": "commit", "ref": "59550dc"},
        ],
        "risks": [
            "Codex AGENTS.md + workspace-root GEMINI.md/CLAUDE.md edits live outside this repo (root not under git); their stability depends on the operator preserving the SESSION START PROTOCOL + Mandatory Startup sections.",
        ],
        "benefits": [
            "OpenCode openwork agent prompt now loads STARTUP_CONTRACT.md FIRST.",
            "All 4 AI harnesses have a path to the contract (auto-inject for Claude; ambient context for Gemini/Codex/OpenCode).",
        ],
        "next_action": "M9 follow-up: durable build_codex_payload target in materializer so Codex MCP wiring auto-syncs with .mcp.json.",
    },
    {
        "sha": "94dc3de",
        "subject": "adr: replace ADR-3 with amended v1.1.0 (Accepted + Empirical Grounding); archive v1.0.0",
        "claim_type": "adr_change",
        "blast_radius": "System",
        "proposal_type": "adr_change",
        "evidence_refs": [
            {"type": "adr", "ref": "docs/adr/ADR-3-metaprompt-kernelization.md"},
            {"type": "url", "ref": "archive/adr-versions/ADR-3-metaprompt-kernelization_v1.0.0_2026-01-12.md"},
            {"type": "url", "ref": "https://arxiv.org/abs/2507.09089"},
            {"type": "url", "ref": "https://www.gitclear.com/ai_assistant_code_quality_2025_research"},
            {"type": "url", "ref": "https://arxiv.org/abs/2506.08872"},
            {"type": "commit", "ref": "94dc3de"},
        ],
        "risks": [
            "Empirical Grounding citations are external; require periodic re-verification (METR Feb 2026 follow-up was abandoned — see ADR-3 §EG-1 limitations).",
        ],
        "benefits": [
            "ADR-3 promoted PROPOSED -> ACCEPTED with traceable empirical grounding from 4 independent studies.",
        ],
        "next_action": "No action; ADR-3 stabilized at v1.1.0.",
    },
    # === Phase 2/3/4 + M13 commits added 2026-05-26 ===
    {
        "sha": "52224e1",
        "subject": "provenance: extend backfill script with 6 meta-workflow commits",
        "claim_type": "provenance_tooling",
        "blast_radius": "Module",
        "proposal_type": "code_change",
        "evidence_refs": [
            {"type": "spec", "ref": "docs/specs/provenance-packet.spec.md"},
            {"type": "test", "ref": "scripts/tests/test_audit_provenance_packets.py"},
            {"type": "commit", "ref": "52224e1"},
        ],
        "risks": [
            "The backfill script was still append-only and could duplicate packets before the 2026-05-26 idempotency update.",
        ],
        "benefits": [
            "Extended retroactive packet coverage from the first stabilization sweep into the meta-workflow commits.",
        ],
        "next_action": "Keep backfill script idempotent and extend it when future governed commits land without live packets.",
    },
    {
        "sha": "d2a4541",
        "subject": 'hc-pack: manifest_version "0" + path: fields; ADR-12 truth-status correction',
        "claim_type": "packaging_tooling",
        "blast_radius": "Module",
        "proposal_type": "config_change",
        "evidence_refs": [
            {"type": "spec", "ref": "ARF/dnas/rose_forest/workdir/dna.yaml"},
            {"type": "spec", "ref": "ARF/workdir/happ.yaml"},
            {"type": "commit", "ref": "d2a4541"},
        ],
        "risks": [
            "Local hApp/DNA manifest fixes do not prove Tryorama end-to-end execution.",
            "Tooling version drift around hc 0.6.1 remains unresolved on Windows PATH.",
        ],
        "benefits": [
            "Updated Holochain pack manifests to the hc 0.6 schema shape (`manifest_version` 0 and `path` fields).",
            "Kept ADR-12 truth status honest while packaging evidence was corrected.",
        ],
        "next_action": "Run hc dna pack and hc app pack inside a compatible holonix/hc 0.6 environment.",
    },
    {
        "sha": "f4a70cf",
        "subject": "adr-12: honest truth-status correction - Tryorama scenarios NOT verified",
        "claim_type": "adr_change",
        "blast_radius": "System",
        "proposal_type": "adr_change",
        "evidence_refs": [
            {"type": "adr", "ref": "docs/adr/ADR-12-consent-gate-protocol.md"},
            {"type": "commit", "ref": "f4a70cf"},
        ],
        "risks": [
            "ADR-12 still lacks Tryorama-level end-to-end evidence until M13 tooling is resolved.",
        ],
        "benefits": [
            "Removed a premature verification claim and separated native unit/build evidence from E2E Holochain evidence.",
        ],
        "next_action": "Keep ADR-12 at Specified until the consent_gate Tryorama scenarios or equivalent Holochain integration proof pass.",
    },
    {
        "sha": "5969d09",
        "subject": "m13: tryorama pin 0.18.3/0.19.3 + MVP_PLAN.md truth-status correction",
        "claim_type": "test_tooling_investigation",
        "blast_radius": "Module",
        "proposal_type": "config_change",
        "evidence_refs": [
            {"type": "test", "ref": "ARF/tests/tryorama/package.json"},
            {"type": "test", "ref": "ARF/tests/tryorama/package-lock.json"},
            {"type": "spec", "ref": "MVP_PLAN.md"},
            {"type": "commit", "ref": "5969d09"},
        ],
        "risks": [
            "Pinned Tryorama package versions document the investigation but do not yet produce a passing end-to-end run.",
        ],
        "benefits": [
            "MVP_PLAN now distinguishes native build/unit evidence from blocked Tryorama evidence.",
            "The M13 tooling gap has concrete package-state evidence instead of a vague blocker label.",
        ],
        "next_action": "Choose the M13 route: holonix main-0.7-dev migration, custom @holochain/client harness, or wait for upstream compatibility.",
    },
    {
        "sha": "c8bc0de",
        "subject": "distill: Levin Corpus -> CCES implications (2026-05-26-levin-corpus-cces-implications.md)",
        "claim_type": "research_distillation",
        "blast_radius": "Module",
        "proposal_type": "spec_change",
        "evidence_refs": [
            {"type": "spec", "ref": "docs/research/2026-05-26-levin-corpus-cces-implications.md"},
            {"type": "commit", "ref": "c8bc0de"},
        ],
        "risks": [
            "Research distillation is design input, not validated substrate behavior.",
        ],
        "benefits": [
            "Converted the Levin Corpus intake into CCES-relevant implications with repo-owned traceability.",
        ],
        "next_action": "Route validated implications into the CCES planning surface without treating the research note as canonical architecture by itself.",
    },
    {
        "sha": "9d15a36",
        "subject": "gitignore: hc-pack artifacts + tryorama sandbox state; + codex provenance-audit-doctor memory",
        "claim_type": "tooling_hygiene",
        "blast_radius": "Local",
        "proposal_type": "code_change",
        "evidence_refs": [
            {"type": "spec", "ref": ".gitignore"},
            {"type": "spec", "ref": "docs/agent-memory/project/provenance-audit-doctor.md"},
            {"type": "commit", "ref": "9d15a36"},
        ],
        "risks": [
            "Generated hc/tryorama sandbox state can still appear as local untracked files if ignore patterns miss nested paths or files were created before the pattern change.",
        ],
        "benefits": [
            "Keeps hc-pack generated artifacts and tryorama sandbox state out of normal code review.",
            "Preserves Codex provenance-audit doctor guidance in repo-owned memory.",
        ],
        "next_action": "Check `git status --ignored` before committing any M13/tryorama follow-up.",
    },
    {
        "sha": "c251875",
        "subject": "distill: ODI Scan delta vs LANDSCAPE-ENTRY + 2026-05-22 digestion",
        "claim_type": "research_distillation",
        "blast_radius": "Module",
        "proposal_type": "spec_change",
        "evidence_refs": [
            {"type": "spec", "ref": "docs/research/2026-05-26-odi-scan-delta-vs-landscape.md"},
            {"type": "commit", "ref": "c251875"},
        ],
        "risks": [
            "ODI landscape deltas remain source-bounded research input until promoted through normal architecture/spec gates.",
        ],
        "benefits": [
            "Compared the Open Distributed Intelligence scan against the existing landscape entry instead of creating an unbounded duplicate report.",
        ],
        "next_action": "Use the delta for the next anti-duplication fit check before adding new distributed-intelligence substrate code.",
    },
    {
        "sha": "ff37a95",
        "subject": "working-todo: A.3 - close 2026-05-25 intake pass loop",
        "claim_type": "operational_state_update",
        "blast_radius": "Local",
        "proposal_type": "spec_change",
        "evidence_refs": [
            {"type": "spec", "ref": "docs/research/2026-05-15-working-todo-list.md"},
            {"type": "commit", "ref": "ff37a95"},
        ],
        "risks": [
            "Working-todo status is intentionally mutable operational state and can drift quickly after heartbeat/autonomy resumes.",
        ],
        "benefits": [
            "Closed the 2026-05-25 intake loop in the master operational surface.",
        ],
        "next_action": "Refresh Section A after the next intake or heartbeat state transition.",
    },
    {
        "sha": "a52f1e0",
        "subject": "docs(zomes): write 5 READMEs - the branch's named purpose finally done",
        "claim_type": "zome_documentation",
        "blast_radius": "System",
        "proposal_type": "spec_change",
        "evidence_refs": [
            {"type": "spec", "ref": "ARF/Cargo.toml"},
            {"type": "spec", "ref": "ARF/dnas/rose_forest/zomes/README.md"},
            {"type": "spec", "ref": "ARF/dnas/rose_forest/zomes/consent_integrity/README.md"},
            {"type": "spec", "ref": "ARF/dnas/rose_forest/zomes/consent_coordinator/README.md"},
            {"type": "spec", "ref": "ARF/dnas/rose_forest/zomes/integrity/README.md"},
            {"type": "spec", "ref": "ARF/dnas/rose_forest/zomes/coordinator/README.md"},
            {"type": "commit", "ref": "a52f1e0"},
        ],
        "risks": [
            "Zome docs are verified against Cargo workspace membership and native tests, not Tryorama end-to-end behavior.",
        ],
        "benefits": [
            "Documented the four active Holochain zomes and explicitly marked six pre-migration folders as excluded dev artifacts.",
        ],
        "next_action": "Keep zome README status blocks aligned whenever ARF/Cargo.toml workspace membership changes.",
    },
    {
        "sha": "cb1447e",
        "subject": "synthesis: commit 112 staged drafts to source chain; regen knowledge log",
        "claim_type": "knowledge_log_update",
        "blast_radius": "Module",
        "proposal_type": "code_change",
        "evidence_refs": [
            {"type": "spec", "ref": "docs/knowledge_log/APPEND_ONLY_KNOWLEDGE_LOG.md"},
            {"type": "test", "ref": "scripts/triage_review_queue.py"},
            {"type": "commit", "ref": "cb1447e"},
        ],
        "risks": [
            "Synthesis drafts are LLM analyses and source-chain entries, not canonical truth claims.",
            "Bulk committing analysis can make future review noisy unless the queue remains actively triaged.",
        ],
        "benefits": [
            "Drained 112 staged synthesis drafts into the source chain and regenerated the append-only knowledge log.",
            "Added a read-only review queue triage script to avoid misclassifying synthesis draft schemas.",
        ],
        "next_action": "Triage the remaining harvest drafts through the ADR-7 license gate before promotion.",
    },
    {
        "sha": "4d7a2ad",
        "subject": "working-todo: A.1 - heartbeat RESUMED 2026-05-26 after spec/code recon",
        "claim_type": "runtime_state_update",
        "blast_radius": "System",
        "proposal_type": "config_change",
        "evidence_refs": [
            {"type": "spec", "ref": "docs/specs/heartbeat-runtime-budget.spec.md"},
            {"type": "test", "ref": "scripts/tests/test_heartbeat_budget.py"},
            {"type": "spec", "ref": "docs/research/2026-05-15-working-todo-list.md"},
            {"type": "commit", "ref": "4d7a2ad"},
        ],
        "risks": [
            "Heartbeat state is live runtime state and must be rechecked against ticks.log and daily_state.json before later claims.",
            "The working-todo note can stale as soon as polls resume or daily counters advance.",
        ],
        "benefits": [
            "Documented STOP removal only after budget defaults matched code and heartbeat budget tests passed.",
        ],
        "next_action": "Monitor daily_state.json against the 40-round cap and update working-todo if poll-disable status changes.",
    },
    # === Codex parallel work + final round 2026-05-26 ===
    {
        "sha": "1edca58",
        "subject": "provenance: backfill phase 2-4 stabilization commits",
        "claim_type": "provenance_tooling",
        "blast_radius": "Module",
        "proposal_type": "code_change",
        "evidence_refs": [
            {"type": "spec", "ref": "docs/specs/provenance-packet.spec.md"},
            {"type": "test", "ref": "scripts/tests/test_audit_provenance_packets.py"},
            {"type": "commit", "ref": "1edca58"},
        ],
        "risks": [
            "Codex's parallel extension of the COMMITS list could have collided with my entries; resolved by inspection — non-overlapping.",
        ],
        "benefits": [
            "Idempotency check (existing packets are skipped) + 13 new COMMITS entries covering my P2-P4 commits. Reduces drift between the two parallel sessions' provenance baselines.",
        ],
        "next_action": "Run the extended script; verify total packet count matches branch commit count.",
    },
    {
        "sha": "8b6a8fe",
        "subject": "test: keep heartbeat budget tests out of live tick log",
        "claim_type": "test_hardening",
        "blast_radius": "Local",
        "proposal_type": "code_change",
        "evidence_refs": [
            {"type": "test", "ref": "scripts/tests/test_heartbeat_budget.py"},
            {"type": "commit", "ref": "8b6a8fe"},
        ],
        "risks": [],
        "benefits": [
            "Test runs no longer pollute .agent-surface/heartbeat/ticks.log with synthetic spend, which would have confused the 2026-05-26 spec-vs-code reconciliation done in P4.2.",
        ],
        "next_action": "No action; defensive test isolation.",
    },
    {
        "sha": "1c22e10",
        "subject": "memory: record hc cli location in wsl",
        "claim_type": "memory_entry",
        "blast_radius": "Local",
        "proposal_type": "code_change",
        "evidence_refs": [
            {"type": "commit", "ref": "1c22e10"},
        ],
        "risks": [],
        "benefits": [
            "Future sessions discover that holochain-cli 0.6.1 lives in WSL holonix shell (not on Windows PATH) without re-deriving — closes the friction loop the operator's 'oh hc dev is in wsl' message surfaced.",
        ],
        "next_action": "When M13 substrate decision lands, link this memory from the M13 follow-up notes.",
    },
]


def changed_files_for_commit(sha: str) -> list[str]:
    """Return workspace-relative paths of files changed by the given commit."""

    result = subprocess.run(
        ["git", "show", "--name-only", "--pretty=format:", sha],
        cwd=REPO,
        capture_output=True,
        text=True,
        check=True,
    )
    paths: list[str] = []
    for line in result.stdout.splitlines():
        line = line.strip()
        if not line:
            continue
        # git show emits paths relative to the git repo root (FLOSS).
        # The provenance artifact_ref expects workspace-relative paths (relative
        # to FLOSS's parent — workspace root C:\~shit\). Map by prefixing FLOSS/.
        paths.append(f"FLOSS/{line}")
    return paths


def existing_commit_activity_ids() -> set[str]:
    """Return commit activity ids already represented by valid packets."""

    seen: set[str] = set()
    if not PROVENANCE_ROOT.exists():
        return seen

    for packet_path in PROVENANCE_ROOT.rglob("*.json"):
        try:
            packet = json.loads(packet_path.read_text(encoding="utf-8"))
        # ValueError, not only JSONDecodeError: invalid UTF-8 and an integer
        # past the digit limit raise other ValueErrors, and deep nesting
        # raises RecursionError.
        except (OSError, ValueError, RecursionError):
            continue
        if not isinstance(packet, dict):
            continue

        for entry in packet.get("a", []):
            activity_id = entry.get("prov_o_activity_id")
            if isinstance(activity_id, str) and activity_id.startswith("commit:"):
                seen.add(activity_id)
    return seen


def main() -> int:
    written: list[tuple[str, Path]] = []
    skipped: list[str] = []
    existing = existing_commit_activity_ids()

    for spec in COMMITS:
        sha = spec["sha"]
        activity_id = f"commit:{sha}"
        if activity_id in existing:
            skipped.append(f"  - commit {sha}: packet already exists")
            continue

        changed = changed_files_for_commit(sha)

        artifact_refs = []
        for rel in changed:
            abs_path = REPO.parent / rel
            if abs_path.exists() and abs_path.is_file():
                try:
                    artifact_refs.append(artifact_ref(abs_path, workspace_root=REPO.parent))
                except (OSError, ValueError) as e:
                    skipped.append(f"  ! {rel}: {e}")
            # Files deleted by the commit are not present in working tree;
            # post-state sha256 is N/A. Skip them for artifact_refs; they're
            # still tracked via the git commit ref in evidence.

        if not artifact_refs:
            skipped.append(f"  ! commit {sha}: no current artifacts to hash")
            continue

        # Cap artifact_refs at 100 per packet to keep packet size sane; if a
        # commit touched more files, list the top 100 + a count.
        capped = artifact_refs[:100]
        capped_note = ""
        if len(artifact_refs) > 100:
            capped_note = f" (capped from {len(artifact_refs)} files)"

        entry = {
            "claim_type": spec["claim_type"],
            "truth_status": "Specified",
            "source_systems": [
                "git",
                "claude-code-sonnet-4.7-stabilization-sweep-2026-05-25",
            ],
            "created_at": datetime.now(timezone.utc).isoformat(),
            "human_collision_node": "kalisam",
            "artifact_refs": capped,
            "evidence_refs": spec["evidence_refs"],
            "risks": spec["risks"],
            "benefits": spec["benefits"],
            "next_action": spec["next_action"],
            "prov_o_activity_id": f"commit:{sha}",
            "in_toto_predicate_type": f"https://flossi0ullk.local/predicates/{spec['proposal_type']}",
            "blast_radius": spec["blast_radius"],
            "proposal_type": spec["proposal_type"],
            "commit_subject": spec["subject"] + capped_note,
        }

        try:
            # Let create_packet chain each backfill onto this identity's head.
            # Passing prior_digest=None here made every packet after the first
            # a sequence above 0 with no prior, which the validator rejects as
            # E_PROVENANCE_SEQUENCE_DISCONTINUOUS.
            packet, packet_path = create_packet(
                [entry],
                identity_dir=IDENTITY_DIR,
                output_root=PROVENANCE_ROOT,
            )
            written.append((sha, packet_path))
            existing.add(activity_id)
        except Exception as e:  # noqa: BLE001 — surface backfill failures loudly
            skipped.append(f"  ! commit {sha}: create_packet failed: {e}")

    print("BACKFILL SUMMARY")
    print(f"  written: {len(written)}")
    for sha, path in written:
        rel = path.relative_to(REPO.parent).as_posix()
        print(f"    {sha} -> {rel}")
    if skipped:
        print(f"  skipped: {len(skipped)}")
        for line in skipped:
            print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
