# FLOSS/CLAUDE.md

Project-local delta. The shared operating rules are the root core (`../CLAUDE.md` / `../AGENTS.md`, source `../INSTRUCTIONS_distilled_superceding_all_prior.md`). This file holds only FLOSS-specific facts. Prior version: `archive/2026-11-20-instruction-reset/FLOSS-CLAUDE.md`.

Do not snapshot phase names, test counts, ADR high-water numbers, or voter/provider rosters here. Read live state from `../.agent-surface/context/CONTEXT_L0.md`, `docs/architecture/OPERATOR_PRIMER.md`, `../INDEX.md`, `docs/adr/INDEX.md`.

## What lives here
- `ARF/` — Holochain DNA (`ARF/dnas/rose_forest/`) + Python ARF layer.
- `packages/` — local consensus gateway (ADR-10): `orchestrator/`, `source_chain/`, `metacoordinator_mcp/`. Router, not controller. Analog votes `[-0.999, +0.999]`.
- `docs/adr/` — decisions; `docs/adr/INDEX.md` is the live set (the v2.0 suite file is frozen).
- `docs/research/` — intake/research, non-canonical.
- `archive/` — legacy superseded canon. Never load as current, and add nothing new: release stale or superseded files by deleting them (root core §1; git history keeps them).

## Commands (verify before claiming a result)
```bash
# Rust / Holochain — Cargo workspace lives in ARF/ (members: rose_forest integrity, coordinator, consent_integrity, consent_coordinator)
cd ARF && cargo test
cargo fmt --check && cargo clippy

# Python
cd ARF && pytest

# Spec gate
C:\Python313\python.exe scripts/spec_gate.py --check
```
- JS Tryorama is deprecated (directive 2026-07-03). Do not cite it as passing. Sweettest is the target runner; on a given checkout, confirm a Sweettest crate exists before claiming Sweettest results.
- Workspace pins `hdi = "=0.7.1"` / `hdk = "=0.6.1"`; AD4M embeds Holochain 0.7.0. Whether the DNA needs a bump to run as an AD4M Language is UNKNOWN until tested.

## Materializers
`.claude/settings.json`, `.codex/hooks.json`, `.agent-surface/**` are generated from `shared-*.json` manifests by `scripts/refresh_agent_surfaces.py`. Edit the manifest, run `--check` and read its full output, back up every drifting path, then regenerate. User-scope targets, including the Claude memory directory (gated since 2026-11-20), need `--include-user-scope` (operator decision). Read the runner's closing `=== files ===` block before any write run. Step table, scopes and hook targets: `docs/architecture/RUNTIME_SURFACES.md` § Agent-Surface Materializers.
