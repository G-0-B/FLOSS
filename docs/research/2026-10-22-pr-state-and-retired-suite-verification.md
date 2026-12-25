# Verification record — PR state, retired-suite coverage and merge-rule facts, 2026-10-22

**Kind:** evidence record. Plane A. Promotes nothing to canon and changes no code.
**Observed:** 2026-10-22T13:22:05Z to 2026-10-22T13:28:08Z.
**Verifier:** Claude (`claude-sonnet-5-5`), at the operator's request.
**Re-verifies:** findings I stated in conversation on 2026-10-12, which were never committed anywhere. Builds on `docs/research/2026-09-06-consent-anchor-lane-a-probe.md` and `docs/adr/ADR-20-provenance-validator-reconciliation.md`.
**Truth labels:** ✅ Verified (a command is given; re-run it rather than trust this page) / ⚠️ Inferred or specified / ❌ Blocked.
**Status words:** CONFIRMED (still true), CHANGED (was true, no longer), SUPERSEDED (made moot by later work), CORRECTED (my 2026-10-12 statement was wrong), NEW, OPERATOR-ATTESTED (rests on the operator's word; not independently verifiable from here).

## 0. Tested state and method

| | |
|---|---|
| Host / tools | MINGW64 (Git Bash on Windows 11); git 2.54.0.windows.1; gh 2.89.0; Python 3.13.1 |
| `origin/main` | `be802243024938219954eff9492363ba9ba2710a`, 2026-10-13T23:04:06-07:00, merge of #61 |
| FLOSS checkout | branch `feat/coordination-room` @ `c11ad67`; 40 tracked files modified, 77 untracked; **7 local commits not on origin, none made for this record** |
| Root repo | `codex/2026-09-06_Reality_Gate` @ `a4d532f`; no remote configured |
| Method | Every check from 2026-10-12 was re-run against live `origin` after `git fetch --prune --tags`. GitHub facts are live API reads at the observation time. Local-machine facts (the user settings file, the checkout state) are specific to this machine. |

Two traps that bit during this work, recorded so a re-run does not repeat them:

- **Git Bash path mangling.** `git show ref:path` fails under Git Bash on Windows unless `MSYS_NO_PATHCONV=1` is set, and the failure is easy to read as an empty result. Every "none found" below was checked against a positive control (the same command finding something elsewhere) or a non-error exit.
- **Piped exit codes.** A piped `cargo test` reported exit 0 over a failed build on 2026-09-06. No result here depends on a piped exit status.

Operator-supplied fact used once: on 2026-10-22 the operator stated that the Supabase keys in the archive `.env` files are an online builder's very old keys, not theirs (§5.1).

## 1. Headline

1. **PR #61 merged on 2026-10-14**, which makes the documentation I put on PR #64 false in several places (§4.1).
2. **Sweettest ran green on trunk** on 2026-10-19: 12 tests, 95 min 48 s, on `main` @ `be80224` (§3.1).
3. **The stale-bundle weakness I called open on 2026-10-12 is closed** by `d488092` (§3.2).
4. **I overclaimed twice on #64.** The Sweettest suite ports 9 of the retired suite's 54 tests (7 substrate bridge, 2 consent), not "the coverage"; and a code comment I was about to repoint was already false before retirement (§4.3, §4.4).
5. **Nothing guards `main` against secrets or Rust lint regressions yet.** The secret-scan CI and the lint hook each exist on a branch with no PR (§5.2, §5.3).
6. **Eleven corrections to my own 2026-10-12 statements** are listed in §2.

## 2. Corrections to my 2026-10-12 statements

| # | I said | Verified now |
|---|---|---|
| C1 | #64 "also drops the dependabot entry" | `.github/dependabot.yml` on `main` has **no** Tryorama entry, so there is nothing to drop. The Dependabot PRs for the suite directories are probably GitHub security updates, which ignore that file. ⚠️ inferred. |
| C2 | Three dangling references to the deleted suite | **Nine lines in seven files** (§4.2). |
| C3 | The five externs Sweettest never calls are "exactly the 5 extern functions the MVP exit criterion names" | MVP_PLAN item 9 says "all 5 extern functions" without naming them. The match to `add_knowledge`, `vector_search`, `link_edge`, `budget_status`, `create_thought_credential` is my inference from items 3 to 7. ⚠️ |
| C4 | Attributed `get_predicates` to `rose_forest.test.ts` | It was covered by a `triple_ontology.test.ts` conductor test. Sweettest still never calls it. |
| C5 | "Merges now come only via your bypass" | Overstated. Dependabot PRs can be approved by `kalisam` (#67 merged on that approval). PRs *authored* by `kalisam` cannot be self-approved. §3.4. |
| C6 | The suite checks only that WASMs exist, "an open finding" | Superseded by `d488092` (§3.2). |
| C7 | Sweettest evidence was stale against the branch head | Superseded; the merged code was exercised on trunk on 10-19 (§3.1). |
| C8 | `d488092`'s title "suggests" it is the stale-bundle fix; diff unread | Diff now read; it is. |
| C9 | Planned to repoint the cited test for "cross-agent rejection" | The citation was already false (§4.4). Repointing would have preserved a false claim. |
| C10 | The Supabase files as an open credential-exposure item | Operator-attested non-issue (§5.1). |
| C11 | Omitted entirely | The retired `consent_gate` suite had 3 tests; Sweettest ports 2. The missing one is in §4.3. |

## 3. Sweettest and the merge path

### 3.1 Trunk evidence ✅ (NEW)

```bash
gh api repos/G-0-B/FLOSS/actions/runs/39237804328/jobs
gh run view 39237804328 --log | grep -E "running [0-9]+ tests?|test result:"
```

| Run | Event / ref | Commit | Job span (UTC) | Result |
|---|---|---|---|---|
| `34255571655` | `workflow_dispatch` on `codex/sweettest-substrate-bridge` | `de9ea44` | 2026-09-08 17:11:21 to 18:45:31 | consent 2/2 (638 s), substrate 7/7 (1933 s) |
| `39237804328` | `schedule` on `main` | `be80224` | 2026-10-19 10:29:21 to 12:05:09 | 3/3 (0.06 s), consent 2/2 (646 s), substrate 7/7 (1950 s) |

Observations, no interpretation:

- The cron run was created at 10:29:18Z for a schedule of `0 5 * * 1`, 5 h 29 min after the nominal time.
- The job exists on `main` only since #61 merged, so the "weekly" cron could not run it before 2026-10-14.
- The three tests in `src/lib.rs` are offline unit tests of the bundle verifier from `d488092`; the nine conductor tests are the consent and substrate files.
- **No Sweettest job executed between 2026-10-11 (`d488092`) and the merge.** Every run before the merge is a `pull_request` event, which skips the job; the run list since 2026-10-10 contains no `workflow_dispatch` event; and the push-to-`main` run at the merge itself shows the Sweettest job with conclusion `skipped` (run `38520066150`). The first execution of the merged harness was the post-merge cron.

### 3.2 `d488092` closes the stale-bundle finding ✅ (SUPERSEDED)

```bash
git show d488092 -- ARF/tests/sweettest/src/lib.rs
```

It replaces the "four WASMs exist and are nonzero" check with `verify_release_wasms`, which reads each release WASM and fails unless `DnaFile::get_wasm_for_zome(...).code` is byte-identical to it, with a "repack via ./tests/sweettest/run.sh" message. It also changes a hash-construction helper from `from_raw_39` to `from_raw_32`; **I did not analyze that change.** ⚠️

### 3.3 The four Hermes review blockers at `be80224`

| # | Blocker (review filed at `c3efa13`) | Now |
|---|---|---|
| 1 | Gate not enforced anywhere | Job exists and ran green on trunk. **Still advisory**: required checks are Green set, Format, Compile check; Sweettest is not among them. Spec definition-of-done boxes: 5 unchecked, 0 checked. PARTIAL. |
| 2 | `ARF/.cargo/config.toml` mislabelled "test tooling only" | The file's header now cites the upstream guest-build contract. PR-body wording not checked. |
| 3 | Stale bundle passes | Closed by `d488092`. |
| 4 | "`await_consistency` is unbounded" | **Premise refuted.** In the pinned source the function defaults to 60 s (`sweet_consistency.rs:30-36` at `3bdeacc`); `await_consistency_s` takes an explicit timeout. The call is also wrapped in a 300 s `tokio::time::timeout` (`lib.rs:154-156`). Per-test timeouts not checked. |

Hermes' non-blocking items are also closed on `main`: the signature assertion now calls `verify_signature()` (`substrate_bridge_test.rs:73-79`), and the consent negative path inspects Bob's source chain before and after (`consent_zome_test.rs:188,233,242`).

Codex's P1 on #61 ("one-argument `await_consistency` fails to compile, E0061") is a **false positive** ✅: the pinned source takes `cells` only, and the job compiled and ran 12 tests. All 7 of #61's review threads ended resolved; the CodeRabbit finding about unnamed coordinator paths was fixed (both paths are named in the plan at lines 445-446 and 486-490).

### 3.4 Merge rules ✅ (CORRECTED, C5)

```bash
gh api repos/G-0-B/FLOSS/rulesets/9980168
gh pr view <n> --json author,mergedBy,reviewDecision,reviews
```

Ruleset `safety rulez`, enforcement `active`: rules `deletion`, `non_fast_forward`, `pull_request`, `required_status_checks`; one bypass actor, user `37503662` (`kalisam`), mode `always`. Pull-request parameters: 1 required approval, `dismiss_stale_reviews_on_push: true`, `required_review_thread_resolution: false`, `require_last_push_approval: false`. Required checks: Green set (required), Format (cargo fmt --check), Compile check (wasm32). The `copilot_code_review` rule recorded in the 2026-09-02 seam packet is no longer present.

| PR | Author | Approvals | Merged by |
|---|---|---|---|
| #61 | `kalisam` | 0 | `kalisam`, bypass ⚠️ |
| #69 | dependabot | 0 | `kalisam`, bypass ⚠️ |
| #67 | dependabot | 1, by `kalisam` | `kalisam`, normal path |

⚠️ The API does not report bypass use directly. It is inferred from three facts: the ruleset requires one approval, `reviewDecision` was `REVIEW_REQUIRED`, and the PR has no approving review.

All six open `kalisam`-authored PRs (#73, #70, #64, #59, #43, #41) need either the bypass or a second reviewer, because GitHub does not allow self-approval. Because stale reviews are dismissed on push, an approval only helps if it is the last thing that happens.

## 4. Retiring the Tryorama suite (PR #64)

State ✅: open, head `8c92928` (unchanged since 2026-09-16), 26 commits behind `main`, 3 ahead, mergeable, 2 live review threads.

### 4.1 Its documentation is now false ✅ (CHANGED)

```bash
git show origin/chore/retire-tryorama-suite-main:CLAUDE.md | grep -n "no executable Holochain integration coverage\|not yet merged"
git show origin/chore/retire-tryorama-suite-main:MVP_PLAN.md | grep -n "#61\|not yet merged\|Blocked on merging\|not on trunk\|bare .cargo test"
```

Text I wrote on 2026-09-14 says #61 is "open and not yet merged" and that "trunk has no executable Holochain integration coverage" (`CLAUDE.md:83` and `:145-146`). `MVP_PLAN.md` says the replacement "passes on PR #61 (run `34255571655` on `de9ea44`)", is "Blocked on merging PR #61", and has "currently 9 tests". Those were true when written and are **false since 2026-10-14**: `CLAUDE.md:83`, `:145-146`; `MVP_PLAN.md:29`, `:91`, `:135`, `:140`, `:158`, `:170`. Four more lines (`MVP_PLAN.md:154`, `:166`, `:342`, `:432`) cite #61 or the pre-merge run and need rewording; I read these from a keyword grep and did not re-read each in full. The bare-`cargo test` warning at `:166` is obsolete after `d488092`. Merging #64 as it stands would write those statements into `main`.

`main` itself currently contradicts reality the other way: `FLOSS/CLAUDE.md:83` still reports "hApp/Tryorama integration tests pass", `MVP_PLAN.md:90` still carries ✅ for it and `:132` still says "just make the existing ones pass". The old suite is still in the tree.

### 4.2 Dangling references ✅ (CORRECTED, C2)

```bash
git grep -n -I "tests/tryorama\|ts-mocha\|provenance_validation.test\|rose_forest.test.ts" origin/chore/retire-tryorama-suite-main -- ':!*.md' ':!archive/**' ':!docs/research/**' ':!docs/reviews/**'
git grep -n -I "tryorama" origin/chore/retire-tryorama-suite-main -- 'ARF/dnas/**/*.md'
```

| Where | Lines |
|---|---|
| `ARF/dnas/rose_forest/zomes/integrity/src/lib.rs` (Layer 0) | 356 |
| `ARF/dnas/rose_forest/zomes/consent_integrity/src/lib.rs` (Layer 0) | 605 |
| `scripts/backfill_stabilization_provenance.py` | 422, 423 |
| `zomes/README.md`, `consent_coordinator/README.md`, `consent_integrity/README.md`, `coordinator/README.md` | 60; 44; 7 and 79; 76 |

Nine lines in seven files. I did not classify each README line as link versus statement. The two zome files are Layer-0 surfaces; a comment-only edit still needs the operator's authorization. Effect of the backfill script's references on re-run is unverified. ⚠️

### 4.3 Coverage inventory ✅ (CONFIRMED at `be80224`)

```bash
git ls-tree -r --name-only archive/tryorama-suite-2026-09-05 -- ARF/tests/tryorama   # then count ^\s*(test|it)\( per file
git ls-tree -r --name-only origin/main -- ARF/tests/sweettest                          # then count #[(tokio::)?test]
```

Archive tag `archive/tryorama-suite-2026-09-05` is on the remote: tag object `eb4c0d96…`, peeling to commit `96ddf85`.

| Retired suite (54 tests) | Tests | Sweettest on `main` (12 tests) |
|---|---|---|
| `triple_ontology.test.ts` | 14 (7 offline schema, 7 conductor) | |
| `spec_compliance.test.ts` | 13 (10 offline schema, 3 conductor) | |
| `rose_forest.test.ts` | 12 | |
| `substrate_bridge.test.ts` | 7 | `substrate_bridge_test.rs`: 7 |
| `python_roundtrip.test.ts` | 3 | |
| `consent_gate.test.ts` | 3 | `consent_zome_test.rs`: 2 |
| `provenance_validation.test.ts` | 2 | |
| | | `src/lib.rs`: 3 offline unit tests of the bundle verifier |

- **Externs.** The coordinator defines nine. Sweettest calls only `assert_triple`, `query_triples` and `get_triple_record` among them (plus the five consent externs). **Never called: `add_knowledge`, `vector_search`, `link_edge`, `budget_status`, `create_thought_credential`, `get_predicates`.** So at least `rose_forest.test.ts` (12) and `python_roundtrip.test.ts` (3) have no counterpart. The remaining retired conductor tests are not mapped test by test. ⚠️ (C3, C4)
- **One consent test not ported:** "rejects a tourist_observe decision that grants more than ReadOnly scope" (`consent_gate.test.ts:119`). The other two map to Sweettest's two.
- **17 conductor-free schema tests are the only code that exercised the five zome schemas** (`triple_ontology` 7 + `spec_compliance` 10, run against Ajv with no conductor). On #64's branch no code or test references `knowledge-triple`, `rose-node`, `thought-credential`, `budget-entry` or `knowledge-edge` schemas by name; the single hit is prose in `ARF/ADR-N-spec-driven-development.md`. Limit: a loader that globs schemas would not show up in a filename grep. These were never wired into CI (`git grep -i tryorama origin/main -- .github/` is empty). Codex's P2 on #64 ("preserve the offline schema contract tests") is valid. ✅

### 4.4 The cited "cross-agent rejection" test never proved it ✅ (NEW)

`integrity/src/lib.rs:355-356` says cross-agent rejection at the conductor level "is covered by the Tryorama test `provenance_validation.test.ts`". That file's own header says the opposite: the forged-provenance rejection is proven by Rust unit tests in the zome, and the Tryorama file "proves the complementary guarantee" that self-authored writes still commit. It uses one player (`alice`), no `addPlayersWithApps`, and has two positive-path tests. It adds that true end-to-end attacker coverage "would need a test-only 'attacker' extern ... deliberately out of scope".

Sweettest has no author-mismatch rejection test either (keyword search found none; the same search did find the bundle-mismatch message and the orphan-decision assertion, so it was working). ADR-15's two-agent conductor enforcement therefore remains unproven on both the old and new harness. The correct edit to the comment is to remove the claim, not to repoint it.

### 4.5 Dependabot ⚠️

PRs #63 and #54 (`ARF/tests/tryorama/`) and #45 (root `@holochain/tryorama`) target manifests that #64 deletes or edits; #64's branch has no root `package.json` dependency on Tryorama. PR #72 is a new Dependabot cargo update for the **new** `ARF/tests/sweettest` manifest. Closure of the first three on merge is expected but not observed.

## 5. Security and hygiene

### 5.1 Supabase `.env` files in the archive: OPERATOR-ATTESTED, not an issue (C10)

```bash
git ls-tree -r --name-only origin/main | grep -E "(^|/)\.env($|\.)" | grep -v "\.example$"
git show origin/main:<path> | sha256sum     # hashes only; values were never printed
git log --diff-filter=A --format='%h %cs' -- <path>
```

Operator statement: the keys belong to an online builder, are very old, and are not the operator's, so there is no exposure to this project. The repository is **public** (`gh repo view`).

Corroboration, limited to what can be read without handling a secret: `archive/old_project/.env` and `archive/bolt_snapshot_5_4/project/.env` are **byte-identical** (sha256 prefix `5031f123e45f8705`), each holds two non-empty assignments (`VITE_SUPABASE_URL`, `VITE_SUPABASE_ANON_KEY`), and each was added in a single commit, `af544f6` on 2026-03-12, into a directory named for a Bolt snapshot (28 files). This is consistent with the statement; it does not prove third-party origin. **Not checked:** whose project the URL points at, key age, revocation, or row-level-security state. I did not decode or test the keys.

Status moves from "needs action" to informational. One follow-on is real: a secret scanner will flag these files, so the secret-scan CI (§5.2) needs a documented allowlist entry stating that they are third-party keys, otherwise its advisory job reports them on every run.

### 5.2 Secret-scan CI is not on `main` ✅ (CONFIRMED)

Branch `chore/secret-scan-ci` @ `9bfc4c88`, 1 ahead and 28 behind `main`, **0 pull requests from it**, no `secret-scan.yml` or `.gitleaks.toml` on `main`. Nothing scans `main` or any PR for secrets.

### 5.3 Lint hook is not landed ✅ (CONFIRMED)

`hooks/hook_rust_lint.py` (commit `2744578`) exists on `origin/feat/coordination-room` and `origin/feat/semantic-extraction-pipeline`, is absent from `main`, has no PR, and `hook_rust_lint` appears **0** times in `~/.claude/settings.json` (user scope was never applied).

## 6. Open pull requests at observation time

16 open; 6 authored by `kalisam`, 10 by Dependabot. Merged since 2026-10-06: #69, #61. Closed unmerged: #74, #71, #65.

| PR | Base ← head | Head | State | Live threads |
|---|---|---|---|---|
| #73 | `main` ← `fix/windows-replace-retry` (new) | `404e9db` | BLOCKED | 2 of 2 |
| #70 | `reconcile/pr38-salvage-20260817` ← `feat/hooks-antigravity-write-tools` | `158dc8f` | CLEAN, no review | 2 of 2 |
| #64 | `main` ← `chore/retire-tryorama-suite-main` | `8c92928` | BEHIND | 2 of 2 |
| #59 | `feat/preservation-spine-standalone` ← `fix/pr43-unclassified-durability` | `7edd1c8` | DIRTY | 2 of 3 |
| #43 | `main` ← `feat/preservation-spine-standalone` | `9fdbd4e` | BLOCKED | 8 of 51 |
| #41 | `main` ← `reconcile/pr38-salvage-20260817` | `5a2375e` | BEHIND (28 behind, 282 ahead) | 2 of 281 |

"Live" means unresolved and not outdated, counted over all pages of the GraphQL `reviewThreads` connection. Change since 2026-10-12: #41 from 8 live to 2; #43 from 9 to 8; the rest unchanged. #59 is DIRTY because its base (#43) moved. #41 carries my `cell.py` docstring correction (authored as `aee4745`); the corrected text is present at `packages/source_chain/cell.py:82` on its head.

- **#70** ✅ both threads valid. `multi_replace_file_content` is absent from `hooks/` and named in `skill-corpus/.../antigravity-tools.md:17`. `hashline.py` handles only `edit`, `replace`, `write`, `write_file`, `multiedit`, and #70 does not touch it (its files: `hook_post_write.py`, `hook_pre_write.py`, `tests/test_hook_surface_attribution.py`).
- **#41's two live threads** are both Codex P2 on `hooks/hook_post_write.py:121` (Hermes `patch` verification), the same `hashline.py` gap as #70's second thread. One decision about `packages/metacoordinator_mcp/hashline.py`, which is on the do-not-modify-without-authorization list, resolves three threads.
- **#73** is a `kalisam` PR (+188/−1) touching `atomic_replace.py`, `provenance.py` and a test; it does not touch `metacoordinator_mcp`, ADRs or zomes. Threads: Codex wants a package-relative import at `provenance.py:27`; CodeRabbit wants the sharing condition described accurately at `atomic_replace.py:8`. Not assessed further.
- **#43** has 8 live threads, mostly Codex P1 on `preservation_spine`. Not touched this session.

## 7. Documentation drift outside #64

- Root `CLAUDE.md` (root repo, no remote, so #64 cannot reach it): lines 67-69 still instruct `npx ts-mocha ARF/tests/tryorama/*.test.ts`, line 83 still reports integration tests as verified.
- `FLOSS/CLAUDE.md` on `feat/coordination-room`: lines 31, 83 and 166-167 carry the same claims.

## 8. Recommended actions

Ordered by what unblocks the most. "Operator" marks items that need authorization this session does not have.

1. **Rewrite #64's documentation against `main`** (§4.1) and rebase it; the facts to state are #61 merged 2026-10-14, cron green on trunk 2026-10-19, the stale-bundle fix, and that Sweettest is advisory. Within the original task's scope.
2. **Decide on the 17 offline schema tests** (§4.3), the one unported consent test, and the ADR-15 conductor-enforcement gap (§4.4). Porting the schema tests to pytest under `tests/` puts them behind the existing Python green set.
3. **Correct the false comment at `integrity/src/lib.rs:355-356`** by removing the claim. Operator: Layer-0 file.
4. **Land #70's `multi_replace_file_content` fix** in its own files. The `hashline.py` change is the **operator's** decision (§6).
5. **Choose a merge path** for the six `kalisam`-authored PRs: bypass or a second reviewer (§3.4). Push fixes before seeking approval.
6. **Open PRs for `chore/secret-scan-ci` and the lint hook**, with an allowlist entry for the Supabase files (§5.1). Applying the lint hook at user scope is a machine-wide write: **operator**.
7. **Rebase #59 onto #43**, then address #43's eight live threads.
8. **Fix root and `FLOSS` `CLAUDE.md` Tryorama lines** (§7).
9. **Close the superseded Dependabot PRs** (#63, #54, #45) once #64 lands.

## 9. Not verified

- Whose project the Supabase keys belong to, their age and revocation state (operator-attested only).
- Whether the PR #61 body was relabelled after Hermes blocker 2; per-test timeouts in Sweettest.
- Which retired conductor tests beyond the file-level mapping in §4.3 lack a Sweettest counterpart.
- The effect of `from_raw_39` → `from_raw_32` in `d488092`; the behaviour of the backfill script's stale references on re-run.
- Whether #63, #54 and #45 will close automatically on merge (§4.5).
- Content of #43's and #73's threads beyond the first comment of each.
- The seven unpushed commits on this checkout were neither reviewed nor pushed by this session.
