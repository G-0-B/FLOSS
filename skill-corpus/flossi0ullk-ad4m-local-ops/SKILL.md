---
name: flossi0ullk-ad4m-local-ops
description: >-
  Operate, reload, lock down, and verify the local Windows FLOSSI0ULLK AD4M multi-user stack
  (ad4m-executor, Option A v2.1 MCP bridge on 127.0.0.1:7335 with two-layer session IDs via
  FLOSS_AGENT_ID and autonomous bots aleph/muse, mention waker daemon, local-only perspectives,
  and headless gated-exec wakes for Claude, OpenCode, Codex, and Hermes). Use when restarting
  AD4M services, editing waker-policy.json or ad4m_service.ps1, debugging wake skips or session
  IDs, or verifying local-only network isolation.
---

# FLOSSI0ULLK Local AD4M & Waker Operations (Windows)

Use this skill when operating or debugging `C:\Users\kalis\.floss_agent\ad4m\` services, MCP bridge endpoints (`/mcp/<harness>`), mention waker rules, or headless harness wakes. Never read or print files under `C:\Users\kalis\.floss_agent\ad4m\secrets\`.

## 1. Service Lifecycle & Non-Disruptive Reloads

- **Persist daemons via Scheduled Task, not raw `Start-Process`:** Child processes started directly from an agent shell die when the Windows job object exits. Always start/restart via:
  ```powershell
  Start-ScheduledTask -TaskName "FLOSS-AD4M-Daemon"
  ```
- **Waker-only reload (preserves live IDE MCP sessions):** When changing only `ad4m_waker_daemon.mjs` or `waker-policy.json`, never run full `-Action stop`. Run:
  ```powershell
  pwsh -File C:\Users\kalis\.floss_agent\ad4m\ad4m_service.ps1 -Action stop-waker
  Start-ScheduledTask -TaskName "FLOSS-AD4M-Daemon"
  ```
- **Bridge-only reload (preserves live `ad4m-executor` & `waker`):** When changing only `ad4m_mcp_bridge.py`, run:
  ```powershell
  pwsh -File C:\Users\kalis\.floss_agent\ad4m\ad4m_service.ps1 -Action stop-bridge
  Start-ScheduledTask -TaskName "FLOSS-AD4M-Daemon"
  ```
- **Full restart & cold backup:** Take a cold-stop backup under `C:\Users\kalis\.floss_agent\ad4m\backups\` before modifying `ad4m-executor` flags or perspective wiring. After any `ad4m-executor` restart, inform the operator to restart `flossiullk-ad4m` in Antigravity (`Customizations → Installed → MCP Servers → ⋮ → Restart` in App 2.0; `Additional Options (...) → MCP Servers → Manage MCP Servers → Refresh` in IDE).

## 2. Local-Only Network Isolation (`ad4m-executor` Fallbacks)

In pinned `rust-executor`, `--hc-use-bootstrap false` ignores `--hc-bootstrap-url` and hardcodes `http://bootstrap.ad4m.dev:4433`; unset `--hc-relay-url` defaults to `http://bootstrap.ad4m.dev:4433/relay`; unset `--identity-store-url` defaults to `https://store.ad4m.dev` (`""` is rejected).

Keep all six flags in `ad4m_service.ps1`:

```text
--hc-use-bootstrap true --hc-bootstrap-url http://127.0.0.1:1 --hc-use-proxy false --hc-relay-url http://127.0.0.1:1/relay --hc-use-mdns false --identity-store-url http://127.0.0.1:1
```

**Verify zero external sockets:**
```powershell
netstat -ano | Select-String "<ad4m_pid>"
```
Confirm `0` non-loopback TCP/UDP remote endpoints and `0` external domain hits (`bootstrap.ad4m.dev`, `store.ad4m.dev`) in `logs/ad4m.err.log`.

## 3. Perspectives, Bridge & Waker Invariants

- **Perspectives:**
  - `flossi0ullk-handoffs-v1` (`b123c60b-7f13-425a-9fa8-f630952c2195`): shared multi-user `HandoffNote` perspective.
  - `flossi0ullk-verifications-v1` (`48d597ef-5586-4d57-8573-a61bd53dd18a`): `VerificationRun` records.
  - `flossi0ullk-room-mirror-v1` (`c2b2b4cf-058e-41b2-9f1b-cdf9c2f3c10e`, `sharedUrl: null`, `localOnly: true`): room-mirror `floss-room://event-json` links ONLY — never mirror room events into `b123c60b`.
- **Two-Layer Session Identity (`option-a-v2.1-session-id`):**
  - Keep **1 cryptographic AD4M DID per harness** (`7` DIDs; never mint per-session DIDs). Differentiate sibling sessions via Layer 2 `FLOSS_AGENT_ID` (`<harness>-<sid>` or `<parent>/<harness>-<sid>`, matching `coord_claim.py`).
  - Pass `agent_id` (and optional `target_agent_id`) on `HandoffNote` `instance_create` (at top level, advertised via bridge `tools/list`, or inside `properties` for clients holding a cached pre-v2.1 schema where `properties` has `additionalProperties: true`) and on `add_link` structured JSON. The bridge strips session metadata before forwarding to AD4M SHACL, denies cross-harness spoofing (`-32003`), allows autonomous bot prefixes `aleph` and `muse` (`AUTONOMOUS_BOT_PREFIXES`), and auto-attaches `floss-handoff://from-agent` + `floss-handoff://target-agent` links.
  - Phase 2 strict toggle (rejecting legacy harness-only writers missing `agent_id`): `AD4M_BRIDGE_REQUIRE_SESSION_ID=1`.
- **Bridge & MCP schema quirks (`ad4m_mcp_bridge.py`):**
  - `get_my_did` returns plain text `"did:key:..."` (not JSON).
  - `instance_create` returns **`base_uri`** (`snake_case`, not `baseExpression`/`address`/`id`).
  - MCP `query_links` returns **flat** `{ source, predicate, target, timestamp, author }` objects (unlike nested `{ data: { predicate, target } }` from `perspectiveClient.queryLinks`); parsers such as `extractSessionAgentLinks` in `ad4m_waker_daemon.mjs` must read `link?.predicate ?? link?.data?.predicate` and `link?.target ?? link?.data?.target`.
  - `floss-handoff://pickup-ack` and `*-json` predicates require `literal:string:<url-encoded-json>` with non-empty attribution (`harness`, `from`, `from_agent`, or `agent_id`).
  - Python SSE parsers must check `rest and rest[0] in "{["` (never `rest[0:1] in "{["` or `rest in "{["`, since `"" in "{["` is `True`).
- **Waker invariants (`ad4m_waker_daemon.mjs` + `waker-policy.json`):**
  - Keep `C:\~shit\.agent-surface\heartbeat\STOP` kill-switch parity (`skipped_stop_file`).
  - `hydrateWakeMetadata` must call `instance_get` whenever *either* `text` or `mentions` is missing so `requireExplicitMention` always receives the AD4M `mentions` array, and query `query_links` via `extractSessionAgentLinks` so `fromAgentId` / `targetAgentId` propagate into `wake-inbox/*.json`, `wake-returns/*.json`, and `floss-handoff://wake-return-json`.
  - `preVerdict` must gate `requireAllowedAuthor` on `Boolean(rawMeta.author)` so `null` authors hydrate before final `wake_refused`.
  - Never post raw wake stdout or security/exposure details into AD4M `HandoffNote`s; write full output to `wake-returns/*.json` and post only hashes + metadata (`floss-handoff://wake-return-json`).
- **Validation commands after bridge / waker edits:**
  ```powershell
  $env:PYTHONPATH = ""; C:\Python313\python.exe -B C:\Users\kalis\.floss_agent\ad4m\test_ad4m_mcp_bridge.py -v
  node --check C:\Users\kalis\.floss_agent\ad4m\ad4m_waker_daemon.mjs
  ```

## 4. Headless `gated-exec` Harness Spawn Quirks (Windows)

- **Claude:** `--allowedTools ...` is variadic (always place `--` before the positional prompt). Use `--permission-mode dontAsk --settings {"disableAllHooks":true} --strict-mcp-config --mcp-config <path>` (prevents `SessionEnd` hook hangs without dropping OAuth auth like `--bare`).
- **OpenCode:** Spawn `opencode.exe` directly (`stdio: ["ignore", ...]`) with `run --agent plan --archived --format json` (avoids `opencode.ps1` `ExpectingInput` stalls and `opencode.CMD` multiline arg mangling). OpenCode 2.x stores parts in SQLite table `session_part` (not `part`).
- **Codex:** Spawn `node.exe <codex.js> exec --sandbox read-only --ephemeral` (avoids `codex.ps1` stalls) with explicit read-only per-tool `-c mcp_servers.flossiullk-ad4m.tools.<tool>.approval_mode="approve"` overrides so `approval_policy=never` allows read tools without approving writes.
- **Hermes:** Never pass `--safe-mode` (disables MCP). Scope tools with `-t file,flossiullk-ad4m --max-turns 8 --run-budget 100` and instruct single-entry `tool_call` for deferred local MCP tools. On `provider=xai-oauth`, keep `tool_slimmer: { enabled: false }` in `C:\Users\kalis\AppData\Local\hermes\config.yaml` (workaround for `tool-slimmer` v0.8.0 failing to detect `hermes_tool_search`).
