---
name: agentmemory-remember
description: Save an insight, decision, or learning to agentmemory's long-term storage with searchable concept tags. Use when the user says "remember this in agentmemory", "save this to memory", "note that" (in a memory context), or wants to preserve knowledge for future sessions via the memory MCP.
argument-hint: "[what to remember]"
user-invocable: true
---

The user wants to save this to long-term memory: $ARGUMENTS

## Quick start

```text
memory_save {
  "project": "app",
  "content": "Rotate JWT refresh tokens on every use. Revoke the old token in auth/refresh.ts.",
  "concepts": "jwt-refresh-rotation, token-revocation, auth-flow",
  "files": "src/auth/refresh.ts"
}
```

On a successful daemon write, use `memory.id` to identify the saved record and
`memory.concepts` to report how it was tagged. An example ID is not a receipt.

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
3. Include only real file paths and, when available, the source observation
   IDs as an array in `sourceObservationIds`. For project knowledge, use the
   same stable `project` identifier that future searches will use.
4. Call `memory_save` with `content` and comma-separated `concepts` and `files`.
   Use `agentId` for the intended writer when relevant. A workspace uses
   `workspace_save` with its own token and message batch instead. Never move
   content between these stores without authorization.
5. Check the actual result. With `success: true` confirm the returned memory ID
   and tags. If the bridge returns `storage: "local"`, report the fallback
   warning. Confirm daemon state before retrying an uncertain write.
6. When correcting a fact, check `memory.supersedes` for the earlier ID.
   A `similarTo` hint means the older record may still be current. A changed
   sentence alone cannot guarantee replacement.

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

This skill is named `agentmemory-remember`, not bare `remember`. The name was
chosen when the corpus also carried a `remember` handoff-note skill, which was
removed on 2026-12-04 (the operator no longer uses it). The name is kept because
installed copies and cross-references use it.

**Plane A only:** a saved memory is a recall candidate, not canon. If what
you're saving is load-bearing (an architecture decision, a contract change),
promote it to an ADR or spec through the normal gate — don't treat this save
as sufficient on its own. Never save secrets, keys, or unredacted sensitive data.

## See also

- `recall`: retrieve what you save here (the pair to this skill).
- `forget`: remove a memory you saved by mistake.
- `lesson`, `memory-discipline`: upstream skills (behavioral rules from corrections;
  when to save unprompted), not carried in this corpus.

## Troubleshooting

See [TROUBLESHOOTING.md](TROUBLESHOOTING.md) if `memory_save` is not available.

## Provenance

Original skill: `rohitg00/agentmemory` plugin, `plugin/skills/remember` (v0.9.36, Apache-2.0; npm tarball sha256 `26b6262f…`, synced 2026-12-14 from v0.9.34, earlier 2026-12-01 from v0.9.28). Renamed `agentmemory-remember` to avoid colliding with FLOSSI0ULLK's pre-existing `remember` handoff-note skill. Local changes: this naming note, and the before/after-calling checks plus the compressed-or-truncated WRONG line. They come from a 2026-07-26 incident in which an agent saved this skill's example as project knowledge. The cause was input truncation (an OmniRoute per-message token cap of about 2k), not the example itself (operator, 2026-12-01), so the checks target missing context, whatever removed it. Troubleshooting is the upstream per-skill `TROUBLESHOOTING.md` beside this file.
