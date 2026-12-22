# Changelog

## 0.3.10

- Route upload-only reviews through their assignment and delivery index. Pin any discovery document used as evidence.

## 0.3.9 — 2026-12-14

- Added the Git Bash path rule: native programs take `C:/~shit/...`, never
  `/c/~shit/...` (observation 0105).
- The prior-work rule names `./scripts/prior_work_search.py` and its exit 2
  (observation 0063).
- Drafted at the operator's instruction (review 2026-12-04, D6) as 0.3.8 on
  `c64b59a`; re-cut here because `ef71db5` took 0.3.8.

## 0.3.8 — 2026-12-12

- Step 2.6 no longer counts model families as independent votes (observation 0112,
  operator-approved 2026-12-12). `CONSENSUS` now needs three successful attempts
  through distinct harnesses, each meeting a stated quality floor; families are a
  redundancy proxy only. Without a floor, or with fewer than three attempts meeting
  it, the disposition is `SINGLE STRONG REVIEWER PREFERRED` or `BLOCKED`. Sources:
  `docs/research/2026-08-26-ensemble-aggregation-prior-art.md` finding 1 and its
  2026-12-09 delta; `docs/governance/manual-review-protocol-v1.0.md` (the harness is
  the unit of independence). The output skeleton records harness and tool access per
  attempt, the quality floor, and the new disposition.

## 0.3.7 — 2026-12-01

- Added "Working rules from observations" (open observations 0063, 0067, 0068, 0070,
  0075, 0076, 0078, 0082, 0086, 0087). Drafted 2026-12-01; trimmed in operator review
  2026-12-03 to drop rules the shared core already states (0079, 0080, 0085, 0090 and
  0091 are carried by the core or by the skill where the mistake happens). Rules
  marked "barrier owed" have failed while written down before; their observations
  stay open until a hook, lint or script exists.

## 0.3.6 — 2026-12-01

- Step 0 resolves the main checkout when run from a worktree of the root repo
  (probe was present, cwd was wrong).
- Added Step 0.5 plan intake for pasted or foreign-agent plans.
- Evidence envelope allows one commit line per repository.
- Ref identity (branch, HEAD, ahead/behind the remote default) is part of freshness.
- Source: the 2026-10-12 and 2026-11-06 observation reviews (archived observations
  33, 45, 48), staged then and ported onto the corpus on 2026-12-01.

## 0.3.5 — 2026-11-24

- Truth status is for capability claims only (root core section 4, operator
  correction 2026-11-24). The truth-status slot offers `❌ Unverified` instead of
  `❌ Blocked`; durable writes are recorded on the action axis (verified /
  performed / attempted; outcome unknown / failed) instead of Verified/Blocked.

## 0.3.4 — 2026-07-30

- Split classification hygiene into required project-input and documentation-example
  slots after injected pressure testing found a combined alternative omitted
  explicit Quick Start exclusion.

## 0.3.3 — 2026-07-30

- Added required Fact/Inference/Unknown and durable-write disposition slots to the
  mandatory response skeleton.
- Tightened nonzero-exit classification: absent output is `Unknown pending output`;
  expected check/drift requires observed output.

## 0.3.2 — 2026-07-30

- Moved the evidence, classification, and OmniRoute attempt/disposition templates
  into a mandatory high-salience response skeleton.
- Completion and any user-facing conclusion now depend on filled slots, including a
  disposition when requests are prohibited.

## 0.3.1 — 2026-07-30

- Refactored operational and OmniRoute guidance into required output slots after
  post-edit tests showed incomplete evidence envelopes and attempt/disposition
  records.
- Added compact nonzero-exit and documentation-example classification hygiene.

## 0.3.0 — 2026-07-30

- Added compact operational-claim contracts: functional-path probes,
  Fact/Inference/Unknown separation, complete evidence envelopes, durable-write
  readback, and manual OmniRoute fallback with attempt preservation, analog-vote
  validation, verified-provider distinction, and human `CONFLICT` escalation.

## 0.2.0 — 2026-04-22

### Added
- `./scripts/orient_probe.py` — deterministic, stdlib-only, no-mutation probe script that emits a markdown (or JSON) orientation packet. Tested against happy, lock-present, cold-start, and JSON-mode paths.
- `references/entry-points.md` — the canonical-entry-point map referenced by v0.1.0 but not previously shipped.
- Step 0 probe as mandatory prelude to any canonical read.
- Token-budget tiers (T0/T1/T2/T3) with explicit caps.
- Failure ladder — per-artifact fallbacks when canonical files are missing.
- Manual probe ladder — shell-only fallback when `orient_probe.py` itself is absent.
- Self-audit checklist — five questions to answer before closing any task.

### Changed
- Tightened the Rules section: added "No broad opens", "Probe before read", and explicit ADR-gate on architecture/governance edits.
- Recast "load files in order" as "stop at the lowest tier that answers the task."

### Rationale
v0.1.0 was a checklist; an agent following it had to attempt-then-recover because nothing in the skill verified canonical files were present. That violated the skill's own stated purpose ("without spraying tokens"). v0.2.0 makes the probe step mandatory and deterministic, so token spend is known before any canon is read.

### Known gaps
- `[VERIFY]` tags in `references/entry-points.md` mark paths inferred from the skill's declarations and workspace conventions. Should be confirmed against the live repo.
- The probe assumes `context_router.py`'s interface is `python context_router.py <query> --format markdown --limit N`. If the real signature differs, adjust `try_router()`.
- Staleness threshold for L0 is hard-coded at 14 days. Move to a config file if multiple canons need different thresholds.
