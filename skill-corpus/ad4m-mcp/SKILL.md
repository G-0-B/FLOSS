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
3. `instance_query` accepts only `id`, `text`, and `mentions` filters (do NOT pass `filter.contains`, which is rejected as unknown, and `text` does not do substring matching). Fetch candidate notes without a `contains` filter (filtering by `mentions` or paging) and match task keywords client-side on each item's `id` and first line of `text` before reading a full body.
4. Keep notes whose `mentions` include this session's DID from `auth_status`. Drop notes addressed only to another harness.
5. A mention match is the harness DID, not this session. A waker-spawned CLI shares the DID. To disambiguate sibling sessions of the same harness, call `query_links(perspective_id, source=<note_base_uri>)` and check `floss-handoff://from-agent` and `floss-handoff://target-agent` (`literal:string:<FLOSS_AGENT_ID>`). If this session was already on an older pickup, or the operator says the newer note was for another session or the waker child, do not switch. Report the collision. Obey the newest bounded note only when this session was started for that note or `floss-handoff://target-agent` names this session's `FLOSS_AGENT_ID`.
6. Do only the bounded action that note names. Return its ACK line in stdout. Do not write a graph receipt unless that note asks for one.
7. When writing a `HandoffNote` via `instance_create` or structured `add_link` JSON, pass this session's `FLOSS_AGENT_ID` as `agent_id` (and optional `target_agent_id`) — accepted at top level or inside `properties` on `instance_create` so the Option A v2.1 bridge strips it before AD4M SHACL and auto-attaches `floss-handoff://from-agent` / `floss-handoff://target-agent` links.

## Pitfalls

- Do not filesystem-search first when the user said the artifact is in ad4m. The MCP is the store.
- The coordination-room MCP and the ad4m-executor binary are different processes. A room health check or an executor checkout is not the handoff store.
- Do not treat a supplied hash in a note as a hash you recomputed.
- A mention of this session's DID is not proof the note is for this process. A waker-spawned session of the same harness shares the DID; check `floss-handoff://from-agent` and `floss-handoff://target-agent` via `query_links`.
- MCP `instance_create` returns `base_uri` (`snake_case`, not `baseExpression`/`address`/`id`), and MCP `query_links` returns flat `{ source, predicate, target, timestamp, author }` objects (not nested `{ data: { ... } }`).

## Provenance

Written in Hermes (`%LOCALAPPDATA%/hermes/skills/flossi0ullk/ad4m-mcp`). Promoted to the FLOSS
corpus on 2026-12-14 at the operator's instruction (skill reconciliation). The only change: the
Hermes-specific waker note now names any harness.
