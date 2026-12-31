# Prior art: coordination substrate for concurrent agents

Date: 2026-12-15
Status: ⚠️ Specified. The workspace checks below were read from code on this date. The paper findings are the authors' and have not been reproduced here.
Authored by: a Claude Code session (f4f1e0a0), one model family. The ADR-18 tier-2 independence caveat applies.
Purpose: digestion group 3 of the 2026-12-09 intake shortlist (open-items record `2026-12-09_CLAUDE_OPEN-ITEMS-RESEARCH-INTAKE.md`, item 10). It maps eight papers onto the coordination room (`docs/specs/coordination-room.spec.md`, `packages/coordination_room/`) and the claim primitive (`scripts/coord_claim.py`, `hooks/hook_pre_write.py`).

| Paper | Where |
|---|---|
| *Claim Plane: Enforceable Change Intents and Dynamic Scope for Parallel Coding Agents* | `_reference/ai-ml/` |
| *Claim Plane Reliability Gains and the Limits of Selective Concurrency for Parallel Coding Agents*, arXiv:2607.21909 | `_reference/ai-ml/` |
| *Decentralized Multi-Agent Coordination and Communication in Shared Codebases* (ParallACT), arXiv:2611.00314 | `_reference/ai-ml/` |
| Qi et al., *Scaling Multi-Agent Intelligence with Substrate-Centric Coordination* (ScaleMAS), arXiv:2610.16120 | `_reference/ai-ml/` |
| *Muffin: A Shared Memory Buffer for Asynchronous AI Agents*, arXiv:2610.31355 | `_reference/ai-ml/` |
| *A Responsibility-Centered Coordination Mechanism for Decentralized Multi-Agent Systems* (RCM), arXiv:2610.21243 | `_reference/ai-ml/` |
| *Git Context Controller: Manage the Context of LLM-based Agents like Git*, arXiv:2508.00031 | `_reference/ai-ml/` |
| Gemp et al., *Decentralized LLM Workflows via Sequential Auctions*, arXiv:2610.22201 | `_reference/ai-ml/` |

## What this workspace has today (read from code, 2026-12-15)

- **Claims.** `coord_claim.py` stores exclusive claims as Git refs with compare-and-swap and TTLs: path 1 h, branch and worktree 4 h. `hook_pre_write.py` denies a Write/Edit tool call when another agent holds a claim on the target's worktree, branch or path, and fails closed when the claim lookup itself fails.
  - Unclaimed paths pass, so claiming is opt-in.
  - Paths outside a FLOSS worktree are not checked (`is_write_allowed` returns true when no FLOSS worktree resolves).
  - Writes made through a shell rather than the Write/Edit tools never reach the hook.
- **Room.** A loopback MCP server with file-level exclusive claims and an append-only broadcast log. Broadcasts can carry `reply_to`, `thread_id` and `evidence_refs`. A generated `BOARD.md` renders the log. The spec states it is a router, not a controller, and does not decide truth.
- **Responsibility.** Per-session open-items records name an owner or decider for each item. The README rule is "point to the owner's record rather than take the item over", and moved items are marked `SUPERSEDED` with their new home.

## What the papers found, and what transfers

**Pre-write admission works, and today mostly by serialising.** Claim Plane makes every worker declare a versioned change intent before writing: exact base commit, typed resources, dependencies, and operations marked committed or contingent. A deterministic control plane then admits compatible intents, serialises overlaps, invalidates work whose premises changed, and fails closed on ambiguous authority.

In the confirmatory study (30 frozen pairs, three seeds, 360 executions):
- **Static admission:** pair pass rose from 23.3% under unconstrained parallel work to 50.0%, and integration success from 65.6% to 96.7%. But it serialised 96.7% of executions, clean ones included.
- **Dynamic admission:** more selective, but it failed closed on undeclared scope in 46 of 90 executions. 45 of those 46 targeted files already declared, at the wrong region.

The authors' narrowed thesis: pre-write admission is a reliable mechanism, but reliability equal to serial execution at parallel throughput is still open.

Transfer:
- Our claim hook is a weaker form of the same idea. It checks *who holds* a path, not *what was declared*.
- It has no base-commit premise: nothing tells a session that a file it read has since changed under a claim it never saw. This session committed onto a branch where about 160 other uncommitted files from other sessions were present, and only explicit-path staging kept them apart.
- The cheapest step toward Claim Plane is recording the base commit with each claim and refusing a write whose base has moved on that path. That is premise invalidation without full intent declarations.

**Independent requesters sharing one repository is the hard case, and chat barely helps.** ParallACT studies exactly this workspace's situation: separately motivated requests to agents in one repository, with no shared plan.
- Parallel agents did far worse than one agent given both tasks. On contradictory pairs Claude Code with Claude Opus 4.8 fell from 62% to 16%, and the gap held across six other harness and model combinations.
- Telling an agent a peer exists did not help significantly.
- A communication channel recovered only a small part of the gap, at extra token cost.
- Sequential ordering or explicit ownership recovered much of it.
- Agents talked about the right topics but failed at acting on what was said.

Transfer: **claims (ownership) are the load-bearing part of the coordination room, not broadcasts (chat).** That matches the room spec's own note that coordination tools, not CRDT merging, carried the result in AgentRoom. It argues for making claiming a default rather than opt-in on contended paths. The likeliest candidates are the open-items records, shared manifests and generated projections.

**A shared store of linked findings scales; message passing does not.** Two papers point the same way.
- *ScaleMAS*: agents interact only through a datastore of linked messages. Each message can cite earlier ones. Reads return at most k results ranked by relevance and by citation count, which proved an effective quality proxy. Messages persist after their authors leave. It kept improving with group size and tolerated agents failing mid-run, at lower compute than coordinator, message-passing or blackboard baselines.
- *Muffin*: agents share intermediate findings asynchronously through a buffer while keeping private reasoning local. That gained 19.2 accuracy points over multi-agent debate with 77.4% fewer tokens.

Transfer:
- The room already has most of the substrate shape: an append-only log, `reply_to` links, `evidence_refs`, persistence.
- Two things are missing: **bounded reads** (`room_read` and `BOARD.md` show the log, not the top k relevant items), and **ranking by how often a broadcast is cited**.
- Both papers also support sharing findings with evidence rather than whole transcripts, which is the open-items record's design.

**Delegation should carry responsibility with it.** RCM couples each delegation with an explicit commitment. The delegator keeps its upstream responsibility while the delegate orchestrates locally downstream. This enabled local failure detection and recovery, and kept communication near linear in group size.

Transfer: this is the workspace's existing rule for spawned sessions. The spawning session checks the result before reporting it done, and records point to the owner rather than absorbing items. It is worth stating in the open-items README as "delegating an item does not end your responsibility for it". A record currently marks a delegated item `SUPERSEDED`, which reads as "no longer mine".

**Context as version control.** Git Context Controller gives an agent's memory explicit COMMIT, BRANCH, MERGE and CONTEXT operations, and reports gains on long-horizon software tasks. Transfer: the workspace already keeps durable state in Git plus open-items records. The idea worth taking is a cheap, explicit "milestone commit" of session state at known points, which `remember` handoffs and checkpoints partly do already. No build implied.

**Markets need real competition.** The sequential-auction paper finds that a market of agents bidding for workflow steps fails both under perfect competition (profits go to zero) and under no competition (value extraction collapses). It works in imperfect competition with learned bid-shading, and still needs a centralised assessor. Together with the decentralised-bidder caution in *Pandora's AI Model Routing Box* (2026-12-14 panels delta in `2026-08-26-ensemble-aggregation-prior-art.md`), this says auction-style claiming is not a near-term fit for a workspace of a handful of cooperating sessions.

## Proposed actions (none taken)

1. **Record the base commit with each claim**, and deny a write when the claimed path has moved since that base. This is premise invalidation, the first Claim Plane property worth having. It changes `coord_claim.py` and the pre-write hook, so it goes through the shared-surface path.
2. **Default-claim contended paths.** Have the pre-write hook require a claim (claiming automatically when free) for a short list of shared files: open-items records, shared manifests, generated projections. Expect serialisation there and accept it, as Claim Plane's static results suggest.
3. **Close the shell-write gap or state it.** Claims and the pre-write hook see only Write/Edit tool calls. Either add a post-hoc check of files changed since the turn began, as the quote-check guard does, or write the limit into the room spec's Falsifiers.
4. **Bounded, citation-ranked room reads.** Add a `room_read` mode that returns the top k broadcasts by relevance and by how many later broadcasts cite them through `reply_to` or `evidence_refs`.
5. **One line in the open-items README:** delegating an item keeps the delegator responsible for checking its result.

## Limits

- Claim Plane's results come from one benchmark (CooperBench), and its authors call the static policy mostly serial. ParallACT covers pairs of agents on a small task set. ScaleMAS and Muffin are reasoning and search benchmarks, not repository work.
- The code reading covers the claim path only. The room server's read behaviour was taken from its spec and tool names, not run.
- Read at abstract, introduction, results and conclusion level.

## Delta 2026-12-16: unprocessed daily research log

Added by Claude Code session f4f1e0a0 from `C:/~shit/.toilet/new_daily_research_unprocesed_log.md` (a daily research log never harvested; 37 arXiv IDs, none of them in Codex's main research log). 4 were already in the corpus, 32 were fetched into `_reference/ai-ml/` (manifest `.agent-surface/intake/unprocessed-log-papers-fetched-2026-12-16.json`), and 1 (2512.00614) is withdrawn on arXiv. Abstract-level; the log's own claims were checked against each abstract, not taken on trust.

| Paper | Key result |
|---|---|
| CoAgent: Concurrency Control for Multi-Agent Systems, arXiv:2606.15376 | Agents acting concurrently on shared live systems produce states no serial order could reach, even when each decision is locally sound. Prompting agents about concurrency barely helps, and classical concurrency control fits badly: agents read broadly, so coarse locks mean long waits or restarts. |
| Verified Detection and Prevention of Concurrency Anomalies in Multi-Agent LLM Systems, arXiv:2606.17182 | Models shared memory, vector indices and tool registries as long-running read-generate-write operations, and formalises four anomalies in TLA+ with counter-examples: stale generation, phantom tool, causal cascade and tool-effect reordering. |
| Claim Plane, arXiv:2607.21909 (already in the corpus) | Parallel coding agents make locally valid changes that collide at integration; enforceable change intents with dynamic scope. |

Transfer: "stale generation" is this workspace's most common multi-session failure: a session writes from a read taken before another session's write. It has a formal name and a TLA+ model now, and both the base-commit claim proposal in this report and PlanFence (memory-context report) are mitigations for it. CoAgent's finding that prompting barely helps supports structural claims over instructions.

## Delta 2026-12-16: `.toilet/` Markdown research reports

Added by Claude Code session f4f1e0a0 from Markdown research reports in `C:/~shit/.toilet/` (operator-commissioned Perplexity, ChatGPT, Gemini and other model outputs, plus one audit). These are relays: each claim is the report's own, and its cited primary sources need checking before use. Reports are left in place in `.toilet/`.

| Source (`C:/~shit/.toilet/`) | Key point |
|---|---|
| `Should FLOSSI0ULLK Build Semantic Extraction Now A Coordination-First Decision.md` | Holds the full extraction build and proposes a **minimum viable coordination kernel** first: seven durable records (Goal, CurrentState, WorkItem, Proposal, Objection, Decision, Outcome) and one deterministic transition function (draft goal → independent proposals → critique → decision → authorised → verifying → accepted, rejected, rolled back or blocked), every transition naming actor, authority, inputs, policy version and time. Models may propose transitions; they don't make them. |
| `What orchestration patterns work for long running.md` (Perplexity) | Long-running work is mostly a harness problem: an event-sourced session log that a crashed agent replays, checkpoint and resume, a separate judge deciding done-ness (models grade themselves too kindly), externalised plan state. Lightest durable engines for a local stack: Restate, DBOS or Hatchet; Temporal only for weeks-long audit-grade history. |
| `2026-10-19_perplexity_DeepResearch_biological_mechanisms_for_coordination.md` | The strongest first experiment it proposes is a shared, provenance-bearing work environment where agents coordinate through independently tested artifacts (SwarmWorld, arXiv:2608.26081), with human-governed boundaries; it warns that support is bounded and swarm superiority is not shown. |
| `distributed multi agent world models- interdisciplinary research synthesis.md` (and its critique) | For merging partial agent states: a distributed assumption-based truth maintenance system (per-agent assumption networks with probabilistic labels) and an explicit **bounded-staleness parameter** (maximum versions or time behind) exposed to each agent, which no reviewed paradigm exposes today. |

Transfer: the coordination kernel's seven records are close to what the open-items rows, the coordination room and ADR-12's ConsentDecision each hold in part; a single transition function over them would replace prose rules about who may close what. A bounded-staleness rule ("act only on state at most K commits or T minutes old, else re-read") is a concrete form of the stale-generation fix from the earlier delta.

## Delta 2026-12-25: a shared-meaning layer for agents

Added by Claude Code session 3051b267 from the 2026-12-25 intake (manifest `C:/~shit/.agent-surface/intake/downloads-to-reference-moves-2026-12-25.json`; PDFs in `_reference/ai-ml/`). A subagent read the full main text of each paper; this session checked the numbers below against the extracted text. Nothing was reproduced. One model family.

*A Layered Protocol Architecture for the Internet of Agents*, arXiv:2511.19699, proposes two layers above today's network stack: one for message types, one for agreeing what terms mean. **Only the clarification step was tested**, with a scripted responder that always answers correctly, in a single run. The abstract's gain of 13 to 72 points is measured against an agent that may not ask at all.

The useful result is the comparison inside the paper. Showing the agent the list of valid meanings mattered for open questions (51%, against 35% without the list). It made no difference to accuracy for filling in a form (72% both ways), where noticing a blank needs no schema. Agreement between many agents is described but, in the authors' words, not an evaluated claim.

Transfer to ADR-23 (AD4M first): this supports trying typed schemas where the valid options are specific to our domain, such as claim predicates or record types. It gives no support for expecting a schema to help where a field is merely missing, and no evidence about agreement at scale. For any AD4M trial, the fair comparison is an agent that can ask questions but has no schema. Owner: the ADR-23 and AD4M sessions.

## Delta 2026-12-26: teams that manage themselves

Added by Claude Code session 3051b267 from *Self-Managing Agent Teams Achieve Collective Intelligence*, arXiv:2612.34628. A subagent read the full paper; this session checked the tables. Nothing was reproduced.

In this design (SMAT), any agent can recruit or retire others, and the team keeps one shared board whose notes can be edited and deleted.

| Test | Self-managing team | Comparison |
|---|---|---|
| Rebuilding five large programs, hidden-test pass rate | 73.05% in 3 hours (71.40% within the pooled runs' budget) | One agent, 24 hours: 51.66%. Sixteen separate runs, pooled: 63.04% |
| 948 bugs in five repositories, share fixed | 11.60% for $232 | One agent working through them in turn: 9.49% for $155 |
| 56 terminal tasks | 68.45% | Several separate tries, counting any success: 65.48% |

**Limits:** all agents ran one vendor's models. No repeats are reported for the five-program test. One program (FFmpeg) supplies most of the gain over the pooled runs. Single agents were limited by time, not given the same budget.

**What it changes here**

- **It narrows our note that one strong agent usually beats a group.** On very large builds with separate workspaces, a team did better. On bug fixing, fixed teams of 20 only matched one agent.
- **Old claims keep being read if they stay findable.** Agents on a comparison team with an add-only board retrieved withdrawn or outdated claims 484 times; the self-managing team, never. The paper did not measure the harm. Our room log is add-only too, but `room_state` already returns only current claims, so agents should check claims there and not in `room_read`.
- It is no argument for letting agents recruit each other here: that was tested with one vendor, separate workspaces, and no operator deciding.

No new build is suggested. The gap that remains is broadcasts that are no longer true, which nothing marks. Owner, if it ever causes trouble: the coordination-room session (`2026-12-07_CLAUDE_OPEN-ITEMS-COORDINATION-ROOM-SESSION.md`).

## Delta 2026-12-28: noticing duplicate work, and acting without agreement

Added by Claude Code session 3051b267 from the 2026-12-28 intake (manifest `C:/~shit/.agent-surface/intake/downloads-to-reference-moves-2026-12-28.json`). Started from a LeapSpace report on duplicated work, and another on groups with incompatible views (AI-generated, run by the operator); the claims rest on the original sources. Subagents opened them, and this session opened the ones marked †. No outside review.

**Noticing duplicate work (RFC-004).** RFC-004 records that no field test was found of noticing duplicates early without claims or locks. Two partial ones exist:

| Source | Result | Limits |
|---|---|---|
| Rakha, PhD thesis, on Bugzilla † | When the bug tracker began showing similar reports while you type, the share of duplicates fell: Firefox 30% to 18%, Mozilla Core 23% to 10%, Eclipse 18% to 12%. | Before and after, no control group. Bug reports, not code. The duplicates left were harder to spot. |
| ConE at Microsoft, arXiv:2101.06542 † | Warned about overlapping changes in 234 repositories. Developers marked 71% of 775 warnings as resolved; when 100 authors were asked directly, 45%. | Measures whether warnings were welcome, not whether duplication fell. |
| PROSPERO, a register of planned reviews † | 138 of 1,054 reviews were registered after a similar one. **In 85 of the 138, the authors had ticked "not similar".** | Self-declared search. |
| Boudreau and Lakhani, coding contest † | When people could see each other's unfinished work, fewer took part and they tried fewer approaches (19 against 27), but the best result was better (100 against 71). | One contest with prizes. |

- **It does not rescue RFC-004 points 4 and 5.** Our own version of the idea failed its test on 2026-12-26 and was dropped: none of 23 hints named a candidate that both judges called fitting (`882eda7`). The bug tracker compares a new report with thousands of earlier reports of the same kind. Ours compared new files with a short list of outside tools. So the evidence is for matching like with like, such as a new open item against existing items, and not for a hint from the register. (Corrected 2026-12-30: this note first said it supported those points.)
- **It fits what replaced them.** A box that says "I looked" does not stop duplicates, so asking "was it tried?" is the better question.
- Parallel tries make sense when the best approach is unknown, and are waste when it is known.

**Acting together without agreeing (RFC-003).** The report found no open network that fits, as our earlier searches did. The nearest are standards bodies: the IETF expects objections to be answered but not always met, and the W3C publishes formal objections, though a council rules on them (excerpts, not reopened here). Nobody has measured whether recording dissent helps or hurts later cooperation. RFC-003 should not claim that it does.

Owner of both: the RFC session (`local_e2255793-d2af-460e-8501-5661315d0864`).

**Agensh**, arXiv:2609.26781, scales a team without a leader to 1,024 agents. On five large builds the pass rate rose from 19.3% with one agent to 28.8% with 128. Compute was not held equal, and no repeat runs are reported, so it shows that far more agents do somewhat better, not that they are worth it. Its board and claims are advisory, which is weaker than our file claims.

## Delta 2026-12-30: taking over unfinished work, and when a team is worth it

Added by Claude Code session 3051b267 from the 2026-12-30 intake (manifest `C:/~shit/.agent-surface/intake/downloads-to-reference-moves-2026-12-30.json`). Started from LeapSpace reports on abandoned projects and on collaboration (AI-generated, run by the operator); the claims rest on the original sources. Subagents opened them, and this session opened the ones marked †, mostly as excerpts or abstracts. No outside review. The agent studies come from the subagents' own search; the LeapSpace reports miss them.

**Taking over another agent's work**

| Source | Result | Limits |
|---|---|---|
| SWE-Residual, arXiv:2610.25899 † (abstract) | Agents continued work that had been reported as finished but still failed hidden tests, and were not told. They succeeded 20.6 to 53.5 points less often than from a clean start. They treated what was there as the definition of what was left to do. | 198 states from two benchmarks. Preprint. |
| Handoff Debt, EMNLP 2026 † | Giving the successor the earlier agent's notes cut its steps by 20 to 46%, and the full record by 57 to 59%. More tasks solved: 6 to 15 points with the full record; with notes, a clear gain for one of three models. | One benchmark. No comparison with starting again. |
| The Handoff Tax, arXiv:2608.24358 † (abstract) | Passing a weak model's full history to a strong one recovered less than half of the quality gap and cost more. Handing down from strong to weak worked well. | Two model families. Preprint. |

**One agent or several, at the same cost**

| Source | Result | Limits |
|---|---|---|
| arXiv:2612.15580 † (abstract) | Debate, checker and planner set-ups never clearly beat repeated tries by one agent. | One 3B model. |
| Chen et al., *Electronics* 2026 † | Teams of small models did worse than one model of the same size, at every size from 0.35B to 9B. | Tool-calling tasks; some gaps rest on one task. |
| Recursive Collective Intelligence, arXiv:2611.32606 † | When each agent held different facts, passing the facts on beat the best of equal-budget separate tries (0.959, margin 0.31). | Copies of one model. |

**What it means here** (inferred)

- **"Finished" is the dangerous word.** Pass work on as "not verified, check it against the original request first", with what was tried and what failed. Whether that sentence removes the loss is not tested.
- If a stronger model takes over from a weaker one's failed attempt, consider starting again from the request plus a short note.
- **Use several agents when they know different things**, not to have the same question answered several times. No clean case was found of a mixed team beating its best member at equal cost.

Suggestion, not taken: open the old worktrees only when a present need points to one, and treat each as unverified. Owner: the reconciliation session (`2026-12-30_CODEX_OPEN-ITEMS.md`).

## Delta 2026-12-30: sharing knowledge without sharing words

Added by Claude Code session 3051b267 from a LeapSpace report on interoperability (AI-generated, prompt by Aleph, run by the operator; manifest `C:/~shit/.agent-surface/intake/downloads-to-reference-moves-2026-12-30-2.json`). The report found no system that keeps meaning, origin, disagreement and usage limits intact as both sides change, and neither did this session. Most of the table comes from this session's own search, opened as abstracts or excerpts. No outside review.

| Source | Result | Limits |
|---|---|---|
| Hripcsak et al., JAMIA 2018, "Effect of vocabulary mapping" | Translating medical codes into a shared vocabulary changed the selected patients by at most 0.26% when experts rebuilt the search by hand. Automatic methods were off by up to 10%, and once by 250%. **What even experts could not fix was two source codes landing on one shared code: the difference is then gone.** | Nine conditions, one field with large, well-kept vocabularies. |
| Groß et al., DILS 2013 | In three years, 8% of the links between two medical vocabularies were removed, and new ones equal to 19% were added. Between another pair, 1% and 6%. | Two pairs. |
| Raad et al., survey, 2020 | Studies put wrong "these two are the same" links on the web at 3%, 4% or about 20%. Chaining them joins things that are not the same. | The estimates disagree widely. |
| Naik and König-Ries 2025 | Proposes tagging each meaning with the viewpoint it belongs to, and linking viewpoints without merging them. | A design on paper, with a water-knowledge case. Not built or measured. |
| Ink & Switch, Cambria, 2020 | Keep the original as it was written, and translate when it is read. A translation can then be added after the data was written. | Research prototype; its authors say it is not ready for production. MIT licence. |

**An existing format to reuse: SSSOM**, a simple standard for sharing links between vocabularies (specification BSD-3, Python tools MIT). Each link needs the two terms, the kind of relation (same, close, broader, narrower, related) and a stated reason; author, date and confidence are optional.

**What it means here** (inferred)

- **Translate when reading, and never overwrite the original claim.** Our claims cannot be edited in place, so this already fits.
- **A link between two vocabularies is itself a claim.** It has an author, it can be wrong, and it can be checked and disputed, so RFC-002 and RFC-003 could cover it without a new mechanism.
- Say "broader" or "narrower" when that is what is meant. "Same" is the relation that does the damage, above all when links are chained.
- A link should name the versions of both vocabularies.
- **Today this cannot be stored.** Rose Forest accepts only 15 fixed predicates (`ARF/dnas/rose_forest/zomes/integrity/src/lib.rs`, lines 237 to 254), and none means "same as", "broader" or "narrower". The fixed list protects against made-up predicates (RFC-002), so the point is not to open it, but to decide whether a few link words belong in it.

Suggestion, not taken: when a second community with its own words exists, try SSSOM's relations before designing any (RFC-004). Nothing to build now. Owner: ADR-17 D2 (predicate form) and the Holochain migration.

**Seen while checking:** our two predicate lists differ. `ARF/ontology/predicates.py` allows `stated` and `predicted_improvement_over`, which the network check would reject, and lacks seven that the network allows. **This looks harmless today:** no path was found that sends `stated` to the network, because the network side extracts its own claim from the text and falls back to `related_to`. Read in the code, not run. ADR-17 D2 keeps three files in step, and `predicates.py` is not one of them; the `related_to` / `relates_to` duplicate is already noted there. Owner: ADR-17 D2, told through the RFC session on 2026-12-31.

**Do not reuse from the LeapSpace report:** "31.5% better task success with half the tokens" as evidence of preserved meaning. That is one paper's abstract about teamwork tasks. AgriTrust is described as a strong case for enforced usage rules, but its test covered two certificates and two contracts in a simulation. The report cites a paper titled as being about modular ontologies for its claims about an ontology-matching contest, so check its references before using any.
