---
name: "flossi0ullk-orient"
description: Use when starting work in the FLOSSI0ULLK workspace, re-orienting after context loss, or deciding which canonical docs and corpora to load first before deeper research or code changes.
version: 0.3.10
---

# FLOSSI0ULLK Orientation

## Mandatory response/output skeleton

For any orientation that returns a user-facing conclusion, emit this skeleton in
order and fill every required slot. Orientation is incomplete, and no user-facing
conclusion may be returned, until these slots are present.

```text
Evidence envelope
cwd: <absolute cwd | Unknown>
commit: <full SHA | not a Git worktree | Unknown>  (one line per repository the conclusion depends on: session worktree, nested FLOSS checkout, remote default branch)
command: <exact command | not run>
output: <relevant observed output | not observed>
truth status (capability claims only): <✅ Verified | ⚠️ Specified | 🔮 Aspirational | ❌ Unverified | Unknown>
falsifier: <specific next observation that would overturn this conclusion>
Fact: <observed artifact or output>
Inference: <conclusion and its assumptions>
Unknown: <not observed or not established>

Classification hygiene
project input: <observed project evidence | none>
documentation examples: <excluded list | none>
exit: <success — observed output | expected check/drift — observed output | failure — observed output | Unknown pending output>

Durable-write disposition
attempted: <attempted | not attempted>
record id: <durable record identity | none | Unknown>
readback command: <exact command | not run>
readback result: <matched identity/content | mismatch | not observed>
action: <verified — readback matched | performed — readback not run | attempted; outcome unknown | failed — readback mismatch>

OmniRoute attempts: <none — requests prohibited/not run | one block per actual request>
OmniRoute attempt (repeat only for each actual request)
attempt: <request identifier>
intended provider / model / family: <catalog target | Unknown>
actual provider / model / family: <response identity | no response | Unknown>
harness / tool access: <harness that ran it; tools used | Unknown>
command or request: <exact invocation | not run>
outcome: <success | failed | partial | not run>
result or error: <observed result/error | not observed>
analog vote: <number | no vote>
vote validation: <valid in [-0.999, +0.999] | invalid | no vote>

OmniRoute disposition
successful attempts: <attempt list; distinct harnesses, and families as redundancy only | none>
quality floor: <stated floor, met by <attempts> | not met by <attempts> | floor Unknown>
failed or partial attempts: <complete attempt-id list | none>
polarization: <configured condition met | not met | threshold Unknown>
disposition: <CONSENSUS | SINGLE STRONG REVIEWER PREFERRED — <reviewer> | BLOCKED | CONFLICT — human resolution>
```

Skipped or prohibited operations fill their slots with `not run`, `none`, and
`Unknown` as applicable; the OmniRoute disposition remains required. Absent command
output **MUST** fill `Unknown pending output`; expected check/drift classification
requires observed output.

Regain orientation on **minimum tokens, maximum verifiability**. Read nothing before you know what is present and fresh.

## Token budget (hard)

| Tier | Target  | When                                                                    |
| ---- | ------- | ----------------------------------------------------------------------- |
| T0   | ≤ 500   | Probe only. Always.                                                     |
| T1   | ≤ 3 000 | Read `CONTEXT_L0.md` + canonical pointers.                              |
| T2   | ≤ 12 000| Escalate to `CONTEXT_L1.md`, `INDEX.md`, or a single routed corpus root.|
| T3   | open    | Only after T1+T2 proved insufficient for the *specific* task.           |

Stop at the lowest tier that answers the task. Do not pre-fetch.

## Core workflow

### Step 0 — Probe (always)

Run the probe to get a deterministic orientation packet. No mutation, no network.

```bash
# In a worktree of the root repo, FLOSS/ is a nested repo and is absent from cwd.
if [ -f FLOSS/scripts/orient_probe.py ]; then
  python FLOSS/scripts/orient_probe.py --query "<task in one line>"
else
  MAIN=$(git worktree list --porcelain | sed -n 's/^worktree //p' | head -1)
  python "$MAIN/FLOSS/scripts/orient_probe.py" --root "$MAIN" --query "<task in one line>"
fi
```

The packet reports: presence, mtime, size, and sha256 prefix for each canonical file; `.agent-surface/events/` queue depth; whether `context_router.py` is runnable; and a routed-corpus shortlist (if the router is present).

If the probe script is absent from cwd AND from the main checkout, fall back to the **Manual probe ladder** at the bottom of this file. Absent from cwd alone means wrong working directory, not a missing tool.

**Ref identity is part of freshness.** The probe reports which files are fresh, not which version of
the repository they belong to, and the root repo and the nested `FLOSS/` repo are often on different
branches. Before any conclusion about repository state, record for each repo the conclusion depends on:

```bash
for R in . FLOSS; do
  [ -d "$R/.git" ] || [ -f "$R/.git" ] || { echo "$R: not a Git worktree"; continue; }
  B=$(git -C "$R" branch --show-current); H=$(git -C "$R" rev-parse HEAD)
  D=$(git -C "$R" symbolic-ref --quiet --short refs/remotes/origin/HEAD 2>/dev/null)
  [ -z "$D" ] && git -C "$R" rev-parse --verify --quiet origin/main >/dev/null && D=origin/main
  if [ -n "$D" ]; then AB="behind/ahead $D: $(git -C "$R" rev-list --left-right --count "$D...HEAD" | tr '\t' ' ')"; else AB="no remote default branch"; fi
  echo "$R: branch=${B:-DETACHED} head=$H $AB remotes=$(git -C "$R" remote | wc -l)"
done
```

Put each line in the envelope's `commit:` slot. A file path such as the kernel can differ by ref, so in
Step 1 read the copy on the ref the task concerns.

### Step 0.5 — Plan intake (a pasted or foreign-agent plan)

A plan written outside this repo's gate history is a hypothesis about the repo. Before treating any of its tasks as unstarted:

1. Resolve which git repo and branch each named path lives in (root repo vs nested `FLOSS/`).
2. Grep `docs/superpowers/plans/` for an existing plan touching the same package, and read its Global Constraints.
3. Diff the plan's `[NEW]` / `[MODIFY]` claims against branches that already carry them.

For an upload-only review, start with the assignment and verify the received frames against its delivery index. Follow the requested evidence scope and declare missing material. A mutable queue or index is a discovery pointer. Pin a snapshot when its contents enter the decision. FLOSSI0ULLK packet preparation and intake live in `tools/cloud-review/README.md` at the workspace root.

### Step 1 — Canon (T1)

In order, read only what the probe marked present and fresh:

1. `.agent-surface/context/CONTEXT_L0.md` — cheap re-orientation.
2. `INDEX.md` — authoritative map of the repo.
3. `FLOSS/CLAUDE.md` — agent-facing operating notes.
4. `FLOSS/FLOSSI0ULLK_Master_Metaprompt_v1_4_0_Kernel.md` — **only** if the task touches governing principles.

### Step 2 — Route (T1 → T2)

```bash
python FLOSS/scripts/context_router.py "<query>" --format markdown --limit 4
```

Open **only the top-routed corpus roots**. If the router is absent or errors, fall back to `references/entry-points.md` in this skill.

### Step 2.5 — Prove operational claims (when applicable)

Health, catalog, and configuration checks prove only those surfaces. Before calling
an operational path ready, run its smallest safe intended operation and preserve the
result. Keep claims separate:

| Label | Meaning |
| --- | --- |
| Fact | Observed command output or readback. |
| Inference | Conclusion drawn from facts; name its assumptions. |
| Unknown | Not observed; do not upgrade it to a claim. |

A health/catalog/configuration result without a successful functional-path probe is
`⚠️ Specified` or `Unknown`, not `✅ Verified` operational readiness.

For an authorized durable write, immediately read back the durable record and match
its identity and required content. If readback is absent or fails, record the write as
`attempted; outcome unknown`; if it mismatches, `failed`. Do not report it as saved.
Write outcomes and gate results are not truth labels (root core section 4).

### Step 2.6 — Manual OmniRoute fallback

Use this only when the packaged reasoning ensemble is unavailable or does not meet
the task's roster requirement. Catalog entries fill the intended-provider slot; a
successful recorded response fills the verified actual-provider slot. Record each
attempt's harness and tool access.

`CONSENSUS` requires at least three successful attempts with valid analog votes, run
through distinct harnesses, each meeting the quality floor the task or roster states.
Distinct model families are a redundancy proxy only, never independence: nine judges
across seven families carried about two independent votes, and one judge per family
carried fewer (`FLOSS/docs/research/2026-08-26-ensemble-aggregation-prior-art.md`,
finding 1). What counts as independent is set by
`FLOSS/docs/governance/manual-review-protocol-v1.0.md`: the harness, not the model name.

When members differ in quality, an unweighted majority loses to the best member (same
record, 2026-12-09 delta). So if no floor is stated, or fewer than three attempts meet
it, do not report `CONSENSUS`: report `SINGLE STRONG REVIEWER PREFERRED`, naming the
reviewer and its evidence, or `BLOCKED`. A met strong-polarization condition fills `CONFLICT — human resolution`; an
unspecified threshold fills `threshold Unknown` and `BLOCKED`.

### Step 3 — Escalate (T2)

If L0 + routed roots did not resolve the task, then — and only then:

- `.agent-surface/context/CONTEXT_L1.md`
- Relevant ADRs in `FLOSS/docs/adr/` for governance/architecture tasks.
- The specific subsystem corpus returned by the router.

### Step 4 — Intake/filewatch/consolidation tasks

For tasks touching intake, filewatch, consolidation, or cross-agent update flow, load (in order of increasing cost):

- `FLOSS/docs/architecture/CONTEXT_DAEMON_ARCHITECTURE.md`
- `FLOSS/docs/superpowers/plans/2026-04-19-filewatch-metaharness.md`
- `FLOSS/scripts/watch_intake.py`
- `FLOSS/scripts/process_intake_events.py`

## Rules

- **No broad opens.** Never `ls -R`, never `cat` a directory-sized glob. If you find yourself wanting to, re-run the router.
- **`_reference/` is cold storage.** Treat it as a published research library, not live canon. Read only when the router returns it *and* the task requires it.
- **ADRs gate architecture/governance edits.** Do not propose changes to shared invariants without citing the relevant ADR (or explicitly opening a new one).
- **`.agent-surface/events/` is runtime queue state.** Not canon. Do not read event contents unless the task is the event-processing pipeline itself.
- **Prefer live artifacts over summaries.** Current code and source-chain records outrank docs; docs outrank `_reference/`.
- **Probe before read.** If you skipped Step 0 you are probably already over-reading.

## Working rules from observations (0.3.7, 0.3.9)

Each rule names its observation. Rules marked **barrier owed** have already failed while written down; the text is a stopgap until a hook, lint or script enforces it. Rules the shared core already states (positive controls, `git -C`, process handles, executor tier, truncated output) are not repeated here.

- **Prior work before design** (obs 0063, **barrier owed**). Before proposing any design, list `git worktree list` and `git branch -a` for every repository involved (FLOSS is nested and has its own), `git grep` the topic on candidate branches, search `.toilet/` and the chat corpora, and read the titles under `docs/agent-memory/project/`. Open every `.toilet/` path the documents you read cite. The script does the search part with a positive control per root: `C:/Python313/python.exe FLOSS/scripts/prior_work_search.py <term> [<term> ...]` (exit 2 means a control failed, so its empty results prove nothing).
- **Search with `st --everything`** (obs 0076 **barrier owed**, 0067, 0087). Content search: `st --mode ai --everything --search "TERM" PATH` (hit lines end `[SEARCH:L<hex>:C<hex>]`; line numbers are hex). For full paths use `--mode classic --path-mode full`. `--everything`, not `-a`: `-a` misses non-hidden gitignored folders. `F:0 D:0 S:0` means no matches, not a broken tool. Every negative result names the flags used as its scope.
- **Joining another effort** (obs 0070). Start at its generated entrypoint, not a remembered file name; check the entrypoint's freshness against the source hash it records; look for a pause, authority or release record; classify each planned step as allowed now or blocked, naming the lane that owns it.
- **When two surfaces disagree, read the decision record** (obs 0075). Search the ADR index first: a conflict between two derived surfaces is often settled by a governing source neither cites.
- **Many worktrees, one path** (obs 0078). Before counting conflicts, test per-path containment: a blob is superseded if a head holding a different blob has it in that path's history. One leaf means take the newest; more than one is a decision. State the limits: committed state only, renames not followed, and a tree assembled from per-path leaves has never existed.
- **Findings records are current-state documents** (obs 0068). Event logs stay append-only. Findings and state documents are edited in place: keep what a reader needs to act, move dead content to a short Superseded list, archive the old full text once, and put the maintenance rule and a "last consolidated" date in the header.
- **Records from a worktree session** (obs 0082). Write inside the worktree and ask the operator to copy into the base checkout; never create placeholders in the base first.
- **A "yes" does not skip a gate's own process** (obs 0086). Before acting on an approval for a change that a workspace gate covers (tier 2 under the reuse gate, or one that needs an ADR), run that gate's procedure: reuse block, probe, independent review, ADR amendment. Approval of the direction is not approval to skip the gate.
- **Native programs from Git Bash take `C:/` paths** (obs 0105). In the Bash tool, pass workspace paths to `git.exe`, `python.exe` and other native programs as `C:/~shit/...`, never `/c/~shit/...`: the `~` right after the drive segment breaks MSYS path conversion, so `git -C /c/~shit/FLOSS` reports the repository missing while `C:/~shit/FLOSS` works. A script that assembles a tree checks that `git rev-parse HEAD` succeeds in its source before copying anything.

## Failure ladder

| Missing artifact         | Fallback                                                              |
| ------------------------ | --------------------------------------------------------------------- |
| `orient_probe.py`        | Confirm it is absent from the main checkout too (Step 0), not only cwd. Then use Manual probe ladder below and open a P1 issue to restore probe. |
| `CONTEXT_L0.md`          | Read `INDEX.md` + `FLOSS/CLAUDE.md` only.                             |
| `INDEX.md`               | Use `references/entry-points.md` in this skill as the map.            |
| `context_router.py`      | Use `references/entry-points.md`; flag the regression.                |
| `.agent-surface/` absent | Treat as cold-start. Do not infer runtime state.                      |

## Manual probe ladder (probe-script-absent fallback)

```bash
for f in \
  .agent-surface/context/CONTEXT_L0.md \
  .agent-surface/context/CONTEXT_L1.md \
  INDEX.md \
  FLOSS/CLAUDE.md \
  FLOSS/FLOSSI0ULLK_Master_Metaprompt_v1_4_0_Kernel.md \
  FLOSS/scripts/context_router.py \
  FLOSS/scripts/orient_probe.py; do
  if [ -f "$f" ]; then
    printf '%s\t%s\t%s\n' "present" "$(stat -c '%y %s' "$f" 2>/dev/null || stat -f '%Sm %z' "$f")" "$f"
  else
    printf 'MISSING\t-\t%s\n' "$f"
  fi
done
ls -1 .agent-surface/events/ 2>/dev/null | wc -l  # runtime queue depth
```

## Self-audit at end of task

Before closing the task, answer:

1. Which tier did I stop at? (T0/T1/T2/T3)
2. What canonical artifacts did I *actually* read — and why each?
3. Did I open anything under `_reference/` or a broad directory? If yes, justify.
4. Did any ADR govern my change? Cite it.
5. Did I mutate `.agent-surface/events/` or source-chain state? If yes, intentionally?

## References

- `references/entry-points.md` — canonical file map with tier tags and one-line purpose.

## Changelog

- **0.3.9** — Added the Git Bash path rule for native programs (observation
  0105), and the prior-work rule now names `./scripts/prior_work_search.py`
  (observation 0063; the pointer dropped when `245d0d3` landed the script).
  Review 2026-12-04, decision D6; re-cut 2026-12-14 because 0.3.8 went to
  observation 0112.
- **0.3.8** — Step 2.6 stops counting model families as independent votes
  (observation 0112); see CHANGELOG.md.
- **0.3.7** — Added "Working rules from observations": prior work, `st` search,
  joining another effort, decision records, per-path ancestry, current-state
  records, worktree records, gate process (observations 0063, 0067, 0068, 0070,
  0075, 0076, 0078, 0082, 0086, 0087). Drafted 2026-12-01; trimmed in operator
  review 2026-12-03 to drop rules the shared core already states.
- **0.3.6** — Step 0 resolves the main checkout when run from a worktree of the
  root repo (probe was present, cwd was wrong). Added Step 0.5 plan intake.
  Evidence envelope allows one commit line per repository. Ref identity (branch,
  HEAD, ahead/behind) is part of freshness. From the 2026-10-12 and 2026-11-06
  observation reviews, ported 2026-12-01.
- **0.3.5** — Truth status is for capability claims only (root core section 4,
  operator correction 2026-11-24): replaced `❌ Blocked` with `❌ Unverified` in the
  truth-status slot, and recorded durable writes on the action axis
  (verified / performed / attempted; outcome unknown / failed) instead of
  Verified/Blocked.
- **0.3.4** — Split classification hygiene into required project-input and
  documentation-example slots after injected pressure testing found a combined
  alternative omitted explicit Quick Start exclusion.
- **0.3.3** — Added required Fact/Inference/Unknown and durable-write disposition
  slots to the mandatory response skeleton. Tightened nonzero-exit classification:
  absent output is `Unknown pending output`; expected check/drift requires observed
  output.
- **0.3.2** — Moved the evidence, classification, and OmniRoute attempt/disposition
  templates into a mandatory high-salience response skeleton. Completion and any
  user-facing conclusion now depend on filled slots, including a disposition when
  requests are prohibited.
- **0.3.1** — Refactored operational and OmniRoute guidance into required output
  slots after post-edit tests showed incomplete evidence envelopes and attempt/
  disposition records. Added compact nonzero-exit and documentation-example
  classification hygiene.
- **0.3.0** — Added compact operational-claim contracts: functional-path probes,
  fact/inference/unknown separation, complete evidence envelopes, durable-write
  readback, and manual OmniRoute fallback with attempt preservation, analog-vote
  validation, verified-provider distinction, and human `CONFLICT` escalation.
- **0.2.0** — Added Step 0 probe, token-budget tiers, failure ladder, manual fallback, self-audit. Tightened rules. Shipped missing `references/entry-points.md` and `./scripts/orient_probe.py`.
- **0.1.0** — Initial checklist.
