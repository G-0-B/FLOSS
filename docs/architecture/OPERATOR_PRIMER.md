# FLOSSI0ULLK Operator Primer

```yaml
id: "flossi0ullk-operator-primer"
version: "0.3.0"
kind: "operator_primer"
status: "adopted"  # lifecycle axis, root core section 4
updated: "2026-11-24"
# No document-level truth status: truth status belongs on each capability row in Current State (root core section 4).
evidence_sources:
  - "INDEX.md"
  - "FLOSS/docs/architecture/RUNTIME_SURFACES.md"
  - "FLOSS/docs/architecture/HOLISTIC_ARCHITECTURE.md"
  - "FLOSS/docs/architecture/METAHARNESS_OPERATING_MODEL.md"
  - "FLOSS/docs/specs/heartbeat-runtime-budget.spec.md"
  - "FLOSS/docs/specs/phase0-substrate-bridge.spec.md"
  - "FLOSS/docs/specs/reasoning-ensemble-router.spec.md"
  - "FLOSS/docs/specs/reasoning-ensemble-synthesizer.spec.md"
  - "FLOSS/docs/specs/reasoning-ensemble-mcp.spec.md"
  - "FLOSS/docs/specs/consent-payload.spec.md"
  - "FLOSS/docs/adr/ADR-12-consent-gate-protocol.md"
  - "FLOSS/docs/research/2026-05-15-working-todo-list.md"
```

## What This Is

FLOSSI0ULLK is a decentralized knowledge commons and coordination substrate.
The short practical version:

- Holochain is the intended truth/provenance substrate.
- Rust integrity zomes and schemas validate load-bearing claims.
- LLMs assist with search, synthesis, formatting, critique, and proposal work.
- Multi-model consensus records decisions, but does not become an authority.
- Shared context, memory, skills, hooks, and MCP servers keep agents aligned.

The project is not "an AI chat app." It is an attempt to make multi-agent,
human-authored, consent-aware coordination durable enough that humans and models
can build on the same state without constantly rediscovering the same context.

## Current State

Use this as the default phase correction:

| Area | Status | Meaning |
|---|---|---|
| MVP Phase 0 substrate viability | Partially verified | DNA/WASM compile/pack and native ontology unit tests passed per `FLOSS/MVP_PLAN.md`; JS Tryorama end-to-end integration did NOT pass on `hc 0.6.1` and was deprecated 2026-07-03 in favor of **Rust Sweettest** (CI run `40309775509` passed 2/2 consent Sweettest scenarios on `be80224` on 2026-10-26; `decision_action_hash` resolution remains unimplemented). |
| Orchestration substrate bridge | Specified | Proof gate: publish, provenance, independent verify, query, fork-visible conflict, no privileged verifier. Active focus has shifted to ADR-17 (KnowledgeTriple contract reconciliation) as the Phase 1 primary deliverable; substrate-bridge validation remains a standing gate. |
| Local consensus gateway | Verified at module level | ADR-10 / `ADR-MCP-ORCHESTRATOR`; analog votes, source-chain append, passive router. |
| Heartbeat automation | Specified; not running (observed 2026-11-24: no STOP file, last real tick in `ticks.log` and `daily_state.json` 2026-07-29; `[ok] probe` lines are test writes, not ticks) | Resumed 2026-05-26 after the STOP file was removed after spec↔code reconciliation (5/5 defaults verified, `test_heartbeat_budget.py` 7/7). Runs as a user-session process (`MSI\kalis`), NOT LocalSystem — LocalSystem lacks user-site packages, `.env`, and `~/.floss_agent` access (verified again 2026-07-07). Check posture: STOP file presence + `daily_state.json` date + `ticks.log` tail. Service runner still pending; see working-todo §A.1 Servy recipe. |
| Reasoning ensemble | Specified prototype | Router, Synthesizer, and MCP wrapper exist; specs were retrofitted after code and now bind future changes. |
| Consent gate | Specified (implementation-backed draft) | ADR-12 stub, JSON schema, Holochain entry types, consent coordinator, DNA wiring, Rust unit tests, static wiring tests, release WASMs, hApp packing, and consent scenarios exist; action-time gating remains pending before Substrate-class ratification. (e2e via **Rust Sweettest** per directive 2026-07-03; JS Tryorama deprecated.) |

If another file says "Phase 0 Tryorama is still the blocker," treat it as
evidence drift unless it explicitly distinguishes the separate orchestration
substrate-bridge validation.

## Mental Model

There are four operational planes:

| Plane | What belongs there | Examples |
|---|---|---|
| Canon | Human-reviewable project truth | `INDEX.md`, ADRs, specs, architecture docs, shared manifests |
| Runtime | Local automation and traces | `.agent-surface/`, heartbeat logs, poll drafts, activity log |
| Source chain | Durable decision evidence | claims, votes, decisions under `~/.floss_agent/.../source_chain/` |
| Reference | External background material | `_reference/`, external papers, fork harvest drafts |

Do not promote runtime output into canon just because a model produced it. Canon
changes need an explicit doc/spec/ADR update and, when load-bearing, a consensus
claim or other provenance pointer.

## How To Start A Session

1. Read `.agent-surface/context/CONTEXT_L0.md`.
2. Read `.agent-surface/context/RESUMPTION.md`.
3. Read `.agent-surface/memory/AGENT_MEMORY.md` if the task has project history.
4. If the task touches runtime, read `FLOSS/docs/architecture/RUNTIME_SURFACES.md`.
5. If the task changes behavior, read the relevant spec in `FLOSS/docs/specs/`.
6. If there is no relevant spec, write the spec before changing behavior.

For routed context:

```powershell
python C:\~shit\FLOSS\scripts\context_router.py "what I am about to do" --format markdown --limit 4
```

## How To Use The System

Use the cheapest surface that can do the job:

| Need | Use |
|---|---|
| Current status | `.agent-surface/context/RESUMPTION.md` and the per-session open-items records linked from the workspace root `INDEX.md` |
| Human-readable runtime map | `FLOSS/docs/architecture/RUNTIME_SURFACES.md` |
| Project architecture | `FLOSS/docs/architecture/HOLISTIC_ARCHITECTURE.md` |
| Operating model | `FLOSS/docs/architecture/METAHARNESS_OPERATING_MODEL.md` |
| Decision history | `FLOSS/docs/adr/INDEX.md` (v2.2.0, 2026-07-16 — see `INDEX.md` for ADR-0..20) |
| Shared memory | `FLOSS/docs/agent-memory/MEMORY.md` |
| Agent-native projections | generated from shared manifests, not edited directly |
| Consensus decisions | `flossiullk-consensus` MCP / source-chain files |
| Reasoning debate | `flossiullk-reasoning-ensemble` MCP or reasoning-ensemble skill |

The heartbeat is a composer, not a manager. The consensus gateway is a router,
not a judge. The reasoning ensemble is a thinking aid, not a canonicalizer.

## Emergency Controls

Heartbeat stop file:

```powershell
New-Item -Path C:\~shit\.agent-surface\heartbeat\STOP -Force
```

Resume only when the budget posture is intentional:

```powershell
Remove-Item -LiteralPath C:\~shit\.agent-surface\heartbeat\STOP
python C:\~shit\FLOSS\scripts\heartbeat.py --once
```

Inspect current runtime state:

```powershell
Get-Content C:\~shit\.agent-surface\context\RESUMPTION.md
Get-Content C:\~shit\.agent-surface\heartbeat\daily_state.json
Get-Content C:\~shit\.agent-surface\heartbeat\poll_state.json
Get-Content C:\~shit\.agent-surface\activity.jsonl -Tail 20
```

Routine heartbeat consensus should use `balanced`. `diverse-max` is intentional
spend for important checks, not a default health pulse.

## Change Discipline

For runtime or architecture behavior:

1. Update or create the spec.
2. Add a failing test when code behavior is involved.
3. Implement the smallest scoped change.
4. Run focused tests.
5. Regenerate shared projections if manifests changed.
6. Record provenance in the per-session open-items record or activity log.
7. Update `INDEX.md` when a canonical entry point changes.

Retrofitted specs are acceptable as debt repayment, but future changes should
not repeat the code-first sequence unless explicitly marked as emergency work.

## What Not To Do

- Do not restart old MVP Phase 0 Tryorama work as if it is the active gate.
- Do not toggle the heartbeat STOP file without checking the current budget posture (`daily_state.json`, staging queue depth) — STOP/resume decisions are intentional, not exploratory.
- Do not run the heartbeat as LocalSystem or any non-`kalis` account; it silently loses litellm, `.env`, and `~/.floss_agent` (2026-05-16 Servy incident, re-verified 2026-07-07).
- Do not run two heartbeat loop instances concurrently.
- Do not run `diverse-max` repeatedly from heartbeat without a changed slate.
- Do not edit generated projections when a canonical manifest can be changed.
- Do not treat model agreement as truth without schema, substrate, or provenance.
- Do not promote fork harvest drafts just to make the ledger bigger.
- Do not rewrite ADR evidence drift silently; reconcile it explicitly.

## Current Best Next Moves

As of 2026-07-08, high-leverage work is:

1. **ADR-17 KnowledgeTriple contract reconciliation** — the Phase 1 primary deliverable. `valid_context`/`known_failures`/`expiry_or_retest_date` fields have been successfully implemented and landed. Pending: Land D1/D2 gates (signed-gradient confidence, enum-now/URI-later predicates).
2. **ADR-12 action-time governed-pattern enforcement**, then harden DID/header binding; gate Substrate-class ratification on Sweettest e2e + cross-frame validation.
3. **spec_gate adoption** (`FLOSS/scripts/spec_gate.py` + `docs/specs/spec-registry.json`) — the D7 "−1 layer" spec-gate is built; wire it into routine change discipline so artifacts are spec'd before they're built.
4. **Sweettest migration** — port deprecated `ARF/tests/tryorama/*.test.ts` scenarios to Rust Sweettest (in-process conductor; sidesteps hc 0.6.1 pairing gap).
5. **Synthesis budget decision** — the `autonomous_synthesis` 900s timeout (pathologically large files like `Holistic_Vision.md` = 932 KB → ~78 chunks) needs a policy call: raise timeout, cap chunks-per-file, or disable until the 17 staged drafts are triaged.

When in doubt, slow down at the canon boundary. Fast iteration belongs in Plane A;
promotion belongs behind specs, tests, provenance, and consent.
