# Prior art: multi-model ensemble aggregation

Date: 2026-08-26
Status: ✅ Verified against primary sources (abstracts and full text as noted)
Purpose: ADR-18 reuse-gate evidence for the ensemble replacement, and correction
of two beliefs this repository has been operating on.

## Why this document exists

The ensemble had a measured defect — six syntheses, all reporting
`largest_cluster_fraction = 1.0`, corpus-wide similarity floor 0.791 against a
0.75 threshold — and the response was to start designing a replacement:
per-question ballots, an admission gate, a dissent-preserving tally. That design
was invented from scratch, in a repository whose own ADR-18 gate exists
specifically to stop that, by an agent that had spent the same session hardening
that gate.

This is the search that should have come first. It changes the design.

## The two findings that matter most

### 1. Model-family diversity does not buy independence

This repository's independence policy — "nontrivial polls span ≥3 provider
surfaces and ≥4 model families; same-family endpoints don't count as
independence" — rests on the premise that different families make different
mistakes. That premise has been measured and it does not hold.

Kohli (Apple), *Nine Judges, Two Effective Votes: Correlated Errors Undermine
LLM Evaluation Panels*, arXiv:2605.29800, 2026-05-28. Nine frontier judges
across seven families, three NLI datasets, 100 human annotations per item:

- **n_eff ≈ 2.18** (95% CI [2.07, 2.31]). Nine judges carry about two
  independent votes. Independence ratio 24.2%.
- **The best single judge matches or beats the full panel on every dataset.**
  MNLI 71.8% vs 72.0% panel (within noise); SNLI 84.2% vs 77.7%; AlphaNLI 91.2%
  vs 88.7%.
- **Same-family correlation is barely higher than cross-family.** Same-family
  φ ≈ 0.437, cross-family mean φ = 0.389 — a difference of 0.047. The three
  most-correlated pairs in the entire panel are all *cross-family*:
  Claude×Gemini 0.603, GPT-4o×Claude 0.588, Mistral×DeepSeek 0.564.
- **Restricting to one judge per family made it worse**: 7 judges, best in each
  family, n_eff *falls* to 1.93. The paper's words: "Family diversity alone does
  not recover independence."
- **Unanimity is nearly worthless as evidence.** 9.1% error rate on unanimous
  items, against ~0.02% predicted under independence.
- **Chain-of-thought increases correlation** (n_eff 1.94).
- Better aggregation does not rescue it: Dawid-Skene EM and accuracy-weighted
  voting close **at most 11%** of the gap *even with oracle access to gold
  labels*. "The bottleneck is correlated judges, not the aggregation algorithm."

The repository's diversity rule is therefore doing less than it claims. It is
not worthless — it is a cheap proxy that rules out the most obvious redundancy —
but it must stop being cited as establishing independence, and "≥4 families,
therefore independent" is not a valid inference.

### 2. Free-form answers are the worst case, and pairwise correlation cannot see it

Chen, *When Does Combining Language Models Help? A Co-Failure Ceiling on
Routing, Voting, and Mixture-of-Agents Across 67 Frontier Models*,
arXiv:2606.27288, 2026-06-25.

- For any policy whose output is one member model's answer, accuracy cannot
  exceed **1 − β**, where β is the rate at which *every* model is wrong on the
  same query. β is the ceiling, and the field rarely reports it.
- **Mean pairwise error correlation ρ cannot identify β.** Error laws with
  identical marginals and identical pairwise correlations can have different
  all-wrong rates. So a correlation-based diagnostic — including the Kish n_eff
  above, and including this repository's similarity-floor check — is necessary
  but not sufficient.
- Across 67 models from 21 providers, a calibrated single-factor model
  **underprices the all-wrong tail by ~2.5×** on open-ended mathematics
  (observed β 0.052 vs 0.023 modelled, 90% CI 1.7–3.4×). Execution-graded code:
  β 0.079.
- **Answer format, not subject, drives co-failure.** Re-asking the *same*
  GPQA-Diamond questions in free-response rather than multiple-choice form
  reopens the tail: β 0.127.
- "On checkable tasks in our pool, combining models rarely beats the single best
  model without a strong query-level routing signal. **Gains come from models
  failing on different questions, not from adding more models.**"

Every poll this repository runs is free-response prose on unresolvable
architecture questions. That is precisely the regime with the highest measured
co-failure and no ground truth to route on.

## Established methods, with the reuse ladder applied

| Method | Reference | Fit here | Ladder |
|---|---|---|---|
| **Universal Self-Consistency (USC)** | Chen et al., arXiv:2311.17311 | Uses an LLM to select the most consistent answer among candidates. Designed exactly for free-form answers where answer extraction fails — our case. Matches standard self-consistency without needing similar answer formats. | **adopt** — closest single replacement for embedding clustering |
| **Mixture-of-Agents (MoA)** | Wang et al., arXiv:2406.04692 | Layered propose-then-aggregate. 65.1% AlpacaEval 2.0 with open models vs GPT-4o 57.5%. Implementation on PyPI as `mixture-llm`. | **adopt/extend** — but see Self-MoA caveat below |
| **LLM-Blender** (PairRanker + GenFuser) | Jiang et al., arXiv:2306.02561, ACL 2023 | Pairwise ranking then generative fusion. `pip install llm-blender`, GitHub `yuchenlin/LLM-Blender`. Requires a trained ranker. | **evaluate** — heavier than we need |
| **Optimal Weight (OW) / Inverse Surprisingly Popular (ISP)** | Ai et al., arXiv:2510.01499 | Training-free aggregation using first- and second-order information; provably mitigates majority-vote failure under mild assumptions. Descends from surprisingly-popular voting (Prelec), which recovers ground truth *even when experts are in the minority*. | **adopt** — directly targets our failure mode |
| **Surprisingly Popular voting** | Hosseini et al., arXiv:2105.09386 | Elicit each voter's answer *and its prediction of others' answers*; the option that beats its predicted popularity wins. Extended to rankings. | **adopt** — one extra prompt field |
| **Kish n_eff panel diagnostic** | arXiv:2605.29800 §3.3 | `n_eff = k / (1 + (k−1)·φ̄)` over binary error vectors; eigenvalue variant `k / λ_max`. Recommended as a **standard panel diagnostic**, with "if n_eff/k < 0.5, treat results with caution". | **adopt** — replaces our ad-hoc metric with a citable one |
| **Co-failure rate β + Clopper-Pearson bound** | arXiv:2606.27288 | Finite-sample certificate on the largest gain any voting scheme could deliver, computable *before* building the aggregator. | **adopt** — tells us whether a panel is worth running at all |

Live research specifically on preserving rather than collapsing disagreement,
which is what this repository actually wants:

- *Preserving Disagreement: Architectural Heterogeneity and Coherence Validation
  in Multi-Agent Policy Simulation*, arXiv:2604.26561 — names "artificial
  consensus" as the failure mode.
- *Beyond Consensus: Trace-Level Synthesis in Mixture of Agents*,
  arXiv:2605.29116 — compressing each agent's reasoning into a vote or a layered
  synthesis loses the thing worth having.
- *Minority Sentinel: When to Overturn Majority Voting in Multi-Agent LLM
  Debates*, arXiv:2606.29270 — majority voting rests on the Condorcet
  independent-errors assumption, which does not hold.
- *From Debate to Decision: Conformal Social Choice for Safe Multi-Agent
  Deliberation*, arXiv:2604.07667 — "agreement among agents is not evidence of
  correctness"; consensus-based stopping rules are unsafe when agents converge
  through social reinforcement.
- *Consensus is Strategically Insufficient: Reasoning-Trace Disagreement as a
  Knowledge-Representation Signal*, arXiv:2606.04223.
- *The Cost of Consensus: Isolated Self-Correction Prevails Over Unguided
  Homogeneous Multi-Agent Debate*, arXiv:2605.00914.
- *When Agents Disagree: The Selection Bottleneck in Multi-Agent LLM Pipelines*,
  arXiv:2603.20324 — heterogeneous MoA beats single models, homogeneous Self-MoA
  beats heterogeneous MoA; the contradiction is a selection problem.

## What this changes about the planned replacement

The ballot design was not wrong, but it was aimed at the wrong layer and it was
being invented rather than adopted.

**Keep, now with a citation instead of a hunch.** Eliciting structured positions
per question rather than clustering whole responses is the right direction — it
is what makes USC, OW/ISP and surprisingly-popular voting applicable at all.
Free-form prose is the format with the measured worst co-failure
(arXiv:2606.27288), so changing the elicitation format is a substantive
intervention, not cosmetics.

**Drop.** A hand-rolled agreement metric. `separation_diagnostics()` measures
whether the clustering threshold sits inside the observed similarity spread,
which is a real defect detector but an invented one. The literature's diagnostic
is n_eff, and the honest reading of arXiv:2606.27288 is that even n_eff is
insufficient — β is the quantity that bounds the achievable gain.

**Add, and this is the important one.** A diagnostic that can conclude *do not
run a panel*. Both papers point the same way: the best single judge frequently
beats the panel, adding judges past ~5 yields nothing, and gains come from models
failing on different questions rather than from more models. Nothing in the
current design can ever return "one strong model would be better here", and it
should be able to.

**Add.** Surprisingly-popular elicitation. One extra field per voter — *what do
you predict the others will say* — and the aggregation can recover a correct
minority position. On this repository's record that is not hypothetical: the
ADR-20 blast-radius question was decided against a minority that was right, and
the correction had to be made twice.

## Honest limits of this survey

- **Search, not systematic review.** Two discovery passes plus targeted arXiv
  queries. No exhaustiveness claim.
- **Abstract-level for most entries.** arXiv:2605.29800 was read in full;
  everything else is abstract plus the discovery snippet. Nothing here has been
  reproduced.
- **Transfer is unproven.** Both headline papers measure classification and
  preference tasks with gold labels. This repository asks unresolvable
  architecture questions with no ground truth, where β and n_eff cannot be
  computed without an adjudicated corpus. arXiv:2605.29800 names this explicitly:
  "The degree of inter-judge correlation may differ on open-ended generation
  evaluation or code review." The direction of the finding is very likely to
  transfer — arXiv:2606.27288's free-response result argues it gets *worse* —
  but the magnitude here is unmeasured.
- **This does not by itself satisfy ADR-18 tier 2.** It is a prior-art record
  gathered by one agent of one model family. The reuse gate's independent-review
  requirement is a separate obligation and remains outstanding — and, per finding
  1 above, that requirement's own independence premise now needs revisiting.

## The reusable lesson

The gate this repository built to prevent reinvention did not fire, because
nothing consults it at the moment a design starts — only at the moment a file is
registered. A reuse gate that runs at registration time catches the artifact and
misses the decision.

Recorded in the failure-mode register as CF-7.

## Delta 2026-12-09: six-paper intake (full read of arXiv:2606.27288 plus five new sources)

Added by a Claude Code session (single model family; the same ADR-18 tier-2
independence caveat as above applies). arXiv:2606.27288 was read in full this
time; the other five were read at abstract, introduction, key results and
conclusion. Nothing has been reproduced. Source PDFs were operator downloads;
text was extracted locally and is not committed.

### What the full read of arXiv:2606.27288 adds to the entry above

- **Learned routers capture roughly none of the oracle gain.** On the 15-model
  pool a TF-IDF logistic router captures 9% of G (CI spans zero), a
  gradient-boosted correctness predictor −9%, a direct best-model classifier
  −127%, and an **LLM-as-router shown every model's strengths picks the single
  best model on 100% of queries and captures exactly 0**. Read against
  `packages/reasoning_ensemble/router.py`, which is a local LLM classifier:
  the paper's evidence is that a prompt-only router has little query-level signal
  about which model will be right when the frontier disagrees. It does not test
  the pass-through / single-strong / ensemble decision the router makes, so this
  is a caution, not a refutation.
- **Diversity pays only at matched quality.** Over all 455 three-model triplets,
  unweighted majority vote *loses* to the best member on average (−0.10 hard,
  −0.02 saturated): weaker diverse members outvote a strong one. A low-correlation
  heterogeneous ensemble beats Self-MoA only inside an accuracy-matched band
  (+0.027 averaged over 60 partitions, positive in all 60; shrinks to
  non-significant as correlation rises). The entry above says "gains come from
  models failing on different questions"; the missing condition is **and are of
  comparable quality on that task**. Any roster rule that admits members by
  family count without a quality floor is in the regime the paper measured as
  harmful.
- **Two opposite regimes, and pairwise statistics cannot tell them apart.**
  Ceiling-bound (open-ended math, code: β 0.05–0.08, little gain available) versus
  realizability-bound (multiple-choice science: β ≈ 0, oracle gain 0.15 that no
  deployable router realized). The operative question is "which regime is this
  workload in", answered by β, not by φ or n_eff.
- **Calibration trap.** Modelling β from the Pearson correlation of 0/1
  indicators understates the tail by an order of magnitude (a spurious 32× against
  a real ~2.5×); the latent (tetrachoric) correlation is the correct input.
  `scripts/review_independence.py` uses φ for Kish n_eff, which is what
  arXiv:2605.29800 specifies, so it is not affected. It would become affected if
  anyone extended it to *predict* an all-missed rate from φ instead of counting it.

### New sources

**Aijaz et al., *Ignorance Is Shared, Knowledge Is Private: Efficiently Mapping
Knowledge Boundaries*, arXiv:2611.41565 (COLM 2026 workshop).** 791k long-tail
facts, five open models 8B–120B.

- Unknown sets overlap across families at Jaccard 0.75–0.91 (near the retest
  ceiling); known sets at 0.16–0.61. One model's unknown map flags another's
  unknowns at 0.76–0.99 precision without probing the second model. This is the
  co-failure tail measured per fact: **on what nobody was trained on, every member
  fails together**, so a panel cannot help there by construction.
- The boundary is cheap to find: one sample flags unknowns at 0.91–0.97 precision;
  only known-versus-weak needs k ≥ 4.
- Reasoning spends most where it cannot help: models think up to 2× harder on
  facts they do not know, and 98.8% of reasoning tokens spent on unknown facts
  precede a wrong answer. A simulated gate (one no-think sample, then hedge or
  retrieve outside the boundary) cut hallucination 90.3% → 1.6% for a 1.6 pp
  accuracy cost; oracle retrieval outside the boundary reached 87%.
- **Transfer here.** Most questions agents in this workspace get wrong are
  workspace-local facts (repository state, what another harness did, whether a
  hook fires) that are outside every model's training boundary. For those, a
  second model, a fresh session or a longer think is co-failure by construction;
  only retrieval (open the artifact, run the probe) changes the answer. This is a
  mechanism-level account of root core §2.6 ("relays != evidence") and of
  `correlated-selves-need-mechanisms-not-opinions.md`. The router's three modes
  have no "retrieve / probe" outcome for knowledge-shaped prompts; the paper
  argues that is the first branch, before any panel. Limits: one domain
  (Arabic-culture facts), open models only, router simulated not deployed.

**Feng et al., *LLMRouter: Unified Infrastructure for Developing, Evaluating, and
Deploying LLM Routers*, arXiv:2608.06867.** Open-source library, 16+ routers
behind one interface, OpenAI-compatible serving, xRouteBench.

- Decomposes any router into context encoder, model encoder, scoring function,
  decision rule and learning signal. Finds: no router dominates; learned routing
  beats the largest fixed model by 14.6% (the gain comes from cheap models
  answering what the largest gets wrong, i.e. pool dispersion, which is consistent
  with arXiv:2606.27288's "routing value scales with dispersion"); **multi-turn
  decompose-and-aggregate does not consistently beat one routing decision**;
  user-conditioned routing helps.
- **ADR-18 ladder: evaluate, not adopt.** It is the prior art any learned router
  for the ADR-19 inference plane must be compared against before building one.
  Precondition both it and the β certificate share: a graded outcome matrix
  (models × queries × correct/cost). This repository has none for model calls;
  the only graded matrix is review findings with adjudication. License not
  checked.

**Collina, Goel, Roth, Ryu, Shi, *Emergent Alignment via Competition*,
arXiv:2509.15090.** Game-theoretic: if the user's utility lies approximately in
the convex hull of several differently misaligned agents' utilities, strategic
competition among them yields near-aligned outcomes in every equilibrium; under a
"pick the best single AI after an evaluation period" protocol the guarantee holds
with no distributional assumption. Experiments: the convex hull of 100
prompt-perturbed personas approximates a target utility better than any single
persona, and LLM opinion hulls approximate human polling better than any single
LLM.

- **Different axis from co-failure.** Co-failure is about shared *errors on
  facts* (diversity is low and hard to buy); this is about spanning *values*
  (diversity helps, and averaging noisy personas concentrates toward the target).
  The two do not contradict; they say diversity is worth more for value
  representation than for factual correctness.
- Transfer is Aspirational: equilibrium play, a Bayesian-rational user and
  committed conversation rules are strong assumptions, and the authors call the
  experiments stylized. The concrete hook is the evaluation-period protocol,
  which resembles choosing one strong reviewer per task class from measured
  history rather than polling everyone. Relevant to ADR-12 governance of voter
  persona prompts and to the pluralism goal; no build implied.

**Raghavan, *Competition and Diversity in Generative AI*, arXiv:2412.08610.**
Formal model plus LLM Scattergories experiments: within-tool variability
(different prompts, same model) is much lower than across-tool variability;
markets that reward distinctiveness select for diverse tools; a model best in
isolation can lose under competition; equilibria are less diverse than the social
optimum.

- **Transfer here.** Persona prompts on one model buy little output diversity, so
  a "panel" of personas on one backend is closer to Self-MoA than to a
  heterogeneous ensemble. Evaluate roster members by marginal contribution to the
  panel (solo findings that survive adjudication, already reported by
  `review_independence.py`), not by standalone benchmark rank.

**Weng, Griffiths, Snell, *Automating Meta-Learning by Learning to Map Task
Distributions to Initial Weights*, arXiv:2612.09003.** A hypernetwork maps
task-distribution parameters to MAML initial weights, avoiding re-meta-training
per distribution. Requires explicit task vectors and a prespecified distribution
space. This repository trains no networks. The only analogue (map a task
descriptor to a harness configuration once) is what `context_router.py` already
does with rules. **Disposition: no sponsor, do not build.**

### Contradiction found in a live surface

`.claude/skills/flossi0ullk-orient/SKILL.md` (manual OmniRoute fallback, line 131
at this date) still defines `CONSENSUS` as "at least three successful independent
model families". This entry (finding 1) and `docs/governance/manual-review-protocol-v1.0.md`
already say family count does not establish independence, and that tool access and
harness are the unit that matters. The skill is the loaded surface; the governance
doc is the correct one. Logged as a task-observer observation against the skill
rather than edited here.

### Net changes to the adoption table

| Item | Change |
|---|---|
| Co-failure β certificate | Unchanged ladder (adopt). The only graded matrix available is adjudicated review findings: `review_independence.py --adjudication` already counts `missed_by_all`; the missing piece is the rate over adjudicated findings with a Clopper-Pearson upper bound, stated as the ceiling on what adding reviewers could recover. |
| Quality floor for panels | **Add.** Members join a panel only within a quality band on the task class; unequal-quality majority vote is measured net negative. |
| Knowledge-boundary gate | **Add (Specified).** Before any panel or long think on a knowledge-shaped question, ask whether it is inside any member's boundary; workspace-local facts are outside all of them, so the branch is retrieve or probe. |
| LLMRouter | **Evaluate** before any learned router for ADR-19; blocked on a graded model-call outcome matrix. |
| Emergent Alignment, Competition and Diversity | Background for pluralism and persona governance; no build. |
| Map-task-to-weights | No sponsor. |

## Delta 2026-12-14: panels and independence (eight papers)

Added by the same Claude Code session (f4f1e0a0), so the single-family caveat still applies. Each paper was read at abstract, introduction, results and conclusion level; none was reproduced. These are digestion group 1 of the 2026-12-09 intake shortlist (open-items record `2026-12-09_CLAUDE_OPEN-ITEMS-RESEARCH-INTAKE.md`, item 10). PDFs are under `_reference/ai-ml/`.

### Updates since the 2026-12-09 delta

The 2026-12-09 adoption table called the β certificate "unchanged (adopt)". That is now built: FLOSS `81124ac` makes `review_independence.py --adjudication` report the missed-by-all rate with an exact Clopper-Pearson interval, and it reports the rate as unmeasurable when an adjudication has no `accepted` list. The orient skill's family-count CONSENSUS rule was replaced in corpus v0.3.8 (`ef71db5`) and installed in v0.3.9 (`f319e09`).

### What the eight papers add

**LLM panels behave like one reviewer with a few extra votes, and the usual fixes do not restore independence.** Second Opinions or Echoes (arXiv:2612.05742) benchmarked panels of up to eight LLMs from eight families against human judgments on 1,404 submissions to six ML venues.
- **Effective size:** eight LLMs had the scoring power of 2.4 to 3.0 humans.
- **Shared misses:** pooled, they missed 33–47% of the weaknesses humans raised, including decisive flaws area chairs repeated.
- **Correlated errors:** their scoring errors were two to four times more correlated than human reviewers'.
- **Persistence:** shared errors survived rebuttal, discussion and the area chair's decision.
- **Remedies:** six were tested (more model diversity, feeding in missed or chair-cited weaknesses, restricting discussion). None restored independent judgment or improved rankings; they lowered scores across the board instead. The gain from adding families came mostly from stronger individual models.
- **Authors' conclusion:** LLMs stay assistive, and decisions stay with humans.

This is the third independent measurement of the same shape (after arXiv:2605.29800 and arXiv:2606.27288), now on long-form review, the task this workspace actually runs. It supports Lane C (operator adjudication) in `docs/governance/manual-review-protocol-v1.0.md` as a requirement, not a courtesy.

**Correlated failure is what a competitive market should produce.** The AI Efficient Market Hypothesis (arXiv:2612.11677) argues that if cheap ensembles at a given budget cannot beat the best single model at that budget (no arbitrage), then the models near the frontier must share failures:
- under voting, errors concentrate on a small shared hard core of queries;
- under routing, there are no specialists with a large advantage on recognisable query categories;
- under verified selection, all models fail on nearly the same queries.

Five quarterly MMLU snapshots of commercial models show small arbitrage gaps and exactly these properties. Two implications: a roster of cheap OmniRoute models should not be expected to match one frontier model at the same price, and a category-based router (for example "send code questions to model X") has little to find.

**Panels that talk to each other get worse, and much of what looks like persuasion is noise.**
- *Talk Isn't Always Cheap* (arXiv:2509.05396): debate accuracy can fall over rounds even when stronger models outnumber weaker ones, because models move from correct to incorrect answers to agree.
- *Not All Flips Are Conformity* (arXiv:2606.00820) decomposes answer changes:
  - 37% of agent-question observations changed under self-reflection alone, with no peer input, so roughly 40% of apparent conformity is spontaneous instability;
  - strict conformity was 29%, and mostly harmful (57–77% correct-to-wrong);
  - reasoning-like presentation alone made otherwise resistant agents adopt errors 20–39% of the time;
  - harmful conformity was predictable from the structure of the disagreement (AUC 0.79).
- *When collaboration fails* (Scientific Reports): one persuasive adversarial agent cut accuracy by 10–40% and raised consensus on wrong answers by more than 30%. Best-of-N and RAG made the persuader more credible. Neither more agents, more rounds nor prompt-level defences reliably helped; the authors call for protocol-level defences such as cross-agent consistency checks.

**The synthesis step is where consensus gets fabricated.** Towards Mitigating Fabricated Consensus (arXiv:2609.31422) finds that fluency-optimised synthesis models dissolve unresolved, grounded disagreements into a consensus the debate never reached. That failure is invisible to passive provenance logging. Its Active Provenance Gate audits each synthesised claim against the debate log, blocks unsupported claims and emits a divergence report; under hard conditions it more than doubled provenance fidelity. Over 75% of users in its human study preferred a report that stated the failure explicitly, though most found the fabricated consensus more fluent. This is CF-4 and CF-10 in `2026-08-25-provenance-failure-mode-register.md`, measured elsewhere.

**Routing is a value-of-information problem, and embeddings are a poor proxy outside the training distribution.**
- *Pandora's AI Model Routing Box* (arXiv:2608.20316, Google DeepMind) treats each value estimate as an inspection with a cost and spends on the expensive estimator only when the value of the information exceeds its cost. Its router matched exhaustive estimation while calling the expensive estimator far less often.
- Its decentralised variant, where specialists bid for queries, raised overall efficiency when competitors' estimates were accurate. When they were noisy, a strategic bidder gained at the expense of the others. This is relevant to any claim or auction scheme on the coordination room.
- *Embedding Geometry Shapes LLM Routing* (arXiv:2610.19198): routers built on semantic embeddings fail on unseen task families, because semantic neighbours do not predict which model will do well. Hidden states of a frozen LLM generalise better.
- Both papers report that, out of distribution and with no cost penalty, no router beat the best single model.

### Transfer to this workspace

1. **Follow-up passes that see prior findings carry the measured risk.** The review workflow in use since 2026-12-13 is `tools/cloud-review/README.md` (root repository): independent first passes, then `--mode challenge` follow-ups that receive a prior finding and its evidence. It supersedes the Lane A/B/C layout of `manual-review-protocol-v1.0.md` in practice; challenge mode is the Lane B analogue, and every reviewer in Lane B sees all prior reviews. The protocol already instructs refutation and asks each reviewer to say whether it confirmed a finding itself. The papers add two things:
   - a Lane B reviewer dropping or reversing a Lane A finding is not evidence the finding was wrong; up to about 40% of such flips are instability, and peer exposure dislodges correct minorities more than it fixes wrong majorities;
   - Lane A findings must therefore survive into adjudication unchanged, with Lane B's refutations attached rather than substituted.

   Measuring persuasion properly needs a self-reflection control: the same reviewer re-asked without the prior reviews.
2. **Any synthesis must be checked claim by claim against its sources, in code.** That covers the reasoning-ensemble synthesizer if re-enabled, a merged review, or a handoff summary, and it is the same defence that applies to compaction laundering (`2026-12-14-provenance-audit-prior-art.md`). Unresolved disagreement is reported as divergence, which is what the 2026-10-22 review's `DISSENT.md` already does by hand.
3. **One adversarial or compromised panel member can steer the panel.** That includes an external model behind OmniRoute, a peer session's message or a pasted review. Protocol-level structure (independent first passes, operator adjudication, per-claim evidence) is the defence; instructions to "be skeptical" are not.
4. **Do not build a category-based or semantic-embedding router on the strength of these results.** The router's similarity bias in `packages/reasoning_ensemble/router.py` (embedding similarity to past divergences forces `ensemble`) relies on exactly the proxy that fails out of distribution. It is disabled, so this is a note for any rebuild, not a fix to make now.
5. **Spend expensive checks only where they change the decision.** Pandora's value-of-information rule and the knowledge-boundary paper's tiered budget (2026-12-09 delta) say the same thing: a cheap first estimate, then the expensive probe only when it could flip the action.

### Net changes to the adoption table

| Item | Change |
|---|---|
| Challenge follow-ups (`tools/cloud-review`, `--mode challenge`; Lane B in the older protocol) | **Amend.** First-pass findings pass to intake unchanged, with challenge refutations attached. Measure reversals against a self-reflection control before reading them as persuasion. Applied to `tools/cloud-review/README.md` on 2026-12-14; the embedded challenge text in `prepare_upload.py` is proposed separately. |
| Synthesis or merge steps | **Add (Specified).** A per-claim provenance check against the source reviews or logs, plus an explicit divergence report; no smoothed consensus. |
| Panel membership | **Reaffirmed:** distinct harnesses and a quality floor (orient v0.3.9). New: count any member whose inputs the operator does not control as a possible persuader, and do not let it alone carry a finding. |
| Cheap-model ensembles in place of a frontier model | **Do not expect gains** at equal budget (AIEMH, co-failure). |
| Semantic-embedding routing | **Not on this evidence**; for any rebuild, prefer measured outcomes, or hidden-state features if routing is kept. |
| Value-of-information gating | **Adopt the principle** for the knowledge-boundary gate when it is built. |

## Delta 2026-12-16: unprocessed daily research log

Added by Claude Code session f4f1e0a0 from `C:/~shit/.toilet/new_daily_research_unprocesed_log.md` (a daily research log never harvested; 37 arXiv IDs, none of them in Codex's main research log). 4 were already in the corpus, 32 were fetched into `_reference/ai-ml/` (manifest `.agent-surface/intake/unprocessed-log-papers-fetched-2026-12-16.json`), and 1 (2512.00614) is withdrawn on arXiv. Abstract-level; the log's own claims were checked against each abstract, not taken on trust.

| Paper | Key result |
|---|---|
| Auditing Multi-Agent LLM Reasoning Trees Outperforms Majority Vote and LLM-as-Judge (AgentAuditor), arXiv:2602.09341 | Majority voting fails under **confabulation consensus**, where agents share correlated biases and converge on the same wrong rationale. Organising traces into a reasoning tree that shows where agents agree and diverge, then auditing the divergence points, beats both majority vote and LLM-as-judge. |
| Delayed Verification in Multi-Agent LLM Systems, arXiv:2606.27409 | Models verification delay as delayed consensus on a graph with grounded corrector nodes. It gives an exact stability threshold: correction that is too strong or too late can destabilise the linear model through an oscillatory mode, and the authors say this does not establish a bounded nonlinear cycle. |
| Exploring the Topology and Memory of Consensus, arXiv:2606.04197 | Across 432 networked naming-game runs, longer memory slows settling in decentralised networks but speeds it in centralised ones. In centralised networks, "faster settling" means locking in to a fragmented outcome. |

Transfer: AgentAuditor is the constructive answer to the correlated-panel problem in this report. Instead of counting votes, look at where reasoning diverges, which is what the cloud-review challenge pass does by hand. The delayed-verification result is a caution against late, heavy correction rounds: checking early and grounding the check (a test, a source) is more stable than a strong late critic. The log's summary ("truth becomes an absorbing boundary") is stronger than the abstract supports.

## Delta 2026-12-16: `.toilet/` Markdown research reports

Added by Claude Code session f4f1e0a0 from Markdown research reports in `C:/~shit/.toilet/` (operator-commissioned Perplexity, ChatGPT, Gemini and other model outputs, plus one audit). These are relays: each claim is the report's own, and its cited primary sources need checking before use. Reports are left in place in `.toilet/`.

| Source (`C:/~shit/.toilet/`) | Key point |
|---|---|
| `FLOSSIOULLK_Research_Session4.md` (2026-07-16) | DarkForest (arXiv:2605.25188): agents that share raw reasoning before committing get worse, because wrong intermediate chains are adopted and amplified; controlled communication (commit first, share less) is reported to cut cross-agent tokens 6.5× and raise accuracy up to 30.7%. Also SwarmSys (arXiv:2510.10047), MARGIN (arXiv:2605.22949) and the delayed-verification paper above. |

Transfer: DarkForest supports the panel rule already in this report (independent first-pass answers before any challenge round) and adds a cost argument. The report's numbers are relayed and unchecked; the paper is not yet confirmed in `_reference/`.

## Delta 2026-12-25: groups whose members hold different facts (five papers)

Added by Claude Code session 3051b267 from the 2026-12-25 intake (manifest `C:/~shit/.agent-surface/intake/downloads-to-reference-moves-2026-12-25.json`; PDFs in `_reference/ai-ml/`). A subagent read the full main text of each paper; this session checked the numbers below against the extracted text. Nothing was reproduced. One model family.

The papers above ask whether panel members make independent errors. These five ask a different question: when each member holds something the others lack, does it reach the decision? In a "hidden profile" test, the facts everyone shares point to a wrong answer, and the facts held by one member each point to the right one.

| Paper | Result | Strength and limits |
|---|---|---|
| *Systematic Failures in Collective Reasoning* (HiddenBench), arXiv:2505.11556 | Across 15 models, groups reach 30.1%, against 80.7% for one agent given every fact. On 18 tasks, code that put everything each agent holds into its first message took GPT-4.1 from 3.7% to 92.6%. In a separate test, only asking agents in the prompt to share everything reached 46.7%, so instructions are not enough. One assigned dissenter helped GPT-4.1 (23.3% to 49.2%) and hurt Gemini-2.5-Flash (88.9% to 30.6%). | Synthetic tasks, built so that the shared facts mislead. The follow-up tests are small. |
| *More Agents, More Echo*, arXiv:2612.24280 | Shared facts win because every holder repeats them. Scripted extra agents show the cause: with Gemma, seven repeating shared facts cost 11.8 points, while repeating a hidden fact added more than 26. Telling agents who holds what, so they send only what others lack, took Gemma from 30.0% to 93.8% (first-message disclosure: 78.5%). At 17 agents the default fell to 10.2% and this method stayed above 91%. | A controlled test of the cause, on the same synthetic tasks. Needs facts that can be named and matched, and truthful agents. When every shared fact was reworded, it raised Gemma from 28.5% to 71.2%, close to first-message disclosure rather than well above it. |
| *Learning to Share, Not to Reason*, arXiv:2612.15369 | Training a 4B model on its own group discussions raised accuracy from 0.21 to about 0.80 in one generation, almost all of it from stating facts. Agents that read facts from others scored 0.08 to 0.09 below agents given the same facts directly. The trained group (0.82 to 0.84) stayed below one agent holding everything (0.91). | One small model, four agents. On tasks like its training set, use of the facts did improve, so "reasoning does not move" holds for HiddenBench only. |
| *Diverse Evidence, Better Forecasts* (InfoDelphi), arXiv:2607.01661 | Splitting evidence between three agents beat debate over identical evidence on real forecasting questions (Brier score, lower is better: 0.1647 against 0.1815, and 0.2212 against 0.2433). | **Weaker than its abstract.** On the first dataset, keeping the evidence identical and only hiding the agents' numeric estimates from each other gave 0.1649, nearly the whole gain. On the second, the split did matter (0.2212 against 0.2426). When the debate baseline gets the same calibration step, the lead is not significant on either dataset. |
| *Epistemic Context Learning*, arXiv:2601.21742 | An agent that first writes a trust profile of each peer from past answers usually beats one that sees only current answers. **It backfires when a trusted peer turns wrong:** Gemini 3 Flash fell from 96.7% to 46.7%. | Four peers, replayed answers, small test sets (90 and 40 questions). History always came from the same dataset, so trust earned on one kind of task and spent on another is untested. |

### What this changes here

- **It does not overturn the earlier findings.** Panels given the same pack still share errors, and none of these papers tests open-ended review or mixed-harness panels. The hidden-profile failure applies where our harnesses hold different things: repository access, session memory, or files only one of them opened.
- **It narrows one earlier line.** "Panels that talk to each other get worse" (2026-12-14 delta) is about members arguing over the same evidence. When members hold different facts, exchanging those facts is what helps; repeating shared ones is what hurts.
- **Agreement built on a shared pack is partly repetition.** Count a fact once, however many reviewers repeat it.

### Suggestions, none taken

1. **Facts first, verdicts later** (tested in part on review work: see the vendor delta below). In a second round, pass on each fact or source that only one member found, once, with its evidence. Leave out verdicts, confidence numbers and tallies. *Shown:* disclosure and removing repeats help on synthetic tasks; hiding numbers helped on one forecasting set. *Inferred:* that this carries over to our reviews. Owner: the RFC process (`local_e2255793-d2af-460e-8501-5661315d0864`) for discussion rounds; `tools/cloud-review/README.md` for reviews.
2. **Compare against one strong agent given everything.** In every paper that reports it, that agent beat the ordinary discussing group; only the best sharing methods matched it on some tests. Same owners.
3. **A track record sets where to look, not what to believe.** RFC-003's author lists choose whose claims a reader sees. If a list is ever used as a weight, a trusted author's bad claim is the case to test. Owner: RFC-003.

## Delta 2026-12-25: does mixing vendors help? (LeapSpace check)

Added by Claude Code session 3051b267 after checking 23 LeapSpace reports (AI-generated, run by the operator 2026-12-16 to 12-20, now in `_reference/`). The reports are leads, not evidence. The claims below rest on the original papers. Subagents opened the sources, and this session opened the ones marked †.

**Short answer: mixing vendors beats asking one model several times. Whether it beats several models from one vendor is unclear, and discussion wipes out much of the gain.**

| Source | Result | Limits |
|---|---|---|
| Chincholikar et al. 2026, *The Price of De-Correlation* (IEEE Access) † (authors' page and repository, not the article) | Error correlation fell from 0.984 to 0.530 with three vendors, at 4.4 times the cost, with no reliable gain in accuracy. | **The baseline is one small model asked five times.** The authors say vendor and model cannot be separated. In a clinical test, a cross-vendor pair (0.607) was still well below a same-vendor pair (0.954) of similar accuracy. |
| Hossain et al., *Agreement Overstates Evidence*, arXiv:2609.22512 † | On one benchmark, top judges from different vendors correlated at 0.42, and Gemini judges with each other at 0.40. A top judge and an open-weight judge: 0.07. GPT, Claude and Grok together carried about 1.4 votes. | On a second benchmark, judges from different vendors were even more alike (0.42) than the Gemini judges were with each other (0.32). On the first benchmark the open judges were much less accurate. |
| Kim et al., *Correlated Errors in Large Language Models*, arXiv:2506.07962 † | When two models are both wrong, they give the same wrong answer 60% of the time on one leaderboard (chance: one third). Sharing a vendor adds only about 2 to 7 points of agreement. **More accurate models share more errors, even across vendors.** | Multiple-choice questions. |
| *Second Opinions or Echoes*, arXiv:2612.05742 † (already in the 2026-12-14 delta) | Before discussion, two model families correlated at 0.48 and one model rerun at 0.64. **After one round of discussion both were 0.72.** Hiding scores and verdicts removed 48 to 65% of the rise, on one venue. | Paper reviews. Errors still became more alike with verdicts hidden, and the panel's scores did not improve. |
| Thakur and Vedula, *Agreement Is Not Alignment*, arXiv:2612.36354 † (abstract) | On five of seven benchmarks, 19 to 48% of what six judges share is not explained by human preference. None of five fixes reduced it consistently. | Assumes human raters share no bias. |

### What this changes here

- **The harness rule stands, with a clearer reason.** Different harnesses help against one model repeating itself. They do not make three votes out of Claude, GPT and Grok.
- **A weaker but different reviewer may add more than a third top one.** That is only a lead: it also makes more mistakes, and the 2026-12-09 quality floor still applies.
- **"Facts first, verdicts later" now has a direct test** on review work. It helps in part. Skipping discussion kept judgments more independent than any restricted form.
- **Know which model each harness runs.** Two harnesses on one model are close to one reviewer.

Suggestion, not taken: count shared misses on our own adjudicated findings before treating agreement as confirmation. `review_independence.py --adjudication` already does the counting. Owner: whoever runs the next review round, under `tools/cloud-review/README.md`.

Not confirmed: the "Kang 2026" figures in the earlier LeapSpace summary (errors correlated about 0.8; unanimous on 73% to 87% of split items). The paper could not be opened.

## Delta 2026-12-26: when to form a position (human groups)

Added by Claude Code session 3051b267. Started from two LeapSpace runs on hidden-profile groups (AI-generated, run by the operator on 2026-12-25 and 12-26); the claims below rest on the original sources, not on the report. Subagents opened them, and this session opened the ones marked †.

| Source | Result | Limits |
|---|---|---|
| Faulmüller et al. 2010 † | People who chose on part of the facts and then got the rest found the best answer 25% of the time (4 of 16). People given all the facts at once, with no early choice, found it 78% of the time. Real groups starting from partial facts: 1 of 15. | Students, one hiring task, small groups per condition. |
| Mojzisch and Schulz-Hardt 2010 † (abstract; percentages from a later paper) | Learning others' preferences first made people less likely to find the best answer: 28% against 61%. Real groups that shared facts before preferences did better too: 40% against 7%. People who knew the preferences paid less attention to the facts. | Four lab experiments. |
| Schulz-Hardt et al. 2006 † | Groups that disagreed before discussion did better, even when nobody was right yet. | Three-person student groups. The disagreement was real, not assigned. |
| Lu, Yuan and McLeod 2012 | In a review of 65 studies, groups mentioned shared facts far more than unique ones (33 comparisons), and did much worse than groups given every fact (odds ratio 8, from 24 comparisons). | Covers what groups do, not which procedure fixes it. |
| Two trials of an AI model guiding human groups † (abstracts) | One (281 groups): more facts shared, no better decisions. The other (138 groups): correct decisions rose from 32.6% to 56.5%. | They conflict. The tasks and the guidance differ. |

### What this changes here

- **Sealed positions protect against one problem and can cause another.** Sealing stops members copying each other. But a member who commits to a position before seeing all the facts tends to defend it.
- **The order the human studies support:** pool the facts first, with no opinions; then each member forms a sealed position on the full set; then exchange reasons. Nobody has tested the whole sequence, in people or in AI models.
- RFC rounds here already send every member the same fact sheet. The gap is the facts members find on their own while writing, which others see only after they have taken a position.

Suggestion, not taken: before sealed positions, add one short step where each member sends only new facts with evidence, and the editor merges them into the fact sheet. Owner: the RFC process (`local_e2255793-d2af-460e-8501-5661315d0864`).

## Delta 2026-12-28: five small models against one

Added by Claude Code session 3051b267 from the 2026-12-28 intake (manifest `C:/~shit/.agent-surface/intake/downloads-to-reference-moves-2026-12-28.json`). Subagents read the papers in full; this session checked the numbers against the text. Nothing was reproduced. No outside review.

*Diversity over Scale* (DiVE), arXiv:2611.28420: five open models of 8 to 12B each propose a new version of a program, and the best one is kept each round. Together they had 25.4% less error than the average member and 16.7% less than a 70B model.

**The headline hides the useful comparison.** Against the best single small model the group was 5.8% better, which is not significant (p = 0.26), while running five times as many programs. Nobody tested one small model given the same number of tries, so mixing models and simply trying more often cannot be told apart.

This fits the earlier notes: a group saves you from having to know in advance which member is best. It needs a score a machine can compute. For the local 4090, the fair first test is one 9B model with five times the tries.
