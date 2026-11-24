---
id: project-truth-label-canon
type: project
created: '2026-05-18'
updated: '2026-11-24'
status: active
applies_to:
- any-agent
source: legacy_claude_memory
legacy_filename: project_truth_label_canon.md
title: Truth status is one status axis, for capability claims only
legacy_description: ✅ Verified / ⚠️ Specified / 🔮 Aspirational / ❌ Unverified label
  capability claims; Blocked is a gate result, not a truth label (root core section 4)
origin_session_id: 567c823f-3cba-4d75-866d-600bd4286e6f
---

Truth status labels **capability claims**: what is built, tested or designed. It is one of the separate status axes in the root core (`INSTRUCTIONS_distilled_superceding_all_prior.md` section 4, synced into root `AGENTS.md` / `CLAUDE.md`). No single label fits every state.

- ✅ **Verified**: predicate + ref + evidence (what was run, on which `repo@branch/commit`, with what output).
- ⚠️ **Specified**: designed and documented; not yet built or validated.
- 🔮 **Aspirational**: intended direction; no spec or implementation.
- ❌ **Unverified**: lacks evidence or attribution; do not cite.

The other axes, each with its own vocabulary:
- **Observation**: `ref` + `observed_at` + claim ceiling (`supports` vs `does_not_establish`).
- **Lifecycle** (documents, decisions): proposed / adopted / superseded / refuted / retired.
- **Gate / decision**: PASS / FAIL / BLOCKED / UNKNOWN, and +1 / 0 / -1.
- **Analog votes** (ADR-10): within `[-0.999, +0.999]`.
- **Actions** (core section 2.3): planned / attempted / performed / verified; missing output is `attempted; outcome unknown`.

**Why:** Prior architecture docs blurred "designed" and "running", so the Spine v0.5 scheme forced honesty about what is built. The 2026-05 version of this entry then over-extended it: it merged "Unverified / Blocked" into one label and said to label every load-bearing claim. That put gate results (Rose Forest DNA "❌ Blocked"), document lifecycle (a Kernel marked `truth_status: "verified"` for being in use) and write outcomes into truth labels. The operator corrected this on 2026-11-24: truth status "obviously cant actually be applicable to every state".

**How to apply:**
- Put a truth label on capability claims only. Label a blocked check with the gate axis, a document's standing with lifecycle, an observation with its ref and time.
- Treat an unlabelled capability claim as Specified at best until verified.
- Don't upgrade Specified to Verified, or Aspirational to Specified, without a test record or ADR.

**Open governance question:** scheme selection (Spine emoji set vs the claim-level `[V]/[S]/[A]/[U]` variant attributed to a "Context Continuation Artifact v0.2.0" that is not on disk) is deferred to a governance ADR. An outstanding critique flagged by another model should be read before that ADR lands. Until then the root core's section 4 is the working set (`INDEX.md`, truth-label section).
