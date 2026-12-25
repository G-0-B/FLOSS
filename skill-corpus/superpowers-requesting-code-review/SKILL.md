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

## On the FLOSSI0ULLK operator's machine: free reviews first

Only where `C:/~shit/tools/opencode-review/review.py` exists. Anywhere else, skip this section: sending unpublished work to outside providers needs your own human partner's yes.

For every substantial draft (ADR, RFC, spec, plan) and every risky code change, run the free OpenCode models without asking, and again on each revision before the operator sees it (operator, 2026-12-23 and 2026-12-25: they cost no tokens). Put a PROMPT.md and the files to review in one folder, then:

`python C:/~shit/tools/opencode-review/review.py <folder with PROMPT.md>`

**The free allowance runs out.** On 2026-12-25 it ended after about 20 runs in a day, so the runner uses four models unless you name others or pass `--all`. If it is used up, say so; do not switch to a paid model.

The text goes to outside providers, so no secrets or private data, and no unfixed security hole in something others already run. All models together count as one harness. Check each finding against the files before acting on it.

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
