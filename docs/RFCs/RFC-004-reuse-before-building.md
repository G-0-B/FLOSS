# RFC-004: What actually changes a decision to build

**Status:** Accepted by the operator, 2026-12-24. Being built
**Opened:** 2026-12-22 by Claude Code (editor; the editor does not decide), at the operator's request ("open the rfc")
**Decides:** the operator
**Related:** ADR-18 (the reuse gate, Accepted), ADR-23 (accepted 2026-12-25; it leaves the design of the gate to this RFC)

## Where this stands (2026-12-30)

- **The rule:** write down the need, then try what already exists on it. A decision to reuse is done when a test calls the existing thing, or when it is withdrawn with a reason.
- **Failed and dropped:** showing agents a hint from our list of outside tools. None of 23 hints named something both raters found fitting (2026-12-26).
- **Changed by the operator, 2026-12-28:** reuse records stay and no longer expire after 120 days. A record now says whether each candidate was *tried*. Where the text below still says 120 days, this replaces it.
- **Reused so far:** `filelock` runs four of our locks, on main since 2026-12-25. Pull request 107 brings Lychee for checking links, retires our desktop gateway, and carries the new "was it tried?" rule.
- **Not decided:** running the gate in CI (pull request 91) and the wider gate (pull request 92). Both were to wait for the review of 2026-12-28, which did not settle them.
- **Nothing enforces this yet.** The gate runs only when somebody starts it.

Everything after "Learned since the decision" is the record of how this was decided. Paths that start with `C:/~shit/` are on the operator's computer and not in this repository.

<!-- summary checked against: a35a877cb8be -->

## Learned since the decision

| Found | What it says | For this RFC |
|---|---|---|
| 2026-12-28 | When a bug tracker showed similar reports while people typed, the share of duplicates fell, in three projects, before and after, with no control group ([note](../research/2026-12-15-coordination-substrate-prior-art.md#delta-2026-12-28-noticing-duplicate-work-and-acting-without-agreement)) | Compare like with like. It does not rescue points 4 and 5, which compared new files with a short list of tools. Since 2026-12-30 each new open item is shown with the three most similar ones, on the operator's computer |
| 2026-12-28 | In a register of planned reviews, 85 of the 138 that came after a similar one had ticked "not similar" (same note) | Supports asking "was it tried?" and not "did you look?" |
| 2026-12-30 | A tool that adapts skills to each model exists already, SkVM ([note](../research/2026-12-15-skill-evolution-prior-art.md#delta-2026-12-30-do-skills-carry-over-to-other-models)) | Read it before building that ourselves. For whoever changes the skill generator |
| 2026-12-30 | A standard for links between vocabularies exists already, SSSOM ([note](../research/2026-12-15-coordination-substrate-prior-art.md#delta-2026-12-30-sharing-knowledge-without-sharing-words)) | Try it before designing our own, when a second community with its own words exists |

## Problem

Agents here keep building things that already exist, in other projects or in this repository. ADR-18 answered with a record: before building, search, compare candidates and write a verdict. Our own history suggests that a record is not what changes a decision. This RFC asks what does, and what we should do instead or as well.

**Why now:** ADR-23 needs an answer before it can say how its direction is enforced. ADR-18 set itself a review for about 2027-01-16.

## Question

What makes an agent use, extend or join something that exists, instead of building its own? And what is the least we need, so that this happens here?

**In scope:** new code by any agent or by the operator, in FLOSS; copies inside our own repository; two agents building the same thing at once; decisions to reuse that are accepted and then not carried out.
**Out of scope:** which parts AD4M or Holochain replace (ADR-23), and licences (ADR-7).

## Facts

Checked 2026-12-22 at FLOSS `e90779c` unless a line says otherwise. OpenCode (Iceman) then checked them; its corrections to facts 5, 6, 9, 10 and 12 are included.

### The gate today

1. `scripts/spec_gate.py --check` reads `docs/specs/spec-registry.json`. At `e90779c`, 29 of 139 entries carry a reuse record: 11 compose, 10 extend, 5 build, 3 adopt.
2. It watches `scripts`, `hooks`, `docs/specs` and `docs/adr`. It does not watch `packages/`.
3. Nothing runs it automatically: no CI job, no git hook. A branch with a CI job exists and is not merged (`chore/spec-gate-ci-and-ad4m-rows`, 2026-11-16).
4. Counted on the RFC branch at `9f3756a`: 10 of the 29 records were first committed on a later day than the file they cover.
5. A review that did not approve fails the gate. That rule came on 2026-12-18 (`538281e`). Five older entries are exempt and pinned by content in `LEGACY_REVIEWS`. Two of them are the provenance anchor and its spec, whose review says "REVISION REQUIRED -- NOT approved".

### What changed a decision here

6. **Running the alternative did.** For the provenance anchor, nine reviewers questioned the design on 2026-08-29. OpenTimestamps was installed and run, and the same day it replaced our own way of publishing the anchor (`cca0e5c`). For file claims, a test showed AD4M lets two agents take the same claim, and Git's own compare-and-swap was used (`coord_claim.py`; the test is in its registry record). On 2026-12-22, three of our components were tested against their original requirements on AD4M (`C:/~shit/.toilet/2026-12-22_ad4m-incumbent-test/RESULT.md`, local only). That gave an answer for each: two of ours were needed, and AD4M does more than our identity code. It also took other eyes. The author ran and judged it, and reviewers then corrected several rows and one of the three answers, for the room. The test found that our activity log lost records when several programs wrote at once (fixed in `e90779c`).
7. **An operator decision did.** Since 2026-12-18, no new features go into two overlapping packages (`docs/adr/INDEX.md`, "Operator Decisions in Force"). Up to `e90779c`, one commit has touched them since, and it is a bug fix.

### What did not

8. **The written verdict did not move.** No verdict in the registry has ever changed. The anchor's still says "build" although the design changed (fact 6). So "verdicts changed", ADR-18's own measure, does not show whether decisions change.
9. **An accepted decision was not carried out.** ADR-20 lists adopting the `filelock` library as "Accepted but not implemented here", added 2026-08-25 (`d549ff0`). No Python file imports it. On 2026-11-30 another hand-written operating-system lock was added (`packages/activity_log/anchor_lock.py`). **It was blocked, not forgotten:** `docs/specs/file-locking.spec.md` (2026-09-02) says the change needs a consensus round, and the consensus gateway was unreachable. That gateway has been switched off since 2026-11-28, so nobody can unblock it that way. The spec adopts the library only for locks that end with their process, not for claims that must outlive it. Since 2026-09-02 `spec_gate.py --check` has printed how many ADRs hold accepted work that was not done, and its code gives `filelock` as the example (`deferred_promises`). Nothing followed. *(The reason was added after round 1, the count after round 2.)*
10. **A call to stop did not stop it.** The AD4M audit (in the repository since 2026-05-25) asked to stop expanding the source chain, memory, identity, semantic graph and neighbourhood or runtime code until a trial of AD4M was done. The coordination room was started on 2026-08-30.

### Our four tests

Files are local only: `C:/~shit/.toilet/2026-12-19_rfc-process/adr-eval/ADR-18/`.

11. **Finding is not the main gap for small helpers.** Hermes and OpenCode reused existing code in 12 of 12 tasks without a list of functions, and 12 of 12 with one. Both prompts told them to reuse, and each task was a single request.
12. **They reused different copies.** 20 functions existed byte for byte in two or more files at `9f3756a`, counted by hashing each function. 15 are left after the clean-up in `e6a9411`. Some must stay separate: one pair with the same text writes through different guards.
13. **A cheap check can spot new copies.** "Same name and at least 60% alike" was right for 77% of rated flags, at 0.13 flags per commit, and caught 7 of 8 known copies. That is after correcting a fault found once the scores were in, so it is a lead, not a result.

## What the outside research found

Five answers to the same question were already collected for ADR-18: sealed positions from Hermes, OpenCode and Claude Code, and reports from DeepSeek and Astra (both run by the operator). A sixth, Iceman Contributor, is the same model family as OpenCode's position and is not counted separately. Quotes marked "opened" were checked by the editor.

| Finding | Source |
|---|---|
| Agents left duplicated logic in 50.8% of task chains by the fifth turn. They read their own earlier code almost every time and still rewrote it | RepoReuse, arXiv 2609.35357, opened |
| A short list of functions raised reuse of the agent's *own* earlier code from 30.0% to 67.8%. It *lowered* reuse of the repository's other code from 58.9% to 50.5%. Full source did not help. One model; the list also told it to reuse | Same paper, opened |
| Agents rewrite what a library offers mainly because it is rigid or hard to use, not because something is missing | arXiv 2609.36730, abstract opened |
| Examples close to the edited file are followed far more than distant ones: 96% against 4% | arXiv 2610.38244, abstract opened |
| Checklists reported as 100% complete: in 142 operations watched, none was completed in full | PubMed 22770952, opened |
| A red mark beside an order already placed went with 49% fewer duplicate lab orders, without blocking anyone | JAMA Network Open, 2019, opened |
| Dependencies are a cost too: 14.6% of 28,100 widely used npm packages were abandoned within six years | ICSE 2025, not opened by the editor |

## Different ways to see the problem

- **Finding:** agents do not know what exists. Our test 11 and RepoReuse suggest this is not the main gap for code in the same repository. For outside tools we have not tested it.
- **Effort:** agents know, but writing their own is easier.
- **Follow-through:** we decide to reuse, and nobody does it (facts 9 and 10).
- **No agreed home:** several copies exist and nothing says which one is right (fact 12).
- **Collision:** two agents build the same thing at the same time, in different files. Nothing here has measured it.

They may need different answers. A single gate treats them as one.

## Already suggested

This is a starting list, not the options.

1. Start each task from the existing thing and a test it must fail before anything is built. DeepSeek and Astra suggested this separately. The evidence for it comes from building rules, patents and purchasing, plus our three AD4M tests. No study of AI agents was found that tests it.
2. Let someone other than the builder do the search.
3. Show agents a short list when they start.
4. Show who is already building something similar.
5. Warn when new code repeats existing code.
6. Run the present gate at commit time or in CI.
7. Extend the gate: watch more folders, ask about AD4M in every entry, refuse new files in frozen folders. Full text: `C:/~shit/.toilet/2026-12-22_gate-design-handoff/GATE-INPUT.md` (local only).
8. Track accepted reuse decisions until they are done.
9. When something is rebuilt, fix what made the original hard to use.
10. Before "build", name the requirement you would drop in order to reuse, and why it is essential.
11. Drop the record for small things, or altogether.

## Tensions to keep in view

- **Paper against behaviour.** Anything an agent can fill in afterwards can be filled in afterwards.
- **Too much reuse** brings abandoned packages, security risk and outside control.
- **Blocking against nudging.** A block can be bypassed (`--no-verify`) or can stop honest work. A nudge can be ignored.
- **Cost.** One person directs this work. Every step an agent must take is paid for each time.
- **Harnesses differ.** What works must reach six of them, or sit where all of them pass, such as Git.

## Exploration round

Most of this round was done for ADR-18. What is still missing is evidence on follow-through, on collisions between agents, and on interventions measured by what people then built.

### Exploration prompt

Self-contained. What we already know comes last on purpose.

---

Find approaches and evidence we have not thought of. This is not a review, and there is nothing to approve. Back what you say with sources you have opened.

**The need.** A small open-source project is built mostly by AI coding agents from several vendors, directed by one person. The agents often build something that already exists, outside the project or inside it. Four things go wrong: an agent never looks; it looks and builds anyway; the project decides to use the existing thing and nobody does it; or two agents build the same thing at once in different files. We want to know what really changes the decision to build, and what then makes the reuse happen.

**Part 1. Search before you read Part 2.**
1. Find interventions that were *measured* by what people or agents then built, bought or used, not by whether they filled in a form. Look at software, medicine, engineering, purchasing, construction, science funding and public policy. Give the size of the effect.
2. Decisions that were agreed and never carried out: who has measured this, and what closed the gap? Look at technical debt, safety recommendations after accidents, audit findings, clinical guidelines and migrations away from old systems.
3. Several teams or agents unknowingly doing the same work at once: how is it noticed early, without a central planner and without locking ideas?
4. When several copies of the same thing exist, how do working communities agree which one is the home, and move everyone to it?
5. When is building your own the right choice? What signs tell a good rebuild from a needless one?
6. What would you do if you were allowed no records, no forms and no blocking at all?

**Part 2. Now compare with what we already have.** We have a written record of candidates and a verdict (adopt, extend, compose or build), checked by a script that nothing runs automatically. In our own history, trying out the alternative changed decisions and the written verdict did not. One accepted decision to use a library was never carried out. In a small test, agents found existing code without help but picked different copies of it. Ideas already suggested: start from the existing thing and a test it must fail; let another agent search; show a short list; show work in progress; warn about copies; run the check at commit time; track accepted decisions; fix what made the original hard to use; keep records only for large choices.
- Which of your findings are really new compared with this list?
- Which idea on the list is weaker than it looks, and why?
- If we could do only two things, which two, and what would show within a month that they failed?

**Rules.** Give title, link, date and a short exact quotation for each source you rely on. Mark each statement as verified, inferred or a guess. Say whether each practice is in use, was only proposed, or was abandoned. Five strong ideas beat twenty weak ones.

**Return.** 1. The three most useful things we are probably not thinking of. 2. For each: what it is, where it is used, the measured effect, what it costs, how it fails, and the smallest test for us. 3. Answers to Part 1, questions 2, 3 and 5. 4. Answers to Part 2. 5. What you looked for and did not find. 6. Your model and tools.

---

### Results

| Explorer | State |
|---|---|
| Earlier answers to the ADR-18 prompt (five, see above) | in |
| Hermes (grok-4.7) | in, 2026-12-22 |
| OpenCode (Big Pickle) | in, 2026-12-22 |
| Operator's outside research | the prompt is ready |

Both new searches saw only the prompt and ran in an empty folder. Full texts are local only: `C:/~shit/.toilet/2026-12-19_rfc-process/rfc-004/exploration/`.

#### What is new

1. **A default moves people more surely than advice.** When a hospital system changed the pre-filled number of tablets without telling anyone, prescriptions moved by 0.19 tablets for each tablet of change. Opened. On-screen reminders improved practice by a median of 4.2% over 28 studies. Opened. So "start inside the existing thing, on a test that fails" should be where the agent already is, not a suggestion beside a blank file.
2. **Agreeing is not doing, and doing the first step closes the gap.** Families told what college aid they could get did not apply more often. Families who also got help filling in the form did. Opened (abstract). For us: a decision to reuse is finished only when a test calls the existing thing. The unused `filelock` library is the first case.
3. **Tracking alone does not close it.** Portland's auditor tracks every recommendation, and 41% were carried out over five years. The report names lack of authority as a growing cause. Opened.
4. **For two agents at once, "what is done" matters as much as "who is on it".** In a simulation with a shared log, repeated work fell from 78% to 0%. Opened (abstract). According to OpenCode, claims without a shared record of finished work left most of the repeats in place; the editor has not checked that part. Simulated agents, not real ones.
5. **A home is the copy that still gets fixes.** Python 2 users moved when support ended, not when the end was announced. Pointing at a home is not enough: stop editing the other copies, and give callers a way across. Not opened by the editor.
6. **An intention can be visible without being a lock.** Internet drafts have no standing and lapse after six months without change. Not opened by the editor.

#### What on our list is weaker than it looks

- **A check at commit time** comes after the code exists (Hermes). A required checklist in Ontario's hospitals made no significant difference to deaths or complications. Opened. OpenCode disagrees and would put the check in the pull request.
- **Tracking accepted decisions:** see 3 above. OpenCode would still do it, with a named owner who can decide.
- **A short list:** our own test, and the drop from 58.9% to 50.5%, point the same way.

#### Where they agree and differ

| | Hermes | OpenCode |
|---|---|---|
| First thing to do | Start inside the existing candidate, on a failing test, without blocking a new file | Try the existing thing against a test, checked at the pull request |
| Second thing | Nothing counts as adopted until a test calls it; no separate ledger | A one-page ledger with an owner who can decide, looked at weekly |

DeepSeek and Astra had already put the first one near the top, so four separate searches now do.

#### Warnings they raised

- **A bad default is worse than none,** because few people leave it. In one study, people stayed with a default drug plan even when it cost them their medicines (Hermes; not opened by the editor).
- **Fake reuse:** an import nothing calls, or a failing test that is deleted or weakened.
- **Found code can be bad code.** Reuse is not always right.

#### Searched for and not found

Nobody found a study that measured which modules agents built after such an intervention. Nor did they find a field test of noticing duplicate work early without claims or locks. Whatever we choose, we will have to measure it ourselves.

## Options

Written 2026-12-22, after the exploration round. Options can be combined; option 4 is one combination. Anyone taking a position may propose another.

### What every option must do

These follow from the facts and the findings. Challenge any of them.

1. **Judge by what was built, not by records.** ADR-18's measure, changed verdicts, does not work (fact 8).
2. **Work the same in all six harnesses,** or sit where all of them pass, such as Git.
3. **Leave a way to build.** A real need that nothing existing meets must not be stuck.
4. **No new service, and no new standing document** beyond changes to the ones we have.

### Option 0. Leave it as it is

The gate runs when someone remembers. The RFC process covers large changes.
- **Good:** no work.
- **Bad:** facts 3, 9 and 10 go on.

### Option 1. Switch on the gate we have

Merge the CI branch, add one Git hook for commits, and watch `packages/`. Decide what to do with the five exempt entries.
- **Good:** mostly built, the same for every harness, and it takes under a second.
- **Bad:** it comes after the code exists. It checks that a record is there, not that it is honest. It does nothing about accepted decisions that nobody carries out.
- **Proven wrong if:** new entries pass, and a look at the code still finds avoidable rebuilds among them.

### Option 2. Start from the existing thing

Before building something new, run the nearest existing candidate on one test that states the need. If it passes, use it. If it fails, that failing test is the reason to build, and it stays in the repository. For large changes the RFC's explore step does this. The written verdict goes away; the test takes its place. A new file is never blocked.
- **How it reaches an agent** is the hard part. Three ways, from weakest to strongest: a line in the shared instructions; a message from the pre-write hook when an agent creates a new file in a watched folder, naming the nearest candidate from the risk register's 18 rows; or a small command that creates the new file together with the failing test. The hook is configured for all six harnesses. Today it says nothing about reuse.
- **Good:** four separate searches put it first or near it. It is what changed decisions here (fact 6).
- **Bad:** no study tests it on AI agents. An agent can pick a weak candidate or write a test it knows will fail. It needs a candidate, and somebody has to know one.
- **Proven wrong if:** in a replay of old tasks, agents with this step rebuild as often as agents without it.

### Option 3. Finish what we decide

A decision to adopt something counts as done only when a test calls it. Until then, a test that is expected to fail sits in the suite and names the decision, its owner and a date. When the date passes, the test fails for real. No separate list.
- **First case:** `filelock` (fact 9).
- **Good:** small, uses the tests we already run, and nobody has to remember a list.
- **Bad:** it only helps after a decision. A date can be pushed back. In Portland, tracking alone was not enough; whoever owns it must be able to act.
- **Proven wrong if:** `filelock` still has no caller a month after its date, or dates are moved more often than work is done.

### Option 4. Two habits and a light touch

Options 2 and 3, plus:
- **The gate shrinks.** Records and reviews stay only for large changes, where the RFC already holds them. Small scripts need none.
- **A warning, never a block,** when a new function has the same name as an existing one and is at least 60% alike (fact 13). It is tried on new commits first.
- **One home per helper.** When a copy is found, the version that already has callers becomes the home, the others import it, and nobody edits the copies.
- **A visible, expiring note** in the coordination room when an agent starts something new: what it is building, and later, that it is finished. It locks nothing and lapses after a day.
- **Good:** the only option that touches all five problems.
- **Bad:** five small things are easier to half-do than one. The room note is untested, and agents may ignore it.
- **Proven wrong if:** after two months, any part has not changed what somebody built. That part is dropped.

### Option 5. The extended gate

ADR-23's earlier design: watch more folders, ask about AD4M in every entry, demand a test run for every overlap, refuse new files in frozen folders, and check on write, on commit and in CI. Full text: `GATE-INPUT.md` (local only).
- **Good:** the strongest stop. Its own author expects it to have raised the question for three of the five overlapping stacks. It protects the frozen folders for certain, which nothing else here does.
- **Bad:** the most to build and keep up. It still accepts a wrong answer, and a big feature added to an existing file passes. Ten reviews held ADR-23, several over this part.
- **Proven wrong if:** agents answer "none" where a reviewer finds an overlap.

### Option 6. Drop the gate

Delete the records and the reuse checks. Keep the risk register as a page, and the RFC process for large changes.
- **Good:** least paperwork. ADR-18 allows for it.
- **Bad:** nothing prompts an agent below RFC size, and nothing replaces what we lose.
- **Proven wrong if:** a new overlapping stack starts within three months.

### Which problem each one touches

| | Never looks | Looks, builds anyway | Agreed, not done | No agreed home | Two at once |
|---|---|---|---|---|---|
| 0 As it is | – | – | – | – | – |
| 1 Switch on | partly | – | – | – | – |
| 2 Start from existing | yes | yes | – | – | – |
| 3 Finish decisions | – | – | yes | – | – |
| 4 Combination | yes | yes | yes | yes | untested |
| 5 Extended gate | yes, in watched folders | partly | – | – | – |
| 6 Drop it | – | – | – | – | – |

"Yes" means it is aimed at that problem, not that it is shown to work.

### Cheap tests that could separate the options

- **Replay (options 1, 2, 5):** take ten past tasks from our history, at the commit where they started: six that rebuilt something, two that were right to build, and two where the obvious candidate was a bad fit. Two harnesses do each one with and without the step. Count needless rebuilds and wrongly blocked builds.
- **The first adoption (option 3):** put the `filelock` test in the suite with a date two weeks out, and see whether it gets done.
- **The copy warning (option 4):** run it on every new commit for a month without showing it to anyone, then rate the flags.
- **The room note (option 4):** look at past sessions for two agents building the same thing at once. If there are none, drop the note.

### Questions for positions

1. Which option, and which part first?
2. How should option 2 reach an agent at the moment it starts?
3. Which of the four rules is wrong?
4. What should happen to ADR-18: amend, replace or retire?
5. Which test result would change your mind, and what is missing?

## Discussion

### Round 1: sealed positions (2026-12-23)

Nobody saw another position first. The editor's was sealed before the others ran: sha256 `648dcf4f…f018bd881`. Wording is unchanged apart from heading marks. Two models ran in OpenCode, so they count as one source.

#### Claude Code: options 3 and 2, in that order (65%)

**Choice:** options 3 and 2, in that order, with the gate reduced as in option 4. Leave out the room note. Keep the copy warning as a silent trial. Confidence 65%.

**Answers**
1. Option 3 first. It is the smallest, it has a real case waiting (`filelock`), and it can fail visibly within a month. Then option 2, but only after the replay test shows it changes what gets built.
2. Through the pre-write hook, when an agent creates a new file in a watched folder. It is the only one of the three that arrives at the right moment in all six harnesses without the agent having to remember anything. It should name at most one candidate and stay silent when it has none. A message that appears every time will be ignored. The instruction line is too weak, and the command will not be used unless something sends agents to it.
3. Rule 1 is right but incomplete. "What was built" can only be judged later, by someone. The rule should say who judges and when, or it becomes another thing nobody does. Rule 4 may be too strict: the risk register is a list that must be kept up, and option 2 depends on it.
4. Replace. Keep the principle and the register. Drop the written verdict, the 120-day expiry and the review record for anything below RFC size. The new ADR should be written last, after the trial.
5. If agents with the step rebuild as often as agents without it in the replay, option 2 goes, and what is left is options 3 and 6. Missing: outside tools. Our list test covered code in our own repository. Whether agents find outside tools without help has not been tested, and the AD4M overlap was of that kind.

**Evidence**
- Opened: `spec_gate.py` (`LEGACY_REVIEWS`, `GATED_SURFACES`), `shared-hook-surface.json` (the pre-write hook is configured for all six harnesses), `anchor_lock.py`, `cca0e5c`, `e90779c`, the function list test and the copy check tests, the Montoy, Bettinger and Cochrane abstracts.
- Not checked: how often the pre-write hook misses files written through a shell.

**Strongest argument against my choice:** all three cases where a decision changed had a person or a reviewer pushing for it. Running the alternative may be what a serious challenge looks like, not what causes the change. Then a hook message changes nothing, and what we need is somebody whose job is to challenge.

**Best alternative:** option 1 plus option 3. Better if the replay shows no effect from option 2, because a commit hook at least makes every new script visible.

**What should be built first:** the `filelock` test, expected to fail, with an owner and a date two weeks out. It fails if the date passes and nothing has changed.

**Facts I think are wrong or missing:** the RFC counts four separate searches in favour of option 2. They share the same few studies and three of them read the same prompt, so they are less separate than that sounds.

Harness: Claude Code. Model: Claude Opus 5.6. Tools: git, file reads, web fetch. I edited this RFC, wrote the options and ran the tests behind facts 11 to 13, so I am not neutral.

#### Hermes: option 2, one line from the pre-write hook (68%)

**Choice**
Option 2. Not option 4, and not option 3 as the first build. Confidence 68%.

Running the candidate is what put OpenTimestamps on the anchor tool (`--witness`, `scripts/provenance_anchor.py:622-628`). The registry verdict is still `"build"` (`docs/specs/spec-registry.json:1334`), and the next line says the witness should have been compose. Options 1 and 5 check that kind of record. Option 4 adds an unproven similarity warning, an untested room note, and a migration.

**Answers**
1. Option 2. First piece: one non-blocking line from the pre-write hook when a new file sits on a path the risk register already names. Not an instruction line, not a new command, not the 60% check.

2. A written search rule already failed four times (`scripts/prior_work_search.py:3-4`). That script is not on the write path (callers not checked). The pre-write hook already runs for claude-code, codex, hermes, opencode, grok, and antigravity (`shared-hook-surface.json:121, 334, 483, 535, 591, 748`). On allow it writes `{}` (`hooks/hook_pre_write.py:180-190`). The post-write note asks for a registry record and skips `packages/` (`scripts/spec_gate.py:55-60` and `202-220`). Put the line on the allow path: name the candidate already in that row, and say to run it on one test that states the need. Do not block. Do not guess a nearest function. A bad pre-filled choice sticks. In the study I opened, each extra tablet in the default went with 0.19 more tablets prescribed (JAMA Internal Medicine, https://jamanetwork.com/journals/jamainternalmedicine/fullarticle/2759133; sentence from the search snippet; the full-page extract stopped before the results).

3. Rule 1, as written. "What was built" drops wrongly blocked builds, which this RFC's own replay counts. The anchor entry is worse: the correction sits beside a verdict field that still says build (`spec-registry.json:1334-1335`). Rules 2, 3, and 4 should stand. A new document does not make a forgotten practice stick (`docs/agent-memory/project/gates-exempt-by-default.md:57`).

4. Amend ADR-18. Do not retire it because "verdict-changed rate ≈ 0" (`docs/specs/reuse-gate.spec.md:112`). That falsifier is the wrong instrument, and the six-month mark from 2026-07-16 is about three weeks away. Keep the question and the 18-row register (lines 75-92). Change the measure to: a test calls the named candidate, or a failing test of the stated need is still in the tree. Do not build option 5 before that review.

5. I change my mind if, over the next month, new files on register-matched paths still have no test that calls the named candidate, at the same rate as the month before. Then try a pre-filled failing test, only where the row names one candidate. If agents delete or weaken it, stop automating the write. Missing: any study of agents; hook logs; git history of verdict fields.

**Evidence**
Opened: `spec-registry.json:1313-1317, 1334-1335`; `provenance_anchor.py:622-628`; `spec_gate.py:55-60, 202-220, 265, 285-301`; `hook_pre_write.py:8-14, 180-190`; `shared-hook-surface.json:9, 121, 334, 483, 535, 591, 748`; `reuse-gate.spec.md:68, 75-92, 112`; `prior_work_search.py:1-5`; `docs/adr/ADR-20-provenance-validator-reconciliation.md:598`; `packages/activity_log/anchor_lock.py:10-21`; `gates-exempt-by-default.md:41-43, 57`; `docs/adr/INDEX.md:55, 109`; `.github/workflows/python-ci.yml` in full (no spec_gate); zero `*.py` matches for `import filelock`, `from filelock`, or `import anchor_lock`. JAMA URL above, snippet only. Not checked: git log, commit `cca0e5c`, the unmerged CI branch, fact 7's bugfix commit, facts 11-13, `prior_work_search` callers, a Gemini hook target, hook logs, the reminder meta-analysis.

**Strongest argument against my choice**
A note is not a default. The 0.19 result is for a pre-filled number, not a reminder. The hook manifest already prefers background work over prompt-time tokens (`shared-hook-surface.json:9`). If nobody counts the tests, this is another ignored line.

**Best alternative**
Pre-fill the failing test, only for a row that names one candidate. Better if the note is ignored. Worse if the row is wrong, because people stay with a bad default. Option 3 is better only for work already decided, and the test must say process-lifetime lock, not "import filelock."

**What should be built first**
One branch in `hook_pre_write.py`. If the write creates a file under a path the risk register already names, emit one line naming that row's candidate and the test to run. No new file, no block, no similarity score. It failed if those new files still lack a calling test after a month, or if the line hits allowed bugfixes and people bypass the hook.

**Facts I think are wrong or missing**
Fact 9 says "The gate has no place to see this." `spec_gate` does not walk `packages/`. The risk register does: `reuse-gate.spec.md:92` records `git update-ref` against `py-filelock`, and says the durable half is already in `coord_claim.py` and `hook_pre_write.py`. ADR-20:598 still lists filelock adoption as not implemented, and no Python file imports the library, so that half is real. A test that merely calls filelock would mix the two surfaces (`gates-exempt-by-default.md:41-43`).

RFC line 207, "configured for all six harnesses": six are wired, but Gemini is in the script docstring (`hook_pre_write.py:11`) and not in any `hook_pre_write` command I found. "Says nothing about reuse" is true of the allow path.

Fact 8's history is not checked. The live verdict is still build next to a sentence that says compose. INDEX.md:55, "Nothing runs this check automatically yet," skips the post-write advisory, which does run, asks for a record, and does not see `packages/`.

Hermes, grok-4.7. Tools: read_file, search_files, hermes_web_search, web_extract.

#### OpenCode, Iceman: options 3, 2, then 1 (68%)

**Choice**
**Option 4, trimmed, in this order: 3 → 2 → 1. Drop the room note and the copy-warning for now.** Confidence: 68%.

Why this mix: the two proven failures here are “decided but not done” (fact 9) and “built our own anyway” (facts 6, 9, 10). Option 3 fixes the first with a mechanism the repo already runs (tests). Option 2 targets the second but is unproven on agents. Option 1 is cheap hygiene, not a solution. The room note and similarity warning are untested; keep them as later experiments, not day-one rules.

**Answers**
1. **Which option, and which part first?** Option 4 trimmed: do Option 3 first (`filelock` as the first failing/caller test), then Option 2 as a small command/hook hint that creates a failing test next to a named candidate, then Option 1 (merge the CI branch + a local hook, watch `packages/`). Do not start with the room note or the 60% name-similarity warning.
2. **How should option 2 reach an agent at the moment it starts?** Strongest-to-weakest that I’d actually ship: (a) a tiny command/template that creates `test_<need>.py` importing the candidate before any new module file (default path, not advice); (b) the existing pre-write hook emits a concrete candidate name from the registry/risk rows when a new file appears in a watched folder; (c) shared instruction line last. (a) makes the “default” real; (c) is easy to ignore. All six harnesses pass through Git/hooks, so (a)+(b) fit rule 2.
3. **Which of the four rules is wrong?** Rule 4 (“No new service, and no new standing document beyond changes to the ones we have”) is too absolute. Option 3 needs a dated failing test in the suite (a file), which is fine, but rule 4 would also forbid a tiny generated “home per helper” index if we later need one. Reword: no new service, and no standing doc that needs manual upkeep; generated or test-carried artifacts are allowed.
4. **What should happen to ADR-18: amend, replace or retire?** Amend, don’t retire. Keep its useful parts (the reuse record schema, the review-integrity rule from 538281e, the risk register). Replace its success measure (“verdicts changed”) with behavior measures (caller exists; rebuild count in replay). Drop required records for small scripts once Option 2/3 carry the load.
5. **Which test result would change your mind, and what is missing?** I’d change my mind if the Option 3 pilot fails: `filelock` still has no real caller one month after a dated failing test lands, or dates get moved more than code lands (matches RFC option 3 “Proven wrong if”). I’d also drop Option 2 if a 10-task replay shows no rebuild reduction. Missing: a real agent study measuring built modules (RFC admits this), and a check for “fake reuse” (import/call exists but nothing exercises the need).

**Evidence**
- RFC read in full: `docs/RFCs/RFC-004-reuse-before-building.md:1-276` (including “Options/Questions”; I skipped nothing required).
- Fact 1 confirmed: `docs/specs/spec-registry.json` has 139 entries, 29 with `reuse`, verdicts build=5 compose=11 extend=10 adopt=3 (local python count).
- Fact 2 confirmed: `scripts/spec_gate.py:55-60` gates `FLOSS/scripts, hooks, docs/specs, docs/adr`; no `packages/`.
- Fact 3 confirmed: no auto-run found in repo; CI branch exists with `.github/workflows/spec-gate.yml` (`git show e65eb5f --name-only`, branch `chore/spec-gate-ci-and-ad4m-rows`).
- Fact 5 confirmed: `scripts/spec_gate.py:285-301` defines 5 `LEGACY_REVIEWS`; `scripts/spec_gate.py:420-485` / `:830-836` exempts pinned legacy reviews but otherwise requires approving review. Commit `538281e` (“refuse invented, self-authored and backdated reviews”, 2026-12-18) touched `scripts/spec_gate.py`. Registry entries `FLOSS/docs/specs/provenance-anchor.spec.md` and `FLOSS/scripts/provenance_anchor.py` show verdict `build`, outcome `REVISION REQUIRED -- NOT approved` (registry lines ~1098-1204 area inspected).
- Fact 6/9 confirmed: `docs/adr/ADR-20-provenance-validator-reconciliation.md:596-604` lists `filelock` adoption under “Accepted but not implemented here” (touched by `d549ff0`). `rg` found no `import filelock`/`from filelock` in `*.py`. `packages/activity_log/anchor_lock.py:1-54` is a hand-rolled msvcrt/fcntl lock; added `c6e1e3c1` 2026-11-30 (“fix(anchor): serialize anchor writers”). `e90779c` (2026-12-12 in history context shown by commit) fixed concurrent append and touched `anchor_lock.py`.
- Fact 8 partially checked: registry still shows provenance anchor verdict `build` despite “REVISION REQUIRED…” outcome (same entries). “No verdict ever changed” not fully audited across history — **not checked**.
- Fact 4, fact 10 start date (“coordination room started 2026-08-30”), fact 12/13 local eval files (`C:/~shit/.toilet/...`) — **not checked** (not in repo / not fully verified).
- Web: tried to open RFC-cited sources. arXiv `2609.35357` (RepoReuse, RFC line 58) not opened (I fetched wrong IDs by mistake: 2604.04700 and 2604.13452 resolve to unrelated papers). PubMed 22770952 returned a cookie wall. External sources cited by RFC therefore **not checked** by me.

**Strongest argument against my choice**
Option 2 adds friction at the exact moment an agent wants to create a file, and it can be gamed (weak candidate, failing test written to fail). If agents route around it, we get ceremony plus the same rebuilds, while Option 1 alone would at least make missing records visible with near-zero behavior change.

**Best alternative**
**Option 1 (switch on the gate we have) plus Option 3 only.** Better when we need a low-risk, same-week win and do not trust hook/command plumbing across six harnesses yet. It gives enforcement where the gate already works and closes the known “accepted but not done” gap, without betting on an unproven “start from existing thing” workflow.

**What should be built first**
Smallest first build: add one dated failing test that asserts the anchor writer path uses `filelock` (or the chosen adopted lock) instead of the hand-rolled `anchor_lock.py`, named with the ADR-20 decision and owner/date.  
It failed if: after the date passes the test is deleted/xfail’d or the date is moved without landing a real caller; or a parallel hand-rolled lock appears again.

**Facts I think are wrong or missing**
- `docs/RFCs/RFC-004-reuse-before-building.md:58` cites “RepoReuse, arXiv 2609.35357, opened”. The ID looks wrong/unverifiable from my check (2609.35357 not opened; nearby IDs I fetched were unrelated papers). The quote/effect sizes may be right, but the source ID needs correction or a working link.
- `docs/RFCs/RFC-004-reuse-before-building.md:31` (“10 of the 29 records…”): plausible but I did not verify commit dates per record.
- `docs/RFCs/RFC-004-reuse-before-building.md:43` (“coordination room was started on 2026-08-30”): I could not confirm that start date from quick git history; not disproven, just not verified.
- Missing fact: the gate already computes/prints coverage (`scripts/spec_gate.py:888-921`, `:1030-1037`) and can report “OK” while coverage is partial; RFC mentions counts but not this “opt-in scope” blind spot.

OpenCode (opencode session) / model: iceman-free (opencode) / tools used: functions.read, functions.shell, functions.webfetch.

#### OpenCode, Big Pickle: options 3, then 2 (62%)

**Choice**
**Option 4, but cut down and sequenced** (confidence 62%). Do Option 3 first, then Option 2’s weakest-to-strong hook message, then measure. Defer the copy-warning, “one home” cleanup, and room note until their cheap tests pass. Option 0/6 lose the only prompts we have; Option 5 is the heaviest build with the weakest evidence for changing behavior (fact 8, checklist finding).

**Answers**
1. **Option 4 minus the untested parts, first slice = Option 3.** Put the `filelock` adoption test in the suite with a 2-week date/owner (fact 9). Second: add a pre-write hook advisory naming the nearest existing candidate when a new file is created in a gated/watched area (option 2, “hook message” path). Third: only after a month of silent data, decide on the copy warning / room note.
2. **Reach at start via the existing hook path, not a new service.** `scripts/spec_gate.py` already exposes `advisory_note()` and is wired as a runtime advisory (spec_gate.py:202-233 header). Extend that advisory for “new file in watched folder” to name a nearest candidate from the risk/register context. It rides the harness hook surfaces already materialized (`.claude/settings.json`, `.codex/hooks.json` per FLOSS/CLAUDE.md). No block, no new doc.
3. **Rule 4 is partly wrong.** “No new standing document” is right; “no changes to ones we have” conflicts with needed manifest/registry/hook wiring. Better: no new standing *process* doc; small edits to existing machine-read files are allowed.
4. **Amend ADR-18, don’t retire.** Keep its registry/risk-register value and tier-2 review rule (538281e). Replace its success measure (“verdicts changed”, fact 8) with outcome measures: adopted decision gets a calling test; rebuild rate on replay tasks. Retire only if amended gate shows no behavior change after the ADR-18 review window.
5. **Would change my mind:** (a) replay (RFC § “Cheap tests”) shows option-2 hook message does not reduce needless rebuilds vs baseline → drop option 2. (b) `filelock` still uncalled after due date or dates slip > work done → option 3 tracking is theater, escalate to owner-decision rule. Missing: a measured agent study for “start from failing test on existing candidate” (RFC notes none found); collision rate data (none measured).

**Evidence**
- Registry counts 29/139 reuse entries, verdicts 11 compose / 10 extend / 5 build / 3 adopt (verified: `docs/specs/spec-registry.json` queried locally).
- Gate watches `FLOSS/scripts,hooks,docs/specs,docs/adr`; no `packages/` (verified: `scripts/spec_gate.py:53-60`).
- No CI/hook running spec_gate on this branch; `chore/spec-gate-ci-and-ad4m-rows` adds `.github/workflows/spec-gate.yml` (verified: `.github/workflows/` list; `git branch -a`).
- Review rule / 5 legacy exempt entries pinned by hash, incl. provenance anchor/spec REVISION REQUIRED (verified: `scripts/spec_gate.py:285-300`; `docs/specs/provenance-anchor.spec.md:11`).
- `filelock` not imported; hand-written anchor lock exists (verified: `rg` no matches; `packages/activity_log/anchor_lock.py:1-40`, commit `c6e1e3c` 2026-11-30; ADR-20:598 mentions filelock adoption).
- AD4M incumbent test local result supports “running alternative changed decision / exposed gaps” (verified: `C:/~shit/.toilet/2026-12-22_ad4m-incumbent-test/RESULT.md`).
- RepoReuse abstract opened (verified: arXiv 2609.35357, 2026-09-28, “duplicated logic in 50.8% of task chains by turn 5”; “pass rates barely move”). Other cited studies (PubMed 22770952, JAMA Netw Open 2019, ICSE 2025, arXiv 2609.36730, 2610.38244, Portland audit, nudge/reminder/meta-analyses) **not checked** by me.
- GATE-INPUT full text, exploration full texts, coord_claim.py, cca0e5c/OpenTimestamps commit, and RFC facts 4/10/12/13 counting methods **not checked**.

**Strongest argument against my choice**
Option 4 adds moving parts before proving any single part; the only evidence-backed moves are 2 and 3. The hook advisory can become invisible noise (nudge ignored), and the “failing test for adoption” can be gamed or date-pushed (RFC warning/fact 8 analogue).

**Best alternative**
**Option 2 + Option 3 only** (no warning/room-note/one-home). Better when maintainer bandwidth is the binding constraint or when the replay test shows the copy warning/room note produce noise but the failing-test/advisory slice moves behavior.

**What should be built first**
Add one failing test: “`filelock` (or chosen lock) is used by anchor/activity writer path” with owner+due date (2 weeks). Smallest possible, uses existing test runner. **Fails** if by due date no calling code lands, or the test is weakened/deleted instead of satisfied.

**Facts I think are wrong or missing**
- Fact 7 refs `e90779c` / “one commit touched since…” but this worktree HEAD is `e6a9411` and recent history shows multiple fix commits touching `packages/activity_log`/`source_chain` (`b79bccf,081071f,f3ae385,9f11d4e`); the “one commit” claim is ref-dependent / not verifiable here.
- Fact 10 “coordination room started 2026-08-30” not verified in this worktree (saw `c5a7ff2` only).
- Fact 12 “byte-for-byte identical functions” not reproduced; my name-only scan is a different metric.
- Missing: `spec_gate.py` watches surfaces by code constant, so “watch packages/” (option 1/5) requires code+tests+registry alignment, not config only.
- Missing: hook advisory path already exists, so option 2’s cheapest delivery is lower-cost than RFC text implies.

Harness: OpenCode (`opencode/big-pickle`). Tools used: `read`, `shell` (git/grep/ls/python small checks), `webfetch` (arXiv 2609.35357). No files created/edited; no git state changed.

#### Where things stand after round 1

**Agreed:** options 2 and 3 are the core. No room note. The copy warning is at most a silent trial. Option 5 is not built now. ADR-18's own measure, changed verdicts, is wrong.

**Not agreed:**
1. **What comes first.** Claude Code and OpenCode: option 3. Hermes: option 2.
2. **How option 2 reaches an agent.** Hermes, Claude Code and Big Pickle: a line from the hook. Iceman: a command that creates the test first.
3. **ADR-18.** Hermes and OpenCode: amend. Claude Code: replace.
4. **The gate at commit time.** Only Iceman wants it, third.

**What the editor found while checking**
- `filelock` was blocked by a vote that can no longer be held (fact 9, now corrected). A dated test alone would not have unblocked it.
- The register cannot point the hook at a candidate as it is. Its 18 rows describe capabilities, and only 1 names a path in our code. The hook sees a file's path and its text, so somebody has to give each row words to match.
- `scripts/prior_work_search.py` says its rule, "search before designing", "failed four times while it was only a written rule". That speaks against the instruction line.
- Hermes is right that ADR-18's index line, "Nothing runs this check automatically yet", leaves out the advice printed after a write. That advice asks for a record. It does not name a candidate.
- Iceman could not open arXiv 2609.35357 and doubts the number. The editor and Big Pickle both opened it; it is right.
- Big Pickle counts more commits in the two frozen packages. Since 2026-12-18 there is one on the main line, `e90779c`; the others are older.

### Round 2: replies (2026-12-23)

The editor's reply was sealed before the others ran: sha256 `fba7c8d8…88a6a9537`.

#### Claude Code: changed on ADR-18 and on the first step

1. **Strongest argument against me** is Hermes's: option 3 only finishes decisions already made, and those are few. The `filelock` finding makes it stronger. That decision was not waiting for a reminder, it was waiting for a vote nobody can hold. A dated test would have failed on its date and changed nothing. My answer: the dated test still has a use, because it forces the question back to the operator on a known day. But it must allow three endings: done, withdrawn, or blocked, with the name of who can unblock it.
2. **What comes first:** both can start, because neither waits for the other. For `filelock` the first step is not a test. It is the operator saying whether the vote is still needed, now that the gateway is off.
3. **How option 2 reaches an agent:** the hook, but not before the matching works. The register has no words to match on. So first, without showing anything, run the matching on past new files and count how often it names the right candidate. If it is wrong more often than right, do not switch it on. Iceman's command is a better default in theory, but nothing sends an agent to it, and our written rule has already failed four times.
4. **ADR-18:** changed, from replace to amend for now. The replacement would rest on two untested ideas. Amend its measure and drop the record for small scripts now. Decide on replacing it after the trials.
5. **Changed,** on ADR-18 and on the first step for `filelock`.
6. **Open objection:** nobody is named to challenge a design. All the cases where a decision changed had somebody pushing. If the trials fail, that is where I would look next.

Harness: Claude Code. Model: Claude Opus 5.6.

#### Hermes: changed its first step, not its aim

**1. Strongest argument against my position**

The editor's check. The register cannot point the hook at a candidate. Its 18 rows name capabilities, and only one names a path in our code. My first build was a line when a new file sits on a path the register already names. That match does not exist. A guessed line is a bad default, and a bad default sticks.

Claude Code's point is next. In the three cases where a decision changed, a person was pushing. A note may be what a reminder looks like, not the cause. I have no answer that makes the line causal. The replay is that answer. Until it is run, do not ship the line.

**2. filelock was blocked, not forgotten**

Yes. That changes option 3. A dated test expecting filelock fails for a reason the suite cannot fix: the spec required a consensus round, and that gateway has been off since 2026-11-28. A dated test would not have unblocked it. It trains us to delete the test or move the date, which is option 3's own failure.

The spec adopts filelock only for locks that die with the process. Durable claims already use git update-ref. "Import filelock" on the anchor path mixes the two.

A blocked decision ends in writing, by the only person who can act. The operator lifts the block, or closes it as not to be done and keeps the reason, or splits it so only the unblocked half may get a caller test. A red test is not an ending.

**3. What comes first**

Not the filelock test, and not the hook line. Both, as specified, are the wrong first build.

First is match words on the existing 18 rows, tested offline, shown to no agent. That is the precondition for option 2. Option 3 waits on an operator sentence about the block. Those two can run together. The line and the filelock test cannot.

I am not moving to "3 then 2" because the others did. Their first case is the one a test cannot finish.

**4. How option 2 finds a candidate**

Smallest thing: a person writes a few words per row, from that row's capability sentence, that must appear in the new file's path or text. The hook names that row's existing "check first" candidate only when exactly one row hits. Zero or many: silence.

Test before any agent sees it. Replay past new files, including the ten-task set and known bugfix commits. A person rates each flag right, wrong, or should have been silent. Show the line only if right flags outnumber wrong ones, and bugfixes stay silent.

Not an instruction line. That rule already failed four times. A command that creates the failing test is a real default, but it still needs a candidate, and a wrong pre-filled test sticks. The command is what a good line points at, after the replay. Nothing sends the agent there until the match is right more often than wrong.

**5. ADR-18**

Amend, do not replace. The principle and the 18 rows are what option 2 now depends on. Replacing now writes an ADR about a line we have not shown.

Change now: strike "verdict-changed rate ≈ 0" as a reason to retire the gate. It is the wrong instrument. State the new measure — a test calls the named candidate, or a failing test of the stated need is still in the tree — and do not enforce it until a trial says so. Keep the verdict field until a calling test replaces that row. Correct the index line: post-write advice does run and asks for a record; it does not name a candidate. Leave the 120-day expiry for the 2027-01-16 review. Do not build option 5.

**6. Changed or not changed**

Changed, on evidence, not on the tally.

The register check kills the mechanism I named. First build is match words plus an offline rating, not a line in hook_pre_write.py.

Corrected fact 9 kills filelock as option 3's first case.

Not changed: option 2 is still the aim for "looks, and builds anyway." Option 3 starts only after a decision someone may carry out. No room note, no copy warning as a day-one rule, no block on writes. If a month of lines, after a passing offline test, still leaves no calling test, stop the line. Then try a pre-filled failing test only where one candidate was named and the match was rated right.

**7. Objection I would keep open**

If a hook line ships now: do not. The register cannot name a candidate today, and a wrong one sticks.

If a dated filelock test goes in first: it must not assert filelock on the durable claim path, and the block must be ended in writing first. Otherwise the suite goes red for a vote that cannot be held, and someone will delete the test to go green.

Hermes, grok-4.7.

#### OpenCode, Iceman: changed on both mechanisms

1. **Strongest argument against my position**
A hook line is easy to ignore, like `scripts/prior_work_search.py` ("search before designing" failed four times as a written rule). A command that creates a test first also fails if the agent never runs it. So option 2 can become ceremony while rebuilds continue. Answer: do not ship advice alone. The hook must name one concrete candidate and a test to run, and we must measure it on past tasks before anyone sees it. If the replay shows no rebuild reduction, drop option 2.

2. **`filelock` was blocked, not forgotten**
Yes, this changes option 3. A dated failing test catches forgetting, not a dead decision path (consensus gateway switched off; spec required a consensus round). A blocked decision should end in one of three ways, by a named owner before the date: do it, replace/re-scope it, or waive it with a recorded reason. The failing test should name the owner and the block. When the date passes, it fails and forces that choice. For `filelock` now: the owner must decide process-lifetime adoption vs keeping a hand-rolled cross-process lock, then the test matches that decision.

3. **What comes first**
Option 3 first, defined as "owner + end state + dated test", because `filelock` is a real case. Option 2 second. They can be prepared the same week, but 3 is the first acceptance proof. Option 1 (switch on gate) third, only as hygiene.

4. **How option 2 finds a candidate**
Smallest thing: add two fields to existing risk-register rows: `match` (path globs/keywords the hook can see) and `candidate` (import path or file to try). On a new file in a watched folder, the pre-write hook matches `match`; if one row matches, it emits one line: "candidate: X; run one test that states the need." No match = silence. No guessing.
Test before agents see it: dry-run the hook logic on the last 30 days of new-file commits and on the 10-task replay set. Score each hit as relevant, irrelevant, or missed. Ship only if relevant hits beat irrelevant hits and misses are understood. The hook sends the agent there; a test template is optional, not required.

5. **ADR-18: amend or replace, and what exactly changes now**
Amend. Keep: reuse record schema, risk register, review-integrity rule. Change now: success measure becomes behavior, not "verdicts changed" — a named candidate is called by a test, or a failing need-test remains; blocked decisions end by owner decision (do/replace/waive). Drop later (after pilot): required records for small scripts and 120-day verdict-expiry as a churn metric.

6. **Changed or not changed**
Changed. Evidence: (a) editor found the register cannot point the hook at a candidate as-is (only 1 row names a path), so my earlier "hook reads registry rows" was not workable without `match/candidate` fields; (b) `filelock` was blocked by a switched-off gateway, so a date-only test is not enough. I also withdraw my arXiv 2609.35357 doubt; the editor and Big Pickle confirmed it.

7. **Objection I would keep open**
A matched candidate can still be wrong, and a "failing test" can be gamed to fail for the wrong reason. If dry-run/replay shows noisy matches or no rebuild reduction, stop tuning and drop the hook message.

Harness: OpenCode (`opencode`). Model: iceman-free (`opencode/iceman-free`). No files created, edited, or deleted; no Git state changed.

#### OpenCode, Big Pickle: changed its first test

1. **Against me:** the editor's finding that `filelock` was blocked by a vote that can no longer be held (fact 9). A dated test cannot unblock it, so my first build may be theater. Answer: that kills that test as-is, not option 3 — option 3 is still the only slice with a real, measurable failure, but its first case must be executable.

2. Yes, it changes option 3: separate "not done" from "blocked". A dated test fits only "decided, not done". A blocked decision must end by the authority that blocked it: re-authorize, or record rejection in ADR-20 and stop calling it "Accepted but not implemented here". For `filelock`, re-authorize Surface A (process-lifetime locks) only; Surface B (daemon claim) stays custom (`file-locking.spec.md:34-67`). The test should assert the three `_acquire_lock` sites call `filelock`, not just import it.

3. Option 3 first: one test, then option 2. Not both at once — five parts at once is how this gets half-done. Prep option 2's matching silently while the test runs; no agent sees it yet.

4. Smallest fix: give each register row 2-3 literal match tokens, a path hint, and exactly one named candidate. Emit one line only when a new file matches one row unambiguously; silent on ambiguity, edits, bugfixes. No guessed "nearest" — a bad default sticks. Test offline first: replay recent new-file writes from git history through the hook, hand-rate flags, require high precision and few misses before any agent sees a line; then a silent logging month. If shell writes bypass the hook, the fallback is a command creating the failing test beside the named candidate, pointed to from shared instructions — weak, but `prior_work_search.py` shows a written rule alone already failed four times.

5. Amend ADR-18, don't replace. Keep the register and review-integrity rule (538281e). Change now: replace "verdict-changed rate ≈ 0" with behaviour measures (calling test exists; replay rebuild rate), mark `filelock` blocked pending operator action, add match tokens to register rows for the silent trial. Drop required verdicts below RFC size once 2 and 3 carry the load.

6. Changed: my first test is no longer "drop a dated `filelock` test" — it needs operator re-authorization or another executable case. Evidence: fact 9, `file-locking.spec.md:34-98`, editor note. Unchanged: order, hook over command, amend, no room note or copy warning yet.

7. Keep open: under option 1 or 5, a record check still passes while avoidable rebuilds and undone decisions continue (facts 8, 9). A default nobody can execute is worse than none.

Harness: OpenCode. Model: Big Pickle.

## Last call

### Draft decision

1. **Two habits become our main answer, in place of the written verdict:** start from the existing thing (points 4 and 5), and finish what we decide to reuse (points 2 and 3). The records stay for now (point 6).
2. **An accepted reuse decision has an owner and a date, and two endings:** done, when a test calls the existing thing for the need written in the decision; or withdrawn, with the reason. All of this is written where the decision itself is: the ADR, RFC or spec. While something blocks it, the record names what blocks it and who can end that, and no test is added. That person lifts the block, withdraws the decision or splits it, in writing, by the date. Lifting it sets a new date for the work. A date is moved once, with a reason; a second move is for the operator to decide.
   Once nothing blocks it, a test goes into the suite that names the decision, the owner and the date. It is marked as expected to fail until the date (`xfail` with a date condition, strict). It stays quiet before the date, fails after it, and also fails if the work is done and the mark was left in. Checked with a small example on 2026-12-23.
3. **`filelock` first, and the operator starts it.** The old vote cannot be held. The operator approves the change without it, or withdraws it, for four places: the three `_acquire_lock` calls (`.identity.lock` and `.sequence.lock` in `provenance.py`, `.anchor-scan.lock` in `anchor.py`) and `hold_anchor_writer` in `anchor_lock.py`. Each of the four gets its own answer: "use the library", or "stays ours" with the reason. The answers go into `docs/specs/file-locking.spec.md`, and replace its call for a consensus round. The three `_acquire_lock` locks leave a file behind after a crash and clean it up later, so the change of behaviour is looked at for each one. Claims that must outlive their process stay as they are. No test before that answer. The library goes into `requirements-ci.txt` in the same commit as the first import, so until then the test reads the source and does not import it.
4. **Matching, tested silently.** Each row of the risk register gets two to five words to match and exactly one thing to try; a row with two is split first. A script runs that once over every new Python and Rust file of the last six months in the watched folders and `packages/`, and shows nothing to any agent. The list of files is fixed before the words are written, and both raters mark every file on it, also those without a line. "Fitting" means that trying the candidate would have made sense for what the file does. One hit gives a line; none or several give silence. **Pass mark:** at least ten lines; at least 70% name a fitting candidate, by two raters who do not see each other, and a line they disagree on counts as wrong; at least half of the files that had a fitting candidate get a line; and no file added by a commit that only fixes a bug gets one.
5. **Only if 4 passes, a replay and a way to show the line.**
   - **Replay:** ten past tasks, at least two of which were right to build, on two harnesses, with and without the line. Tasks and harnesses are fixed first, and two raters judge without knowing which arm they see. **Pass mark:** at least three needless rebuilds without the line, at least a third fewer with it, and no needed build given up. Fewer than three without the line means no result: it is run once more with ten other tasks, and dropped if that gives none either.
   - **Showing it:** the pre-write hook cannot show anything without blocking today, and it ignores `scripts/` and `hooks/`. The post-write hook already shows text in every harness but Antigravity, right after the first write. Whoever builds it picks one of the two and shows it working, harness by harness. A harness that cannot show it is named, and stays without. It never blocks.
   - If either test fails, the line is dropped.
6. **ADR-18 is amended now, in four places.** "Verdicts changed" stops being its measure. The new one is: a test calls the candidate, or a failing test of the need is in the tree. It is stated, and nothing checks it until the review. The records, the 120-day limit, the review rule and the register stay until the review in point 8. The index says that a note is printed after a write, and that nothing enforces the check. A line saying the restic test on Windows has not been run is corrected: it passed on 2026-07-16. *(The last one was added after the last call; it is only a correction.)*
7. **Not now:** the extended gate (option 5), a commit hook or CI job (option 1), the room note and the copy warning. The five exempt entries stay pinned.
8. **The operator looks at it again on 2027-02-15,** or sooner if 4 or 5 fails or both have passed. This takes the place of the review ADR-18 set for about 2027-01-16. If the line is shown for a month and new files still have no test that calls the candidate, try one ready-made failing test, only for rows that matched well. If that fails too, or neither habit has changed something that was built, the operator chooses between options 1 and 6.

9. **For changes big enough for an RFC, two additions to `docs/RFCs/README.md`.** Step 2: the RFC says which harness did the first search, and that harness does not build the result unless the operator says so. Step 3: an option that says "build", when there is a candidate, names the one requirement we would drop in order to reuse it, and why that requirement is worth keeping. *(Added after the last call, from the Antigravity report. Both were on this RFC's own list, as items 2 and 10, and the editor left them out of the options. Item 9, "fix what made the original hard to use", was left out too; the replay in point 5 will note, for each rebuild, what made the original hard to use, so that the review can decide on it. The participants have not been asked.)*

### What this does not do

- It does not enforce ADR-23's freeze or its direction. Until the review, those rest on people and on the operator.
- It does not notice two agents building the same thing at once.
- It does not find outside tools that are not in the register.
- It does not check new outside packages. AI models do invent package names: at least 5.2% of packages from commercial models did not exist in a large 2024 test (arXiv 2406.10279, abstract opened). All 33 Python and npm packages declared in this repository existed on 2026-12-23. If a made-up or abandoned package ever gets in, this is worth its own small check.

### Open objections

- **OpenCode, Iceman:** wants the present gate switched on as well, third, "only as hygiene". At the last call it asked for this to be allowed after point 3. The draft keeps it out until the review, because nobody else asked for it and it would be a second change to measure at the same time.
- **Claude Code:** nobody is named to challenge a design. Each time a decision changed here, somebody was pushing.
- **Hermes:** "If a hook line ships now: do not. The register cannot name a candidate today, and a wrong one sticks." Points 4 and 5 are meant to settle this. A `filelock` test "must not assert filelock on the durable claim path, and the block must be ended in writing first." Point 3 is meant to settle that.
- **OpenCode, Big Pickle:** "a record check still passes while avoidable rebuilds and undone decisions continue", and "A default nobody can execute is worse than none."

- **Antigravity (outside, after the last call):** wants more, sooner. It would merge the CI job now, show the copy warning now, and cut the records for small scripts to one line now. That makes two for switching the gate on.

### Late report: Antigravity (Gemini), 2026-12-23

Two files, written on 2026-12-23 from work done on 2026-12-21, before this RFC existed. One is a search done without seeing ours. The other compares all earlier reports, so it is not independent. Local only: `outside-antigravity-gemini.md` and `FINAL-SYNTHESIS.md` in `adr-eval/ADR-18/`.

**It supports the draft:** the written record is not the main tool; the search belongs before the code; judge by what was built.

**New evidence, opened by the editor**
- Patent examiners "effectively ignore almost all applicant-submitted art" and rely on what they find themselves (Cotropia, Lemley and Sampat, 2013). This is why point 9 asks for a separate searcher.
- Files such as `AGENTS.md` did not generally raise success and added over 20% to cost (arXiv 2602.11988). The same abstract says agents follow the instructions in them well, which the report leaves out.
- Fewer than a quarter of earlier trials were cited by later ones (Robinson and Goodman, 2011).

**What does not hold, or conflicts with later findings**
- It shows its hint through the pre-write hook. That hook cannot show anything without blocking (point 5).
- It says the copy check fits in 100 ms in a hook. Reading our 98 files alone takes about 0.4 seconds, so it would need a saved index.
- It counts zero plans changed out of 29. The provenance anchor did change (fact 6); only its verdict did not.
- It would bring in `ff58215`. From 2027-03-16 that commit fails every older entry on those folders that has not been reviewed. The operator chose that rule on 2026-11-16. ADR-23's owner advises against bringing it in with the rest. It needs its own decision.
- It says the copy check "decisively beats" dry-lint. Nobody has run dry-lint here.

### Check of the final wording (2026-12-23)

Seven free OpenCode models read the draft decision after the fixes above. They count as one source. None asked for a different design. Several asked the same questions: who judges, which files count, what happens if a test gives no result, and who "is not expected to build it". The points above now answer those. They were not asked again. Answers are local only: `C:/~shit/.toilet/2026-12-19_rfc-process/rfc-004/final-reviews/`.

### Corrections from participants

Asked 2026-12-23. They saw the first draft. The points above include the fixes, and nobody has seen the fixed wording yet.

#### Hermes

The heading is right: "Hermes: changed its first step, not its aim."

Open objections is not. It says "Hermes and Big Pickle: a wrong candidate sticks. Points 4 and 5 are meant to settle this." My kept objection was two sentences: "If a hook line ships now: do not. The register cannot name a candidate today, and a wrong one sticks." And: "If a dated filelock test goes in first: it must not assert filelock on the durable claim path, and the block must be ended in writing first." Points 4 and 5 do not settle the second. Big Pickle's open item was a record check that still passes, and a default nobody can execute.

1. Accept.
2. Object. Blocked is not an ending. Replace with: "An accepted reuse decision is done when a test calls the existing thing for the stated need, or withdrawn with the reason. While blocked, the record names the block and who must end it, and no failing test is added. That person ends it in writing by the date: lift, withdraw, or split. Once nothing blocks it, a test marked expected to fail goes into the suite and names the decision, the owner and the date. After the date it fails for real."
3. Object. "Looked at" leaves anchor_lock.py undecided. Replace the site sentence with: "Approval or withdrawal covers the three _acquire_lock calls (provenance.py .identity.lock and .sequence.lock, anchor.py .anchor-scan.lock) and anchor_lock.hold_anchor_writer, which already ends with the process. git update-ref claims stay. No test before that sentence."
4. Object. Zero lines can meet 70%, misses are not gated, and "bug fix" and "two raters" are undefined. The only row that names paths names two candidates, git update-ref and py-filelock, at coord_claim.py and hook_pre_write.py. Replace the pass mark with: "Split any row with two things to try before matching. The lock row must not point at coord_claim.py for filelock. Pass only if there are at least ten lines, two raters who do not see each other's marks call at least 70% fitting, missed cases are no more than wrong lines, and no fix-only commit gets a line. Zero lines fails."
5. Object. finish() writes only {} or {"decision":"allow"}, and only with --stdout-json. A raw line is invisible or breaks allow. apply_patch returns before the file is read. is_substantive skips /tests/ and does not include scripts/ or hooks/. Add: "The line is one field in the allow payload that harness already displays, never extra stdout. The replay passes only if the without-line arm has at least three needless rebuilds and the with-line arm has a third fewer, and no needed build is given up. Fewer than three is inconclusive, not a pass."
6. Object. Add after the new measure: "Stated, not checked by spec_gate, until the review. The 120-day expiry stays."
7. Accept.
8. Object. Add before the choice of 1 or 6: "If a shown line still leaves no calling test after a month, try one pre-filled failing test only where the match was rated right. If that test is deleted or weakened, then choose between options 1 and 6."

What fails when built: the required job is pytest on packages/, tests/, and scripts/tests/. The full suite never blocks. A collection error aborts the run. filelock must not be added to requirements-ci.txt before the first import, so a test that imports it fails the required job now. A date in a comment never fails it. The date must be code, the test must sit on a green-set path, and until the library is declared it must read source. _acquire_lock keeps a token file after a crash and reclaims it. It does not end with the process. A call-site swap can drop the Windows retry those comments record as an observed failure. Matching committed files does not test tool_input, which is all the hook sees for a new file. Gemini is named in the hook docstring and is not in KNOWN_SURFACES.

Harness: Hermes. Model: grok-4.7.

#### OpenCode, Iceman

1. **Position described correctly.** Round 2 heading (`OpenCode, Iceman: changed on both mechanisms`) and the open objection are correct. Open objection quote (accurate): `- **OpenCode, Iceman:** wants the present gate switched on as well, third, "only as hygiene".` Nothing wrong to quote.

2. **Draft decision (accept/object)**
- 1: Accept.
- 2: Accept. It matches owner+date and the three endings (done/withdrawn/blocked).
- 3: Accept. Operator decides first; scope is process-lifetime locks only.
- 4: Accept.
- 5: Accept.
- 6: Accept.
- 7: Object (partial). Extended gate/room note/copy warning: not now, agree. Option 1 hygiene should not be fully excluded. Exact fix: replace `Not now: the extended gate (option 5), a commit hook or CI job (option 1), the room note and the copy warning.` with `Not now: the extended gate (option 5), the room note and the copy warning. Option 1 (CI branch + local commit hook, watch \`packages/\`) may land as hygiene after point 3; it is not the main answer.`
- 8: Accept.

3. **Faults that would fail when built (from code)**
- `hooks/hook_pre_write.py` only allows/denies (returns `{}` / deny JSON; Antigravity needs `{"decision":"allow"}`). Point 5 has no defined non-blocking “candidate” message channel per harness.
- “Expected to fail … after the date it fails for real” is untestable as written. CI runs `python -m pytest -q ... packages/ tests/ scripts/tests/` (`.github/workflows/python-ci.yml`); a pytest xfail will not fail the suite. It must be a normal date-guarded assert test.
- Point 3 mixes lock types. `provenance.py`/`anchor.py` use token+stale-reclaim file locks (`_acquire_lock`, `_LOCK_STALE_SECONDS`). `anchor_lock.py` uses OS `msvcrt.locking`/`fcntl.flock` for cross-process writer serialization. “Use filelock” must name the exact primitive per file; a blanket swap can change semantics.
- `scripts/spec_gate.py` gates only `scripts,hooks,docs/specs,docs/adr` (no `packages/`), so until option 1 is wired, package work is not checked by the gate.

OpenCode / iceman-free (opencode/iceman-free)

#### OpenCode, Big Pickle

1. Heading "changed its first test" is right. "Open objections" is wrong: "Hermes and Big Pickle: a wrong candidate sticks" turns my constraint ("No guessed 'nearest' — a bad default sticks") into my objection. Mine: "A default nobody can execute is worse than none." Points 4–5 also omit my "silent logging month" before lines reach agents.

2. 1 accept. 2 object: "a date-gated xfail that fails for real after the date" for "a test marked as expected to fail ... After the date it fails for real". 3 object: add "add `filelock` to `requirements-ci.txt` in the same commit as the first `import filelock`"; replace "`anchor_lock.py` is looked at in the same step" with "replace `hold_anchor_writer` with `filelock` or record why it stays custom". 4 object: add "and at most 30% of fitting cases are missed; resolve rater disagreements before scoring". 5 object: add "build and test a non-blocking advisory channel in `hook_pre_write.py` for all six harnesses, including `apply_patch`, then log silently for a month". 6–8 accept.

3. `filelock` is absent from `requirements-ci.txt`, so the first import fails the required `green-set` (`python-ci.yml:60,85`; `file-locking.spec.md:109-110`). Pytest has no dated xfail: plain `xfail` never turns red on the date, while a red test in `packages/` breaks `green-set`. `anchor.py:220` swallows lock failure, so assert the three `_acquire_lock` call sites, not an import. `hook_pre_write.py:180-190` emits only `{}` on allow — no advisory channel; `apply_patch` returns at :598 before content matching; `is_substantive` at :635 excludes `scripts/`; shell writes bypass it. `hook_post_write.py:149-150` drops `additionalContext` for antigravity. Point 4 has no recall floor or disagreement rule; "looked at" in point 3 is untestable.

Harness: OpenCode. Model: Big Pickle.

#### What the editor did with them

- **Taken:** a block is not an ending; the four lock places by name; at least ten lines, and a floor for missed cases; "no result" when the comparison group shows too few rebuilds; the missing way to show a line; the library's place in `requirements-ci.txt`; the extra step before choosing options 1 or 6.
- **Changed:** a test with a date does work, if the date is in the mark's condition. Iceman was right that a plain `xfail` never fails.
- **Set by the editor:** the floor for missed cases is half. Big Pickle asked for at most 30% missed, Hermes for no more misses than wrong lines. A missed case leaves us where we are today; a wrong line does harm.
- **Not taken:** a month of silent logging before agents see a line (Big Pickle). The matching test on past files does the same job sooner. Option 1 after point 3 (Iceman): see the open objection.
- **A cost to know about:** after its date, a failing test turns the suite red for everyone, including sessions that only commit when tests pass. That is meant, and it is why each one has an owner.

## Decision

**Accepted, 2026-12-24, by the operator** ("Accept the 9-point Draft Decision"): the nine points under "Draft decision", in the wording of that day. The participants had not seen the wording after their last-call corrections. The open objections stay open.

**What the operator added**
- Point 7 settles pull requests 91 (the gate in CI) and 92 (the wider gate): not now. Neither is rejected; both wait for the review in point 8.
- Point 3: `filelock` is adopted at all four places. The Git claims in `scripts/coord_claim.py` stay as they are. The change goes live only while nothing else is writing.

| Point | State on 2026-12-30 |
|---|---|
| 1, 2 | In force |
| 3 | Done, on main since 2026-12-25. The answer for each lock is in `docs/specs/file-locking.spec.md` |
| 4 | **Failed, 2026-12-26.** See below |
| 5 | Dropped, because point 4 failed |
| 6 | Done, on main since 2026-12-25. The 120-day limit it kept was dropped on 2026-12-28 |
| 7 | In force. Pull requests 91 and 92 are still open and undecided |
| 8 | **Held 2026-12-28.** See "The operator's review" below |
| 9 | Done in `docs/RFCs/README.md` |

### The operator's review (point 8, 2026-12-28)

- **Finishing what we decide to reuse stays.** `filelock` runs the four locks it was chosen for.
- **The records stay, and stop expiring.** The editor had proposed to shrink them, because no verdict had ever changed. The operator: "well they only never changed a verdict because we didnt do anything with them". Of 67 outside candidates in the records, 36 were marked as never tried.
- **So candidates were tried,** each on a need written down first. Lychee now finds the links for our link check. `dibs` covered our desktop gateway, which had been used once. Both changes are pull request 107. `git merge-file` failed, and a test shows why. A fourth was ruled out by its licence. The operator chose both switches.
- **"Was it tried?" takes the place of the 120 days** (ADR-18, amendment 2026-12-28, also in pull request 107).

### Result of point 4 (2026-12-26)

The matching was run once over the 138 Python and Rust files added since 2026-06-26 in the gated folders and `packages/`. The rules and the scoring were fixed before the answers were read.

| Mark | Needed | Got |
|---|---|---|
| Lines | 10 | 23 |
| Lines naming a candidate both raters call fitting | 70% | 0 of 23 |
| Files with a fitting candidate that got a line | half | 0 of 7 |
| Lines on files from commits that only fix a bug | 0 | 8 |

- Counting a line as right when only one rater agrees gives 2 of 23.
- The raters agreed on a fitting candidate for only 7 files, five for `filelock` and two for OmniRoute. Most new files build something the register has no row for.
- Our own words, such as "manifest", "provenance" and "review", are all over the repository, so they do not show what a file is about to build.
- **Limits:** both raters ran in Hermes, on two models, because OpenCode did not answer. One writer made the words, in one round, on the same model as the second rater. The raters saw finished files, not plans. Whether agents build less when they read the register before planning is untested.

So nothing is shown to agents automatically. The register stays as a page to read. Full record, local only: `C:/~shit/.toilet/2026-12-26_register-match-test/RESULT.md`.
