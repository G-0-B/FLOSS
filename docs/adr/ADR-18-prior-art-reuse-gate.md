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

- PR38/`salvage_spine` generalization is Tier 2 pending; blocking probe: restic on Windows, whose file backup and restore passed on 2026-07-16. That does not cover the Git parts, which are not probed (`spec-registry.json`). Retrospective audit recorded as gate-miss trace #1 in the spec.
- The gate is judged by whether a test calls the candidate, or a failing test of the need is in the tree. *(Changed 2026-12-24, see below. It was: the gate retires if there are fewer than 5 uses in about 6 months, verdicts almost never change, records cost more than 10% of the work, or hook logs show that agents already search first.)*
- Prime directive preserved: the gate is symbolic validation (JSON + date arithmetic in spec_gate); LLM reviewers assist and dissent but do not decide — `--check` does.

## Amendment 2026-12-18: review rule

Operator decision, 2026-12-18. Decision 3 originally sent Tier 2 reviews to the consensus gateway's `reuse-review` voter profile (three surfaces, three families), and `spec_gate.py` enforced three surfaces and four families. The gateway is disabled in every harness, and the manual review protocol counts harnesses, because a model's access to tools and sources separates reviewers more than its name does. The protocol's rule now applies here, in `reuse-gate.spec.md`, in the schema and in the gate. Three later reviews (Hermes, OpenCode and Codex, 2026-12-18) showed the first version of this change accepted invented reviews, so a review now has to name known harnesses, exclude the author's, approve, and point to a pinned record that names the artifact and its hash. Five older reviews stay valid, each pinned by content.

## Amendment 2026-12-24: what counts as working

Operator decision, accepting RFC-004 (`docs/RFCs/RFC-004-reuse-before-building.md`).

1. "Verdicts changed" is no longer the measure. The new one: a test calls the candidate, or a failing test of the need is in the tree.
2. This is stated, not checked. `spec_gate.py` does not look for it until the review.
3. The records, the 120-day limit, the review rule and the register stay until then.
4. The review is on 2027-02-15, or sooner if RFC-004 points 4 or 5 fail or both pass. It replaces the one due about 2027-01-16.

A CI job, a commit hook and a wider gate (pull requests 91 and 92) are not now.

## Amendment 2026-12-28: "was it tried?" in place of an expiry

Operator decision, from the review that amendment 2026-12-24 set, held early because RFC-004's matching test failed. The operator's reason: the records "only never changed a verdict because we didnt do anything with them". Of 67 outside candidates in the records, 36 were marked as never tried.

Three candidates were then dealt with on one written need each. Lychee took over the finding of links in `scripts/lint_repo_links.py`. `dibs` covered `packages/computer_use_gateway`, which had been used once and is removed; `dibs` is the first to try if agents ever share the desktop. `git merge-file` failed, and `tests/test_surface_write_guard.py` shows why.

1. Records no longer expire. `evidence_window_days` is not read any more.
2. A record searched on or after 2026-12-29 that names outside candidates fails `--check` unless one was tried, passed or failed, or all are ruled out by fact: `licence`, `platform` or `gone`.
3. `--check` prints how many outside candidates in the records nobody tried. That is a list of work, not a failure.
4. **Limit:** a record that names no outside candidate passes. The gate cannot see what the author left out.

## Compliance note

This ADR and the reuse-gate spec/schema are themselves registered in spec-registry.json; the spec carries the gate's own reuse block (verdict: `extend` — extending spec_gate rather than building new machinery).
