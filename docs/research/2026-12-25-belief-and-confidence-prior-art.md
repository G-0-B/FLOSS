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

1. Reword INV-008 as above. It matters only when parents are stored; RFC-002 records that the network does not store them today. Owner: ADR-17 D3, through the RFC session (`local_e2255793-d2af-460e-8501-5661315d0864`).
2. Add "copied evidence counts once" to the tests for any future rule that combines checks. Owner: the same session.

## Limits

Not read: the companion papers these four rely on (Halpern and Fagin on belief as evidence, Denoeux's cautious rule). Filed the same day but not digested: *Possibilistic inferential models*, *Integral Imprecise Probability Metrics*, *Statistical inference with belief functions*, and the machine-learning papers on uncertainty in `_reference/ai-ml/`.
