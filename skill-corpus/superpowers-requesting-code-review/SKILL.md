---
name: "requesting-code-review"
description: Use when completing tasks, implementing major features, or before merging to verify work meets requirements
---

# Requesting Code Review

Dispatch a code reviewer subagent to catch issues before they cascade. The reviewer gets precisely crafted context for evaluation — never your session's history.

**Core principle:** Review early, review often.

## When to Request Review

**Mandatory:**
- After completing major feature
- Before merge to main

**Optional but valuable:**
- When stuck (fresh perspective)
- Before refactoring (baseline check)
- After fixing complex bug

**Executing a plan?** superpowers:subagent-driven-development reviews each task with its own task reviewer, and both it and superpowers:executing-plans end with one whole-branch review using [code-reviewer.md](code-reviewer.md). Follow their review steps; don't add a review of your own after each task.

## On the FLOSSI0ULLK operator's machine: one free review

Only where `C:/~shit/tools/opencode-review/review.py` exists. Anywhere else, skip this section: sending unpublished work to outside providers needs your own human partner's yes.

**When:** a decision or a risky change is finished, and you can name a doubt that a test or a look at the source cannot settle. Once, without asking. Not on every revision, not for wording, and not to collect approvals (operator, 2026-12-27: slow down, take turns, stay under the limit).

Put PROMPT.md (the question, what would prove the work wrong, what is already known) and a copy of every file the reviewer needs in one folder. It can read that folder and nothing else.

`python C:/~shit/tools/opencode-review/review.py <folder>`

- One model reviews; the models take turns and all sessions share one limit. If it says NOT REVIEWED, write that down and go on. Do not retry, and do not switch to a paid model.
- Check each finding against the files before acting on it. Finding nothing is a valid result.
- After a fix, prove it with a test that failed before. Send only the changed part, and what it touches, if a doubt remains.
- For security, data loss, going public or a formal approval, also ask another harness. All OpenCode models together count as one.
- The text goes to outside providers: no secrets, no private data, and no unfixed security hole in something others already run.

## How to Request

**1. Get git SHAs:**
```bash
BASE_SHA=$(git rev-parse HEAD~1)  # or: git merge-base origin/main HEAD
HEAD_SHA=$(git rev-parse HEAD)
```

**2. Send the review assignment:**

Use [code-reviewer.md](code-reviewer.md) with an authorized subagent, external reviewer, or review surface. For an independent first pass, send the same pinned candidate and assignment with its scope, required inputs, and decisive checks. Keep other reviewers' findings out of that pass. Ask the reviewer to report actual inputs, prior exposure, and which claims come from running checks, reading source, or relying on receipts. For upload-only review, confirm the received inventory before counting coverage.

**Placeholders:**
- `[DESCRIPTION]` - Brief summary of what you built
- `[PLAN_OR_REQUIREMENTS]` - What it should do
- `[BASE_SHA]` - Starting commit
- `[HEAD_SHA]` - Ending commit

**3. Act on feedback:**
- Fix Critical issues immediately
- Fix Important issues before proceeding
- Note Minor issues for later
- Push back if reviewer is wrong (with reasoning)

## Common Rationalizations

| Excuse | Reality |
|--------|---------|
| "I'll just review the diff myself instead of dispatching a reviewer" | You're the coordinator — reviewing the diff inline burns the context window you need to keep driving the work. Dispatch a reviewer subagent: the diff and the evaluation live in its context, and only the findings come back to you. |
| "The reviewer needs my whole session history to understand the change" | Hand it precisely crafted context, never your session's history. That keeps the reviewer on the work product, not your thought process. |

## Red Flags

**Never:**
- Skip review because "it's simple"
- Ignore Critical issues
- Proceed with unfixed Important issues
- Argue with valid technical feedback

**If reviewer wrong:**
- Push back with technical reasoning
- Show code/tests that prove it works
- Request clarification

See template at: [code-reviewer.md](code-reviewer.md)
