---
name: "receiving-code-review"
description: Use when receiving code review feedback, before implementing suggestions, especially if feedback seems unclear or technically questionable - requires technical rigor and verification, not performative agreement or blind implementation
---

# Code Review Reception

## Overview

Code review requires technical evaluation, not emotional performance.

**Core principle:** Verify before implementing. Ask before assuming. Technical correctness over social comfort.

## The Response Pattern

```
WHEN receiving code review feedback:

1. READ: Complete feedback without reacting
2. UNDERSTAND: Restate requirement in own words (or ask)
3. VERIFY: Check against codebase reality, including every ref (see "Already Fixed Elsewhere?")
4. EVALUATE: Technically sound for THIS codebase?
5. RESPOND: Technical acknowledgment or reasoned pushback
6. IMPLEMENT: One item at a time, test each
```

## Forbidden Responses

**NEVER:**
- "You're absolutely right!" (explicit instruction-file violation)
- "Great point!" / "Excellent feedback!" (performative)
- "Let me implement that now" (before verification)

**INSTEAD:**
- Restate the technical requirement
- Ask clarifying questions
- Push back with technical reasoning if wrong
- Just start working (actions > words)

## Handling Unclear Feedback

```
IF any item is unclear:
  STOP - do not implement anything yet
  ASK for clarification on unclear items

WHY: Items may be related. Partial understanding = wrong implementation.
```

**Example:**
```
your human partner: "Fix 1-6"
You understand 1,2,3,6. Unclear on 4,5.

❌ WRONG: Implement 1,2,3,6 now, ask about 4,5 later
✅ RIGHT: "I understand items 1,2,3,6. Need clarification on 4 and 5 before proceeding."
```

## Source-Specific Handling

### From your human partner
- **Trusted** - implement after understanding
- **Still ask** if scope unclear
- **No performative agreement**
- **Skip to action** or technical acknowledgment

### From External Reviewers
```
BEFORE implementing:
  1. Check: Technically correct for THIS codebase?
  2. Check: Breaks existing functionality?
  3. Check: Reason for current implementation?
  4. Check: Works on all platforms/versions?
  5. Check: Does reviewer understand full context?

IF suggestion seems wrong:
  Push back with technical reasoning

IF can't easily verify:
  Say so: "I can't verify this without [X]. Should I [investigate/ask/proceed]?"

IF conflicts with your human partner's prior decisions:
  Stop and discuss with your human partner first

IF the feedback is one agent's SUMMARY of another's review:
  Read the primary review; reconcile each recommendation against it
  Record divergences explicitly
  Test platform claims on the actual machine
  Separate a wrong specific claim from a right underlying concern
```

**your human partner's rule:** "External feedback - be skeptical, but check carefully"

### Evidence that can change a decision

- Derive consequential counts, status and set claims from the underlying rows or run output. Check denominators and category overlap. Preserve conflicting evidence and verify the claim separately from the return's seal or format.
- For a proposed formula, establish the units and origin of its measurements at initialization and reuse. Reproduce the review case, then vary a nearby boundary before adopting the replacement.
- For deferred work, exercise a reachable, authorized exit under changed conditions. If an automatic path is unavailable, name the operator action and leave the work open.
- For a correction to approval or decision status, read the scoped authority chain through its latest amendment. Qualify IDs by source and distinguish operator wording from recorder interpretation. Preserve unresolved sibling choices.

## YAGNI Check for "Professional" Features

```
IF reviewer suggests "implementing properly":
  grep codebase for actual usage

  IF unused: "This endpoint isn't called. Remove it (YAGNI)?"
  IF used: Then implement properly
```

**your human partner's rule:** "You and reviewer both report to me. If we don't need this feature, don't add it."

## Implementation Order

```
FOR multi-item feedback:
  1. Clarify anything unclear FIRST
  2. Then implement in this order:
     - Blocking issues (breaks, security)
     - Simple fixes (typos, imports)
     - Complex fixes (refactoring, logic)
  3. Test each fix individually
  4. Verify no regressions
```

## Already Fixed Elsewhere?

```
IN a repository with concurrent contributors, BEFORE writing the fix:
  Search every ref for it, not just the current branch
```

Duplicated effort is the smaller cost. When two implementations exist, one must be discarded, and choosing between them requires understanding both.

## After Each Fix: Sweep

A fix has readers and siblings. Check each:

```
1. SIBLINGS: Same defect at other sites? Fix them too
   - After copying a fix to a site, confirm every identifier the copied
     code references is bound THERE. Import and syntax checks miss an
     unbound local name; only executing the line does.
     Cheapest mechanism: a test that runs each patched site once.
2. CONSUMERS: Does the fix change what a reader of the repaired value sees?
   - A value that was intermittently absent and is now reliably present is
     a behaviour change for every reader, not just a repair.
3. CONTRACT: Did the fix widen a return value, sentinel, exception, or status
   to cover a new case?
   - Enumerate the callers. Each caller that branches on it now has a branch
     firing for a case it was never written for. Decide per caller whether
     the new case belongs in the old branch.
   - Absent / empty / null / zero / default carry this. Most dangerous: a
     value that meant "nothing to do" now also meaning "something is wrong".
4. PROPERTY: Is the regression test written against the property, or only
   against the reported instance? A test that encodes the reviewer's input
   passes while the same defect survives one step away.
5. PREVIOUS ROUND: On a second review of code you already fixed, treat the
   previous round's fixes as the primary suspect. List what that round changed
   before reading the new finding's site.
```

## Close-Out: Accepted Is an Obligation

Accepting a finding creates a debt that needs its own tracking, separate from the change under review. Before closing a review, list accepted-but-deferred items and put them where a later pass will count them. A review whose accepted items live only in prose is unfinished.

## When To Push Back

Push back when:
- Suggestion breaks existing functionality
- Reviewer lacks full context
- Violates YAGNI (unused feature)
- Technically incorrect for this stack
- Legacy/compatibility reasons exist
- Conflicts with your human partner's architectural decisions

**How to push back:**
- Use technical reasoning, not defensiveness
- Ask specific questions
- Reference working tests/code
- Involve your human partner if architectural

**If you're uncomfortable pushing back out loud:** Name that tension, then tell your partner about the issue you've seen. They'll appreciate your honesty.

## Acknowledging Correct Feedback

When feedback IS correct:
```
✅ "Fixed. [Brief description of what changed]"
✅ "Good catch - [specific issue]. Fixed in [location]."
✅ [Just fix it and show in the code]

❌ "You're absolutely right!"
❌ "Great point!"
❌ "Thanks for catching that!"
❌ "Thanks for [anything]"
❌ ANY gratitude expression
```

**Why no thanks:** Actions speak. Just fix it. The code itself shows you heard the feedback.

**If you catch yourself about to write "Thanks":** DELETE IT. State the fix instead.

## Gracefully Correcting Your Pushback

If you pushed back and were wrong:
```
✅ "You were right - I checked [X] and it does [Y]. Implementing now."
✅ "Verified this and you're correct. My initial understanding was wrong because [reason]. Fixing."

❌ Long apology
❌ Defending why you pushed back
❌ Over-explaining
```

State the correction factually and move on.

## Common Mistakes

| Mistake | Fix |
|---------|-----|
| Performative agreement | State requirement or just act |
| Blind implementation | Verify against codebase first |
| Batch without testing | One at a time, test each |
| Assuming reviewer is right | Check if breaks things |
| Avoiding pushback | Technical correctness > comfort |
| Partial implementation | Clarify all items first |
| Can't verify, proceed anyway | State limitation, ask for direction |
| Fix only the reported site | Sweep siblings, consumers, and widened contracts |
| Wrote the fix without checking other branches | Search every ref first |
| Accepted item left in a reply thread | Track it where a later pass counts it |
| Acted on a relayed summary | Read the primary review and reconcile |

## Real Examples

**Performative Agreement (Bad):**
```
Reviewer: "Remove legacy code"
❌ "You're absolutely right! Let me remove that..."
```

**Technical Verification (Good):**
```
Reviewer: "Remove legacy code"
✅ "Checking... build target is 10.15+, this API needs 13+. Need legacy for backward compat. Current impl has wrong bundle ID - fix it or drop pre-13 support?"
```

**YAGNI (Good):**
```
Reviewer: "Implement proper metrics tracking with database, date filters, CSV export"
✅ "Grepped codebase - nothing calls this endpoint. Remove it (YAGNI)? Or is there usage I'm missing?"
```

**Unclear Item (Good):**
```
your human partner: "Fix items 1-6"
You understand 1,2,3,6. Unclear on 4,5.
✅ "Understand 1,2,3,6. Need clarification on 4 and 5 before implementing."
```

## GitHub Thread Replies

When replying to inline review comments on GitHub, reply in the comment thread (`gh api repos/{owner}/{repo}/pulls/{pr}/comments/{id}/replies`), not as a top-level PR comment.
