# ADR-18: Prior-Art & Reuse Gate (before_build_check, enforced)

```yaml
adr: 18
title: "Prior-Art & Reuse Gate — adopt/extend/compose/build evidence, fail-closed"
decision_status: "Accepted (operator-approved 2026-07-16: shape B+C, 120-day window)"
truth_status: "Specified; --check enforcement Verified on landing"
friction: "Low (Tier 1: one JSON block) / Medium (Tier 2: adversarial review)"
date: "2026-07-16"
generator: "claude-fable-5"
supersedes: []
relates_to: ["ADR-4 (SDD)", "ADR-10 (consensus gateway)", "ADR-17 (open-review field convention)", "D7 spec_gate 2026-06-12"]
design_record: "docs/research/intake_raw/2026-08-10-root/reports/2026-07-16-prior-art-reuse-gate-design-proposal.md (relocated from workspace root 2026-08-10) + .toilet/2026-07-16-prior-art-reuse-gate-continuation.md (Codex packet, still in .toilet pending a later intake pass)"
```

## Context

The reuse principle ("search before building") existed in three unenforced forms: spec_gate (D7), SDD constitutional gates, and the `before_build_check` concept. PR38 demonstrated the cost of non-enforcement: a working bespoke preservation capsule built in territory plausibly covered by BagIt/OCFL/restic/in-toto. Repo history (ADR-1/RFC-001: KERI/AD4M/hREA built too early) shows this is a recurring failure mode, second only to doc-explosion.

## Decision

Unify and enforce, adding no new machinery:

1. **Evidence (Tier 1):** spec-registry entries may carry `"tier": 1|2`; tiered entries must carry a `reuse` block (schema: `docs/specs/reuse-gate.schema.json`) recording capability, dated search, candidates with per-claim truth status, an adopt→extend→compose→build verdict (adopt is default; burden of proof increases rightward), and a testable irreducible delta.
2. **Enforcement:** `spec_gate.py --check` fails closed on missing/stale/invalid blocks (120-day evidence window). Advisory (never-blocking) runtime path rides the existing `hook_post_write` → `advisory_note()` wiring.
3. **Review (Tier 2):** architecture-class work (needs-an-ADR heuristic) additionally requires adversarial reuse review under `docs/governance/manual-review-protocol-v1.0.md`: two to four reviewers, each on a different harness, excluding the author's. `compose`/`build` verdicts require ≥1 direct probe; unprobed incompatibility claims cannot justify `build`. *(Amended 2026-12-18, see below.)*
4. **Emergency exception:** `"emergency": true` downgrades to a warning; the gate fires at promotion/generalization, never at preserve-first action.
5. **Guideline loop:** the search protocol and Reinvention Risk Register in `reuse-gate.spec.md` are ACON-style natural-language-optimizable guidelines; every gate miss becomes a failure trace that refines them.

## Consequences

- PR38/`salvage_spine` generalization is Tier 2 pending; blocking probe: restic on Windows (authorized, not yet run). Retrospective audit recorded as gate-miss trace #1 in the spec.
- The gate retires to a plain checklist if its falsifiers fire (<5 uses in ~6 months, verdict-changed rate ≈ 0, record cost >10% of implementation effort, or hook logs show search-first is already reliable).
- Prime directive preserved: the gate is symbolic validation (JSON + date arithmetic in spec_gate); LLM reviewers assist and dissent but do not decide — `--check` does.

## Amendment 2026-12-18: review rule

Operator decision, 2026-12-18. Decision 3 originally sent Tier 2 reviews to the consensus gateway's `reuse-review` voter profile (three surfaces, three families), and `spec_gate.py` enforced three surfaces and four families. The gateway is disabled in every harness, and the manual review protocol counts harnesses, because a model's access to tools and sources separates reviewers more than its name does. The protocol's rule now applies here, in `reuse-gate.spec.md`, in the schema and in the gate. Three later reviews (Hermes, OpenCode and Codex, 2026-12-18) showed the first version of this change accepted invented reviews, so a review now has to name known harnesses, exclude the author's, approve, and point to a pinned record that names the artifact and its hash. Five older reviews stay valid, each pinned by content.

## Compliance note

This ADR and the reuse-gate spec/schema are themselves registered in spec-registry.json; the spec carries the gate's own reuse block (verdict: `extend` — extending spec_gate rather than building new machinery).
