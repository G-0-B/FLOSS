---
id: feedback-use-st-not-grep
type: feedback
created: '2026-11-17'
status: active
applies_to:
- any-agent
source: hand_added_claude_projection
legacy_filename: feedback_use_st_not_grep.md
title: Search with Smart Tree (st), not grep or find, including in subagent briefs
legacy_description: Operator wants Smart Tree (st --mode ai --everything, --search / --find)
  instead of grep/find for searches in this workspace, including subagent briefs
---

Search with `st`, not grep or find:

- File contents: `st --mode ai --everything --search "PATTERN" DIR`. Output carries `[SEARCH:L..:C..]` line markers.
- File names: `st --mode ai --everything --find "REGEX" DIR`.
- `--mode classic` gives a readable tree; `--mode json` gives machine-readable output.

**Why:** On 2026-11-17 the operator corrected an agent that used grep and also told a subagent to grep. st is cheaper on tokens. Without `--everything`, dotted and ignored directories (.toilet, .agent-surface, .claude) show up as empty instead of being reported as skipped.

**How to apply:** Write st into every subagent brief as well. git and gh are still fine for commit and PR evidence.

Related: [[reference-context-router]]

Provenance: first written by hand into the Claude memory projection on 2026-11-17; promoted here on 2026-11-20 so materializer runs stop dropping it.
