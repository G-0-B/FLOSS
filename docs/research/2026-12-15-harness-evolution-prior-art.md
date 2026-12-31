# Prior art: harness engineering and harness self-improvement

Date: 2026-12-15
Status: ⚠️ Specified. Abstract-level reading of twelve papers; nothing reproduced. Workspace mapping by reference to existing surfaces only.
Authored by: a Claude Code session (f4f1e0a0), one model family (ADR-18 tier-2 caveat applies).
Purpose: area report for a dedicated session. Source pool: the 2026-12-09 to 2026-12-15 Downloads intake (open-items record `2026-12-09_CLAUDE_OPEN-ITEMS-RESEARCH-INTAKE.md`). PDFs under `_reference/ai-ml/agent-harness/` unless noted.

## Papers

| Paper | Key result |
|---|---|
| Agentic Harness Engineering, arXiv:2604.25850 | A closed loop with three observability pillars: each editable component as a file (explicit, revertible); trajectories distilled into a drill-down evidence corpus; **every edit paired with a self-declared prediction checked against the next round's outcomes**. Terminal-Bench 2 pass@1 69.7% → 77.0%, above the hand-built Codex harness. |
| Harness Updating Is Not Harness Benefit, arXiv:2605.30621 | Proposing useful harness updates is flat in model capability (a 9B model's updates help about as much as a frontier model's). Benefiting from updates is non-monotonic: mid-tier models gain most, weak and strong tiers less. |
| Harness-Bench, arXiv:2605.27922 | 106 offline tasks and 5,194 trajectories: harness configuration alone produces large variation in completion, process quality, efficiency and failure behaviour across the same models. |
| HarnessCompass, arXiv:2608.01918 | Unconstrained evolution overfits the evolution tasks. Restricting edits to task-agnostic changes, adding the agent's own first-person feedback on the harness, and optimising components separately: SWE-bench Verified 54% → 66% in five iterations. |
| RRSI, arXiv:2609.24972 (Google Cloud AI Research) | Recursive harness self-improvement overfits: in-distribution gains shrink or vanish out of distribution. Regularisation (an annealed edit budget, constrained selection) keeps the gains. |
| Self-Harness, arXiv:2606.09498 | An agent improves its own harness without a stronger external agent: mine weaknesses from traces, propose minimal edits tied to failures, **accept only after regression testing**. Held-in and held-out pass rates improved in all nine model-benchmark pairs. |
| The Last Harness You'll Ever Build, arXiv:2604.21003 | Two levels: a worker, an adversarial evaluator and an evolution agent tune one task's harness; a meta-loop learns the evolution blueprint across tasks. |
| System Optimizations for Cost-Efficient Agent Harnesses, arXiv:2611.12122 | Accuracy depends mostly on the model; harness differences move **cost** (up to 2.6× on the same model and task). An interposition layer over Claude Code and Codex cut cost up to 35% at equal accuracy. |
| Auditing Agent Harness Safety, arXiv:2605.14271 | A harness can return a correct, benign answer over a trajectory that touched unauthorised resources or leaked context between agents. Output-level scoring cannot see this, so audit the whole trajectory for boundary compliance, execution fidelity and stability. |
| Mingbird, arXiv:2610.02001 | A local-first harness for Windows and Ollama. Small open models (2B–35B) fail under cloud-scale harnesses for harness reasons: tool prefill overflows context, self-correction diverges, tasks are silently abandoned. Ten fixes, including a byte-level prefill budget, a **finish gate that re-reads the task before accepting completion**, and loop detection by signature. Scored 0.886 against 0.631 (goose), 0.479 (opencode) and 0.405 on 18 real tasks. |
| Code as Agent Harness, arXiv:2605.18747 | A survey framing code as the harness substrate: interface, mechanisms, multi-agent scaling. |
| Meta-Harness, arXiv:2603.28052 (`_reference/ai-ml/`) | An outer loop searches over harness code with a proposer that reads the source, scores and traces of all prior candidates through the filesystem; it beats hand-engineered baselines on Terminal-Bench 2. |

## What this means for this workspace

- **The workspace already runs a manual version of this loop.** Task-observer observations, staged skill updates under `skill-updates/`, operator approval and materializer regeneration together form a harness-evolution loop. The literature's results say what to add:
  - **a predicted effect recorded with each change and checked later** (Agentic Harness Engineering's decision observability). Observations today record the issue and the fix, not a testable prediction;
  - **regression replay before acceptance** (Self-Harness, SkillBoost in the skills report). Parked observation 0081 already proposes replaying past transcripts against a proposed gate;
  - **a bias toward task-agnostic, minimal edits, with an edit budget** (HarnessCompass, RRSI). This guards against overfitting a skill to the session that prompted it.
- **Harness choice moves cost more than accuracy.** That supports measuring session-start injection bytes and per-turn hook output (the instruction-files report proposes a byte budget) as the first cost lever.
- **Trajectory audit over output audit.** Auditing Agent Harness Safety is the general form of what the quote-check guard and the pre-write claim hook each do in one place: check the process, not just the final answer.
- **Local models.** Agent memory records a local RTX 4090 laptop. Mingbird's evidence is that small local models fail mostly for harness reasons, and its finish gate and prefill budget are cheap. Relevant if local Ollama voters or workers come back. (The provenance report also notes OpenCode, which Mingbird outscored, is an active harness here.)

## Suggested scope for a dedicated session

1. Add a `predicted_effect:` field (plus a later `observed_effect:`) to how this workspace records skill and harness changes, and decide who checks it. Coordinate with the task-observer review, which owns observation format.
2. Build the transcript-replay check from parked observation 0081 as the regression gate for skill and hook changes.
3. If local models return to the roster, evaluate Mingbird's finish gate and prefill budget before building local harness logic.

## Limits

Abstracts and introductions only. Most results are on public coding or terminal benchmarks, not on governance-heavy work like this workspace's.

## Delta 2026-12-15: research-log papers

Added by Claude Code session f4f1e0a0 from Codex's Decentralized AI Reliability research log (`C:/~shit/.toilet/decentralized-ai-reliability-research-log.md`, v1.8.0). Papers fetched into `_reference/ai-ml/` (manifest `.agent-surface/intake/research-log-papers-fetched-2026-12-15.json`); abstract-level reading, nothing reproduced. R-numbers are the log's entry ids.

| Log id | Paper | Key result |
|---|---|---|
| R028 | SemaClaw, arXiv:2604.11548 | Harness engineering for personal agents (OpenClaw-era): as models converge, the harness becomes the main site of differentiation and of control, auditability and reliability. |
| R029 | Agentic AI in the SDLC, arXiv:2604.26275 | A six-layer reference architecture for agentic software engineering, and a synthesis of evidence (SWE-bench Verified from 1.96% to 78.4% between late 2023 and April 2026). |
| R036 | TeamGym, arXiv:2610.37571 | Team decisions built so that a minimal set of pivotal facts is spread across agents; measures where distributed evidence chains lose them. |
| R031 | Engineering Signals of Human-AI Collaboration, arXiv:2608.13884 | Descriptive longitudinal metrics from vLLM and SGLang across AI-tooling eras; it reports correlation, not causation. |

Transfer: TeamGym's pivotal-fact design is a ready test for this workspace's handoffs (session to session, compaction to resume): plant the facts a decision needs across records and check that they arrive. It complements the preregistered-handoffs finding in `2026-12-14-provenance-audit-prior-art.md`.

## Delta 2026-12-15: daily-digest papers

Added by Claude Code session f4f1e0a0 from the Cowork scheduled task "Daily research task digest" (85 runs, 2026-06-10 to 2026-09-23; only the runs from 2026-09-16 onward still have transcripts on this machine, so this covers their 24 recommended papers, 6 of which were already in the corpus). Missing papers fetched into `_reference/ai-ml/` (manifest `.agent-surface/intake/daily-digest-papers-fetched-2026-12-15.json`). Abstract-level; nothing reproduced.

| Paper | Key result |
|---|---|
| An Empirical Study of Harness Design for Coding Agents, arXiv:2609.20804 | With the loop fixed and planning, action space and context management varied: **rule-based elision before LLM summarisation** is the context-management win, recoverable elision adds machinery models do not use, and planning saves cost rather than adding accuracy for strong models. |
| Agentic Societies Need a Social Harness, arXiv:2609.17527 (University of Washington) | In societies of agents acting for different principals, even honest agents often fail with current messaging primitives, and faulty or malicious agents can stall progress or steer outcomes. Proposes a layered **social harness**, separate from each agent's personal harness, that prevents, detects and supports investigation of bad interactions. |
| JustFit, arXiv:2609.17475 | Local serving of a 27B model with a 262K-token window on a 24 GiB laptop through just-in-time KV and state management. |

Transfer: the social-harness split names what the coordination room, the claim hooks and the quote-check guard are together, a social harness, as distinct from each tool's own harness. It argues for treating them as one designed layer. The harness-design study supports cheap rule-based trimming of context (for example of hook output) before any model-written summary.

## Delta 2026-12-16: unprocessed daily research log

Added by Claude Code session f4f1e0a0 from `C:/~shit/.toilet/new_daily_research_unprocesed_log.md` (a daily research log never harvested; 37 arXiv IDs, none of them in Codex's main research log). 4 were already in the corpus, 32 were fetched into `_reference/ai-ml/` (manifest `.agent-surface/intake/unprocessed-log-papers-fetched-2026-12-16.json`), and 1 (2512.00614) is withdrawn on arXiv. Abstract-level; the log's own claims were checked against each abstract, not taken on trust.

| Paper | Key result |
|---|---|
| Argus: A General-Purpose Agentic Reasoning Runtime for Long-Horizon Tasks, arXiv:2608.05144 | Self-improvement works where supervision is dense (a numeric score). Argus targets research, where the objective is underdefined and feedback is sparse, delayed and contested. The log describes fixed roles (manager, planner, engineer, reviewer) that admit memories, skills and routes only after role-owned review and task-native verification. |

Transfer: "admit only after review and verification" is the admission rule this workspace applies by hand to skills and memories (staged skill updates, memory-not-canon). Argus is a worked runtime where that rule is built in, worth reading for how admission is enforced.

## Delta 2026-12-16: `.toilet/` PDFs and transcripts

Added by Claude Code session f4f1e0a0 from PDFs and transcripts that sat in `C:/~shit/.toilet/` and were filed into `_reference/` on 2026-12-16 (manifest `.agent-surface/intake/toilet-pdfs-transcripts-to-reference-2026-12-16.json`). Several are deep-research reports the operator commissioned (Perplexity, LeapSpace, Gemini); they are relays, so their claims are labelled as theirs and need checking against the cited primary sources before use.

| Source | Key point |
|---|---|
| Gemini, "Harness-level agent metacognition framework" (2026-11-20, filed as `2026-11-20_gemini_neon_important_corrections_of_project_misdirection.pdf`) | Five layers around a frozen model, from cheapest up: metacognitive instruction files (evidence gates listing what does *not* count as proof, named failure modes, a three-fix circuit breaker); deterministic hooks that catch hedging words, repeat loops and stuck searches; reflection loops grounded in outside feedback (Reflexion, LATS); persistent episodic-to-procedural memory; and self-optimising harnesses (ACE playbooks, DSPy GEPA). Its advice: instrument first (a short instruction layer, two or three hooks, failure-trace logging) before adding reflection graphs. |
| OpenAI, *Codex-maxxing for long-running work* (white paper), `_reference/ai-ml/OAI_WhitePaper_Codex-maxxing26.pdf` | Durable pinned threads as the home of a workstream; voice input and mid-run steering; a memory vault kept outside the conversation, which when stored in git makes diffs a review surface ("repositories hold code; the vault holds rolling context"); thread automations and goals. It notes that long threads carry context but cost more than fresh short ones. |

Transfer: much of the root instruction file's discipline (no hedges, the three-fix breaker, evidence before claims) matches this Gemini report's layer 1. Its layer 2 is the gap: the workspace states these rules in prose, while the report (and observation-log experience) says rules ignored under context pressure need hooks. A hedging-word hook on final replies, or a repeat-search detector, is a cheap next step. The Codex white paper's git-backed memory vault is what `docs/agent-memory/` already is; its point that diffs become the review surface supports keeping memory there rather than in opaque stores.

## Delta 2026-12-25: recursive self-improvement (three papers)

Added by Claude Code session 3051b267 from the 2026-12-25 intake (manifest `C:/~shit/.agent-surface/intake/downloads-to-reference-moves-2026-12-25.json`; PDFs in `_reference/ai-ml/`). A subagent read the full main text of each paper; this session checked the numbers below against the extracted text. Nothing was reproduced. One model family.

| Paper | Result | Strength and limits |
|---|---|---|
| *Recursive Self-Deterioration*, arXiv:2612.31822 | Two feedback loops can each look safe alone and do harm together, sometimes while the system's own score still rises. In RoTTA, a published image classifier that keeps learning, error rose 55.0 points with both loops on, 34.2 with only its own predictions as training targets, 4.9 with only its own confidence choosing the training images, and 5.2 with neither: 21.1 points more than the separate effects predict (95% CI 15.7 to 26.3). | The exact boundary is proved for linear systems only. In RoTTA the training-target loop already failed alone, so it shows added harm, not two safe loops failing. The authors name LLM pipelines as the next test; none was run. |
| *RSI-Harness* (no arXiv id on the copy) | Improving the improver beat only improving the harness. The learned improver carried over to new models and tasks; the tuned harness mostly did not. | The lead over the strongest rival (3.2 to 4.1 points) has a 95% interval that includes zero on all three models. **Its acceptance gate let bad edits through:** on tasks the algorithm never saw, 14% of accepted improver edits and 18% of accepted harness edits did not help. Edits that only reworded prompts recovered 13% of the improver's gain. |
| *Recursive self-improvement of AI research agents* (AIDE2), arXiv:2609.26457 | In eight days an agent rewrote its own code; seven rewrites passed a grade that the rewritten agent never saw. About a quarter of the rejected rewrites had scored higher on the visible signal. Reward hacking fell from 55% to 32% on 38 test pairs (human-built agent: 39%). | No intervals on the reward-hacking figures, and the final agent's prompt reminds it that solutions are scored on a private split it cannot see. That may explain part of the fall (our inference). Whether an improved agent is also a better improver was inconclusive. |

### What this changes here

- **"Accept only after regression testing" is not enough.** A gate checked on its own tasks still passes some bad edits. The missing piece is a small set of checks the improver never sees.
- **Our loops are tested one at a time, if at all.** Skill edits, saved memories and instruction edits all act on the same sessions. The theorems do not cover text-only loops, so this is a reason to look, not a finding about us.
- **Rewording is the weak lever.** Better choice of which failures to look at, and how to propose a fix, mattered more than wording. That fits the task-observer rule that a second violation needs a barrier, not a clearer sentence.
- **Our "few, general edits" advice is half supported.** General edits transferred. None of the three papers varied the number of edits as a test.

### Suggestions, none taken

1. **Keep a small set of tasks out of sight** of the task-observer review, and check accepted skill edits on it later. Owner: the task-observer review.
2. **If a combined test is ever run, include an arm with everything off.** Compare both loops on, each alone, and neither, on fixed checks. Without the "neither" arm the interaction cannot be computed. It is costly, so only worth it if a loop looks harmful. Owner: the task-observer review, with whoever owns memory settings.

## Delta 2026-12-28: hooks, program control and trade-offs

Added by Claude Code session 3051b267 from the 2026-12-28 intake (manifest `C:/~shit/.agent-surface/intake/downloads-to-reference-moves-2026-12-28.json`). Subagents read the papers in full; this session checked the numbers against the text. Nothing was reproduced. No outside review.

| Paper | Result | How far to trust it |
|---|---|---|
| *LLM-as-Code: Agentic Programming for Agent Harness*, arXiv:2606.15874 (the paper behind OpenProgram) | Argues that a program, not the model, should decide the order of steps. Its screen-control agent scored 86.8 in at most 15 steps, against 80.4 for the best listed agent with up to 100. | **No controlled test.** The rivals' scores were copied from a public leaderboard. The paper's own table covers the three task areas its agent targets, so the overall scores may not be like for like. Nothing separates program control from the rest of the design. |
| *HookEvo*, arXiv:2611.27294 | Lets a model edit several lifecycle hooks and their shared memory together. It beat a rival by 5 to 8 points on four tasks with a small 4B model. | The reported versions are the best scores **on the test tasks**. One winner contained no code at all, only a written rule. Some hooks hold rules for single products. |
| *NavRSI*, arXiv:2612.25663 | Improves task score, safety and cost together. Best spread of trade-offs in 23 of 30 settings, but only 3% better on the overall score. | The "best" version is also picked on the test tasks. No repeat runs are reported. |

**What it means here** (inferred)

- "Rules in code beat rules in prose" is still our working rule, but these papers do not prove it. HookEvo helps where a hook can check a fact and stop an action, and one of its winners was plain text.
- **OpenProgram's paper is an argument, not evidence.** If it is tried, compare it with the same model in the current harness, on the same tasks, with the same number of steps. Owner: the operator.
- A hook that records a fact and another that acts on it should be reviewed as one change.

## Delta 2026-12-30: do self-improving agents get better at improving?

Added by Claude Code session 3051b267 from the 2026-12-30 intake (manifest `C:/~shit/.agent-surface/intake/downloads-to-reference-moves-2026-12-30.json`). Started from a LeapSpace report on systems that revise themselves, which missed these papers (AI-generated, run by the operator); the claims rest on the original sources. Subagents opened them, and this session opened the ones marked †, mostly as excerpts or abstracts. No outside review.

| Source | Result | Limits |
|---|---|---|
| Waiting for Gödel, arXiv:2612.06167 † (abstract) | Agents that edited their own harness got better at the tasks, but were not reliably better editors than the version they started from. A simple prompt change shrank much of the advantage that earlier work had reported. | Five models, three benchmarks. Preprint. |
| Improving the Improver, arXiv:2612.14010 † (abstract) | Later versions could beat the first, but the gains went up and down instead of adding up. | Web search agents. Preprint. |
| STOP, arXiv:2310.02304 | A self-improved improver did better on unseen tasks with GPT-4, and worse with two weaker models. | Small algorithm tasks. |
| Masked Erosion, arXiv:2610.38392 † (abstract) | When safety rules overlap, an "is the score higher?" gate can delete one unnoticed, because the others still prevent the harm. The loss shows up later, for example with a weaker model. A larger test batch made this worse. **Freezing the safety text, or testing with one safeguard removed at a time, kept the protection.** | Two agent environments. Preprint. |

**What it means here** (inferred)

- Expect better results on tasks, not a loop that speeds itself up.
- This qualifies the 2026-12-28 advice in the skill report: a check that an edit breaks nothing cannot see that a spare safeguard is gone.
- "Nothing bad happened after we removed it" is weak evidence when another rule covers the same harm. Name what else covers it before removing a safety rule.

Suggestion, not taken: no automatic edit may touch safety wording. Owner: whoever next proposes automatic skill or harness edits; nothing here runs such a loop now.
