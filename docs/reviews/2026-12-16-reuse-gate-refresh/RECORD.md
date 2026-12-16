# Reuse Gate Refresh Independent Review Record (2026-12-16)

Four independent model families (`Google Gemini`, `NVIDIA Nemotron`, `DeepSeek`, `OpenAI GPT`) across three distinct surfaces (`Antigravity`, `OpenCode`, `Codex CLI`) independently reviewed the `extend` verdict for `FLOSS/docs/specs/reuse-gate.spec.md` + `FLOSS/scripts/spec_gate.py` and audited the four new Reinvention Risk Register rows (`AD4M`, `Holochain 0.7.1`, `hREA 0.5`, `git update-ref` CAS / `py-filelock` / `coord_claim.py`) plus Gate-Miss Note #2 under ADR-18 adversarial review rules (`docs/governance/manual-review-protocol-v1.0.md`).

All raw receipts and `PACKET.md` are sealed in `C:/~shit/_reuse_probes/returns/reuse-gate-review-2026-12-16/SHA256SUMS.txt`.

## Panel Verdicts & Receipts

| Family | Surface | Reported / Selected Model | Session / Artifact | Verdict | Receipt SHA-256 |
| --- | --- | --- | --- | --- | --- |
| Google Gemini | Antigravity | Gemini 4 Carbon (`antigravity-547310ca`) | `antigravity-gemini.md` | `CONDITIONAL` (supports `extend`) | `95ded2ea76421b476598ad04cab95c50704a44aa59ff2c06712a0b94dea405cb` |
| NVIDIA Nemotron | OpenCode | `opencode/nemotron-3.5-lightning-free` | `ses_2805ef...` / `opencode-nemotron.jsonl` | `SUPPORT` (supports `extend`, `+1 ADOPT`) | `eea44c6ed82588d64d60dfdc02161c062587806aa8ba0da5c33929f5f82df832` |
| DeepSeek | OpenCode | `opencode/deepseek-v4.1-flash-free` | `ses_d7fa2c21bffeEB5O4jH8xAOfbj` / `opencode-deepseek-resume.jsonl` | `CONDITIONAL` (supports `extend` once conditions met) | `9c25b11978943bed361e6d3b813c190c5867e2e41692d8437539d6a643b089f6` |
| OpenAI GPT | Codex CLI | `gpt-6.2-sol` (`--sandbox read-only --ephemeral`) | `codex-gpt.md` | `CONDITIONAL` (supports `extend`; `0 HOLD` until conditions met) | `feeeff6ad01ffcace3c7ba6ad6eb4eb377ec186694da01ad1b32e0690c885a84` |

## Replacement Analysis & Consensus

- **Strongest replacement candidates considered:** `Archgate` (`0.50.0` probed; `0.61.0` latest) and `Conftest / OPA` (`0.71.1` probed). `Conftest / OPA` fails R3 (cannot read/hash arbitrary Markdown files) and R4 (requires an external filesystem walker). `Archgate` is the strongest host replacement, but the `2026-11-16` probe observed `ctx.glob` skipping gitignored files (Run 2) and a malformed ADR header failing open (`pass: true, total: 0, exit 0`, Run 6), plus a 106 MB Bun binary and TypeScript port of 900+ lines of Python stdlib rules. All 4 reviewers confirmed the `extend` verdict survives replacement on the current Python stdlib + `hook_post_write.py` contract.
- **Conditions addressed before landing:**
  1. Reconciled `docs/specs/reuse-gate.spec.md` §Tier-2 review (`3` families prose vs `scripts/spec_gate.py`'s `REVIEWER_MIN_SURFACES = 3` / `REVIEWER_MIN_FAMILIES = 4`).
  2. Tightened the 4 new Reinvention Risk Register rows: pinned AD4M to `0.13.1-staging.11 @ 0b833087` + Oxigraph fallback + pending `ADR-7` CAL-1.0 review; noted Holochain `0.7.2` upstream recommendation alongside `0.7.1` pairing; downgraded `hREA 0.5` to `Specified` candidate compose (unprobed, gated on M14 `0.7.1`, `sprout` `Apache-2.0` default-branch LICENSE, `update_rea_economic_event` silent-discard caveat); rewrote the lease row FOSS-first (`git update-ref` CAS vs `py-filelock 3.18.0` lifetime split per `file-locking.spec.md`) with `coord_claim.py` as verified `compose`.
  3. Fixed Gate-Miss Note #2 citations (`docs/research/2026-05-09-ad4m-coasys-audit-delta.md` §§B–C + 2026-11-15 refresh; qualified `scripts/epistemic/` as untracked in main/feature branch; preserved `receipt_verifier.py` and `coord_claim.py` as custom residual deltas).
  4. Added this `RECORD.md` + `spec-registry.json` `reviewer` object prior to clearing `REVIEWER_GRANDFATHERED = {}`.

## Preserved Dissent & Unresolved Follow-Ups

- **Archgate `0.61.0` parity (`DeepSeek` & `OpenAI GPT`):** `0.61.0` has not been re-probed against the two `0.50.0` defects (ignored-file walk and malformed-header fail-open); keep the `extend` choice bounded by a fresh `0.61.0` parity probe or an explicit cost/no-new-machinery decision before the next 120-day refresh (`2027-03-28`).
- **Cited probe paths on trunk (`DeepSeek`):** `b87a83da:docs/reviews/2026-11-16-reuse-gate-review/{conftest,archgate}-probe/PROBE.md` reside on `chore/gate-packages-dnas-workflows-manifests` (`b87a83d`), not yet merged into this branch's history (`git show b87a83da:...` resolves them).
- **hREA `0.5` & multi-host leases (`Antigravity` & `OpenAI GPT`):** `hREA 0.5` release-tag license and cross-DNA compatibility remain unprobed until M14 `0.7.1`; `coord_claim.py` remains strictly host-local.
