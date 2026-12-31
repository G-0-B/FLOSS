# Prior art: agent instruction files (AGENTS.md, CLAUDE.md) and harness policy

Date: 2026-12-14
Status: ⚠️ Specified. The workspace measurements below were taken on disk on this date. The paper findings are the authors' and have not been reproduced here.
Authored by: a Claude Code session (f4f1e0a0), one model family. The ADR-18 tier-2 independence caveat applies.
Purpose: digestion group 4 of the 2026-12-09 intake shortlist (open-items record `2026-12-09_CLAUDE_OPEN-ITEMS-RESEARCH-INTAKE.md`, item 10). It checks this workspace's always-loaded instruction surfaces against four papers.

| Paper | Where |
|---|---|
| Gloaguen et al., *Evaluating AGENTS.md: Are Repository-Level Context Files Helpful for Coding Agents?*, arXiv:2602.11988 | `_reference/ai-ml/` |
| dos Santos et al., *Configuration Smells in AGENTS.md Files: Common Mistakes in Configuring Coding Agents*, arXiv:2606.15828 | `_reference/ai-ml/` |
| Chatlatanagulchai et al., *Agent READMEs: An Empirical Study of Context Files for Agentic Coding*, arXiv:2511.12884 | `_reference/ai-ml/` |
| Pan et al., *Natural-Language Agent Harnesses*, arXiv:2603.25723 | `_reference/ai-ml/agent-harness/` |

## What the papers found

- **Context files cost more and do not reliably help.** In *Evaluating AGENTS.md*, across four coding agents on SWE-bench and on a new benchmark of developer-written context files:
  - context files raised inference cost by more than 20% and increased the number of steps;
  - LLM-generated files slightly lowered success, and developer-written ones slightly raised it, neither significantly;
  - instructions were followed (agents ran more tests, searched and read more, used repository-specific tooling), but **repository overviews did not help**.

  The authors' advice: keep context files to specific instructions the agent cannot get from the codebase, and evaluate any addition before deploying it.
- **Six recurring smells.** *Configuration Smells* catalogued them from grey literature and pull requests, then measured them in 100 popular repositories:
  - Lint Leakage (62%): rules a linter already enforces;
  - Context Bloat (42%): over 200 lines;
  - Skill Leakage (35%): rarely used, task-specific procedures that belong in skills loaded on demand;
  - Blind References: paths without saying why or when to read them;
  - Init Fossilization: generated once and never revised;
  - Conflicting Instructions.

  91 of 100 repositories had at least one. Context Bloat, Skill Leakage and Conflicting Instructions tend to occur together.
- **Context files are long, hard to read, and actively maintained.** *Agent READMEs* studied 2,303 files from 1,925 repositories. They are long and hard to read; Claude Code and Copilot files are much longer than Codex files. They are revised often, more like configuration than documentation.
- **Harness policy can be a short, inspectable document.** *Natural-Language Agent Harnesses* expresses run-level harness policy as editable natural-language documents, executed by a shared runtime. It matched code-based and prompted harnesses across coding, terminal and computer-use benchmarks with much shorter policies, and the explicit modules could be ablated one at a time.

## This workspace, measured 2026-12-14

Always-loaded or startup-injected surfaces for a Claude Code session in `C:/~shit`:

| Surface | Lines | Bytes | Commits |
|---|---|---|---|
| `CLAUDE.md` (root) | 81 | 10,881 | 32 |
| `.agent-surface/STARTUP_CONTRACT.md` (injected) | 72 | 7,525 | 10 |
| auto-memory `MEMORY.md` index | 72 | 5,821 | n/a (outside git) |
| `FLOSS/CLAUDE.md` (when working in FLOSS) | 30 | 2,421 | 21 |
| `AGENTS.md` (other harnesses' core) | 74 | 8,988 | 10 |

The session-start hooks also inject the full text of the superpowers `using-superpowers` skill and the caveman output-style rules on every turn (not counted above).

- **Context Bloat:** no file reaches the 200-line heuristic, but the line count hides it. Root `CLAUDE.md` averages about 134 bytes a line, and a Claude session starts with roughly 25–30 KB of instructions before any task text. Measured in bytes, not lines, this is the bloat case. Observation 0107 already recorded one consequence: an addition pushed the startup injection past the harness's 10 KB cutoff, and the whole contract stopped reaching the model.
- **Init Fossilization:** absent. Every surface has been revised many times.
- **Lint Leakage:** essentially absent. The rules are about process and evidence, not style.
- **Skill Leakage, found.** Root `CLAUDE.md` §6 carries AD4M and Holochain operating rules:
  - run AD4M out of process;
  - read back after `SHACLShape` writes;
  - `proof.valid`/`FlowReceipt` proves a signature, not execution;
  - graph sync is not a lease;
  - policy pins;
  - cold-stop backup.

  These matter only during AD4M work. Neither `skill-corpus/flossi0ullk-ad4m-local-ops` nor `skill-corpus/ad4m-mcp` contains the `SHACLShape`, `FlowReceipt` or out-of-process rules (checked by text search), so they load in every session and are absent from the skills that load when AD4M work happens. The startup contract's "Git safety before merge, rebase or bulk moves" section is the same shape, though its stakes may justify keeping it always loaded.
- **Conflicting Instructions, found and hit this session.** `FLOSS/hooks/hook_session_guards.py` blocks `grep` and `find` in favour of `st`. The installed task-observer skill, which root `CLAUDE.md` makes mandatory at session start, tells the agent to run `grep` (7 mentions) and `find` (5 mentions) for its restatement and id checks. The guard lets a repeated identical call through, so the conflict costs a turn rather than blocking work, but it teaches the agent that instructions can be overridden by retrying.
- **A stale instruction (a fossil within a maintained file).** The core says "`_reference/` is read-only". In practice the operator uses it as the research library that intake is sorted into: 1,659 files were moved in on 2026-12-09 and 2026-12-12 on explicit instruction. The rule as written is either wrong or narrower than it reads (never edit existing works; add only on instruction).
- **Repository overview content.** The core's topology section and the live-pointer lists are partly overview. The paper found overviews do not help. Here, though, most of that section states facts an agent cannot infer from the code: two repositories, the two authority ladders, which surfaces are generated. That is the "specific instructions beyond the codebase" the paper does endorse. The live-pointer list is the part closest to a plain overview.

## Proposed actions (none taken; the root core is operator canon)

1. **Move AD4M operating rules into the AD4M skills**, leaving a one-line pointer in the core. This removes always-loaded bytes and puts the rules where AD4M work loads them. It is an edit to the core's source (`INSTRUCTIONS_distilled_superceding_all_prior.md`) and to the skill corpus, so it needs operator approval and the shared-surface regeneration path.
2. **Resolve the grep/st conflict at the source.** Either exempt the task-observer workspace path in the guard, or record in the guard's message that skill-mandated commands are expected to be retried. Do not ask a third-party skill to change its snippets.
3. **Reword the `_reference/` rule** to match practice, for example "add only on operator instruction; never edit or delete existing works".
4. **Add a byte budget, not a line budget, to the startup injection check.** Measure the injected bytes per harness and fail over the limit. This turns observation 0107's lesson into a wall.
5. **Evaluate before adding.** Per *Evaluating AGENTS.md*, any new always-loaded rule should first show it changes behaviour on a few replayed tasks. The cheapest version is replaying past session transcripts against a proposed rule, which parked observation 0081 already describes.

## Limits

- The papers measure coding-task success on public repositories. This workspace's instructions are mostly about evidence, authority and coordination, which those benchmarks do not score. "Did not improve task success" does not show "did not prevent a governance error".
- The byte figures are file sizes, not measured tokens actually delivered to the model.
- Read at abstract, introduction, results and conclusion level, plus the smell definitions in full.

## Delta 2026-12-16: `.toilet/` Markdown research reports

Added by Claude Code session f4f1e0a0 from Markdown research reports in `C:/~shit/.toilet/` (operator-commissioned Perplexity, ChatGPT, Gemini and other model outputs, plus one audit). These are relays: each claim is the report's own, and its cited primary sources need checking before use. Reports are left in place in `.toilet/`.

| Source (`C:/~shit/.toilet/`) | Key point |
|---|---|
| `Modular Claude Code Instruction Framework  Research & Scaffolding Script.md` | Describes the converged hierarchy: a root `CLAUDE.md` for project-wide rules, a `.claude/rules/` tree of topic files with YAML frontmatter that scopes each rule to paths or roles, and a gitignored `CLAUDE.local.md` for personal overrides, mirroring the cross-vendor `AGENTS.md` convention. Includes a scaffolding script. |

Transfer: path-scoped rule files are the mechanism for loading a subtree's rules only when that subtree is touched, which is what the root core asks for in prose ("read subtree AGENTS.md before editing there"). Check current Claude Code documentation before relying on the frontmatter fields it describes.

## Delta 2026-12-30: stale lines, growing files, and removing rules

Added by Claude Code session 3051b267 from the 2026-12-30 intake (manifest `C:/~shit/.agent-surface/intake/downloads-to-reference-moves-2026-12-30.json`). Started from LeapSpace reports on removing rules and on keeping notes current (AI-generated, run by the operator); the claims rest on the original sources. Subagents opened them, and this session opened the ones marked †, mostly as excerpts or abstracts. No outside review. The first two rows come from the subagents' own search; the LeapSpace reports miss them.

| Source | Result | Limits |
|---|---|---|
| Xu and Wu, arXiv:2610.30571 † (full text) | When the instruction file and the code disagreed, 90.1% of choices followed the outdated file. Claude Code reported the conflict in 79 of 80 runs and mostly followed the file anyway. Codex rewrote working code to match the file in 20 of 80 runs, and the original tests then failed in 17. **One sentence in the user-level file, giving existing code precedence, raised choices that follow the code from 4.2% to 91.4%.** | 40 small made-up Python projects; coding conventions only; Sonnet 5.5 and GPT-6 Sol. Preprint. |
| Chakrabarti, arXiv:2608.11095 † (parts) | In 1,867 repositories, instruction files more than tripled over their lifetime. Recording why each line exists let AI maintainers prune almost all the excess in a constructed test. | The pruning result is mostly from constructed prompts. One author, preprint. |
| Strangfeld et al. 2026 † | A hospital changed 15 low-value alerts (10 retired, 3 made silent, 2 replaced). Time spent on alerts fell 48.6%, with no rise in harm. | Nine months, one hospital, no control group. |
| Fallon et al. † | Replacing a pop-up with a silent order panel cut alerts by 80%, and correct orders rose from 23% to 61%. **An earlier step, showing the pop-up less often, had lowered them to 14%.** | One hospital, before and after. |

**What it means here** (inferred)

- **A wrong line is worse than a missing one.** Correct or delete it. A note beside it saying "outdated" may not be enough.
- The root core already ranks the live state above repository documents, which is close to the tested sentence. Whether it has the same effect on coding conventions is not tested.
- When a rule goes, watch the thing it protected, not whether anyone complains. Fallon's team saw the drop only because they kept measuring.
- With no failures in *n* occasions, the true failure rate can still be as high as about 3/*n*. Count occasions, not days.

Suggestion, not taken: when a line is added to an instruction file, add the reason in a few words; start removals with lines whose reason nobody can give. Owner: the operator, since the root core is operator canon.

**Do not reuse from the LeapSpace reports:** "outdated documents last 4.7 years before they are fixed". It is the average age of references that were still outdated, in popular GitHub projects.
