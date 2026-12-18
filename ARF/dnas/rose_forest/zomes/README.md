# Rose Forest zomes

Index of zome folders under `ARF/dnas/rose_forest/zomes/`. **Per [`FLOSS/CLAUDE.md`](../../../../CLAUDE.md) and [`ARF/Cargo.toml`](../../../Cargo.toml), only 4 zomes are active in the current workspace.** Only 1 folder (`memory_coordinator/`) remains on disk as an excluded reference stub; the other 5 legacy `hdk 0.3–0.5` zome folders (and sibling DNA `ARF/dnas/infinity_bridge/`) were removed on 2026-12-16 and archived at git tag `archive/legacy-zomes-2026-12-16` (commit `4ba67c0`).

## Active workspace members (4)

These are the four zomes listed in `ARF/Cargo.toml` `[workspace] members`. They inherit `hdi = "=0.7.1"` / `hdk = "=0.6.1"` from the workspace and pack into [`workdir/rose_forest.dna`](../workdir/) → [`ARF/workdir/rose_forest.happ`](../../../workdir/).

| Folder | DNA zome name | Layer | Doc |
|---|---|---|---|
| [`integrity/`](integrity/) | `rose_forest_integrity` | Integrity (substrate) | [README](integrity/README.md) — RoseNode + KnowledgeEdge + KnowledgeTriple + BudgetEntry + ThoughtCredential validation; 15/15 native unit tests |
| [`coordinator/`](coordinator/) | `rose_forest` | Coordinator | [README](coordinator/README.md) — 9 externs (add_knowledge, vector_search, link_edge, budget_status, create_thought_credential, assert_triple, query_triples, get_triple_record, get_predicates) + RU budget + ontology dispatch + vector ops (8/8 tests) |
| [`consent_integrity/`](consent_integrity/) | `consent_integrity` | Integrity (substrate) | [README](consent_integrity/README.md) — ConsentPayload + ConsentDecision per [ADR-12](../../../../docs/adr/ADR-12-consent-gate-protocol.md); 15/15 native unit tests |
| [`consent_coordinator/`](consent_coordinator/) | `consent` | Coordinator | [README](consent_coordinator/README.md) — 5 externs wrapping consent_integrity + cross-entry `scope_granted ⊆ consent_scope` check; 2/2 native unit tests |

## Excluded reference stub (1)

| Folder | Original intent | Status | Note |
|---|---|---|---|
| [`memory_coordinator/`](memory_coordinator/) | Persistent memory coordinator (Layer 1) | Excluded | References archived `../ontology_integrity` (available at tag `archive/legacy-zomes-2026-12-16`); pending M14 Gate 2b/8 evaluation |

## Retired pre-migration zomes (archived at `archive/legacy-zomes-2026-12-16`)

These legacy `hdk 0.3–0.5` folders were removed from the active tree on 2026-12-16 and preserved at git tag `archive/legacy-zomes-2026-12-16` (commit `4ba67c0`):

| Archived folder | Original intent | Disposition |
|---|---|---|
| `hrea_integrity/` | hREA economic-coordination integrity | Retired in favor of composing upstream hREA 0.5 as a separate DNA role (M14 Gate 8) |
| `hrea_coordinator/` | hREA coordinator | Retired in favor of upstream hREA 0.5 |
| `identity_integrity/` | KERI/ACDC identity integrity | Retired in favor of AD4M 0.13.x `did:key` identity |
| `identity_coordinator/` | Identity coordinator | Retired in favor of AD4M 0.13.x `did:key` identity |
| `ontology_integrity/` | Standalone ontology integrity (38 unit tests, `2,393` lines) | Active `rose_forest_integrity` currently carries only the 15-predicate allow-list; disposition (port to `0.7.1` vs move to AD4M SHACL) is tracked in **M14 Gate 2b** |

The sibling folder `ARF/dnas/infinity_bridge/` (separate DNA) is similarly retired and preserved at tag `archive/legacy-zomes-2026-12-16`.

## Why the split

Linking two integrity crates into one coordinator produced duplicate Holochain export symbols (the `validate` extern collides). Each integrity zome therefore gets its own coordinator dependency. That's why `consent_coordinator` exists as a separate folder rather than being absorbed into `coordinator`.

## Building + packing

From a holonix `main-0.6` dev shell (WSL on Windows):

```sh
cd FLOSS/ARF
cargo build --release --target wasm32-unknown-unknown   # ~38s incremental, ~5min cold
hc dna pack dnas/rose_forest/workdir/                    # emits rose_forest.dna (~2.0 MB)
hc app pack workdir/                                     # emits rose_forest.happ (~2.0 MB)
```

DNA manifest: [`workdir/dna.yaml`](../workdir/) (manifest_version `"0"`, `path:` fields per holochain 0.6 schema).
hApp manifest: [`../../workdir/happ.yaml`](../../../workdir/happ.yaml).

## Native unit tests

```sh
cargo test --manifest-path ARF/Cargo.toml   # 40/40 pass total
cargo test -p consent_integrity             # 15/15 pass
cargo test -p rose_forest                   # 8/8 pass (vector_ops)
cargo test -p rose_forest_integrity         # 15/15 pass
cargo test -p consent                       # 2/2 pass
```

## Holochain integration tests

End-to-end Holochain tests live in **Rust Sweettest** at [`ARF/tests/sweettest/`](../../../tests/sweettest/) (`consent_zome_test.rs` `2/2` pass in CI run `40309775509`). JS Tryorama was retired on 2026-07-03 (archived at tag `archive/tryorama-suite-2026-09-05`, removed from tree 2026-12-16). Full `0.6 -> 0.7.1` migration and Sweettest substrate-bridge validation are tracked in [`docs/superpowers/plans/2026-05-26-holochain-0.7-migration.md`](../../../../docs/superpowers/plans/2026-05-26-holochain-0.7-migration.md) (M14).

## Cross-refs

- Substrate architecture: [`docs/architecture/HOLISTIC_ARCHITECTURE.md`](../../../../docs/architecture/HOLISTIC_ARCHITECTURE.md)
- Symbolic-first design: [`ARF/SYMBOLIC_FIRST_CORE.md`](../../../SYMBOLIC_FIRST_CORE.md)
- ADRs: [`ADR-2 Holochain Substrate`](../../../../docs/adr/ADR-2-holochain-substrate.md), [`ADR-12 Consent Gate`](../../../../docs/adr/ADR-12-consent-gate-protocol.md), [`ADR-Suite v2.0`](../../../../docs/adr/FLOSSI0ULLK-ADR-Suite-v2.0.md)
- Specs: [`docs/specs/`](../../../../docs/specs/) (rose-node, knowledge-edge, knowledge-triple, budget-entry, consent-payload, provenance-packet, etc.)
- MVP plan: [`MVP_PLAN.md`](../../../../MVP_PLAN.md)
