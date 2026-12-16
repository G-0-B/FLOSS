---
id: project-holochain-0-7-migration-pending
type: project
created: '2026-05-26'
updated: '2026-12-16'
status: pending
applies_to:
- any-agent
title: M14 — Holochain 0.6 → 0.7.1 substrate migration (Sweettest + composition)
---

## What's actually true

The next substrate-class work item is migrating the active 4-zome `ARF/` workspace from `holonix main-0.6` (`hc 0.6.1`, `hdi 0.7.1`, `hdk 0.6.1`) to **Holochain `0.7.1` stable** (`holonix main-0.7`, `hdi =0.8.1`, `hdk =0.7.1` / `0.7.2`) with **Rust Sweettest** (`ARF/tests/sweettest/`), matching AD4M `0.13.x` (`Holochain 0.7.x`) and upstream `hREA 0.5` (`happ-0.5.0-beta.1`). JS Tryorama was retired (`2026-07-03` directive; removed `2026-12-16`).

Plan + 8 sequential gates + rollback procedure live at [`docs/superpowers/plans/2026-05-26-holochain-0.7-migration.md`](../../superpowers/plans/2026-05-26-holochain-0.7-migration.md).

## How to apply

- Do NOT start the migration without reading the replanned M14 doc first — it specifies snapshot/rollback discipline, `Action`/`FlatOp` callback updates, and per-gate verification order.
- Substrate blast radius — APPROVE ≥ 0.85, OVERRIDE FORBIDDEN per ADR-12. Provenance packet required on each substrate-class commit.
- **`ADR-21` (next free integer; `ADR-13`..`20` are already assigned)** drafted alongside Gate 7 with explicit operator approval (hard-stop surface).
- Companion update needed: [`holochain-version-line-skew`](holochain-version-line-skew.md) memory once the pin lands.
- Sister project `FLOSSI_U/` — verify whether it depends on Holochain too before merging the migration anywhere shared.

## Why it matters

1. Aligning `ARF/` onto `0.7.1` unblocks loading `rose_forest.dna` alongside AD4M `0.13.x` (`Holochain 0.7.x`) and composing upstream `hREA 0.5` as a second DNA role (Nondominium pattern) instead of maintaining dead `0.3–0.5` zomes.
2. `consent_zome_test.rs` (`2/2` in CI `40309775509`) and `substrate_bridge_test.rs` in `ARF/tests/sweettest/` must be ported and verified against `0.7.1` before `ADR-12` substrate ratification.
