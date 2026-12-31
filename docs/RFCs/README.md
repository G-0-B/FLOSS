# RFCs: how we discuss a change before we build it

Adopted by the operator on 2026-12-20, after trying it on RFC-002. The operator decides every RFC. Agents and outside tools advise.

## Which changes need one

| Change | Needs |
|---|---|
| Bug fix, docs, tests, research, undoing something, emergency | Nothing new |
| Small decision that binds others | One row in the [ADR index](../adr/INDEX.md), under "Operator Decisions in Force" |
| New meaning for a shared spec; new package, service or protocol; rule for all harnesses; reopening an ADR; anything hard to undo | RFC |

The operator can decide anything directly at any time. The record then says "decided without discussion".

## Steps

1. **Draft.** Anyone opens `RFC-NNN-short-name.md`: the problem, evidence that it hurts now, and the facts, each with a file or link. The opener edits the RFC but does not decide it.
2. **Explore, before any option is written.** Agents and the operator's outside tools look for approaches nobody here has thought of, including outside software. The RFC carries a self-contained prompt for this. What we already know goes at the end of the prompt, so it does not steer the search. Another harness checks the RFC's facts now, before anyone answers from them. The RFC says which harness did the first search. That harness does not build the result unless the operator says so.
3. **Options.** Two or more, plus "do nothing". Say for each what would prove it wrong. An option that says "build", when something exists already, names the one requirement we would drop to reuse it, and why that requirement is worth keeping.
4. **Discussion,** as below.
5. **Last call,** one day or until the operator decides. The editor lists agreements and open objections. Participants correct their own summaries.
6. **Decision.** The operator accepts, rejects, defers or withdraws it. Open objections are shown, never outvoted.
7. **Build.** Spec, tests from the spec, the smallest implementation, then a check in real use.
8. **ADR last,** one page: the decision, why, what was rejected, and how we confirmed it. Until then the accepted RFC is the authority.

The [reuse gate](../adr/ADR-18-prior-art-reuse-gate.md) still applies before anything is built.

## How agents discuss

1. **New facts first.** Each participant sends only facts the RFC does not have yet, each with a file or link, and no opinion. The editor adds each one to the RFC's facts, once, before anyone writes a position.
2. **Sealed positions.** Same question and sources for all. Each gives a choice, evidence with a file or link, its best alternative, and what would change its mind. Nobody sees another's until all are in. The editor seals first, with a hash.
3. **Replies.** The editor passes on facts and arguments, not confidence numbers, scores or a count of who chose what. Each answers the strongest argument against it, may offer a new or merged option, and says "changed" or "not changed". A change names the evidence behind it.
4. **One more round at most,** for an open objection with new evidence.

First positions and dissent stay in the RFC word for word.

- **Who:** the operator chooses, with at least two harnesses besides the editor. Several models run in one harness count as one source. An outside report counts as one more position.
- **Where:** the RFC file. AD4M notes may announce a round but do not hold it, because notes can be removed or overwritten.
- **Later review:** someone who discussed a text cannot be its independent reviewer.

**Why facts first:** in one study, people who took a position on part of the facts and then got the rest found the best answer 25% of the time, against 78% for people who had everything first. Hiding scores and verdicts also kept AI reviewers from copying part of each other's errors ([notes](../research/2026-08-26-ensemble-aggregation-prior-art.md), 2026-12-25 and 2026-12-26 sections). The study was small, and nobody has tested the two steps together.

**Why sealed:** in studies we collected, panels of AI models that talked to each other often did worse, and 37% of answers changed when a model was simply asked again ([notes](../research/2026-08-26-ensemble-aggregation-prior-art.md), 2026-12-14 section).

## Keeping an RFC current

Every RFC opens with **"Where this stands"**: what was decided, what is built, what waits, and what is still wrong, in one screen. Below it, **"Learned since the decision"** lists findings that came later. The rest is the record, and stays as it was written.

- **Change anything in an RFC,** and you read its summary again, correct it, set its date, and put in the new stamp.
- **Write a research section that names an RFC,** and you add a row to that RFC with a link to the section. A finding is not adopted by being listed.
- **A pull request finishes something an RFC waits for,** and it updates that RFC too.

`scripts/tests/test_rfcs_stay_current.py` checks the first two, and that the list below gives the same status. It runs on every pull request, and its message says what to change. It cannot tell whether a summary is right, and it does not see the third.

## When to drop this process

If no RFC has changed a proposal after five RFCs, or by 2027-03-20, reduce this to a checklist. One thing is checked automatically, see "Keeping an RFC current". Nothing else is.

## Where it comes from

The "substantial changes only" rule and last call come from Rust. Recorded rejections and dissent come from Python's PEPs. "Answer objections, don't count votes" comes from the IETF ([RFC 7282](https://www.rfc-editor.org/rfc/rfc7282.html)). Short ADRs that are replaced and not rewritten come from Michael Nygard. Sealed first positions are ours.

## List

| RFC | Question | Status |
|---|---|---|
| [001](RFC-001-Distributed-Identity-Semantic-Economic-Integration.md) | Distributed identity, semantic and economic integration | Retired by the operator, 2026-12-30. Kept as history |
| [002](RFC-002-triple-confidence.md) | What a knowledge triple's confidence means | Accepted by the operator, 2026-12-20. Partly built |
| [003](RFC-003-conflicting-views.md) | Holding conflicting claims without collapsing them | Accepted by the operator, 2026-12-20. Being built |
| [004](RFC-004-reuse-before-building.md) | What actually changes a decision to build | Accepted by the operator, 2026-12-24. Being built |
