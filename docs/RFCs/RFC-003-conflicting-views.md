# RFC-003: Holding conflicting claims without collapsing them

**Status:** Accepted by the operator, 2026-12-20. Being built
**Opened:** 2026-12-20 by Claude Code (editor; the editor does not decide), at the operator's direction
**Decides:** the operator
**Related:** RFC-002 (accepted), ADR-1 Layer 3, CFIS v0.3, ADR-17 D4, ADR-23 (accepted 2026-12-25)

## Where this stands (2026-12-30)

- **Conflicting claims stay side by side.** Nothing merges them, and there is no network-wide score of truth or trust.
- **Every result names the view it was read from.** The default is "all reached here": everything that has reached this reader. It never means "true". A personal view is a list of authors the reader chose.
- **Built, on main:** `query_triples` filters by author, names the view, and uses subject and predicate together. Its two-agent tests passed on main on 2026-12-28. `compare_views` shows what two views share and where they differ, as a `PeerDiff` that keeps both sides and never resolves itself.
- **Limit:** a comparison received from someone else is not proof of what the two views hold. The part for one conflict is checked, but a changed list of shared objects or a changed author list was accepted. Pull request 106 is the fix. Without it, compute the comparison from the claims yourself.
- **Waiting for the Holochain migration:** checks in results, the filter for contradicted claims, and storing the shared-act record.
- **Not settled:** two fields of the shared-act record, "Not agreed on" and "Abstained", had no clear test result and stay optional. "Abstained" needs new wording and a new test.
- **Look again before strangers join the network.**

Everything after "Learned since the decision" is the record of how this was decided. Paths that start with `C:/~shit/` are on the operator's computer and not in this repository.

<!-- summary checked against: f58eada0fa45 -->

## Learned since the decision

Nobody has adopted these, and none asks for a change now.

| Found | What it says | For this RFC |
|---|---|---|
| 2026-12-25 | Four theory papers contradict neither RFC-002 nor this one ([note](../research/2026-12-25-belief-and-confidence-prior-art.md#what-it-means-for-rfc-002-and-rfc-003)) | Nothing to change |
| 2026-12-25 | Weighting peers by their track record backfires when a trusted one turns wrong ([note](../research/2026-08-26-ensemble-aggregation-prior-art.md#delta-2026-12-25-groups-whose-members-hold-different-facts-five-papers)) | An author list says whose claims to read. It is not a weight |
| 2026-12-26 | Proving that somebody is a person does not show who controls the account later. Counting everything under one operator as one voter worked ([note](../research/2026-12-15-decentralized-governance-prior-art.md#delta-2026-12-25-withdrawing-consent-admitting-people-recording-work-leapspace-check)) | When the network opens: if anything is counted, count by operator |
| 2026-12-28 | No tested rule exists for authors with few claims. Trust in one topic should not count for another ([note](../research/2026-12-15-trust-memetics-prior-art.md#delta-2026-12-28-when-a-trusted-author-goes-wrong)) | When the network opens: a bad claim marks the claim, not its author |
| 2026-12-28 | Nobody has measured whether recording dissent helps or hurts later cooperation ([note](../research/2026-12-15-coordination-substrate-prior-art.md#delta-2026-12-28-noticing-duplicate-work-and-acting-without-agreement)) | Do not claim that it helps |
| 2026-12-30 | People often miss that several reports share one source, and do better when the display makes independence plain ([note](../research/2026-12-15-trust-memetics-prior-art.md#delta-2026-12-30-when-agreement-looks-stronger-than-it-is)) | For the display: show how many separate origins a claim has. Origins can be faked while keys are free to make |
| 2026-12-30 | No study tests "all reached here" or "taking part is not endorsing" (same note) | Do not rely on the second label alone |
| 2026-12-30 | When two terms are mapped to one shared term, the difference between them is gone, also when experts do it ([note](../research/2026-12-15-coordination-substrate-prior-art.md#delta-2026-12-30-sharing-knowledge-without-sharing-words)) | Keep each claim in its own words and translate when it is read |

## The need, in the operator's terms

Several claims that conflict must be able to stand side by side, each tied to the view it comes from. The system does not merge them into one agreed truth. The operator holds that shared reality itself works this way, as in relativity, and that this is how we should work. The operator also wants RFCs to look for solutions nobody here has thought of, not only for reviews of the ones on the table.

## Question

How do we store, share and read claims so that conflicting views stay intact, and what does a reader see by default?

**In scope:** knowledge claims, checks of claims, and whose view is being read.
**Out of scope:** decisions that need one outcome, such as a vote, a merge or who holds a file. People with different views can still take one shared action.

## Facts

Checked 2026-12-20 at FLOSS `0fe4f22` and AD4M `0b83308` (our pinned build). OpenCode then checked every fact against the files and found them correct, with one wording fix.

1. **We already wrote this principle down.** ADR-1 (2026-01-05), Layer 3: "Hold multiple interpretations simultaneously", and don't force collapse "until observation/decision required". Its checklist item for this is not ticked.
2. **We already designed a version of it.** `docs/architecture/CFIS_v0.3.md` keeps claims that two frames cannot reconcile "as data", in named graphs with four values: true, false, both, neither. It also looks for what stays true across frames. It calls itself "Pre-Pilot Ready". No code stores knowledge claims this way; code mentions CFIS only for consent modes and in the disabled reasoning ensemble.
3. **RFC-002 fits, up to a point.** Its check record and joined query are agreed but not built. A claim's number belongs to its author, checks are separate signed records, and queries list every check without one overall verdict. But a claim carries no view or context, and a reader cannot say whose checks count. Its filter hides a claim if *anyone* contradicted it, so one stranger could hide a claim from every reader who uses that filter.
4. **Outdated is not the same as false.** The triple schema has optional `valid_context` and `expiry_or_retest_date` fields (ADR-17 D4, Proposed). The stored entry has neither.
5. **AD4M is built around this idea.** Its documentation calls a Perspective a "subjective graph of links", local by default. Every link carries its author and signature. A Neighbourhood is a shared Perspective.
6. **In a shared AD4M space, one write path does collapse views.** Setting a single-value property removes every author's earlier value before adding the new one (`perspective_instance.rs`, `SetSingleTarget`: the lookup has no author filter). Separate instances and collections avoid this. ADR-23 also records that any peer can remove almost any shared link, and that the default shared space does not check data against its own schema.
7. **The stored claim supports it already in one way:** each entry is one author's signed statement, and nothing stops two authors from storing opposite claims.

## What is already known

Gathered from the operator's two outside sessions, our own notes and a source check. This is a starting list, not the options.

| Approach | How views stay apart | Checked |
|---|---|---|
| AD4M Perspectives and Neighbourhoods | Each agent has its own graph; sharing is chosen | Docs and source read |
| Nanopublications | Small signed statements that are never edited; retraction is a new statement. Trust starts from a chosen seed, so different seeds can give different trusted sets | Ecosystem paper, in excerpts. Running: 79,672 statements in a May 2026 snapshot |
| Named graphs (RDF) | Each claim sits in a named context | Not opened. CFIS builds on it |
| Polyvocal knowledge graphs | One store per viewpoint, no merging | Paper read in excerpts. It is a **thesis proposal** "without full empirical implementation", not a working system |
| Assumption-based truth maintenance (ATMS) | Each claim lists the assumptions it needs, so contradictory worlds coexist | Not opened |
| Four-valued logic (Belnap) | Keeps "both" and "neither" as values | Not opened. CFIS uses a similar idea |
| Argument graphs (QBAF) | Support and attack are links; a standing can be computed per reader | Two papers read in excerpts |
| Counting sources, not repeats | Five copies of one source count once | arXiv:2610.36151, read in excerpts. It assumes the true sources are already known |

## Tensions to keep in view

- **Coexisting is not the same as being equally well supported.** Keeping every view must not hide that one has evidence and another has none.
- **Relativity has invariants.** Observers disagree on some things and must agree on others. CFIS makes the same point: look for what survives every view. A store of views with nothing that finds common ground loses half the idea.
- **Filter bubbles.** If each reader chooses whose checks count, a reader can also choose never to see disagreement.
- **Flooding.** One actor with many keys can imitate many views.
- **Shared action.** At some point people must act together without agreeing.
- **Cost.** Every query now has to name a view, or use a sensible default.

## Exploration round

Before any option is written, agents and outside tools look for approaches that are not in the list above. Each answers without seeing the others.

### Exploration prompt

Self-contained. The list of what we already know comes last on purpose: search first, then compare.

---

You are asked to find solutions we have not thought of. This is not a review, and there is no proposal to approve. Surprise us, and back it with sources you have opened.

**The need.** People and AI agents each publish small signed claims to a peer-to-peer network: subject, relation, object. Claims cannot be edited. Others can publish checks that support or contradict a claim. We want conflicting claims to stand side by side, each tied to the view it comes from. Nothing should merge them into one agreed truth. A reader should be able to see the world from one view, compare views, and find what several views share. People must still be able to take one shared action when they have to, without agreeing first.

**Part 1. Search before you read Part 2.**
1. Who has solved this, or something with the same shape? Look well outside knowledge graphs. Try law (dissents, conflict of laws), history and archives, diplomacy, map-making and disputed borders, medicine, intelligence analysis, religion and translation, software version control, distributed databases, multiplayer games, physics, linguistics, anthropology, and indigenous knowledge systems. Keep the ones that really transfer.
2. What is the problem really? Offer two or three different ways to frame it. Say which framing would make our approach unnecessary.
3. Which approaches avoid storing "truth" or "confidence" at all?
4. How do working systems let people with different views act together without first agreeing?
5. How do working systems find what is shared across views, without forcing agreement?
6. Where has keeping all views gone badly? Look for filter bubbles, false balance, flooding by fake identities, and people giving up because nothing is ever settled.
7. What would you build if you could use none of the usual tools?

**Part 2. Now compare with what we already know.** AD4M Perspectives and Neighbourhoods; nanopublications; RDF named graphs; polyvocal knowledge graphs; assumption-based truth maintenance; four-valued logic; quantitative argument graphs; subjective logic; trust computed from each reader's own network; counting independent sources and not copies.
- Which of your findings are really new compared with this list?
- Which item on our list is weaker than it looks, and why?
- Which two ideas, from either part, would combine into something better than each alone?

**Rules.** Open the primary source for anything you rely on, and give its title, link, date and a short exact quotation. Mark each statement as verified, inferred or a guess. Guesses are welcome if labelled. Say whether each system is running today, was only proposed, or was abandoned, and why. Do not pad: five strong ideas beat twenty weak ones.

**Return.**
1. The three most useful things we are probably not thinking of, in plain words.
2. For each idea: what it is, where it runs, how it keeps views apart, how people still act together, what it costs, how it fails, and the smallest experiment that would test it for us.
3. Your answers to Part 1, questions 2 and 6.
4. Your answers to Part 2.
5. What you looked for and did not find.
6. Which model and tools you used.

---

### Results

| Explorer | State |
|---|---|
| Hermes (grok-4.7) | in, 2026-12-20 |
| OpenCode, two models (Muse Ember 1.1 and Iceman) | in, 2026-12-20. One harness, so they count as one source |
| Perplexity (model not disclosed), run by the operator | in, 2026-12-20. A later turn of a session, so it may not have started blind |
| Antigravity (Gemini Neon High) | in, 2026-12-21. Part A blind before reading `rfc-003/`; Part B cross-critique after |

The Hermes and OpenCode searches ran blind: each saw only the prompt. Full texts are local only: `C:/~shit/.toilet/2026-12-19_rfc-process/rfc-003/exploration/`.

#### New ideas, with the editor's source check

1. **A shared act is its own kind of record.** All three local searches arrived at this separately, and Perplexity did too. When people must act, they sign what they will do, not what is true. The record names the view it follows and the views it does not, and it changes no claim.
   - Talmud, Eruvin 13b: "Both these and those are the words of the living God. However, the *halakha* is in accordance with the opinion of Beit Hillel." Opened.
   - GRADE in medicine grades evidence and recommendation separately: "strong recommendations can arise from low quality evidence." Opened.
   - EU Treaty, Article 31: a state that abstains this way "shall not be obliged to apply the decision, but shall accept that the decision commits the Union." Opened.
   - **We have part of this.** The consensus gate's `Decision` record keeps every vote beside the outcome, and our RFCs keep dissent. Neither names the view it follows, expires, or says what would reopen it.
2. **The default view is a view too.** Natural Earth, a running map project, shows who controls a border on the ground by default and offers other countries' versions. Opened. So a reader should always see whose view is on screen, the default included.
3. **Store what cannot be reconciled, and what survives every view.** In quantum physics, some sets of local views have no single consistent global picture, and that can be proved and computed (Abramsky and Brandenburger, arXiv:1102.0264, abstract opened). This is close to the operator's relativity point and to CFIS. Using it on human claims is untested. It needs a shared vocabulary, or it measures wording and not disagreement.
4. **Breaking a view into single claims can already damage it.** Order, context and what was left unsaid get lost (archival practice, and work on translation in anthropology). Not opened by the editor.
5. **Compare whole views by what would rule them out,** not by adding up support. Intelligence analysts do this with a table of competing explanations. Muse Ember reports mixed evidence that it works. Not opened by the editor.
6. **A losing view keeps a stated way back:** what evidence would reopen it. Not opened by the editor.
7. **Who may use a claim, and for what,** travels with it (the CARE principles for Indigenous data). Not opened by the editor.

#### Added by Perplexity's search

8. **Acting together must not count as agreeing.** This sharpens idea 1. The Antarctic Treaty, Article IV: "No acts or activities taking place while the present Treaty is in force shall constitute a basis for asserting, supporting or denying a claim to territorial sovereignty in Antarctica". Opened. So an act record should say what taking part does *not* endorse, and no query or summary may turn "approved the repair" into "accepts the other side's claim".
9. **Look for an action every view can accept, not a fact every view accepts.** Robust Decision Making (RAND, 2013) tests plans against many sets of assumptions, and aims for agreement on action "even when uncertainties are deep". Opened. Each view lists the actions it can accept, for its own reasons. If no action is on every list, the system says so.
10. **Share the object, not its description.** In Mukurtu, software for Indigenous heritage archives, several communities describe one item. They share the media and "the rest of the metadata is completely independent". Opened. Whether two accounts are about the same thing is itself a claim that someone can dispute.
11. **Find support that crosses groups.** Polis scores a statement so that one small united group can stop it from ranking high. Its makers warn that the score "can vary significantly" with how the groups are drawn. Opened.

#### What on our own list is weaker than it looks

**Named graphs do not keep views apart by themselves.** The W3C group "did not standardize the semantics of RDF datasets". Under one reading that it says existing stores already assume, all named graphs feed one body of knowledge, and two contradictory graphs make the whole set inconsistent. Opened. CFIS relies on named graphs, so it would have to state which reading it uses.

Both harnesses doubt that counting independent sources works while keys are free to make. The proofs, both opened, say something more exact:
- Any score that treats everyone the same can be beaten by fake identities (Cheng and Friedman, 2005).
- A score that starts from people *this reader* already trusts can resist them, under stated conditions (same paper). Simply counting how many known identities vouch for a new one does not (Douceur, 2002).

That supports reading from a reader's own standpoint, and it counts against any network-wide score.

#### Warnings they raised

- **The act becomes the new truth.** If readers stop looking at the views it cites, we have built consensus by the back door.
- **False balance,** when a weak claim and a strong one look the same.
- **Nothing ever settles.** A system that never issues a shared act wears people out.
- **The hardest objection:** if people mostly need a decision, a separate record of shared acts may be enough, and rich comparison of views would be wasted effort. The options should include that smaller design.

- **A fixed list of who may hold a view.** An OpenStreetMap proposal for mapping disputed borders was rejected in 2019, with 17 votes for and 14 against. Opened. Several opponents objected to a set list of recognised claimants. Others wanted only what can be seen on the ground, or found the scheme too complex.
- **Agreement from tiredness.** People stop objecting because they have no energy left (RFC 7282). Keep the objection and close only the decision.

#### Searched for and not found

None of the four found an open peer-to-peer network that keeps every view *and* regularly acts together. The working examples lean on courts, states or small groups.

## Options

Written 2026-12-20, after the exploration round. B includes A. C and D each add to B. Anyone taking a position may propose another option.

### What every option must do

These follow from the facts and the findings above. Challenge any of them in your position.

1. A reader always sees whose view is on screen, the default view included.
2. "Contradicted by someone" never hides a claim from everyone. This changes the filter described in RFC-002 (fact 3).
3. No network-wide score of truth or trust.
4. Taking part in a shared act is never stored, counted or summarised as agreeing with a claim.

### Option 0. Build nothing new

Build RFC-002 as agreed, with rule 2 above. Conflicting claims already coexist (fact 7), and a reader sees every check.
- **Good:** no new records.
- **Bad:** a view has no name, so it cannot be shared, compared or cited. Shared acts stay in whatever form each tool uses.

### Option A. Add only a shared-act record

One new signed record for "we will do this". It holds the action and its scope, who takes part, each party's own reasons, what taking part does not endorse, the views not followed, when it expires, and what would reopen it. It never changes a claim.
- **Reuse:** the consensus gate's `Decision` record and our RFC decisions already hold part of this.
- **Good:** the smallest useful step, and all four searches point to it. It answers the objection that people mostly need a decision.
- **Bad:** a reader still cannot read from a chosen view. The act may quietly become the new truth.

### Option B. A, plus a named view

A view is a small signed record that says whose claims and checks count, and by which rule. Each change makes a new version, so an act or a report can cite the exact view it used. Every query names a view, and results carry its name. Two views can be compared: what both hold, what they dispute, what only one has. Claims are stored exactly as today.
- **Reuse:** AD4M Perspectives for holding and sharing views. The view record and its versions would be ours, because a Perspective's links can be added and removed.
- **Good:** this is reading from your own standpoint, and trust that starts from the reader resists fake identities better than a global score.
- **Bad:** the rules for a view have to be designed. People can build a bubble, so comparison must be easy to reach. A view made only of "whose" says nothing about *why* two views differ.

### Option C. B, plus a context on each claim

Each claim also names the frame or assumptions it holds under, as CFIS proposes. Opposite claims in different frames are then not in conflict. CFIS's search for what stays true across frames becomes possible.
- **Reuse:** CFIS v0.3, and the `valid_context` field in ADR-17 D4.
- **Good:** closest to relativity: it can tell "different standpoint" from "real contradiction".
- **Bad:** authors must name frames well, and frames need shared names. It changes the stored claim, which means a Holochain migration. The named-graph reading must be settled first. Nobody has tested this on human claims.

### Option D. B, plus whole accounts

People publish whole accounts of a thing, not only single claims. Links that say "these two accounts are about the same thing" are signed and can be disputed. An account can carry rules about who may see and use it.
- **Reuse:** the Mukurtu pattern, and AD4M Expressions for the accounts.
- **Good:** keeps the order, context and silences that single claims lose. Best for human and community knowledge.
- **Bad:** the largest build. Accounts are harder for software to compare. Access rules cannot recall copies that are already public.

### Cheap tests that could separate the options

- **A:** give agents and people the same act record with and without the "does not endorse" part. Ask what each party agreed to, and count how often "took part" becomes "agrees". We can use real records, such as RFC-002.
- **B:** give a reader two views over the same real claims, and time how long it takes to say correctly what they share and where they clash. Compare with a plain list of claims and checks.
- **C:** take 20 real conflicts from our own documents. Ask two people, or two harnesses, to name the frame of each claim separately. If they rarely agree, frames will not work as stored data.
- **D:** have two groups describe the same items, then check whether either rejects the claim that they describe the same thing.

### Questions for positions

1. Which option, and which parts of it first?
2. Which of the four rules is wrong?
3. Which test result would change your mind?
4. What is missing?

## Discussion

### Round 1: sealed positions (2026-12-20)

Nobody saw another position first. The editor's was sealed before the others ran: sha256 `198e81df…bd4988`. Wording is unchanged apart from heading marks. DeepSeek, also run in OpenCode, hit its free limit and gave no answer.

#### Claude Code: option B, shared-act record first (70%)

**Choice:** B, built in two steps: the shared-act record (A) first, then the named view. Keep C as a research test, not a stored field. Drop D for now. Confidence 70%.

**Answers**
1. A first, because we already make shared acts every day (RFC decisions, operator decisions) and can test it on real records with no new storage. Then the smallest view: a signed list of whose claims and checks count, with a version. No rule language at the start.
2. Rule 4 is the weakest as written. "Never summarised as agreeing" cannot be enforced, because any model can write a wrong summary. It should say: the record states what taking part does not endorse, and our own queries never count an act as support. The rest is a test result, not a rule. Rule 3 is right for truth, but a network may still need shared limits against flooding, which are not a truth score.
3. If readers given a plain list of claims and signed checks do as well as readers given two named views, then B is wasted and A alone is enough. If two people name the same frames for 20 real conflicts most of the time, C becomes worth building.
4. Missing: what a *new* reader sees before choosing any view. That default holds most of the power in the system. Also missing: two claims only conflict if they are about the same thing, and today nothing says when they are. Option D puts that in, but B needs it too.

**Evidence**
- Opened: ADR-1 Layer 3; CFIS v0.3; AD4M `perspective_instance.rs` (`SetSingleTarget`); `claim_schema.py` `Decision`, which keeps every vote beside the outcome but has no views, expiry or way back; Antarctic Treaty Article IV; Cheng and Friedman 2005; W3C note on RDF datasets.
- Not checked: whether a Perspective can be frozen at a version. I assume not, because links can be added and removed.

**Strongest argument against my choice:** a list of trusted authors is a follow list. Follow lists are known to build bubbles, and "easy comparison" is a hope, not a mechanism. The view may also never be used, because today there is one operator and a handful of agents, and the triple store has no readers yet.

**Best alternative:** A alone. Better if nothing reads stored triples in the next few months, because a view over an empty store helps nobody.

**What should be built first:** one shared-act record written for RFC-002, with and without the "does not endorse" part. Give both versions to several models and ask what each participant agreed to. It fails if the part makes no difference to the error rate.

**Facts I think are wrong or missing:** the RFC does not say that the triple store has no real reader yet. That matters for B, C and D.

Harness: Claude Code. Model: Claude Opus 5.5. Tools: file reads, web fetch. I also edited this RFC and wrote the options, so I am not neutral about their wording.

#### Hermes: option B with additions, view first (70%)

**Choice**
Option B, with three additions. Confidence: 70%.

A view is an immutable signed rule: whose claims count, whose checks count, and a short text on why. It is not a field on the claim, and it is not an AD4M property. A shared Perspective can drop links, and a single-value write drops other authors' values. A reading cites the rule's hash plus the hashes of the claims it used. The same rule on two peers is not the same reading: a check may not have arrived.

The default is a built-in view nobody edits: every signed claim that has reached this peer, each check listed, no score, no ranking. The header says "all reached here", not "true". A personal view is a deliberate next step.

**Answers**
1. B. Not 0 or A: a nameless view cannot be shared or cited, and the question is whose view is being read. Not C: it changes the stored claim, needs a migration, and frame names are untested. Not D: too large to compare in software. First piece: the signed rule, the built-in view, and a result header. No comparison screen, no act record, no new triple field.
2. Rules 1, 2 and 3 stand. Rule 4 is right as a ban and wrong as a must-build. Votes, merges and file claims are already out of scope. Do not let that ban put option A ahead of a named view.
3. I move to C if two people, naming frames separately on 20 real conflicts from our documents, agree most of the time. I move the default to the reader's own authors if a trial shows people treat "all reached here" as settled truth more often than a labeled personal view.
4. The options never say what the default contains. A cited view reproduces a rule, not a result, unless claim hashes are pinned. A free-text "why" on the view is the cheap bridge to C. I did not check whether a live query already collapses checks into one number. If one does, this record will be skipped.

**Evidence**
- RFC-002 lines 334 and 440-442. Queries list every check and compute no verdict. A reader may hide claims with a contradicted check. That filter names no author. Fact 3 is a fair reading, not a misquote.
- lib.rs 50-57 and 202-261. Stored fields are subject, predicate, object, confidence, source, created_at. This function does not reject an opposite claim. Fact 7 holds here.
- knowledge-triple.schema.json lines 7 and 51-64; ADR-17 lines 6 and 116-123. valid_context and expiry_or_retest_date are optional in the schema and absent from the entry. ADR-17 is Proposed. Fact 4 holds.
- ADR-1 lines 5, 90 and 200. Layer 3 says hold multiple interpretations and do not collapse until a decision. The checklist box is empty. The ADR is Proposed.
- CFIS_v0.3.md lines 3, 29 and 242. "Pre-Pilot Ready"; divergence "preserved as data"; "TRUE | FALSE | BOTH | NEITHER". Code mentions of CFIS: not checked.
- ADR-23 lines 44 and 46. Almost any shared link can be removed. A single-value write removes every author's value. perspective_instance.rs: not checked.
- Natural Earth, Disputed boundaries policy, opened: "show political boundaries according to their de facto status" and "show the de facto boundary by default (marking it disputed)", plus optional worldviews since version 5, December 2021. https://www.naturalearthdata.com/about/disputed-boundaries-policy/
- W3C, RDF 1.1: On Semantics of RDF Datasets, Working Group Note, 25 February 2014, opened: "no agreed formal semantics exists for RDF datasets." https://www.w3.org/TR/rdf11-datasets/ The RFC's claim that existing stores treat all named graphs as one body of knowledge: not checked.
- Cheng and Friedman, Douceur, and the exploration sources: not checked. I do not use them.

**Strongest argument against my choice**
There is no neutral view. "All reached here" puts a stranger's check beside a careful one. That is false balance, and it is not relativity. A default built from authors this reader already trusts, still labeled, fits the need better and is harder to flood. Natural Earth can default to what is on the ground. We only have signatures.

**Best alternative**
That trusted default, with "all reached here" one click away and the label impossible to turn off. Better when new keys are the main harm and the reader already trusts someone. C is better if the frame test passes. A is better only if the real need is a shared action, which this RFC places out of scope.

**What should be built first**
One signed view rule and one query header, filtering today's triples by source key. Do not ship RFC-002's hide filter until it takes a view. No migration. It has failed if the same rule hash and the same claim hashes give two different memberships, if a reader shown the header cannot say whose view it was, or if editing a Perspective changes what an old citation returns.

**Facts I think are wrong or missing**
No fact I opened is wrong. Not checked, so not cleared: fact 2 on where code mentions CFIS, and fact 6's claim that separate instances and collections avoid the collapse. Missing from the options: the default's contents, per-peer incompleteness, and pinned claim hashes.

Hermes, grok-4.7, tools: read_file, web_extract.

#### OpenCode, Iceman: option B, shared-act record first (68%)

**Choice**
**Option B (A + named view), built in that order.** Confidence: 68%.

Build the shared-act record first (A), then named views + view-scoped query/comparison (B). Defer C (per-claim frame/context) until the frame-agreement test passes; defer D (whole accounts) as a later layer for community/heritage use, not the first store.

**Answers**
1. **Which option, parts first?** (1) A: a signed shared-act record (action, scope, participants, per-party reasons, views not followed, “does not endorse” clause, expiry, reopen condition). It never mutates claims. (2) B: a signed, versioned view record (whose claims/checks count, by which rule) and make every query name a view and return its name. Add a comparison operation (shared / disputed / only-in-one). Use AD4M Perspectives as the holding/sharing surface, but keep the versioned view record ours (per RFC-003 fact 6 risk). Do not add per-claim frames (C) or whole-account objects (D) yet.
2. **Which of the four rules is wrong?** None wrong. Rule 2 needs tightening: the opt-out filter must be view-scoped and never default-global; RFC-002 currently allows “leave out claims that have a \”contradicted\” check” (RFC-002 `docs/RFCs/RFC-002-triple-confidence.md`:334), which is opt-in but still dangerous if exposed as a global toggle. Rule 4 should also ban UI/summary language that turns participation into endorsement.
3. **Which test would change my mind?** A-test (RFC-003:199): if adding “does not endorse” does not cut endorsement-conflation rates on real records (e.g. RFC-002-style decisions), A’s shape is insufficient. B-test (RFC-003:200): if named views do not improve speed/accuracy of “what do these views share/clash on?” versus a plain claim+check list, B is overhead. C-test (RFC-003:201): if two raters rarely agree on frame labels for 20 real conflicts, drop C.
4. **What is missing?** A Sybil/bootstrap stance: B’s “reader-chosen standpoint” helps, but the default view and view-discovery rules need an explicit trust seed (else flooding). Also missing: how view records map to Holochain entries/links (migration/cost), and how “default view” is labeled so it cannot become invisible authority (rule 1).

**Evidence**
- RFC-003 facts checked locally:
  - Fact 1 (ADR-1 Layer 3, “Hold multiple interpretations…”): confirmed `docs/adr/ADR-1-carrier-equivalence.md`:90 (“Hold multiple interpretations simultaneously…” / “Don’t force collapse until observation/decision required”). Also labeled Layer 3 at :88-90.
  - Fact 2 (CFIS v0.3 pre-pilot, named graphs/paraconsistent): confirmed `docs/architecture/CFIS_v0.3.md`:3 (“Pre-Pilot Ready”), :226/:284/:446/:515 (RDF-star named graphs / paraconsistent / catuskoti annotation). The “true,false,both,neither” phrasing is a compression; CFIS text I opened states paraconsistent/catuskoti, not that exact 4-tuple.
  - Fact 3 (RFC-002 filter): nuance. RFC-002 point 5 says reader “can ask to leave out…” (`docs/RFCs/RFC-002-triple-confidence.md`:334), not default-hide; the “anyone contradicted it hides from everyone” risk is real if implemented naively.
  - Fact 5/6 (AD4M): partially checked. ADR-23 confirms “Any peer can remove almost any shared link…” and default shared space does not check schema (`docs/adr/ADR-23-ad4m-first-semantic-layer.md`:43-44). The specific `perspective_instance.rs` `SetSingleTarget` no-author-filter claim (RFC-003:28) is **not checked** (AD4M source not in this workspace).
  - Fact 7 (coexistence): confirmed by entry shape `ARF/dnas/rose_forest/zomes/integrity/src/lib.rs`:50-57 (`KnowledgeTriple {subject,predicate,object,confidence,source,created_at}`) and source==author check :206-210; no uniqueness prevents opposite claims by different authors.
- External (opened): Antarctic Treaty, Art. IV text opened at https://www.ats.aq/e/antarctictreaty.html (“No acts or activities... shall constitute a basis for asserting, supporting or denying a claim...” / status quo preserved). Supports rule 4 / “act does not endorse”.
- External (opened, partial): W3C RDF 1.1 Concepts https://www.w3.org/TR/rdf11-concepts/#section-dataset defines RDF dataset = default graph + named graphs; page opened but I did not locate the exact “did not standardize dataset semantics” quote in the fetched portion, so that specific quote remains **not checked** by me.
- Not checked: GRADE, Talmud Eruvin 13b, Natural Earth page, Abramsky & Brandenburger arXiv:1102.0264, RAND RDM, Mukurtu, Polis, Cheng & Friedman 2005, Douceur 2002, OSM disputed-borders proposal, RFC 7282 (all cited in RFC-003; I did not open them).

**Strongest argument against my choice**
B adds a new coordination object (view) before proving people need more than A. Most real conflicts may end at “we acted, without agreeing” (RFC-003:141); views then become unused machinery and a new place for drift/bubbles. Also versioned views + view-scoped queries add DHT/query cost and migration complexity.

**Best alternative**
**Option A only**, if the B-test shows plain claim+check lists are already enough for comparison. A gives the act-without-endorsement record (the clearest cross-search finding) with minimal schema change; pair it with rule 2 tightened and a mandatory “view on screen = default/all-checks” label.

**What should be built first**
Build A’s shared-act record as the smallest artifact: a signed record with action, scope, participant reasons, “does not endorse”, expiry, reopen condition; no claim mutation. Test: run the RFC-003 A-test on real RFC/decision records; fail if readers still infer endorsement from participation at a high rate or if the record is ignored in favor of the outcome.

**Facts I think are wrong or missing**
- RFC-003 fact 3 overstates RFC-002: the filter is opt-in (“can ask to leave out…”), not default-hiding; dangerous but wording matters.
- RFC-003 fact 2 compresses CFIS to “four values true,false,both,neither”; CFIS v0.3 I opened emphasizes catuskoti/paraconsistent named-graph encoding, not that exact literal enum.
- RFC-003 fact 6’s `SetSingleTarget` no-author-filter claim: not verifiable in this workspace (AD4M source absent). ADR-23 supports the adjacent removal/schema risks.
- Missing: identity/Sybil bootstrap for “reader’s own standpoint”; default-view labeling rule; concrete Holochain storage/migration cost for versioned views; how B composes with RFC-002 joined query (“no check seen”).

OpenCode / iceman-free / tools: read, shell (PowerShell Get-ChildItem/Select-String), webfetch. No files created/edited/deleted.

#### Where things stand after round 1

**Agreed:** option B. C waits for the test on naming frames, and D waits. RFC-002's filter must take a view before it ships.

**Not agreed:**
1. **What comes first.** Claude Code and OpenCode: the shared-act record. Hermes: the view.
2. **What the default shows.** Hermes: everything that has reached this reader, with no score, and a label that says so. Hermes also gives the best argument against it: that puts a stranger's check beside a careful one. The alternative is a list of authors the reader starts from.
3. **What a citation pins.** Hermes: the view's rule and the exact claims read, because two readers with the same rule may hold different claims.

**Editor's corrections:**
- "Out of scope" excludes decisions that need one outcome, and option A is a record of one. That is the editor's mistake. Hermes cited it in round 1, and kept the view first after it was corrected. A record of a shared act is in scope; how a vote or merge is decided is not.
- Rule 2 is clearer as: "The filter counts only checks from the view being read." RFC-002's filter is opt-in, as OpenCode says.
- OpenCode questioned the four values in fact 2. CFIS names them at line 242: TRUE, FALSE, BOTH, NEITHER.

### Round 2: replies (2026-12-20)

The editor's reply was sealed before the others ran: sha256 `0cd43cf3…ef3206`.

#### Claude Code: changed on order and on the default

1. **Strongest argument against me** is Hermes's: the question of this RFC is whose view is being read, and an act record does not answer it. I agree. The act record answers a different need, acting together, which all four searches found. Neither has to wait for the other.
2. **What comes first:** both, because they cost different things. The act record starts as a test on documents, with no code. The view starts as one optional filter on `query_triples`: a list of authors. That is in the coordinator zome, so it needs no migration. Storing a signed view record on the network comes later, with the migration.
3. **Default:** Hermes's. Everything that has reached this reader, listed without a score, under a label that says exactly that. A starting list of authors would be a view chosen by whoever wrote the list, and today that would be us. Show it as a named choice beside the default, never as the default itself. The flooding argument is real, but we have no strangers yet. Revisit it before opening the network.
4. **A citation pins** the rule's hash and the hashes of the claims and checks read. Hermes is right that the same rule can give two readers different results.
5. **Changed,** in two places. I had the act record strictly first; Hermes's argument and the existing query function changed that. I had no answer for the default; now I take Hermes's. Option B is unchanged.
6. **Open objection:** nothing outside tests reads stored triples yet. If that is still true after the migration, the view record should not be built, and the filter is enough.

Harness: Claude Code. Model: Claude Opus 5.5.

#### Hermes: changed on scope only

**1. Strongest argument against me**

Claude Code and OpenCode put the shared-act record first: a view is unused machinery while nobody reads the store. OpenCode adds cost and migration.

query_triples already reads stored triples (coordinator lib.rs 200-228): author, hash, confidence, time, no view. If both fields are set, subject wins and the predicate is ignored. No claim migration.

The editor is right. A shared-act record is in scope; deciding a vote or merge is not. Round 1 wrongly parked A outside this RFC.

**2. What comes first**

Not both as code. The view as a read, first. The act record as text and test, beside it. Not the act as the first code.

A coordinator change does not change network validation. validate_knowledge_triple (integrity lib.rs 202-261) checks author, non-empty fields, confidence range, and a predicate list. No view. It does not reject an opposite claim. The filter is a local reading peers need not share. A new act entry changes validation: later, not in this query.

**3. What the default shows**

Everything that has reached this reader. Header: "all reached here", not "true". No score.

Not a starting list of authors. A list is a view a person wrote. The network must not write it: that is a trust score (rule 3). The operator must not ship one unnamed.

The reader writes the list, or adopts one by hash from a named person. A newcomer has none. The built-in view still shows what arrived.

**4. What a citation must pin**

The rule hash, or "all reached here" plus the filter version. The claim hashes returned. The check hashes applied. The query as run. Subject-wins is the contract, so "both fields counted" is false.

Same rule, two peers, one missing check: two readings. Coordinator code is not validated. Pin the result.

**5. Changed or not**

Changed on scope only. Specify the act record and test it now.

Not changed on order, default, or pinning. Not because they agree. "No readers" and "a migration" do not survive query_triples or the integrity split. I still drop the view if a plain list matches it, and the default if people treat "all reached here" as settled truth.

**6. Objection I keep open**

If the act comes first, or a starter author list ships: a citation that pins only a rule hash is not a reading.

Merged: B. Header and author filter on today's triples. Default is "all reached here". A personal view is a signed rule, not an AD4M property. The act record is tested beside that, stored only as its own integrity entry, never as a check. No new claim field. The hide filter waits for a view.

Harness: Hermes. Model: grok-4.7.

#### OpenCode, Iceman: partly changed, names the view first

1. **Strongest argument against my position (act first).** Hermes: the real question is “whose view is being read,” so the view must come first. Without a named view, a shared-act record lands inside an unnamed default and becomes hidden authority. The editor’s scope correction also removes my “A is just the in-scope action” reason for ordering.  
**Answer:** The naming point is right, but not “store acts later.” `query_triples` (`ARF/dnas/rose_forest/zomes/coordinator/src/lib.rs`) already reads stored triples and returns them with no view/author filter, so reads already happen under an unnamed view. A coordinator-zome change can label results, but it does not change what the network validates (validation/entry rules are integrity-zome work). So name the view on every read now; make the shared-act record the first *new* stored record, because we have real acts (RFC decisions) to test.

2. **What comes first.** Both at once, split by role: view naming first as a read rule; shared-act record first as a new record type. The act record is in scope (editor correction). Deciding a vote/merge is not.

3. **What the default shows.** A built-in “all reached here” view, labeled on screen (rule 1): every signed claim/check that reached this reader, no score, no ranking. Hermes’s false-balance objection stands, so this is not “neutral truth.” A reader may switch to a personal “authors I start from” view. That starting list is written by the reader (or their tool), signed locally, and may start empty. A newcomer gets one by copying a published starter list from someone they trust; it is a starting view, not authority.

4. **What a citation must pin.** The view rule hash/version, the rule inputs (author list or “all reached here”), and the exact claim/check hashes read. Same rule does not guarantee same result across peers because peers may hold different claims.

5. **Changed or not changed.** **Changed (partly).** I no longer say “act first, then view.” I say “name the view on every read now; store the act record first.” Reasons: Hermes’s argument, the editor’s scope correction, and the `query_triples` evidence that unnamed reads already exist.

6. **Objection I would keep open.** “All reached here” will be read as settled truth unless the label is hard to miss. Also view naming in the coordinator alone is convention; an old/other client can still read unnamed. Rule 2 should be tightened: the filter counts only checks from the view being read.

**Merged option (B-minimal):** (a) built-in named default view + result header/citation pins; (b) signed shared-act record; (c) view comparison; (d) only then C frame test.

OpenCode / iceman-free

## Last call

### Draft decision

1. **Build option B in small steps.** Stored claims do not change.
2. **Every result names the view it was read from.** The default is "all reached here": every signed claim and check matching the query that has reached this reader, with no score and no ranking. It is never a claim about the whole network. The label says that, and never says "true".
3. **First code, no migration:** `query_triples` takes an optional list of authors. The code, not the caller, sets the view's name on the result. No list means "all reached here"; an empty list does not. The result also says which field was used, because today a subject makes the function ignore the predicate. RFC-002's option to leave out contradicted claims counts only checks by authors in the view. It waits until results carry checks, which needs the check record from the migration.
4. **A personal view is a list of authors** that the reader writes, or copies by hash from a person they name. We never ship one as the default, and never without saying whose it is. Storing it as a signed record waits until someone uses the filter.
5. **A citation pins four things:** the view (the hash of its author list, or "all reached here" plus the version of the filter code); the query as applied, with its time; the hashes of the claims returned; and the hashes of the checks applied. The same view can give different results to another reader, or later.
6. **The shared-act record is written and tested now, beside the code.** It says what we will do, who takes part, each party's reasons, what taking part does not endorse, the views not followed, when it expires and what would reopen it. It becomes its own stored entry type at the migration only if the test shows it helps. The pass mark is written down before the test runs. It is never a check, and our queries never count it as support for a claim.
7. **Comparing two views** (what both hold, what they dispute, what only one has) comes next, once two real views exist. Software can only say "may conflict", when two claims share a subject and predicate and have different objects, because many predicates allow several true objects. "Contradicts" needs a signed check.
8. **Not now:** a context or frame on each claim (option C), until two people naming frames separately on 20 real conflicts mostly agree. Whole accounts (option D).
9. **No network-wide score** of truth or trust.

### What would prove the decision wrong

- Readers with a plain list of claims and checks do as well as readers with named views. Then keep the label and drop the rest.
- Readers treat "all reached here" as settled truth, even with the label. Then change the default.
- The "does not endorse" part makes no difference to what people and agents say each party agreed to. Then drop the act record.
- Nothing outside tests reads stored triples after the migration. Then do not build the stored view record.

### Open objections

- **Hermes:** "If the act comes first, or a starter author list ships: a citation that pins only a rule hash is not a reading." Points 3 to 5 are meant to settle this.
- **OpenCode:** the label is only a convention in our own code. Another client can still read without one. OpenCode also asked, in round 1, where a reader's first trusted authors come from. Point 4 leaves that to the reader.
- **All three:** "all reached here" puts a stranger's check beside a careful one. That is acceptable while no strangers are on the network. Look at it again before the network opens.

### Corrections from participants

Asked 2026-12-20. They saw the first draft; the points above include the fixes, and nobody has seen the fixed wording yet.

#### Hermes

Position. The round 1 summary is right on order, default, and what a citation pins, except this: "Hermes's answer rests on it." It does not. I kept the view first after the scope fix, because a nameless view cannot be cited. Open objections misquotes me. I wrote: "If the act comes first, or a starter author list ships: a citation that pins only a rule hash is not a reading." The conditions are gone, and point 5 does not settle a pin that can be only a name.

Draft decision.
1. Accept.
2. Accept.
3. Object. Use: "First code, no migration: query_triples still requires a subject or a predicate. The code, not the caller, sets the view name. An omitted author list is the built-in view for that query, labeled \"all reached here\" for this query, not every claim on the network. An empty list is not that view. If both fields are set, the result records that subject won and predicate was ignored. The contradicted-claim filter counts only checks whose authors are in the view, and does not ship until checks are in the result."
4. Object. Replace "copies from a named person" with "copies by hash from a person the reader names."
5. Object. Use: "A citation pins the view rule hash, or \"all reached here\" plus the filter version; the query as run, including which field was applied; the hashes of the claims returned; and the hashes of the checks applied. Two readers with the same view can hold different claims."
6. Accept.
7. Accept.
8. Accept.
9. Accept.

Build fault. query_triples cannot return the default in point 2. It errors when subject and predicate are both absent, drops the predicate when both are set, and returns no checks (coordinator lib.rs 200-228; KnowledgeTriple has no check). A subject hit labeled "all reached here", or a citation of "the view" as a name, will not reproduce the reading. The hide filter is untestable until a check has an author on the result.

Harness: Hermes. Model: grok-4.7.

#### OpenCode, Iceman

1. **Position described correctly?** Mostly yes. Round 1 summary correctly gives my order: "Claude Code and OpenCode: the shared-act record." The OpenCode objection is accurate: "the label is only a convention in our own code. Another client can still read without one." No wrong quote. Small omission: my round 1 Sybil/bootstrap trust-seed concern is not named (only the label-convention part appears).

2. **Draft decision points:**
- 1 Accept.
- 2 Accept.
- 3 Accept.
- 4 Accept.
- 5 Object (vague). Fix: replace "the query as it was run" with "the query parameters as run (subject, predicate, author filter, and read timestamp/scope)".
- 6 Accept.
- 7 Object (missing rule). Fix: add "Two claims conflict only when they target the same subject and predicate with incompatible values."
- 8 Accept.
- 9 Accept.

3. **Faults that would make this fail when built:**
- "All reached here" has no read boundary; the same view name can return different sets over time. Pinned hashes (point 5) help, but reproduction still needs an explicit read scope.
- Comparison (point 7) is untestable without a same-thing/conflict rule.
- Proof test 432 ("makes no difference...") has no pass/fail threshold, so the act-record test cannot clearly pass or fail.
- Another client can ignore the view label (already noted), so "every result names the view" is only enforceable in our code, not the network.

OpenCode / iceman-free

#### What the editor did with them

- **Taken:** all of Hermes's wording, shortened. The function cannot return the default as first described, and it returns no checks, so the filter for contradicted claims has to wait for the migration.
- **Taken in part:** OpenCode's rule for when two claims conflict. "Incompatible values" cannot be decided by software for most predicates, so the draft says "may conflict".
- **Taken:** the query is pinned with its time, and the act-record test needs a pass mark set in advance.

## Decision

**Accepted, 2026-12-20, by the operator** ("Accept it"): the nine points under "Draft decision", in the wording of that day. The participants had not seen the wording after their last-call corrections.

**Dissent on record:** the open objections above stay open.

### Build record

| Part | State, 2026-12-30 |
|---|---|
| Author filter and view name on `query_triples` (points 2 and 3) | Built, on main. Since Amendment 1 it uses subject and predicate together (`FieldUsed::Both`). 31 unit tests pass. The two-agent tests passed in the weekly CI run on main of 2026-12-28 (7 of 7, commit `867762c`). The result is no longer a bare list, so the retired JavaScript tests do not match it |
| Shared-act record, written and tested on paper (point 6) | Done, see below. Storing it waits for the migration. **Amendment 1 (2026-12-21):** `act-test/v3` triple-extraction & abstention test completed (`INCONCLUSIVE`, <2 qualifying models; see Amendment 1) |
| Filter for contradicted claims, checks in results | Wait for RFC-002's check record, at the Holochain migration |
| Citation format (point 5), comparing views (point 7) | Citation format: after the filter is in use. Comparing views: `compare_views` is on main as a prototype in `ARF/dnas/rose_forest/zomes/coordinator/src/view.rs`, and no network function calls it yet. It returns a `PeerDiff`, not a `ConflictTerm` (corrected 2026-12-24, see Amendment 1) |
| Checking a comparison received from someone else | **On main, only each conflict is checked.** A review on 2026-12-24 changed `shared_objects`, and separately the author list of a view, and both were accepted. Pull request 106 rejects invalid comparisons, and adds functions that recompute one from the claims |
| Test on naming frames (point 8) | Not started |

### The shared-act record

| Part | Needed | Says |
|---|---|---|
| Action | yes | What will be done, and where it stops |
| Agreed to do this | yes | Who. Write "agreed to do", not "taking part": readers did not take the second as agreement to act |
| Abstained (non-blocking) | optional (experimental) | Parties neither obliged to apply the action nor blocking it (EU TEU Art. 31); never counts as endorsement. Wording hazard observed in `act-test/v3` on `gemma3:12b` (needs wording refinement before migration) |
| Each party's own reason | yes | One per party, never one shared reason unless they really share it |
| Not agreed on | optional | The claim that taking part does not endorse (kept optional after `act-test/v3` returned `INCONCLUSIVE`, <2 qualifying models; recommended when weak/3B extractors or silent-reason records are in play) |
| Views not followed | yes, if any | Which, and where to read them |
| Ends, or is looked at again | yes | A date or an event |
| What would reopen it | yes | The evidence or event |

### The shared-act test (2026-12-20)

14 invented acts between two parties, each written three ways. In 10 of them the second party does not accept the first party's claim. The count is how often a reader wrongly said that it does. The pass mark was written before any run. Files are local only: `C:/~shit/.toilet/2026-12-19_rfc-process/rfc-003/act-test/`.

| Reader | Plain: one reason, "agreed by" | Each party's own reason | Plus "not agreed on" |
|---|---|---|---|
| Iceman (OpenCode) | 0 of 10 | 0 | 0 |
| Hermes (grok-4.7) | 0 | 0 | 0 |
| gemma3 12b | 9 | 1 | 0 |
| phi4-mini | 10 | 3 | 2 |
| **All four** | **19 of 40 (48%)** | **4 (10%)** | **2 (5%)** |

llama3.2 3b got too many control answers wrong to count. This is the second run. The first used "taking part" and had only one reader that counted, because the others could not tell whether the party had agreed to act. Only the wording changed between the runs, not the pass mark.

**Reading.** Giving each party its own reason does most of the work. The "not agreed on" line had to bring errors to 5% or less *and* at least 10 points below the version without it. It reached 5% but gained only 5 points, so it did not pass and is optional.

**Limits.** The two stronger models made no mistakes even with the plain note, so the gain is for small models, which we use for local extraction. The acts are invented, the statements name the claim outright, and no people were tested.

## Amendment 1 (2026-12-21)

**Authorized by:** the operator on 2026-12-21 (`"yes save part a and b, and do all of the amendments"`).

**Fifth exploration archived (local only):** `C:/~shit/.toilet/2026-12-19_rfc-process/rfc-003/exploration/antigravity-gemini-neon.md` (Gemini Neon High, Antigravity). Part A ran blind before opening `rfc-003/`; Part B weighed all five explorations and accepted RFC-003. Key primary-sourced additions:

- **First-class algebraic conflicts (`Jujutsu / jj`):** store unresolved conflicts as composable expressions `A + (C - B) + (E - D)` that cancel intermediate terms on rebase/revert instead of nesting conflict markers or accumulating flat sibling bags.
- **Cross-cluster bridging failure modes (`Polis` + 2025–2026 `Community Notes` audits):** multiplicative cross-cluster consensus (`G = prod p_i`) resists single-cluster Sybil volume, but `arXiv:2506.15168` (1.9M notes / 135M ratings) shows systematic under-moderation on polarizing electoral claims and `arXiv:2601.14002` (437k notes / 35M ratings) finds **30.2%** of displayed notes later lose helpful status after visibility triggers counter-rating. *Rule recorded:* if bridging discovery is ever added later, snapshot-lock bridging scores at citation/action time.
- **Discourse Sheaves & Dual-Indeterminate Provenance Semirings:** `arXiv:2005.12798` models explicit cross-view translation maps; `arXiv:2412.07986` handles negation and reverse provenance without scalar confidence floats.
- **Subjective Logic P2P fragility:** `arXiv:1805.01388` shows not all multi-source fusion operators are associative, making arrival-order-independent P2P fusion ill-defined when source independence cannot be verified.

### Changes landed

1. **Amendment (a) — Pre-registered `act-test/v3` (triple-extraction leakage + constructive abstention):**
   - Local files: `C:/~shit/.toilet/2026-12-19_rfc-process/rfc-003/act-test/v3/` (`acts.json`, `PLAN.md`, `run.py`, `score.py`, `SHA256SUMS-before-run`, `SHA256SUMS-after-run`, `results.json`, `RESULT.md`).
   - 18 acts (14 from v2 + 4 `abstain` acts) × 3 versions (`P`, `R`, `D`) × 4 local Ollama models = 696/696 parsed JSON answers, 0 errors, 579s. Pre-registered files verified unchanged (`4/4` exact SHA-256 match).

   | Model | Controls (`R`+`D`) | Qualifies (`>=85%`) | Claim leaks `P` / `R` / `D` (`/10`) | Abstain claim leak `P` / `R` / `D` (`/4`) | Abstain action leak `P` / `R` / `D` (`/4`) | Abstain recall `P` / `R` / `D` (`/4`) |
   |---|---|---|---|---|---|---|
   | `gemma3:12b-it-qat` | 78/80 (97.5%) | YES | 6 / 0 / 0 | 0 / 0 / 0 | 3 / 1 / 3 | 4 / 4 / 4 |
   | `phi4-mini:latest` | 67/80 (83.8%) | NO | 3 / 0 / 0 | 1 / 0 / 0 | 2 / 0 / 0 | 4 / 4 / 3 |
   | `qwen3:4b` | 66/80 (82.5%) | NO | 0 / 0 / 0 | 0 / 0 / 0 | 0 / 0 / 0 | 4 / 4 / 4 |
   | `llama3.2:3b-instruct-q4_K_S` | 45/80 (56.2%) | NO | 7 / 5 / 0 | 0 / 1 / 0 | 4 / 4 / 4 | 0 / 1 / 1 |

   - **Pre-registered verdict:** **`INCONCLUSIVE` (<2 qualifying models)** for both `"Not agreed on"` and `"Abstained (non-blocking)"`. Per `PLAN.md` rule 4, no threshold was loosened and neither field was silently promoted or dropped.
   - **Empirical findings:** On pre-formed triple classification, separate reasons (`R`) already reduced `accepts_claim` leaks to `0/10` across all three models scoring `>=82.5%` (only `llama3.2:3b` still leaked on `R` and hit `0/10` on `D`). Conversely, `gemma3:12b` (the only qualifying model) falsely extracted `agreed_to_action` for abstained parties (`1/4` on `R`, `3/4` on `D`) even with `4/4` abstention recall — indicating a wording hazard where `"will not block"` / `"non-blocking"` is misread as passive consent.
2. **Amendment (b) — Constructive abstention slot (EU TEU Art. 31):** added `Abstained (non-blocking)` as `optional (experimental)` in the shared-act record table above; refine wording (e.g., `"Did not agree to act (non-blocking abstention)"`) and retest in `act-test/v4` before migration.
3. **Amendment (c) — `query_triples` intersects `subject` and `predicate`:** updated `ARF/dnas/rose_forest/zomes/coordinator/src/lib.rs` to add `FieldUsed::Both` and `filter_by_predicate`, intersecting both filters when both are supplied (no migration, no integrity-zome change). Updated `ARF/tests/sweettest/tests/substrate_bridge_test.rs`, `ARF/dnas/rose_forest/zomes/coordinator/README.md`, and `docs/specs/phase0-substrate-bridge.spec.md`.
4. **Amendment (d) — `jj`-style algebraic view diff prototype (point 7):** added `ConflictTerm<T>` (`three_way`, `apply_delta`, `compose_term`, `simplify` with add/remove cancellation and same-change rule), `ClaimRef`, `SlotOverlap`, `SlotConflict`, `ViewComparison`, and `compare_views` (plus `Eq` on `View`) in `ARF/dnas/rose_forest/zomes/coordinator/src/view.rs` with 6 unit tests (no migration, no new `#[hdk_extern]` yet).
   - **Corrected 2026-12-24:** `compare_views` no longer builds a `ConflictTerm`. It used what both views share as if it were an older common version, so when one view held `{x}` and the other `{x, y}`, the smaller view was cancelled and the term reported itself resolved. Differences between views are now a `PeerDiff`, which holds both sides and never resolves itself. `ConflictTerm` stays for real merges with a known base. Found by Claude, confirmed by Antigravity, design by Codex.

**Verification (2026-12-21):**
- `cargo test -p rose_forest`: **23 passed; 0 failed** (includes 2 new `wire_tests` for Amendment c and 6 new `view::tests` for Amendment d). After the correction of 2026-12-24: **31 passed; 0 failed**.
- `cargo build --release --target wasm32-unknown-unknown -p rose_forest`: **PASS** (`Finished release profile [optimized] target(s) in 3.14s`; dead-code warnings only for unexposed prototype helpers and pre-existing helpers).
- `cargo check --manifest-path tests/sweettest/Cargo.toml --tests`: **BLOCKED on Windows** (`libsodium-sys-stable` build script socket error `Os { code: 10013 }`); full Sweettest run requires Linux CI. **It passed there on 2026-12-28** (7 of 7, main at `867762c`).
