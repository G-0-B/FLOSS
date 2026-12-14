---
name: ad4m-mcp
description: Use when the user says ad4m. Query the MCP first.
version: 0.1.0
---

# AD4M MCP

## When to Use

Load when the user says ad4m, or says a handoff, note, or task is in ad4m. Do not load it for executor builds or coordination-room health checks unless they also named the MCP.

When the user says ad4m, they mean the flossiullk-ad4m MCP server. Not an executor checkout, not a docs tree, and not a directory whose name contains ad4m.

A tool name in the deferred catalog is not a live session. `auth_status` is the connection check.

## Pickup

1. Call `auth_status`. If it is not authenticated, say so and stop. Do not reconstruct the note from disk.
2. `list_perspectives`, then `describe_perspective` on the handoff perspective. Pass a `class_name` from that schema (`HandoffNote` when that class is present).
3. `instance_query` with a contains filter on the task words. Widen only if the count is zero. A large result comes back as one JSON line; extract each id and the first line of `text` before reading a body.
4. Keep notes whose `mentions` include this session's DID from `auth_status`. Drop notes addressed only to another harness.
5. A mention match is the harness DID, not this session. A waker-spawned CLI shares the DID. If this session was already on an older pickup, or the operator says the newer note was for the waker child, do not switch. Report the collision. Obey the newest bounded note only when this session was started for that note.
6. Do only the bounded action that note names. Return its ACK line in stdout. Do not write a graph receipt unless that note asks for one.

## Pitfalls

- Do not filesystem-search first when the user said the artifact is in ad4m. The MCP is the store.
- The coordination-room MCP and the ad4m-executor binary are different processes. A room health check or an executor checkout is not the handoff store.
- Do not treat a supplied hash in a note as a hash you recomputed.
- A mention of this session's DID is not proof the note is for this process. A waker-spawned session of the same harness shares the DID.

## Provenance

Written in Hermes (`%LOCALAPPDATA%/hermes/skills/flossi0ullk/ad4m-mcp`). Promoted to the FLOSS
corpus on 2026-12-14 at the operator's instruction (skill reconciliation). The only change: the
Hermes-specific waker note now names any harness.
