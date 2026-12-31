---
id: project-holochain-0-7-migration-pending
type: project
created: '2026-05-26'
updated: '2026-12-31'
status: pending
applies_to:
- any-agent
title: M14 — Holochain 0.6.1 → 0.7.3 stable + Sweettest migration (replanned 2026-12-16/18, retargeted 2026-12-31)
description: M14 targets Holochain 0.7.3 stable (hdi 0.8.3, hdk 0.7.3, holonix main-0.7, iroh/QUIC) with Rust Sweettest, installed holochain skill v1.0.0-rc.3 (pins 0.7.2/0.8.2, API-compatible), Gate 2b ontology_integrity disposition, AD4M Language composition, and upstream hREA 0.5 — Tryorama and ADR-13 references superseded.
---

## What's actually true (updated 2026-12-31)

The next substrate-class work item is migrating `FLOSS/ARF/` from EOL `holonix main-0.6` (`hc 0.6.1`, `hdi =0.7.1`, `hdk =0.6.1`) to **Holochain `0.7.3` stable** (`holonix main-0.7`, `hdi =0.8.3`, `hdk =0.7.3`, `holochain_client 0.9.3`, iroh over QUIC; released 2026-12-21 with empty `hdk`/`hdi` changelogs vs `0.7.1`/`0.7.2` and conductor fixes `#6093`, `#6062`, `#6084`, `#6098`, plus chain-fork warrant fix) using **Rust Sweettest** (`ARF/tests/sweettest/`).

- **Why urgent:** Local AD4M (`0.13.1-staging.11`, `0b83308`) embeds Holochain `0.7.0` and upstream `hREA` (`happ-0.5.0-beta.1`) runs on `0.7.x`. Staying on `0.6.1` prevents `rose_forest.dna` from loading as an AD4M Language or composing `hREA 0.5` as a second DNA role.
- **Installed `holochain` skill (`v1.0.0-rc.3`, `854edc7`):** `FLOSS/skill-corpus/holochain/` (`Soushi888/holochain-agent-skill`, Apache-2.0) is materialized across all 6 harnesses (`codex`, `claude`, `hermes`, `grok`, `grok_user`, `agents`) targeting `hdk =0.7.2` / `hdi =0.8.2` / `holonix main-0.7`, `@holochain/client 0.21.2`, `@holochain/hc-spin 0.700.2`. Still latest upstream as of 2026-12-31 and API-compatible with `0.7.3` (zero `hdk`/`hdi` API changes). Follow its `references/workflows/upgrade-holochain-0.7.md` (`UpgradeHolochain07`) when migrating `ARF/` from `0.6.1`.
- **Companion caveat (`hREA` lockfile):** Per `FLOSS/skill-corpus/holochain/SKILL.md:151`, `hREA` `happ-0.5.0-beta.1` pins `hdk =0.7.0` / `hdi =0.8.0` (before `0.7.1` cap-grant changes) — check its lockfile / Sensorica Nondominium fork before mixing with `0.7.3` crates.
- **Cleanup already merged into `main` (PR #99, Dec 25; `ADR-23` accepted in PR #102, Dec 25):**
  - JS Tryorama retired (`archive/tryorama-suite-2026-09-05`, removed on `c823a41`); replaced by Rust Sweettest (`consent_zome_test.rs` `2/2` on `0.6.1` CI `40309775509`).
  - Legacy `hdk 0.3–0.5` zomes (`hrea_*`, `identity_*`, `ontology_integrity`, `dnas/infinity_bridge`) archived at annotated tag `archive/legacy-zomes-2026-12-16` → `4ba67c0`.
  - **Gate 2b (`ontology_integrity` disposition):** Active `rose_forest_integrity` carries only the 15-predicate allow-list; archived `ontology_integrity` (`2,393` lines, `38` unit tests) holds `OntologyType`/`OntologyRelation`/domain-range/inference logic. Before Gate 3 closes, explicitly choose **Path A** (port to `0.7.3` with tests) or **Path B** (explicit AD4M SHACL ADR with negative-control tests).
  - **Gate 7:** Uses `ADR-21` (or next free integer; `ADR-13` is already assigned to Yumeichan Watch).
  - **Gate 8:** Composition spike — register `rose_forest.dna` (`0.7.3`) as an AD4M Language (out-of-process RPC/MCP) and test `hREA 0.5` as a second DNA role in `happ.yaml`.
- **Security constraint (Dev Pulse 153):** Membrane proofs are checked via normal validation rather than at handshake; `consent_integrity` MUST keep enforcing invariants on entry/link ops directly.
- **License boundary:** Holochain, AD4M, and hREA are `CAL-1.0` (not `GPL-3.0`); resolve compatibility with `ADR-7` (`AGPL-3.0`) via `ADR-22` / license review before distributing combined artifacts.

Plan + sequential gates + rollback live at [`docs/superpowers/plans/2026-05-26-holochain-0.7-migration.md`](../../superpowers/plans/2026-05-26-holochain-0.7-migration.md). See also [`ad4m-holochain-reuse-and-gaps.md`](ad4m-holochain-reuse-and-gaps.md).

## How to apply

- Do NOT start the migration without reading the replanned M14 doc and loading the `holochain` skill (`UpgradeHolochain07`) before touching `ARF/` code.
- Substrate blast radius — `APPROVE >= 0.85`, `OVERRIDE FORBIDDEN` per `ADR-12`. Explicit operator approval required before editing `ARF/dnas/*/zomes/integrity/` or `consent_integrity/` (hard-stop surfaces).
- Companion update needed: [`holochain-version-line-skew`](holochain-version-line-skew.md) once `0.7.3` lands.
- Sister project `FLOSSI_U/` — verify whether it depends on Holochain too before merging anywhere shared.

## Why it matters

1. Unblocks **M14 Gate 8 / ADR-23 D5** (network-enforced `consent` / `rose_forest` validation inside an AD4M Language).
2. Replaces the retired JS Tryorama path with Rust Sweettest (`substrate_bridge_test.rs` + `consent_zome_test.rs`) on supported Holochain `0.7.3` + iroh/QUIC.
3. Prevents silent loss of `ontology_integrity` semantics via explicit Gate 2b disposition.
