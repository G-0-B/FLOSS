# FLOSSI0ULLK Runtime Surfaces

```yaml
id: "flossi0ullk-runtime-surfaces"
version: "0.3.0"
kind: "operator_guide"
status: "Active"
updated: "2026-11-20"
truth_status: "Specified with partial implementation evidence"
evidence_sources:
  - "FLOSS/docs/architecture/METAHARNESS_OPERATING_MODEL.md"
  - "FLOSS/docs/specs/heartbeat-runtime-budget.spec.md"
  - "FLOSS/scripts/heartbeat.py"
  - "FLOSS/scripts/poll_high_roi_actions.py"
  - "FLOSS/scripts/heartbeat_slate.py"
  - "FLOSS/scripts/review_queue.py"
  - "FLOSS/packages/metacoordinator_mcp/"
  - "FLOSS/packages/activity_log/schema.py"
  - "FLOSS/packages/activity_log/provenance.py"
  - "FLOSS/docs/specs/provenance-packet.spec.md"
```

## What This Is

This is the operator map for the local FLOSSI0ULLK metaharness: the scripts,
MCP surfaces, logs, and generated projections that run around the project.

If you need the shortest human-first overview before operating anything, start
with `FLOSS/docs/architecture/OPERATOR_PRIMER.md`, then come back here for
commands and runtime inventory.

The short version:

- Canon lives in docs, specs, ADRs, and shared manifests.
- Runtime traces live under `.agent-surface/` and `~/.floss_agent/`.
- Heartbeat is a local composer, not an authority.
- Consensus gateway records claims/votes/decisions, but does not decide truth by itself.
- Provenance packets sign cross-agent handoffs before governed claims can bind.
- Generated projections are disposable; canonical sources are not.

## Emergency Controls

### Stop Heartbeat

Create:

```powershell
New-Item -Path C:\~shit\.agent-surface\heartbeat\STOP -Force
```

Heartbeat checks this file before every tick and between work items.

### Resume Heartbeat

Delete:

```powershell
Remove-Item -LiteralPath C:\~shit\.agent-surface\heartbeat\STOP
```

Only resume after `FLOSS/docs/specs/heartbeat-runtime-budget.spec.md` still
matches the intended budget posture.

### Inspect Current State

```powershell
Get-Content C:\~shit\.agent-surface\context\RESUMPTION.md
Get-Content C:\~shit\.agent-surface\heartbeat\daily_state.json
Get-Content C:\~shit\.agent-surface\heartbeat\poll_state.json
Get-Content C:\~shit\.agent-surface\heartbeat\ticks.log -Tail 40
Get-Content C:\~shit\.agent-surface\activity.jsonl -Tail 20
python C:\~shit\FLOSS\scripts\audit_provenance_packets.py
```

## Runtime Inventory

| Surface | Entry Point | Cost | Output | Canonical Spec / Doc |
|---|---|---:|---|---|
| Heartbeat composer | `FLOSS/scripts/heartbeat.py` | Mixed | `.agent-surface/heartbeat/`, `.agent-surface/context/RESUMPTION.md` | `docs/specs/heartbeat-runtime-budget.spec.md` |
| Dynamic poll slate | `FLOSS/scripts/heartbeat_slate.py` | Local | `.agent-surface/heartbeat/next_slate.json` | `docs/architecture/METAHARNESS_OPERATING_MODEL.md` |
| High-ROI poll | `FLOSS/scripts/poll_high_roi_actions.py` | Voter calls | `.agent-surface/polls/`, source-chain claims | `docs/specs/heartbeat-runtime-budget.spec.md`, ADR-10 |
| Consensus gateway | `FLOSS/packages/metacoordinator_mcp/` | Voter calls | `~/.floss_agent/cells/.../source_chain/` | ADR-10 / `ADR-MCP-ORCHESTRATOR` |
| Coordination room | `FLOSS/packages/coordination_room/` + `flossiullk-coordination-room` MCP (`127.0.0.1:7334`) | Local | `.agent-surface/rooms/default/events.jsonl` | `docs/specs/coordination-room.spec.md` — file-claim router; start or stop with the daemon launchers' `-Only room` switch. Add `-DryRun` to preview. |
| Reasoning ensemble | `FLOSS/packages/reasoning_ensemble/` + `flossiullk-reasoning-ensemble` MCP | Local/LLM calls | `.agent-surface/reasoning/` | `docs/specs/reasoning-ensemble-{router,synthesizer,mcp}.spec.md` |
| Activity log | `FLOSS/packages/activity_log/schema.py` | Local | `.agent-surface/activity.jsonl` | `docs/research/2026-05-18-metaharness-unification.md` |
| Provenance packets | `FLOSS/packages/activity_log/provenance.py`, `FLOSS/scripts/audit_provenance_packets.py` | Local | `.agent-surface/provenance/` | `docs/specs/provenance-packet.spec.md` |
| Review queue | `FLOSS/scripts/review_queue.py` | Local | read-only rollup | `docs/architecture/METAHARNESS_OPERATING_MODEL.md` |
| Shared context | `FLOSS/scripts/materialize_shared_context_surface.py` | Local | `.agent-surface/context/CONTEXT_L0.md`, `CONTEXT_L1.md` | `shared-context-surface.json` |
| Shared skills | `FLOSS/scripts/materialize_shared_skill_surface.py` | Local | Codex/Claude/OpenCode/Hermes/Grok skills | `shared-skill-surface.json` |
| Shared memory | `FLOSS/scripts/materialize_shared_agent_memory.py` | Local | `FLOSS/docs/agent-memory/`, `.agent-surface/memory/` | `shared-agent-memory-surface.json` |
| AI/harness roster | `FLOSS/scripts/materialize_shared_ai_roster.py` | Local | `.agent-surface/harness/AI_ROSTER.md`, `ai-roster.json`, `HARNESS_UPDATE_PACKET.md` | `shared-ai-roster-surface.json` |
| Intake watcher | `FLOSS/scripts/watch_intake.py` | Local | `.agent-surface/events/incoming/` | `docs/architecture/METAHARNESS_OPERATING_MODEL.md` (overlap-dedup + backpressure guard landed 2026-07-07) |
| Intake processor | `FLOSS/scripts/process_intake_events.py` | Local | `.agent-surface/events/processed/`, `queue-summary.json` | `docs/architecture/METAHARNESS_OPERATING_MODEL.md` |
| Autonomous synthesis | `FLOSS/scripts/autonomous_synthesis_loop.py` | LLM calls | `docs/knowledge_log/staging/` (Plane A; `--commit` human-gated) | `docs/architecture/METAHARNESS_OPERATING_MODEL.md` |
| Spec gate | `FLOSS/scripts/spec_gate.py` | Local | `docs/specs/spec-registry.json` (fail-closed `--check`) | `docs/specs/spec-gate.spec.md` |

## Agent-Surface Materializers

**Read this before hand-editing any agent config file.** Most of them are
generated, and an edit to a generated file is silently reverted the next time
anyone regenerates. Policy lives in-repo as JSON manifests;
`FLOSS/scripts/refresh_agent_surfaces.py` projects it into each harness's
native format in six steps, in this order:

| Step | Script | Canonical source |
|---|---|---|
| `agent-surface` | `materialize_shared_agent_surface.py` | `shared-agent-surface.json` (MCP registry, context pointers) |
| `context` | `materialize_shared_context_surface.py` | `shared-context-surface.json` |
| `skill` | `materialize_shared_skill_surface.py` | `shared-skill-surface.json` |
| `agent-memory` | `materialize_shared_agent_memory.py` | `shared-agent-memory-surface.json` + `docs/agent-memory/` |
| `hook` | `materialize_shared_hook_surface.py` | `shared-hook-surface.json` |
| `ai-roster` | `materialize_shared_ai_roster.py` | `shared-ai-roster-surface.json` |

**`agent-surface` is not one step.** It also calls the roster and memory
materializers, so running it alone also rewrites `.agent-surface/harness/*` and
the agent-memory outputs listed below.

Hook targets: `claude`, `claude_user`, `codex`, `hermes_user`, `opencode`,
`grok`, `grok_user`, `antigravity`. The `gemini` target was removed on
2026-11-24 (Gemini CLI retired 2026-11-22); `.gemini/settings.json` is no
longer managed. On 2026-11-25 the `gemini` skill target and the `gemini` and
`vibe` agent-surface targets went too (Vibe retired the same day), so
`.gemini/skills/`, `.vibe/`, `vibe-floss.ps1` and
`.agent-surface/VIBE_STARTUP.md` keep their last contents and are no longer
refreshed. Antigravity's targets also live under `~/.gemini/` and are kept.
Not every harness supports every event: Hermes has only
`PreToolUse`/`PostToolUse`. `opencode` writes no config file. Its target
declares `surface: "plugin"`, and `.opencode/plugins/floss-write-hooks.ts`
reads the manifest at runtime; the materializer only checks that the plugin
file exists.

`antigravity` writes `.agents/hooks.json` with `payload_shape: "named_hook"`.
Antigravity's file is a top-level map of named hooks with no `hooks` wrapper;
the target owns only the key in `hook_name` and keeps every other named hook.
Events listed in `flat_events` (SessionStart, PreInvocation, PostInvocation,
Stop) are written as flat hook-object lists. The hook scripts now handle
Antigravity 2.0's capitalized `Path`/`Content`/`Target`/`Replacement` and
`hookEventName` inputs plus native stdout contracts keyed on
`--surface antigravity` (`{"decision": "allow"|"deny"}` on `PreToolUse`, `{}` on
`PostToolUse`, `{"injectSteps": ...}` on `SessionStart`). The `antigravity`
target passes `--stdout-json --surface antigravity` to both write hooks and runs
`session_start_inject.py --surface antigravity` on `SessionStart`. There is no
user-scope `antigravity_user` target for `~/.gemini/config/hooks.json`.

**Every FLOSS hook registration declares its harness with `--surface`**
(since 2026-11-25): `claude_user` → `claude-code` (the label
`hook_post_write.py` infers for Claude's Write/Edit), `codex` → `codex`,
`hermes_user` → `hermes`, `grok`/`grok_user` → `grok`, `antigravity` →
`antigravity`. The pre hook builds the claim identity as
`<surface>-<session id>` and, with no surface, refuses every write inside a
FLOSS checkout (`E_AGENT_ID_MISSING`). The hooks run from the primary checkout
while the flags reach a harness only through a write run, so the hook code
and a write run that carries these flags must land together.
`scripts/tests/test_hook_surface_flags.py` pins the mapping.

The `claude` (project) hook target is **deliberately empty**; every FLOSS hook
lives in `claude_user`. Claude Code merges user and project hooks, so a hook
declared in both fires twice, and `hook_post_write` would write duplicate
consensus Claims. "Project hooks aren't firing" is the designed state. Look in
`~/.claude/settings.json`, with the hook log at `$HOME/.floss_agent/hook.log`.

**Hooks the materializer does not own are kept (since 2026-11-24).** Within a
managed event, only FLOSS-owned entries are replaced: an entry is owned when
its command references a manifest `hook_scripts` path or equals a command the
target renders. Other tools' hooks, such as Orca's in `~/.claude/settings.json`,
stay where they are. This applies to the JSON, YAML (Hermes) and TOML (Grok
user) targets. An empty array clears only the owned entries. A
`payload_shape: "hooks_only"` file (`.codex/hooks.json`,
`.grok/hooks/flossi0ullk.json`) is rebuilt from the manifest alone, so a
foreign entry found there is `REFUSED` before anything is written. `--check`
still prints only DRIFT or OK, so before a user-scope write, diff the planned
payload rather than trusting the DRIFT line.

### Write scope: what `--include-user-scope` does and does not cover

- **Repo scope** writes inside the workspace: `.claude/settings.json`,
  `.codex/hooks.json`, `.agents/hooks.json`, `.agent-surface/**`.
- **User scope** targets write machine-wide files outside any diff. They are
  skipped unless `--include-user-scope` is passed: `claude_user`,
  `hermes_user`, codex and antigravity user configs, and user skill
  directories, and the Claude memory directory under `~/.claude/projects/`
  (`memory_dir`, declared `"scope": "user"` in `shared-agent-memory-surface.json`).
  The flag reaches the `agent-surface`, `agent-memory`, `hook` and `skill` steps
  (`USER_SCOPE_STEPS` in `refresh_agent_surfaces.py`). Treat it as an operator
  decision.
- **The memory directory was ungated until 2026-11-20.** Before that, every
  write-mode run rewrote it, flag or not, and dropped hand-added lines. It is
  now skipped and named without the flag. A repo-scope declaration that
  resolves outside the workspace fails closed. With the flag, `--check` prints
  a `WARN` naming any index line a write would drop. Promote memories into
  `docs/agent-memory/`; never edit the projection.
- **Refusals exit non-zero in every mode:**
  - A user config that cannot be parsed refuses only that target, and the run
    keeps listing the rest. Seen live: `tomlkit` 0.15.0 rejects a valid
    `~/.codex/config.toml`, so `codex_user` is reported as `REFUSED`.
  - Skill projections follow the C04 preservation contract (integrated
    2026-11-20 from the C04 main port, draft PR G-0-B/FLOSS#78, itself ported
    from PR41). The rule (operator, 2026-09-29): a skill changed where it is
    installed is never overwritten. Each marker records a per-file sha256
    baseline:
    - `UPDATE`: only the shared base moved, so the copy is updated.
    - `EVOLVED`: the harness changed it. It is kept and surfaced as `KEEP`.
    - `CONFLICT`: both sides changed. It is kept.
    - `DIVERGED`: there is no baseline. It is kept.

    Only projections whose marker names this workspace are written. New
    copies are prepared privately and published without clobbering
    (`scripts/skill_projection_staging.py`). Deferred work prints
    `UPDATE_DEFERRED` or `PRUNE_DEFERRED` and exits non-zero.

The runner ends with a `=== files ===` block: every target the run would write
(or wrote) across all steps, plus everything skipped, refused or warned about.
Read that block and the steps above it in full, and back up every listed path
before a write run.

```powershell
C:\Python313\python.exe C:\~shit\FLOSS\scripts\refresh_agent_surfaces.py --check   # report drift, write nothing
C:\Python313\python.exe C:\~shit\FLOSS\scripts\refresh_agent_surfaces.py           # all six steps, repo scope only
```

`--workspace-root` now controls the memory and skill steps' output folders. A
disposable copy still writes the real `.agent-surface/context/` and
`.agent-surface/hooks/` folders, because those two steps' default output
folders are not yet derived from `--workspace-root`.

The root instruction files are **not** materialized. `CLAUDE.md` and `AGENTS.md`
carry a verbatim copy of `INSTRUCTIONS_distilled_superceding_all_prior.md`.
Antigravity reads the core from `AGENTS.md`, so
`.agents/rules/antigravity-operating-procedure.md` holds only Antigravity's own
delta. `C:\~shit\.agent-surface\tools\sync_instruction_core.py --check` keeps the
copies in sync and checks that the delta keeps its required content and carries
no core text (this tool is local to the operator workspace, not part of this
repository).

## Token-Budget Rules

The heartbeat bug fixed on 2026-05-19 was simple: high-diversity polls ran too
often even when the slate had not changed.

Current rules:

- routine heartbeat polls use `balanced`;
- `heartbeat` voter-profile alias resolves to `balanced`;
- `poll_high_roi_actions.py` defaults to `balanced`;
- `diverse-max` is opt-in or slow periodic confirmation only;
- unchanged high-ROI slates are skipped until `FLOSS_HEARTBEAT_CONFIRM_INTERVAL_TICKS` elapses;
- poll round accounting parses actual ranked results when possible.
- autonomous synthesis is skipped when staged drafts already meet
  `FLOSS_SYNTHESIS_STAGING_CAP`.

Useful overrides:

```powershell
$env:FLOSS_HEARTBEAT_DISABLE_POLLS = "1"
$env:FLOSS_HEARTBEAT_PROFILE = "balanced"
$env:FLOSS_HEARTBEAT_WIDE_PROFILE = "diverse-max"
$env:FLOSS_HEARTBEAT_WIDE_INTERVAL_TICKS = "72"
$env:FLOSS_HEARTBEAT_CONFIRM_INTERVAL_TICKS = "72"
$env:FLOSS_DAILY_ROUND_CAP = "40"
$env:FLOSS_HEARTBEAT_DISABLE_SYNTHESIS = "1"
$env:FLOSS_SYNTHESIS_STAGING_CAP = "25"
```

## SDD Discipline

When changing a runtime surface:

1. Write or update a spec in `FLOSS/docs/specs/`.
2. Add a failing test for the behavior.
3. Change the runtime code.
4. Run focused tests first, then the relevant broader slice.
5. Append durable provenance to `.agent-surface/activity.jsonl` or the working todo.
6. Update this guide if an operator would need to know the change exists.

## Common Commands

Read the operator primer:

```powershell
Get-Content C:\~shit\FLOSS\docs\architecture\OPERATOR_PRIMER.md
```

Run heartbeat once without doing work if STOP is present:

```powershell
python C:\~shit\FLOSS\scripts\heartbeat.py --once
```

Preview the current review queue:

```powershell
python C:\~shit\FLOSS\scripts\review_queue.py --limit 20
```

Audit provenance packets:

```powershell
python C:\~shit\FLOSS\scripts\audit_provenance_packets.py
python C:\~shit\FLOSS\scripts\audit_provenance_packets.py --json
```

Check shared projections:

```powershell
python C:\~shit\FLOSS\scripts\materialize_shared_context_surface.py --workspace-root C:\~shit --check
python C:\~shit\FLOSS\scripts\materialize_shared_skill_surface.py --workspace-root C:\~shit --check
python C:\~shit\FLOSS\scripts\materialize_shared_agent_memory.py --workspace-root C:\~shit --check
python C:\~shit\FLOSS\scripts\materialize_shared_ai_roster.py --workspace-root C:\~shit --check
python C:\~shit\FLOSS\scripts\materialize_shared_agent_surface.py --workspace-root C:\~shit --check
```

Run the token-budget tests:

```powershell
cd C:\~shit\FLOSS
python -m pytest scripts\tests\test_heartbeat_budget.py packages\metacoordinator_mcp\tests\test_voters.py -q
```

## Promotion Boundary

Runtime output is not canon by default.

- `.agent-surface/heartbeat/` is operational state.
- `.agent-surface/polls/` is evidence and review material.
- `.agent-surface/activity.jsonl` is durable provenance.
- `.agent-surface/provenance/` is signed Plane A packet evidence.
- `~/.floss_agent/.../source_chain/` is local source-chain evidence.
- Canon changes still require doc/spec/ADR updates and, when load-bearing, consensus claims.


## Exclusive Git-REF Claim Enforcement (coordination-v1)

File, branch, and worktree exclusive write claims live in Git refs under `refs/agent-claims/<kind>/<encoded-id>` (atomic expected-old CAS via `FLOSS/scripts/coord_claim.py`, schema `FLOSS/docs/specs/coordination-claims.schema.json`), enforced fail-closed in `FLOSS/hooks/hook_pre_write.py`.

- **`FLOSS_AGENT_ID`** (required inside any FLOSS checkout): unique per-session caller identity inherited by the harness process/session or derived per-harness. Resolution order in `FLOSS/hooks/hook_pre_write.py`:
  1. Explicit `FLOSS_AGENT_ID` env var (always wins).
  2. `<harness>-<session_id>` when `--harness <name>` / `--surface <name>` (validated against `KNOWN_SURFACES`: `antigravity`, `claude`, `claude-code`, `codex`, `grok`, `hermes`, `opencode`; unknown, conflicting, or malformed flags fail closed) or `FLOSS_HARNESS_NAME` is set and hook stdin carries a valid durable session key (`session_id`, `sessionId`, `conversation_id`, or `conversationId`; `tool_use_id`/`toolUseId` is never accepted for identity).
  3. Otherwise fail closed inside any FLOSS checkout (exit `2` + `decision: deny` on `--surface antigravity` or `permissionDecision: deny` elsewhere, with `E_AGENT_ID_MISSING`).
- **Symmetry helpers:** `FLOSS/hooks/session_start_inject.py` resolves the same ID (defaulting harness to `claude` when `CLAUDE_ENV_FILE` is set unless overridden), writes `export FLOSS_AGENT_ID='<agent_id>'` into `CLAUDE_ENV_FILE` idempotently when safe, and renders `## Coordination identity` in `additionalContext` (or `injectSteps` when `--surface antigravity`). `FLOSS/scripts/coord_claim.py` (`resolve_default_holder()`) defaults from `FLOSS_AGENT_ID`, falling back to `grok-<GROK_SESSION_ID>` when unset.
- **`FLOSS_CLAIM_FORCE_LIST`** (optional): comma-separated allowlist of actor IDs permitted to run `force_drop(..., force=True)` before `2 * ttl`. Empty/unset means only the current holder may force-drop before `2 * ttl`.
- **Default TTLs:** `3600` seconds (1h) for `path` claims; `14400` seconds (4h) for `branch` and `worktree` claims. Silent expiry before `2 * ttl` is prohibited.
- **Audit log:** `.agent-surface/coord/claims.jsonl` (workspace root) records `force_drop`, `force_drop_denied`, and `E_CLAIM_DATA` events.
- **CLI:** `C:\Python313\python.exe FLOSS/scripts/coord_claim.py [--repo-root <path>] {claim|release|force-drop|list}`. With `--repo-root` set to the FLOSS repo, a relative path is read relative to that repo, so `FLOSS/.untracked/x` claims a nonexistent `floss/.untracked/x`; pass an absolute path.

### Trust boundary of claims

Claims coordinate **honest agents**: sessions that want to stay out of each other's files and stop when told a file is taken. They are not a security control against an agent or process that intends to write anyway, and nothing here should be read as one. Enforcement has three layers, and only the first is a hard refusal:

1. **File-write tools** (`Write`, `Edit`, `apply_patch`, `write_file`, `search_replace`, ...): `hook_pre_write.py` refuses a write to a file claimed by someone else, fail-closed. This holds only where the harness honours the refusal: a hook's exit `2` must reach the harness unchanged (Codex and Grok run hooks through PowerShell, which turns exit `2` into `1`, so their commands carry `; exit $LASTEXITCODE` or `--stdout-json`; canaries 2, 4 and 5, 2026-11-27 to 2026-11-30).
2. **Shell commands** (`hook_session_guards.py --mode shell-claims`, PreToolUse on shell tools): a command that names a file claimed by someone else next to a write verb (`write_text`, `Set-Content`, `>`, `rm`, ...) is refused **once** with the holder's name; the identical repeat is allowed, because naming a file is not proof of writing it. A write whose path is hidden (a variable, a relative path after `cd`, a script file) is not seen here.
3. **After any shell command** (`--mode shell-claims-after`, PostToolUse): if a file claimed by someone else changed during the call, the caller is told and asked to undo its own change. Nothing is reverted, because a hook cannot tell the caller's write from the holder's own concurrent write; an automatic revert would clobber the holder.

OS file locks cannot replace this: a claim must outlive every process that writes (agents write through short-lived child processes), and an OS lock is released when its process exits (see `docs/specs/file-locking.spec.md`, Surface B).
