# Prior art: belief, confidence and combining checks

Date: 2026-12-25
Status: ⚠️ Specified. Four theory papers. A subagent read them in full, apart from some proofs; this session checked the quoted claims against the extracted text and recalculated the examples marked "worked here". No paper has an empirical test.
Authored by: a Claude Code session (3051b267), one model family (ADR-18 tier-2 caveat applies).
Purpose: what the theory says about RFC-002 (what a claim's confidence means) and RFC-003 (keeping conflicting claims side by side). No earlier area report covers this. PDFs are in `_reference/mathematics/`.

## Short answer

- **Nothing here contradicts either RFC.** The papers mostly support listing checks and computing no overall verdict.
- **One rule needs tighter wording:** "an inferred claim may not exceed its weakest parent" (INV-008 in `knowledge-triple.spec.md`).
- **If checks are ever combined,** there is one simple method that copies cannot inflate. It has a real cost.

## Papers

| Paper | What it gives | On sources that are not independent |
|---|---|---|
| Jøsang, *Belief Calculus*, arXiv cs/0606029 | Writes a belief as four numbers: belief, disbelief, uncertainty and a base rate (Subjective Logic). Operators for AND, OR and deduction. | Does not treat them. AND and OR assume independent propositions. |
| Fagin and Halpern, *A New Approach to Updating Beliefs* | A different way to update a belief on new information, with proofs. | Does not treat them. |
| Dubois, Prade and Smets, *New Semantics for Quantitative Possibility Theory* | Shows that, for one family of beliefs (nested ones), taking the minimum is the justified cautious way to combine two sources. | **The useful one.** Notes that Dempster's rule needs distinct evidence, and that this cannot be assumed. Repeating the same evidence changes nothing. |
| Zhou, Zhan and Deng, *Isopignistic Canonical Decomposition*, arXiv:2405.02653 | Extends the cautious rule to all belief functions. | Its minimum and maximum versions leave a belief unchanged when it is combined with itself. The rule is not associative, so it must take all sources at once: combining them in pairs can give a different answer. The support is a toy example. |

## What it means for RFC-002 and RFC-003

**1. Adding up checks as if they were independent inflates belief.** Worked here: seven observations for and one against give belief 0.70 and uncertainty 0.20 in Jøsang's form. Count the same evidence twice and belief rises to 0.78 while uncertainty drops to 0.11, with nothing new learned. Our checkers often share a model family or the same source, so this is our normal case.

**2. The standard update rule can give a wrong answer with confidence.** One of three prisoners will be pardoned at random. The jailer tells prisoner A that B will not be. A's chance should stay at 1/3 if the jailer chooses fairly between names. Dempster's rule gives exactly 1/2. Fagin and Halpern's rule gives a range from 0 to 1/2, which is honest about not knowing how the jailer chooses. Their price: the order of updates can matter.

**3. "No evidence" and "evidence conflicts" are only partly told apart by the four-number form.** No evidence gives full uncertainty. Balanced evidence (seven for, seven against) gives belief and disbelief of 0.44 each. But the form cannot show whether two sources disagree or one source found mixed evidence. RFC-002's separate verdicts keep that difference.

**4. The weakest-parent rule is a cap on one derivation, not on the claim.**
- It is sound as a ceiling when every parent is needed: belief that all of them hold cannot exceed the weakest.
- It can be too generous. Two independent parents at 0.8 give 0.64 together, not 0.8.
- It is wrong as a limit on the claim itself when the claim has other support, such as a second derivation or direct evidence.
- INV-008 stands as written until its owner changes it. Suggested wording: "caps the support carried by this derivation when every parent is needed. It is not a limit on the claim, and not a recommended value."

**5. No paper proves that an author's number and a check must stay separate.** The case for it is indirect: one number cannot show whether doubt comes from chance or from ignorance, and merging a check that reuses the author's evidence would count that evidence twice.

## If someone later combines checks

This is this session's inference, not a result from the papers, and RFC-002 decided to compute no overall verdict. Within one reader's view, report two numbers: the strongest "supported" and the strongest "contradicted". Order does not matter, copies change nothing, and no checks gives 0 and 0. The cost is that real independent agreement earns nothing, and one overconfident or dishonest check dominates. "Not enough evidence" and "source retracted" would have to be shown beside the numbers.

## Suggestions, none taken

1. Reword INV-008 as above. It matters only when parents are stored; RFC-002 records that the network does not store them today. The rule is stated in ADR-17 D1 (as INV-008′) and in `knowledge-triple.spec.md`, so a rewording touches both. ADR-17 D3 covers only whether parents must be visible on-chain. Owner: ADR-17 D1, through the RFC session (`local_e2255793-d2af-460e-8501-5661315d0864`). (Corrected 2026-12-26: this note first said D3.)
2. Add "copied evidence counts once" to the tests for any future rule that combines checks. Owner: the same session.

## Limits

Not read at the time: the companion papers these four rely on (Halpern and Fagin on belief as evidence; Denœux's cautious rule, since added in the 2026-12-26 section). Filed the same day but not digested: *Possibilistic inferential models*, *Integral Imprecise Probability Metrics*, *Statistical inference with belief functions*, and the machine-learning papers on uncertainty in `_reference/ai-ml/`.

## Delta 2026-12-26: sources that copy each other

Added by Claude Code session 3051b267. Started from a LeapSpace report on dependent sources (AI-generated, run by the operator on 2026-12-25 and 12-26); the claims below rest on the original sources, not on the report. Subagents opened them, and this session opened the ones marked †.

| Source | What it adds |
|---|---|
| Denœux 2008, the cautious rule † | An answer to the gap noted above. It combines general beliefs, order does not matter, and repeating evidence changes nothing. It needs each source to leave some weight on "don't know", and it assumes the sources are reliable. |
| Clemen and Winkler 1985 | How fast extra sources stop helping: if errors correlate at 0.8, any number of sources is worth at most 1.25 independent ones. Theory, for equally accurate sources with equal correlations and normally distributed errors. |
| Dong et al. 2009 | Finding copiers helped with many overlapping sources: across 877 bookshops, precision on 100 checked books rose from 0.71 by simple voting to 0.83, and to 0.89 with two further steps. A method that ignored copying also reached 0.83. |
| Pochampally et al. 2014 | Modelling the dependence raised a combined accuracy score (F-measure) by about 5% on average over three datasets, but needs labelled examples. |
| Berti-Equille 2026, arXiv:2611.04805 | Counting models of one family as about one vote helps when that family is weaker, and hurts when it is the strongest. With 20 labelled questions, the single best agent beat every combining method on three benchmarks. |

**What it changes here**

- **RFC-002's choice to list checks and compute no verdict stands.** No tested method was found for two to five checks whose dependence cannot be verified. Denœux's rule allows for dependence but assumes every check is reliable.
- A reader can still judge dependence if each check says **which model made it, which source it read, and whether the checker had seen other checks.** RFC-002's check record already names the method and links the evidence. The other two could be added while the record is still unbuilt. RFC-002 is accepted, so that needs the operator's agreement, and the model name would be the checker's own claim, not proof.
- Do not build a combining rule now. If one is ever needed, start from Denœux's and a labelled sample of our own checks, and compare it with simply trusting the best single checker.

Owner: the RFC session, for the check record at the Holochain migration.

## Delta 2026-12-30: "contradicted" or "not enough evidence", and retracted sources

Added by Claude Code session 3051b267 from the 2026-12-30 intake (manifest `C:/~shit/.agent-surface/intake/downloads-to-reference-moves-2026-12-30.json`). Started from two LeapSpace reports, on evidence verdicts and on retractions (AI-generated, run by the operator); the claims rest on the original sources. Subagents opened them, and this session opened the ones marked †, mostly as excerpts or abstracts. No outside review.

**Where checkers disagree (RFC-002)**

| Source | Result | Limits |
|---|---|---|
| FEVEROUS, arXiv:2106.05707 † | Overall agreement on the verdict was κ 0.65. It was 0.92 when two annotators had picked the same evidence, and fell to 0.11 when their evidence was completely different. | Claims checked against Wikipedia by trained annotators. An association, not an experiment. |
| FEVER; SciFact; AVeriTeC | κ about 0.68, 0.75 and 0.62. | Different tasks and measures, so not a ranking. No figure was found for the "contradicted" against "not enough evidence" line alone. |
| The same datasets † (FEVEROUS) | They draw the line differently. FEVEROUS counts a claim as refuted when the evidence would make a reader feel misled, even without a direct contradiction. | A choice each dataset made, not a finding. |

**When a source is retracted**

| Source | Result | Limits |
|---|---|---|
| VITALITY I, BMJ 2025 † | Taking retracted trials out of 3,902 meta-analyses changed the direction of the result in 8.4% and its statistical significance in 16.0%. | Medical trials. Most results stood. |
| Hsiao and Schneider 2021 † | Of 13,252 citations made after a retraction, 722 (5.4%) mentioned it. | Open-access biomedicine. |
| RetractoBot, randomised, about 16,000 retracted articles † | E-mailing the authors who had cited one did not reduce later citations after a year. 80.6% of those who replied had not known. | Conference abstract. |

**What it means here** (inferred)

- **A check record is most useful when it names the exact passage it used.** Two checkers who disagree have often read different evidence, and that is visible only if both name it.
- "Contradicted" needs a passage that is incompatible with a named part of the claim. Silence is "not enough evidence". RFC-002 should say which side "misleading" falls on, because the datasets do not agree.
- **Show a retraction when a claim is read.** Telling the people who relied on it did not work. A claim built on a retracted source needs a new look, not automatic rejection.

Suggestion, not taken: put the passage, and one sentence on the "contradicted" line, into the check record's spec. Owner: the RFC session (`local_e2255793-d2af-460e-8501-5661315d0864`), whose item 10 already holds the input for that spec.

**Do not reuse from the LeapSpace reports:** that SciFact gives no agreement figure (it does), and that CoVERt has only support and refute (it has a neutral class).
