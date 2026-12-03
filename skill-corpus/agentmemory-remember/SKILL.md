---
name: agentmemory-remember
description: Save an insight, decision, or learning to agentmemory's long-term storage with searchable concept tags. Use when the user says "remember this in agentmemory", "save this to memory", "note that" (in a memory context), or wants to preserve knowledge for future sessions via the memory MCP. Distinct from the cross-session handoff `remember` skill.
argument-hint: "[what to remember]"
user-invocable: true
---

The user wants to save this to long-term memory: $ARGUMENTS

## Quick start

```json
memory_save {
  "content": "We rotate JWT refresh tokens on every use; the old token is revoked server-side in auth/refresh.ts.",
  "concepts": "jwt-refresh-rotation, token-revocation, auth-flow",
  "files": "src/auth/refresh.ts"
}
```

Expected output:

```text
Saved memory abc12345 with 3 concepts: jwt-refresh-rotation, token-revocation, auth-flow.
```

**Before calling:** name, out loud, which turn of the conversation the content
came from. If you cannot point at one, you have nothing to save — say so
instead of calling the tool.

**After calling:** read the response back. Confirm `concepts` is non-empty and
matches what you intended, and that `content` is your text rather than markup
or a truncated fragment. A malformed save is unretrievable and silently
useless.

## Why

A memory is only as useful as the terms that retrieve it. Tag with specific
concepts so a future `recall` finds it, and preserve the user's own phrasing.

## Workflow

1. Pull the core insight, decision, or fact out of `$ARGUMENTS`.
2. Extract 2-5 lowercased concept phrases. Prefer specific over generic
   (`jwt-refresh-rotation` beats `auth`).
3. Extract referenced file paths (absolute or repo-relative). Empty if none.
4. Call `memory_save` with `content`, `concepts` (comma-separated string), and
   `files` (comma-separated string). In a multi-agent setup pass `agentId` so
   the memory lands in the right agent's scope.
5. Confirm the save and echo the concepts so the user knows the retrieval terms.
6. To update a fact, save the corrected version outright: near-duplicate content
   supersedes the old record, which leaves recall but stays in the version chain.

## Anti-patterns

WRONG: `concepts: "stuff, code, notes"` (generic tags nothing can find later).

RIGHT: `concepts: "jwt-refresh-rotation, token-revocation"` (specific, retrievable).

WRONG: saving because you were asked to "remember this" but the conversation
was compressed, truncated or resumed and you cannot locate the actual
insight. Report that you have nothing concrete to save. An empty result is recoverable; a fabricated memory
poisons every future recall and must be hunted down and deleted.

## Checklist

- Content preserves the user's phrasing, not a paraphrase.
- Concepts are specific, lowercased, 2-5 items.
- File paths are real references, not guesses.
- Confirmation echoes the exact concepts tagged.

## FLOSSI0ULLK note — naming and scope

This skill is named `agentmemory-remember`, not bare `remember`, because this
corpus already has a `remember` skill (cross-session handoff note written to
`.remember/remember.md` — no MCP call, just a markdown file). The two solve
different problems:

| | `remember` (existing) | `agentmemory-remember` (this skill) |
|---|---|---|
| Target | `.remember/remember.md` file | agentmemory long-term store (via `memory_save`) |
| Scope | Cross-*session* handoff, forward-looking, <20 lines | Durable, searchable insight/decision/pattern |
| Retrieval | Next session reads the file directly | Future `recall` / `memory_smart_search` |

**Plane A only:** a saved memory is a recall candidate, not canon. If what
you're saving is load-bearing (an architecture decision, a contract change),
promote it to an ADR or spec through the normal gate — don't treat this save
as sufficient on its own. Never save secrets, keys, or unredacted sensitive data.

## See also

- `recall`: retrieve what you save here (the pair to this skill).
- `forget`: remove a memory you saved by mistake.
- `remember`: the unrelated cross-session handoff-note skill — see table above.
- `lesson`, `memory-discipline`: upstream skills (behavioral rules from corrections;
  when to save unprompted), not carried in this corpus.

## Troubleshooting

See [TROUBLESHOOTING.md](TROUBLESHOOTING.md) if `memory_save` is not available.

## Provenance

Original skill: `rohitg00/agentmemory` plugin, `plugin/skills/remember` (v0.9.34, Apache-2.0; npm tarball sha256 `c1f71fa4…`, synced 2026-12-01 from v0.9.28). Renamed `agentmemory-remember` to avoid colliding with FLOSSI0ULLK's pre-existing `remember` handoff-note skill. Local changes: this naming note, and the before/after-calling checks plus the compressed-or-truncated WRONG line. They come from a 2026-07-26 incident in which an agent saved this skill's example as project knowledge. The cause was input truncation (an OmniRoute per-message token cap of about 2k), not the example itself (operator, 2026-12-01), so the checks target missing context, whatever removed it. Troubleshooting is the upstream per-skill `TROUBLESHOOTING.md` beside this file.
