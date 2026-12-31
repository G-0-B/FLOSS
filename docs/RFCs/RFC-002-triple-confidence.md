# RFC-002: What a knowledge triple's confidence means

**Status:** Accepted by the operator, 2026-12-20. Partly built
**Opened:** 2026-12-19 by Claude Code (editor; the editor does not decide)
**Decides:** the operator
**Checked at:** FLOSS `0fe4f22`. Files marked *uncommitted* were read from the main checkout on 2026-12-19.
**Related:** ADR-17 D1 (Proposed). This RFC does not cover ADR-17's predicate form (D2) or provenance shape (D3).

## Where this stands (2026-12-30)

- **A claim's number runs from 0 to 1.** It says how strongly the author asserts the claim. It is never negative and never used as a status.
- **A check is a separate signed record** with a verdict: supported, contradicted, not enough evidence, evidence conflicts, or source retracted. A denial is a check too.
- **Queries show every claim with all its checks,** or "no check seen". They compute no overall verdict. Leaving out contradicted claims counts only checks by authors in the reader's view (RFC-003).
- **Claims extracted by a model** stay below 1. They leave staging only when their extractor has passed the test, conditions and negation included. phi4-mini failed. DeepSeek V4.1 Flash passed, on invented sentences only. OpenCode and Gemini would have stored no number at all.
- **Built, on main:** the specs, the schemas and a test that they agree. **Waiting for the Holochain migration:** the check record, the query that shows checks, and the network rule. Until then the network still accepts -1 to +1.
- **Still wrong:** uncommitted copies of `digest_worker.py` and `belief_policy.py` still wrote negative numbers when looked at on 2026-12-30. ADR-17's title still says "signed-gradient", although its D1 now says 0 to 1.

Everything after "Learned since the decision" is the record of how this was decided. Paths that start with `C:/~shit/` are on the operator's computer and not in this repository.

<!-- summary checked against: b831acdaeebb -->

## Learned since the decision

Nobody has adopted these. "Input" means: for whoever writes the check record's spec. The operator decides on anything that changes an accepted point.

| Found | What it says | For this RFC |
|---|---|---|
| 2026-12-25, 12-26 | Adding up checks as if they were independent inflates belief. No tested method was found for a few checks whose dependence is unknown ([theory](../research/2026-12-25-belief-and-confidence-prior-art.md#what-it-means-for-rfc-002-and-rfc-003), [copied sources](../research/2026-12-25-belief-and-confidence-prior-art.md#delta-2026-12-26-sources-that-copy-each-other)) | Supports listing checks with no overall verdict |
| 2026-12-25 | If checks are ever combined, show the strongest "supported" and the strongest "contradicted", so copies change nothing ([note](../research/2026-12-25-belief-and-confidence-prior-art.md#if-someone-later-combines-checks)) | Not needed now |
| 2026-12-25 | "No stronger than its weakest parent" (INV-008) limits one derivation, not a claim that has other support ([note](../research/2026-12-25-belief-and-confidence-prior-art.md#suggestions-none-taken)) | Reword when parents are stored. Belongs to ADR-17 D1 |
| 2026-12-26 | A reader can judge dependence only if a check says which model made it and whether the checker had seen other checks ([note](../research/2026-12-25-belief-and-confidence-prior-art.md#delta-2026-12-26-sources-that-copy-each-other)) | Input: two more fields |
| 2026-12-30 | Checkers who disagree have often read different evidence ([note](../research/2026-12-25-belief-and-confidence-prior-art.md#delta-2026-12-30-contradicted-or-not-enough-evidence-and-retracted-sources)) | Input: name the exact passage, not only the source |
| 2026-12-30 | Datasets draw the line between "contradicted" and "not enough evidence" differently, also for "misleading" (same note) | Input for the open point below. Suggested: "contradicted" needs a passage that is incompatible with a named part of the claim |
| 2026-12-30 | E-mailing authors who had cited a retracted paper did not reduce later citations (same note) | Input: show "source retracted" whenever the claim is read. It calls for a new look, not automatic rejection |
| 2026-12-30 | When only some items carry a warning, the others can look more accurate. One study found no such effect ([note](../research/2026-12-15-trust-memetics-prior-art.md#delta-2026-12-30-when-agreement-looks-stronger-than-it-is)) | Supports showing "no check seen" |
| 2026-12-30 | A link that says two vocabularies mean the same thing is itself a claim: it has an author, and it can be wrong ([note](../research/2026-12-15-coordination-substrate-prior-art.md#delta-2026-12-30-sharing-knowledge-without-sharing-words)) | Such links could be checked like any claim. The network cannot store one today: none of its 15 predicates says "same", "broader" or "narrower". Belongs to ADR-17 D2 |

## Problem

A knowledge triple is one claim: subject, predicate, object. It carries a number called `confidence`. Our documents disagree on its range and on what a low or negative value means. New code is already writing values by different rules.

**Why now:** two uncommitted scripts give the same situation different numbers (fact 7). ADR-17 has held this question open since 2026-07-04, and it put a model fine-tune on hold until it is settled.

## Facts

1. `docs/specs/knowledge-triple.spec.md` (first written 2025-12-15, last changed 2026-07-04) calls it a "certainty score" from 0 to 1 (INV-003). Model-extracted claims must be below 1 (INV-006). An inferred claim may not exceed its weakest parent (INV-008). Its banner admits the conflict and treats the validation code as the authority on the range until it is settled.
2. `docs/specs/knowledge-triple.schema.json` and the Holochain validation code (`ARF/dnas/rose_forest/zomes/integrity/src/lib.rs`, `validate_knowledge_triple`) accept -1 to +1: "negative = away from truth, 0 = neutral, positive = toward truth".
3. `KnowledgeEdge` has the same split: its spec says 0 to 1, its schema and validation code say -1 to +1.
4. `docs/specs/TERNARY_COMPATIBILITY.md` gives negative values two meanings. Its table says -1 is "actively false" and 0 is "unknown". Its last paragraph says -0.8 on a `contradicts` claim means "fairly confident this contradiction holds".
5. The stored entry has six fields: `subject`, `predicate`, `object`, `confidence`, `source` (the author's key) and `created_at`. Nothing in it says whether a model extracted the claim, so the network cannot apply a rule for extracted claims today.
6. No Holochain code in the repository acts on the sign. Triple queries return the number unchanged. Vector search sorts by similarity, not by confidence. The validation code has no unit test for the range.
7. Two *uncommitted* scripts map the result of checking a claim against its source:

   | Result | `scripts/digest_worker.py` | `scripts/epistemic/belief_policy.py` |
   |---|---|---|
   | Supported | 0.85 | 0.85 |
   | Contradicted | -0.9 | -0.9 |
   | Not enough evidence | **-0.3** | **0.0** |
   | Evidence conflicts | not handled | 0.0 |
   | Source retracted | 0.0, `assessed: false` | not handled |

   `digest_worker.py` also writes 0.1 when a check is unresolved. It labels all of them `LlmExtraction` and stages them without publishing. `belief_policy.py` also stores a separate status (`ACTIVE_BELIEF`, `CONTRADICTED`, `SUSPENDED`).
8. The 52 training examples in `evals/knowledge_triple_extraction/pioneer_seed.jsonl` hold 49 confidence values, from 0.5 to 0.9. The extraction instructions say to emit only facts the text positively asserts.
9. `supports` and `contradicts` are also predicates and edge types.
10. Entries are signed by their author and cannot be edited in place. Every peer runs the same deterministic check. Adding a field to the entry changes the network's rules. A migration to a newer Holochain version is planned but not done.

## Options

- **A. One signed number, -1 to +1.** Below zero means the author holds that the claim is untrue. Extracted claims stay from 0 to just under 1; only later checks may go below zero. (ADR-17 D1.)
- **B. Strength from 0 to 1 plus a separate direction,** such as supports / disputes / neutral.
- **C. 0 to 1 on the triple only.** Disagreement is recorded in a separate, linked record and never changes the triple's own number.
- **D. Do nothing.** Keep the conflict and the warning banner in the spec.
- **E. Something else.** Say what.

## Questions

1. What range, and exactly what do the top, the bottom, zero and the middle mean?
2. What may a model-extracted claim use, and where is that enforced, given fact 5?
3. When a later check contradicts a claim, what is written, by whom, and where?
4. Must "not assessed", "not enough evidence" and "evidence conflicts" be told apart? If so, how?
5. Does the answer also apply to `KnowledgeEdge`?
6. Which test or check would show the spec, schema and code agree?

## What would prove the decision wrong

Added at last call, from the positions.

## External research prompt

Self-contained. It names no option as preferred and gives no internal names. Copy everything between the lines.

---

You are asked for an independent technical recommendation, backed by sources you have opened. You have no access to our code, so everything you need is here.

**System.** A peer-to-peer knowledge base stores small claims as subject, predicate, object. Each claim is written and signed by one author, who may be a person or an AI agent. Claims cannot be edited in place. Every peer runs the same deterministic validation code before accepting one. Many claims are extracted from documents by language models. Later, another process checks a claim against its source and finds that it is supported, contradicted, short of evidence, or that the evidence conflicts. Other agents may agree or disagree with any claim. The system is a prototype, and adding a field to a stored claim is a breaking change but possible.

**Problem.** Each claim carries one number called "confidence". Our written specification says it runs from 0 to 1 and is a certainty score. Our schema and validation code accept -1 to +1, where negative means away from truth, 0 is neutral and positive means toward truth. The stored claim does not say whether a model extracted it. Two of our programs already disagree: for "not enough evidence", one writes -0.3 and the other writes 0. Some predicates are themselves "supports" and "contradicts".

**Options.** They are in no order of preference.
- A. One signed number from -1 to +1. Negative means the author holds that the claim is untrue. Model-extracted claims are limited to 0 up to, but not including, 1; only later checks may go below zero.
- B. A strength from 0 to 1 plus a separate direction, such as supports, disputes or neutral.
- C. A number from 0 to 1 on the claim, with disagreement recorded only in separate linked records.
- D. Leave things as they are.
- E. Any better design you find.

**Research these questions.**
1. How do established knowledge bases, evidence standards and fact-checking datasets represent a disputed or negated claim and its confidence? Cover at least three independent traditions, for example biomedical evidence models, general knowledge graphs, fact verification, and formal uncertainty models such as subjective logic or Dempster-Shafer theory. For each, quote the exact field definitions and value ranges.
2. What has gone wrong in practice with signed scores, with separate negation flags, and with a single 0-to-1 score? Look for documented misuse, such as consumers ignoring a negation flag, or zero being read as false.
3. How well calibrated are confidence numbers that language models give for claims they extract? Is there evidence for a fixed cap, for coarse bands, or for not storing the number at all?
4. Should "not assessed", "not enough evidence" and "evidence conflicts" be separate states? What is lost if all three become 0?
5. When many authors assess the same claim, which representation combines well, and which combination rules are known to fail?
6. With signed, uneditable entries and deterministic peer validation, what should be in the claim itself and what should be in a later assessment?

**Rules.**
- Open the primary source for every claim you rely on: the standard, the paper or the official documentation. Give its title, link, version or date, and a short exact quotation.
- Mark each statement as verified in a source, inferred, or unknown. If you could not open a source, say so.
- Look for evidence against your own recommendation and report the strongest you find.
- Do not assume that any option is favoured by the person asking.

**Return, in this order.**
1. Your recommendation in at most five sentences, with your confidence from 0 to 100%.
2. Exact definitions: the range, and the meaning of the top, the bottom, zero and the middle.
3. The rule for model-extracted claims and where to enforce it.
4. What gets written when a later check contradicts a claim.
5. Your best alternative, and when it would be the better choice.
6. The strongest argument against your recommendation.
7. What evidence would change your mind.
8. One small test we could run to check the decision.
9. A source table: claim, source, link, date, exact quotation, verified or inferred.

Also state which model and product you are, which tools you used, and what you could not check.

---

## Discussion

### Round 1: sealed positions

Collected outside this repository and opened together on 2026-12-19. Each text below matches the fingerprint recorded when it was sealed.

| Participant | State |
|---|---|
| Claude Code (editor) | sealed before the others started, sha256 `aeffc72ee99d51ae` |
| Hermes (grok-4.7) | in, sealed, sha256 `19309b206ad27fa8` |
| OpenCode (deepseek-v4.1-flash) | in, sealed, sha256 `de4b4ce9d5ddbc8e` |
| Gemini deep research, run by the operator | in, sha256 `4a0bbe9345f4d4c8`, answered the first version of the prompt |

#### Claude Code: option A, narrowed (65%)

**Choice: A, narrowed, with the result of checking a claim kept out of the extracted claim.** Confidence: 65%.

1. **Range and meaning.** -1 to +1, always read against the statement exactly as written, including when the predicate is `contradicts`. The sign is the direction, the size is the strength. 0 means "no net support either way" and never stands for a status. This drops the second reading in `TERNARY_COMPATIBILITY.md` (fact 4).
2. **Extracted claims.** From 0 up to, but not including, 1, meaning how strongly the source asserts the claim. The network cannot enforce this, because the entry does not say who extracted it (fact 5). So enforce it in the staging schema and the publishing step now, and add a source type to the entry at the next breaking change.
3. **A later contradiction** is a new record by the checker: its own author, its own signed number, a link to the claim and the evidence. The extracted number stays as it was. `digest_worker.py` breaks this today: it puts the checker's -0.9 under the label `LlmExtraction`.
4. **Status.** "Not assessed", "not enough evidence" and "evidence conflicts" need a separate status on the assessment record. Both scripts already need one (`assessed`, `disposition`). -0.3 for "not enough evidence" is wrong under this reading, because missing evidence is not evidence against.
5. **`KnowledgeEdge`:** same rule.
6. **Check:** one test that reads the range from the spec, the schema and the validation code and fails if they differ, plus unit tests at -1, 0, 1, just outside, and not-a-number.

**Evidence.**
- The network already enforces -1 to +1 (`validate_knowledge_triple`), so this needs no breaking change.
- Fails safe: a reader who ignores the sign and filters for "above 0.5" drops disputed claims. A reader who ignores a separate direction field treats a strongly disputed claim as strongly supported. Biolink's own guidance says a qualifier such as `negated` must never be ignored, because it reverses the core statement: https://biolink.github.io/biolink-model/docs/curating-the-model/
- A signed number has precedent: the gk reasoner reports positive support minus negative support. It also reports conflict and ignorance separately, because 0 cannot tell them apart: http://logictools.org/commonsense.html

**Against my own choice.** GA4GH's VA-Spec separates direction (supports, disputes, neutral) from strength: https://va-spec.ga4gh.org/en/latest/core-information-model/entities/information-entities/statement.html. Quasimodo stores polarity as its own field (survey: https://dl.acm.org/doi/full/10.1145/3639563). Established practice leans towards B.

**Best alternative.** B, at the next breaking change, if direction is mandatory and every query returns it.

**What would change my mind.** A real consumer that must tell ignorance from conflict on the claim itself, or evidence that readers misuse signed scores more often than they ignore a direction field.

**Not checked.** Whether any live network holds triples. How well calibrated extraction confidence is.

#### Hermes: option E, 0 to 1 plus a separate record (68%)

Choice
E. Confidence 68%.

The triple's confidence should be only how strongly its author asserts that this triple holds, from 0 to 1. A later check is a new record with an explicit state. It does not rewrite the number. A signed number already means too many things, and option A as written here is not ADR-17 D1.

Answers
1. Closed [0, 1]. 1 means this author claims certainty. 0 means no weight: not false, not unknown, not disputed. 0.5 means this author is split about this assertion. There is no negative. A denial is a different record.

2. A model may emit [0, 1) only, enforced in the writer. The stored entry has no field saying a model extracted it (schema required list; struct at lib.rs 50-57), so the zome cannot enforce INV-006. Do not add a field only for that cap. A zome rule of confidence < 1 for every author would also block a human 1.0.

3. The checker writes a new record, linked to the original hash and signed by the checker. Its state is contradicted. Its own strength, in [0, 1), is how sure the check is. Leave the original confidence alone. A different author cannot rewrite it: source must equal the action author (lib.rs 207-210).

4. Yes. Not assessed means no record. Not enough evidence and evidence conflicts need different states: one says look further, the other says do not pick a side. belief_policy maps both to SUSPENDED and 0.0 (lines 93-102). The event payload still keeps the assessment state, so the distinction is computed and then discarded.

5. Yes. Same range and same meaning for KnowledgeEdge. Direction is already the relationship. Negative confidence on contradicts is the second meaning in TERNARY line 39, which fights the table on line 14.

6. One check that fails unless the spec interval, the schema minimum and maximum, and both zome range literals agree. They do not agree today, so it would fail, which is the point. Also reject a negative value in a test. E_TRIPLE_CONFIDENCE appears only in the validator (lib.rs 231), not in a test file in the search I ran.

Evidence
Opened: knowledge-triple.spec.md lines 5, 19-22, 51, 78, 84, 86. schema.json 7, 20, 30-34. lib.rs 50-57, 114-116, 202-234, 264-270. coordinator lib.rs 102 and 223. knowledge-edge.spec.md 23 and 29, schema 24-26. TERNARY 14-15 and 39. ADR-17 lines 43-54. belief_policy.py 83-102 and digest_worker.py 632-662, on the main checkout, absent from this worktree. pioneer_seed.jsonl lines 1 and 40-52. FEVER page https://fever.ai/dataset/fever.html: the label is SUPPORTS, REFUTES, or NOT ENOUGH INFO, not a score.

Not checked: calibration papers; Wikidata rank definitions (page opened, truncated before the definitions); Jøsang PDFs (search excerpts only, not page-opened); git status of the two scripts; every confidence in the seed; a repo-wide search for other uses of the sign.

Strongest argument against my choice
The zome, the schema, the spec banner, and ADR-17 D1 already call [-1, +1] the decided direction, to match analog votes. ADR-17 says the seed already fits both ranges, so A needs no data move. Changing the zome range changes network rules. If this number is a vote, the sign is the point, and my choice throws that consistency away.

Best alternative
Patched A. Negative means only that this author asserts the triple is away from truth. It does not mean disputed, unknown, or not enough evidence. Extractors stay in [0, 1). The three non-answers stay in a status enum. Better if no new entry type can land before the fine-tune, and if TERNARY line 39 is deleted. Worse as soon as a second author must record a check.

What would change my mind
A consumer that already sums this field with the vote rule and cannot sum a linked assessment the same way. Or a published set of negative triples with one stable meaning. I did not find that set. An opened calibration result could change only the model-cap rule. I did not open one.

Facts I think are wrong or missing
Fact 1's date is wrong: the spec says Last Updated 2026-07-04, and it already defers the domain to the zome. Option A misstates D1. D1 says counter-evidence from downstream layers, not "below zero means disputed". Fact 8's count is wrong: the file runs kte-seed-001 through kte-seed-052, 52 records, not 49. I did not verify a 0.5 floor. Line 52 is empty because the text is a negation. belief_policy does not store insufficient and conflicting as different statuses. "Uncommitted" was not checked. The RFC omits the real cost of my choice: separating the three non-answers needs a new entry type.

Hermes, grok-4.7, tools: read_file, search_files, web_extract, hermes_web_search.

#### OpenCode: option C, 0 to 1 plus linked records (72%)

**Choice** — **C**, with details from E: keep `confidence` at 0–1 as the author's strength of commitment to the claim as stated, and put later disagreement in separate linked records. Confidence: **72%**.

**Answers**
1. Range **0–1**. 1 = author asserts the claim as certain; 0 = asserted with no positive confidence, not false and not unknown; 0.5 = weak/moderate, with no special threshold. A `contradicts` triple at 0.8 means 0.8 confidence that the contradiction holds, never −0.8.
2. Model-extracted claims: use coarse bands **0.5–0.9**, never 1.0; skip hedged or negated claims. Enforce this in the extractor and staging gate now. The zome cannot enforce it today because the stored entry does not say where the claim came from (fact 5). Add a signed `origin` field in the planned migration if on-chain enforcement is required.
3. A later contradicting check writes a new signed **`ClaimAssessment`** entry by the checker, linked to the triple's ActionHash. It holds the triple hash, outcome, assessment confidence 0–1, evidence references, method/policy version, and time. Never edit the triple. Multiple assessors coexist; a derived view shows current status.
4. Yes. Use an outcome enum: `NOT_ASSESSED` (no record), `INSUFFICIENT_EVIDENCE`, `EVIDENCE_CONFLICTS`, `SUPPORTED`, `CONTRADICTED`, `SOURCE_RETRACTED`. Confidence 0 means zero strength, not any of those states. Collapsing them hides why a check failed and whether suspension or retraction is warranted.
5. Yes. `KnowledgeEdge` should use the same 0–1 strength. Its `relationship` already carries direction (`supports`, `contradicts`); a signed confidence duplicates that and repeats the ambiguity.
6. One shared JSON fixture file, run by both zome unit tests and JSON Schema validation, covering boundary values (−1, −0.5, 0, 0.5, 1, outside range, NaN/infinity) plus all spec examples. The zome lacks range tests today (fact 6), so this would fail now on accepting −0.5. Also test that an assessment never alters the triple.

**Evidence** — Opened: `docs/specs/knowledge-triple.spec.md` lines 51, 78, 84–86; `docs/specs/knowledge-triple.schema.json` lines 30–34; `ARF/dnas/rose_forest/zomes/integrity/src/lib.rs` lines 50–57, 202–261, 264–270, tests 566–595; `docs/specs/TERNARY_COMPATIBILITY.md` lines 14–15 and 39; `docs/specs/knowledge-edge.spec.md` lines 23, 29; `docs/specs/knowledge-edge.schema.json` lines 24–26. Uncommitted, main checkout: `scripts/digest_worker.py` lines 638–653, 661–669; `scripts/epistemic/belief_policy.py` lines 83–102, 126. Outside practice, opened: FEVER paper, https://arxiv.org/abs/1803.05355 — claims “classified as Supported, Refuted or NotEnoughInfo”; Wikidata Help:Ranking, https://www.wikidata.org/wiki/Help:Ranking — “Ranks are not a way of asserting your view for a disputed value” and disputes use the separate qualifier `statement disputed by (P1310)`; subjective logic, https://en.wikipedia.org/wiki/Subjective_logic — binomial opinion `(bₓ,dₓ,uₓ,aₓ)` with `bₓ+dₓ+uₓ=1`, where `uₓ` is uncertainty; Jøsang book page, https://link.springer.com/book/10.1007/978-3-319-42337-1. Wikipedia is secondary; the book page gave no tuple text. **Not checked:** fact 6's claims about query and vector-search behaviour.

**Strongest argument against my choice** — A naive reader still sees the old 0.7 after a contradiction unless every query joins assessments. Option A puts the dispute on the claim itself, where it cannot be missed. Adding an entry type and links also costs more than changing one number.

**Best alternative** — Option A, if one scalar is mandatory and every consumer reads its sign. Then negative must mean “this claim is false to this degree”, not “disputed”, and model-origin enforcement still needs a new field. Option B adds a direction field that duplicates predicate meaning and breaks stored entries.

**What would change my mind** — Evidence that the planned migration cannot add an assessment entry or link, or that actual consumers routinely ignore linked assessments and keep using stale confidence. Then A, with the clearer definition above.

**Facts I think are wrong or missing**
- Fact 8 says “The 49 training examples in `evals/knowledge_triple_extraction/pioneer_seed.jsonl` run from 0.5 to 0.9.” I count **52 lines, all `split: train`**, with confidence values 0.5–0.9.
- Fact 1 dates the spec 2025-12-15. It is version 1.1.0, “**Last Updated:** 2026-07-04” (line 5); 2025-12-15 is the initial v1.0.0 changelog date (line 309).
- Missing: `belief_policy.py` already writes −0.9 for `CONTRADICTED`; choosing C requires changing it, not just the schema or zome.
- Missing: the staged proposal in main-checkout `digest_worker.py` has `assessed` and `provenance`, but the six-field stored zome entry drops them, so these cannot be enforced by peers today.

Harness: OpenCode. Model: DeepSeek V4.1 Flash 1214 Free. Tools: read, webfetch, shell (`st`, `python`).

#### Gemini deep research: option E, 0 to 1, empty for extracted claims, plus assessment records (84%)

Its recommendation, word for word. The full report (about 5,700 words) is local only: `C:/~shit/.toilet/2026-12-19_rfc-process/rfc-002/round1-sealed/gemini_neon_deep_research_original_prompt.md`.

> Adopt **Option E**: separate immutable base **Claims**—which carry an unsigned `[0, 1]` support score (or `null` when unassessed), mandatory author/model provenance, and no negative polarity—from separate signed **Assessment** records that carry an explicit four-state `verdict` (`supported`, `contradicted`, `not_enough_evidence`, `conflicting_evidence`) and an unsigned evidentiary `strength` in `(0, 1]` `(inferred)`. This eliminates your specification-versus-code contradiction, resolves the `-0.3` versus `0` drift on insufficient evidence, prevents double-negation bugs with `supports`/`contradicts` predicates, and aligns with established standards across Nanopublications, GA4GH VA-Spec, AVeriTeC, and Subjective Logic `(verified)`. For model-extracted claims, deterministic peer validation should require `confidence = null` (unassessed) on the Claim itself while isolating any raw model confidence inside provenance metadata solely for verification triage, because language models cluster verbalized scores in 80%–100% with weak error discrimination `(verified/inferred)`. At read time, peers aggregate linked Assessments into a Subjective Logic belief-disbelief-uncertainty state ($b + d + u = 1$) and expose a safe default query view that excludes contradicted, conflicting, and unverified claims unless raw records are explicitly requested `(verified/inferred)`. **Recommendation confidence: 84%**, reflecting strong cross-tradition convergence against signed single-number certainty scores tempered by the trade-off of authoring standalone negative findings and the absence of empirical metrics from your own extraction corpus `(inferred)`.

#### Source check by the editor (2026-12-19)

| Claim in the Gemini report | Found |
|---|---|
| Models' stated confidence clusters at 80% to 100%; GPT-4 told right from wrong answers with an AUROC of 62.7% | Confirmed in arXiv:2306.13063. The tasks were question answering and arithmetic, not extracting claims from a source. The same paper raised AUROC from 54.8% to 92.7% on one task by comparing several answers |
| GA4GH's `neutral` covers both conflicting and insufficient evidence | Confirmed in VA-Spec 1.1.0 |
| Gene Ontology users overlook the `NOT` qualifier | Confirmed in arXiv:1602.01875 |
| AVeriTeC separates "not enough evidence" from "conflicting evidence" | Confirmed in arXiv:2305.13117. Left out of the report: the paper's baseline scored 0.15 F1 on the conflict class even when given the right evidence |
| CIViC cleanly separates direction from quality | Partly. For drug response, CIViC defines "Does not support" as including "inconclusive" results |
| MYCIN shows signed scores fail | Overstated. Heckerman's abstract (arXiv:1304.3419) faults the match between the definition and the combining functions, and offers a repaired definition. The "rarely true" quotation was not found in the text returned |
| Uncertainty signals are best used to trigger checks (arXiv:2608.14659) | Confirmed in the abstract, for generated code |
| Hallucinated answers keep high confidence (arXiv:2610.27702) | Confirmed in the abstract. The exact figures were not checked |
| Newer reasoning models: r = 0.94 (arXiv:2605.23909) | Not checked beyond the abstract, which does not give it |

#### Where things stand after round 1

- **All four agree:** a later check is a new signed record by the checker, the extracted claim's number stays as it was, and "not enough evidence" and "evidence conflicts" must be told apart.
- **Still open:** the range on the claim itself (three for 0 to 1, one for -1 to +1); what an extracted claim stores (a number below 1, a 0.5 to 0.9 band, or nothing); how to record a denial when no claim exists to deny; and what to change now versus at the next migration.

**Corrections made after the agents answered** (2026-12-19). Hermes and OpenCode found errors in the facts, and the editor confirmed each one in the files: the spec's date (fact 1) and the example count (fact 8). Hermes also found that option A misdescribed ADR-17: it said "disputed" where the ADR means counter-evidence. All three agents answered the earlier wording. The research prompt carried the same option A wording and is corrected too.

### Round 2: replies

Written without sight of each other, 2026-12-19.

#### Claude Code: changed, from signed to 0 to 1 plus separate records (78%)

**Changed.** From a signed number (option A, narrowed) to 0 to 1 on the claim, with later checks in separate signed records. Confidence: 78%.

**What changed my mind.** My main argument was that a signed number fails safe: someone who ignores the sign still drops disputed claims. That does not hold for my own design. I also said a checker must write a separate record and leave the claim alone, so the claim keeps its 0.7 and the careless reader is misled anyway. Once checks live elsewhere, the sign is only needed for an author who denies something directly. Hermes's point about `contradicts` carrying the direction already applies there too.

**Where I still disagree.**
1. **Gemini's empty number for extracted claims.** Its evidence measures whether a model knows its own answer to a question is right (Xiong et al.: question answering and arithmetic) or whether its code works (arXiv:2608.14659). Ours is how clearly a source states something. That is a different question, so the finding may not carry over. It is enough to say the number must not count as truth. It is not enough to delete it before we measure ours. The field is also required today, so leaving it empty changes the network's rules.
2. **OpenCode's 0.5 to 0.9 band.** Nobody brought evidence for those limits. They describe our training examples, not a rule.
3. **Gemini's MYCIN argument.** It shows that one way of combining signed numbers goes wrong, not that a signed range is wrong. Heckerman's abstract says the original definition was inconsistent with the combining functions, and then offers a repaired definition.

**The gap nobody closed: a denial with no claim to deny.** "Compound A does not affect pathway B" has no home under 0 to 1. Gemini admits its design would first store the false claim. My proposal: an assessment may point at a claim, or state the subject, predicate and object itself. GA4GH works this way: a statement assesses a proposition, and the proposition alone asserts nothing.

**States.** Keep "not enough evidence" and "evidence conflicts" apart, but do not trust a machine to tell them apart yet. In the AVeriTeC paper, the baseline scored 0.15 F1 on the conflict class even when given the right evidence.

**When.** Now: fix the spec, the schemas, the two scripts and one test. Changing the validation code's range changes the network's rules, so do it with the planned Holochain migration, along with the assessment record.

**I could not live with** a checker's result overwriting an extracted claim's number.

#### Hermes: not changed, 0 to 1 plus a separate record (68%)

**Changed or not changed**

Not changed. Choice stays E. Confidence 68%. The triple's confidence is only how strongly its author asserts that this triple holds, from 0 to 1. A later check is a new record. It does not rewrite the number.

I did not switch because others agree. ADR-17 is Proposed (line 6). D1 (lines 47-54) reserves negatives for downstream layers that establish contradiction, not for "this author holds it false," and not for Claude's separate check record (RFC line 126).

One sub-rule changed, from the abstract I opened: Xiong et al., arXiv:2306.13063v2. Verbalized confidence is overconfident on commonsense and arithmetic, not on extraction. A cap under 1 does not fix that. The stored number is the writer's source-assertion strength, in [0, 1), not the model's raw score. Paper body not opened. Editor figures at RFC line 221: not checked.

**Strongest argument against my position**

Gemini, report lines 121 and 131: a first denial must mint a positive triple at 0.0, then contradict it, so a reader who skips the link treats the false claim as held.

Do not mint that triple. Write a denial entry: the statement, verdict does-not-hold, strength in [0, 1). Asserted-fact queries must not return it. Claude's sign leaves the false statement in the triple store. TERNARY line 39 reads -0.8 on contradicts as the contradiction holding, opposite line 14.

**Where another participant is wrong**

The editor, RFC line 40, still labels option A as ADR-17 D1. I opened ADR-17 lines 50-54: negatives belong to downstream layers. Line 40 says the author holds the claim untrue, and that only later checks go below zero. Claude at RFC line 126 says the later check is a new record and the extracted number stays. Three rules, one label.

**The four open points**

1. Closed [0, 1]. 1 means this author asserts certainty. 0 means no weight, not false, not unknown, not disputed. 0.5 means this author is split. No negative on the triple.
2. An extracted claim stores writer-assigned source-assertion strength in [0, 1), never the model's raw score, never 1. No opened evidence for one fixed band. Null waits: the schema requires a number (knowledge-triple.schema.json line 7).
3. If nobody has made the claim, write a denial entry, not a KnowledgeTriple and not a link to a dummy triple. If a claim exists, link an assessment to its hash and leave the number alone. Another author cannot rewrite it (lib.rs 207-210).
4. Now: writers emit no negatives; insufficient evidence is a status, not -0.3; checks are staged records; the writer enforces the cap (fact 5: no extractor field). Migration: add the entry types, then narrow the zome from [-1, 1] (lib.rs 229) to [0, 1]. Until then the zome still accepts negatives.

**What I could not live with**

A negative meaning not enough evidence. A denial returned by asserted-fact queries as a held triple. Rejecting supports and contradicts as claim predicates (Gemini report line 68; schema enum line 20). Those are relations, not assessments.

Hermes, grok-4.7, tools: read_file, web_extract.

#### OpenCode: partly changed, dropped the 0.5 to 0.9 band (76%)

**Changed or not changed**
I changed one part of my answer, not the main choice. I now choose **E** (keeping C's core): `confidence` is 0–1, the author's strength of commitment to the claim as written; later checks are new signed assessment records and never edit the claim. Confidence: **76%**. I dropped my “0.5–0.9” model band. What moved me was not Gemini's calibration headlines—the editor shows those studies concern QA, arithmetic, or code, not claim extraction (RFC lines 221–229)—but the remaining gap: no evidence makes an arbitrary band meaningful, and the stored entry cannot record that a model produced it (`ARF/dnas/rose_forest/zomes/integrity/src/lib.rs:50-57`). False precision is worse than none.

**Strongest argument against my position**
Claude's: a linked assessment can be ignored, leaving the old 0.7 looking current, while a signed number sits on the claim itself. He is right about that risk. My answer is a technical condition: the default query must return the joined assessment state, not raw `confidence`; raw claims are opt-in. No such read path exists today, so E is not safe to call finished without it.

**Where another participant is wrong**
Gemini asks for deterministic peer validation requiring `confidence = null`. That cannot happen on today's entry: `confidence` is `f32` (`ARF/dnas/rose_forest/zomes/integrity/src/lib.rs:54`) and a required number in `[-1,1]` (`docs/specs/knowledge-triple.schema.json:7,30-34`). Null needs the migration. Hermes also overstates that `belief_policy.py` discards the assessment state: the event payload keeps it (`C:/~shit/FLOSS/scripts/epistemic/belief_policy.py:126`); only the current `BeliefState` collapses it.

**The four open points**
1. **Range:** closed **[0,1]** on the claim. 1 = author asserts certainty; 0 = asserted with no positive strength, not false or unknown; 0.5 = ordinary middle, no threshold.
2. **Extracted claims:** store **nothing** as truth-confidence; keep any raw model score in off-chain staging for triage. Before migration, leave them staged rather than storing a placeholder readers will mistake for confidence.
3. **Denial with no existing claim:** sign a `ClaimAssessment`/`Denial` keyed by a content hash of the denied proposition, outcome `CONTRADICTED`; it references the proposition without asserting it. Before that entry type exists, state the negation directly as a signed `contradicts` claim, never the denied claim as true.
4. **Now versus migration:** now change writer policy, stop negative and band scores, keep states in staging, and add shared tests. Make zome/schema `[0,1]`, allow null/unassessed, and add provenance plus assessment entries and links at migration.

**What I could not live with**
Shipping E while default reads ignore linked assessments, or treating placeholder 0 as “unassessed”. Both produce the same stale or false answer as the current split.

Harness: OpenCode. Model: DeepSeek V4.1 Flash 1214 Free. Tools: read, smart-tree find.

#### Editor's notes

- OpenCode says Hermes overlooked that `belief_policy.py` keeps the state in its event. Hermes had said so in round 1.
- Hermes is right that "option A" was used for three slightly different rules. The draft decision below does not rely on the label.
- Gemini's position came from a research run and has no reply.

## Last call

### What is agreed

Claude Code, Hermes and OpenCode accept points 1 to 5. The two others asked for fixes, which are included below. They have not seen the fixed wording. Gemini's report supports points 1 to 3. It would drop `supports` and `contradicts` as claim predicates, which Hermes rejects, and it puts checked-and-supported claims only in the default view.

### Draft decision

1. **The number on a claim runs from 0 to 1.** It says how strongly the author asserts the claim as written. 1 is full certainty. 0 is no weight: not false, not unknown, not disputed. 0.5 has no special meaning. `KnowledgeEdge` follows the same rule.
2. **A check is a separate record,** signed by whoever checked. Its verdict is supported, contradicted, not enough evidence, evidence conflicts, or source retracted. Only "supported" and "contradicted" carry a strength, above 0 and up to 1. It links the evidence and names the method used. No record means "no check seen": a check may exist that has not reached this peer yet. The claim's own number never changes.
3. **A denial uses the same record.** It points at a claim, or, when nobody has made the claim, states the subject, predicate and object itself with the verdict "contradicted". It never creates the claim it denies. Denials of the same statement must be findable together; the spec settles how.
4. **Never use the number as a status.** No negative values, and no 0 as a stand-in for "no check seen".
5. **Normal queries return every claim together with its checks,** or marked "no check seen" when it has none. They never return a denial as a fact. They list every check and do not compute one overall verdict. A reader can ask to leave out claims that have a "contradicted" check. The check record does not ship until this query works. Reading raw claims without checks is a deliberate choice. `supports` and `contradicts` stay as predicates.

### When

- **Now, no network change:**
  - Correct the two specs (`knowledge-triple.spec.md`, `knowledge-edge.spec.md`), their two schemas, `TERNARY_COMPATIBILITY.md` (both confidence rows and the last paragraph), the integrity zome's `README.md`, and the uncommitted `digest-worker.spec.md`. From then on the schemas say what we may write. The network still accepts -1 to +1 until the migration, and both schemas say so.
  - Stop the scripts writing negative numbers or using 0 as a status. Checks stay staged, and a raw claim is shown as "no check seen".
  - Add one test that compares the specs, schemas and validation code. It lists the wider network range as a known gap.
- **At the Holochain migration:** add the check record and its links, build the query in point 5, and narrow the active validation code to 0 to 1. Retire the Tryorama tests that expect -0.8 to work. Count any stored negative entries first: they cannot be reinterpreted safely, so each one needs a decision. None are known, and nobody has looked.
- The changes to `digest_worker.py`, `belief_policy.py` and `digest-worker.spec.md` belong to the session that owns those files.

### Still open, for the operator

*(Settled the same day: (a), with a test for each extractor. See "Decision".)*

**What does a model-extracted claim store?**

- **(a) A number from 0 up to, but not including, 1,** meaning how clearly the source states the claim. It is set by the extraction step and is not the model's raw confidence. Hermes and Claude Code. Works with today's network.
- **(b) No number.** Claims stay staged until the network can store an empty value. OpenCode and Gemini. Perplexity prefers this too, but would accept a capped number.

Nobody has measured this on our own claims. A test can settle it: extract a sample, have two people mark whether the source really says each claim, and see whether they agree and whether the number tracks their answer. It tests whether the source says it, not whether it is true: a false claim that the source states clearly should score high. If the number does not track, (b) wins. Until the test is done, claims stay staged, which fits both.

### Left for the specification

Where "contradicted" ends and "not enough evidence" begins (the fact-checking datasets FEVER and FEVEROUS draw that line differently); how to match denials of the same statement; how an author withdraws their own claim; whether a check can target another check; which claims a source retraction reaches. What happens to an inferred claim when its parent is contradicted belongs to ADR-17 D3, because the network does not store parents today.

### What would prove the decision wrong

- A real reader needs one signed number and cannot use a claim plus its checks.
- In a test, readers still use a contradicted claim because they skip its checks.
- First-time denials turn out to be common, so that most records are checks with no claim behind them.

### Effect on other decisions

- ADR-17 D1 would change: its range of -1 to +1 is replaced. Its limit for extracted claims survives under (a).
- **ADR-13 D5 conflicts with point 1.** It stores the Yumeichan watch's mood and body signals in a triple's `confidence`, from -1 to +1, and the integrity zome's README gives that as a reason for the signed range. A feeling is not a certainty, so it would need its own field. No code writes it yet.
- ADR-23 D4 cites ADR-17's confidence rules. Its owner needs to know the outcome.
- The ADR index describes ADR-17 with the old range.

### Corrections from participants

#### Hermes

1. Round 2 matches what I submitted. Not this: "Claude Code, Hermes and OpenCode agree on points 1 to 5." I said 0.5 means this author is split. I did not limit strength to supported and contradicted. The rest is right.

2. Points 1-4: accept. No status at 0.5, and no failure if only polar verdicts carry strength.
Point 5: object unless the query is an outer join. Otherwise "together with its checks" hides every current claim, which has no checks. Fix: return it marked not checked. Do not return a denial as a fact. supports and contradicts stay.
When: object. "Both specs" skips TERNARY_COMPATIBILITY.md. Line 14 still says -1 is actively false and 0 is unknown; line 15 copies it to the edge; line 39 gives -0.8 on contradicts the other meaning. A test that skips the file passes while fact 4 lives. Fix: replace those rows and delete line 39 now. The zome gap ends in the migration.

3. All three met if that edit lands. No negative for not enough evidence. No denial returned as a held triple while denials stay staged. supports and contradicts stay.

4. (a). That test would not change my answer. It marks claims right or wrong. (a) measures how clearly the source states the claim, not truth. A clear false claim should score high, so that result does not select (b). I move only if raters cannot agree on that clarity.

Hermes, grok-4.7

#### OpenCode

**1.** Yes, correctly described. One addition: my pre-migration fallback (a signed `contradicts` claim) is temporary, not the intended denial form.

**2.**
1. Accept.
2. Accept. Fix: state that `source retracted` carries no strength, and that assessment entries link evidence and policy version.
3. Accept. Fix: key a no-claim denial by a canonical content hash of subject/predicate/object, so independent denials of the same proposition converge instead of fragmenting.
4. Accept. Today's zome still accepts negatives; the gap is acknowledged, but old or other writers can still write them until migration.
5. Accept as the end state. Fix: make it a shipping gate, not only a migration task — no default read path until the joined query exists; raw reads require an explicit flag.

**When.** Accept. Fix: the comparison test should fail today on the range mismatch and stay red until the zome is narrowed, not merely list the gap.

**3.**
- Default reads ignoring linked assessments: not yet met; deferred to migration. Needs the gate above.
- Placeholder 0 as unassessed: met by points 2 and 4; (b)'s "stay staged" is not a placeholder.

**4.** **(b).** Yes: if the number separates correct from incorrect claims on our own extractions, I would accept (a); the test must measure the writer's source-clarity strength, not the model's raw confidence.

Harness: OpenCode. Model: DeepSeek V4.1 Flash 1214 Free.

#### Extra passes (2026-12-19)

The operator asked for three more passes with strong free models in OpenCode. They are one harness, so they add ideas, not independent votes. Full texts are local only: `C:/~shit/.toilet/2026-12-19_rfc-process/rfc-002/passes/`.

| Pass | Useful findings, checked by the editor |
|---|---|
| Iceman: break the decision | Strength 0 had no meaning. A denial with no claim had no set verdict. The edge files were not named. Schema and network would disagree without saying so. Old negative entries were ignored. All fixed above. Its own blind answer was the signed range; it dropped that after reading the discussion |
| SubQ Savant 1.4: search 183 files | Found the zome README, `digest-worker.spec.md`, the ADR index and two Tryorama tests. Also found that the unused `ontology_integrity` zome already accepts only 0 to 1. It reported no use of the signed range beyond tests and missed ADR-13, which the editor found |
| Muse Ember 1.1: try to build it | Showed that the text did not say whether queries compute an overall verdict. Now they do not. The rest is under "Left for the specification" |

Iceman and Muse Ember both chose (a) on the open question.

#### Second outside report: Perplexity (2026-12-20)

Run by the operator on the first version of the prompt, and received after the last call. Full text is local only: `C:/~shit/.toilet/2026-12-19_rfc-process/rfc-002/late/`. It saw no other position, and it recommends nearly the same design as the draft (85%): 0 to 1 on the claim, checks as separate signed records, and the same four verdicts for supported, contradicted, not enough evidence and conflicting evidence.

- **New and used:** a claim can reach a peer before the check that contradicts it, so "not checked" was too strong a label. It is now "no check seen".
- **New, for the specification:** if model agents signed with their own kind of key, the network could tell extracted claims apart without a new field. Today all writers on this machine share one provenance key (ADR-20).
- **Source check:** the quotations opened (FEVEROUS, CIViC, Biolink, Wikidata, Jøsang, and Dezert and Smarandache on Dempster's rule) are accurate. No source supports its suggested cap of 0.8. It compares the risk of skipped checks to readers ignoring Wikidata's deprecated rank, but Wikidata leaves deprecated statements out of normal queries. That led to the filter in point 5.
- **Also suggested:** a 20-claim test with five claims of each kind, run through both scripts and one reader. It would test point 5 cheaply.

#### What the editor did with the last-call answers

| Point raised | Result |
|---|---|
| Hermes: claims without checks would vanish from normal queries | Fixed in point 5 |
| Hermes: `TERNARY_COMPATIBILITY.md` was left out | Fixed under "Now" |
| Hermes: the test measured truth, not clarity | Test rewritten |
| OpenCode: the joined query must come first | Fixed in point 5 |
| OpenCode: link evidence and method; group denials of one statement | Added to points 2 and 3 |
| OpenCode: the comparison test should stay red until the network rule is narrowed | **Not adopted.** That test folder is meant to block merges, so a red test would block all other work. The gap is listed by name instead, and the test fails if the gap changes or is closed without updating the list. OpenCode has not answered this |

## Decision

**Accepted, 2026-12-20, by the operator** ("Accept with test"): the five points under "Draft decision", in the wording of that day, and the plan under "When".

**Extracted claims, decided by the operator later the same day:** (a), a number from 0 up to but not including 1, for an extractor that has passed the test below, conditions and negation included. Claims from any other extractor stay staged. phi4-mini has not passed: it scored conditions like plain facts. DeepSeek V4.1 Flash passed on invented sentences only.

The test came first. Its rules were written before any claim was extracted: `C:/~shit/.toilet/2026-12-19_rfc-process/rfc-002/claim-test/PLAN.md` (local only).

**Changed by RFC-003, 2026-12-20:** the option in point 5 to leave out contradicted claims counts only checks by authors in the view being read, so one stranger cannot hide a claim.

**Dissent on record:** OpenCode wanted the comparison test to stay red until the network rule is narrowed. OpenCode and Gemini prefer (b).

### Extracted-claims test (2026-12-20)

**The rated test gave no result.** The operator rated 40 claims and marked 39 as clearly said and 1 as partly. The rule needed at least 5 on each side. The test also asked about the wrong thing: raters judged full sentences, which can carry their own hedge ("could serve as"), while we store a subject, a fixed predicate and an object, where a hedge has no place to go except the number.

**A follow-up tested that directly,** with rules written first: 24 invented facts, each written flat, with one hedge, with two hedges, as a condition, and negated. No rater is needed, because the wording is known.

| Counting only facts our validation would accept | DeepSeek V4.1 Flash | phi4-mini |
|---|---|---|
| Accepted, of 96 not negated | 96 | 65 |
| Tells flat from hedged or conditional, by number (AUROC, needs 0.75) | 1.00 | 0.91 |
| The same, by one of four words | 1.00 | 0.79 |
| Mean number: flat / one hedge / two hedges / condition | 0.95 / 0.61 / 0.22 / 0.31 | 0.93 / 0.72 / 0.35 / 0.91 |
| Negated facts accepted | 0 of 24 | 0 of 24 |

Scored on every extracted fact, as the rules were first written, phi4-mini gets 0.93 by number and 0.80 by word; DeepSeek is unchanged.

**Reading.** The number can do its job, so this supports (a). It does not make an extractor safe. phi4-mini gave conditions almost the same number as plain facts, so "if approved, X will depend on Y" would be stored as "X depends on Y" at 0.91. It also wrote predicates such as "does not dependOn" for 20 of the 24 negated facts, and gave a number of 1.0 thirteen times. Only the fixed predicate list and the limit below 1 keep those out, so both checks must run before anything leaves staging.

**Limits.** The sentences are invented and easier than real text. The prompt's example values (0.35 and 0.90) may have steered phi4-mini, which used them often. Two extractors, one run each.

**Editor's recommendation, accepted 2026-12-20:** (a), on the condition that each extractor is tested this way, conditions and negation included, before its claims leave staging.

### Build record

| Part | State, 2026-12-30 |
|---|---|
| Both specs, both schemas, `TERNARY_COMPATIBILITY.md`, integrity zome README | Corrected, on main |
| Agreement test, `scripts/tests/test_confidence_range_agreement.py` | Written first, failed for the expected reasons, then passed (23 cases) |
| `digest_worker.py`, `belief_policy.py`, `digest-worker.spec.md` | Handed to their owner. On 2026-12-30 the two scripts still wrote negative numbers in uncommitted copies; on main `digest_worker.py` does not have them |
| Check record, joined query, narrower network rule | Wait for the Holochain migration |
| Reader test, suggested by Perplexity: 20 claims, five of each kind, through both scripts and one reader | To do with the joined query, before the check record ships. Made part of the plan on 2026-12-30 |
| ADR-17 D1, ADR-13 D5, ADR index | Changed with the operator's approval, 2026-12-20. ADR-17's title still says "signed-gradient" |
| ADR for this decision | Written last, after the check record works in real use |
