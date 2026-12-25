---
name: flossi0ullk-shared-surface
description: "Use when changing or extending the shared FLOSSI0ULLK agent surface: MCP servers, context manifests, skill manifests, materializers, or agent-native projections for Codex, Gemini, Claude-adjacent tooling, OpenCode, Hermes, or Grok."
---

# FLOSSI0ULLK Shared Surface

The shared surface is generated, not hand-curated per client.

## Core workflow

1. Edit canonical sources only:
   - `.mcp.json`
   - `FLOSS/shared-agent-surface.json`
   - `FLOSS/shared-context-surface.json`
   - `FLOSS/shared-skill-surface.json`
   - `FLOSS/shared-agent-memory-surface.json`
   - `FLOSS/skill-corpus/*`
   - `FLOSS/docs/agent-memory/*`
2. Regenerate native views with the single runner:
   - `python FLOSS/scripts/refresh_agent_surfaces.py`
   - Add `--include-user-scope` to also write `~/.codex/config.toml`, `~/.grok/*`, and the
     AppData Hermes home. A live Hermes gateway is refused, not clobbered.
   - `--only <step>` runs one step; `--list` names them. The six individual
     materializers still work standalone.
3. Run `python FLOSS/scripts/refresh_agent_surfaces.py --check` before stopping.
   A step reporting exit 1 under `--check` means drift **or** a step error —
   read that step's own output above the summary to tell them apart.
4. If a change affects multiple surfaces, update the plan doc and context pointers so future agents can discover it cheaply.
5. If a change touches filewatch, intake queues, or consolidation routing, also update:
   - `FLOSS/docs/superpowers/plans/2026-04-19-filewatch-metaharness.md`
   - `FLOSS/docs/specs/intake-event.spec.md`
   - `FLOSS/docs/specs/intake-event.schema.json`

## Rules

- Do not hand-edit generated projections when the canonical source can be changed instead.
- **`.mcp.json` is the single source of truth for MCP servers.** Never hand-edit a harness config (Codex, Hermes, OpenCode, Gemini, Vibe) — change `.mcp.json` and re-run the runner. Hand-editing is what produced the 2026-07-24 six-surface drift, after the propagator had been silently crashing for a week.
- **Materializers resolve the wrong root from a worktree.** They derive the workspace root as the script checkout's parent. From a worktree nested under `FLOSS/.worktrees/` or a sibling at the workspace root, the root is wrong and canonical sources may be absent.
  - From a worktree, run a materializer only with `--check` or `--dry-run`, never to write.
  - On reported DRIFT, read the path column before regenerating. Paths outside the expected workspace, or inside another checkout, mean wrong root, not drift.
  - The skill materializer takes `--workspace-root`; from a worktree, pass the real workspace root or stay in `--check`.
  - The memory materializer writes user scope only with `--include-user-scope` (checked 2026-12-01 in `scripts/materialize_shared_agent_memory.py`). It still treats a missing canonical source as zero entries, so never pass that flag from a checkout whose `docs/agent-memory/` is absent or partial.
- **Classify a file by its writer, not its label.** Before calling a file in a canonical folder a source, an export, or a projection, grep the materializers for a writer that targets it and byte-compare (`cmp`) a suspected projection against its siblings. Labels in planning documents drift, and decisions get gated on them.
- **`--check` from the real workspace cannot vouch for a branch:** it reads the primary checkout's corpus. To verify a corpus branch, use the throwaway-workspace recipe in `references/surface-map.md`. A projection reported DIVERGED is kept, not installed; report it as distinct from clean.
- **Find the delivery route before an upgrade, removal or trim** (obs 0071). List every copy of the skill with its route (account sync, user plugin, cloud plugin, project projection, user skill folder) and who can change it, and choose which copy to keep before touching anything. Re-read the live inventory when you execute, not when you plan. Example: Claude loads the superpowers skills from the plugin, so a corpus change does not reach Claude for them.
- **Harvest before overwrite** (obs 0061). Before any materializer write, run `--check` for that exact scope. For every path it would write or reports DIVERGED, diff the installed copy against the corpus, and bring installed-only content into the corpus, or record why not, first. Skills and harness-written rule files both count. The C04 preservation materializer keeps DIVERGED copies rather than overwriting them; it does not harvest them.
- **Read the whole `=== files ===` block before a write run** (obs 0088), and snapshot every path it reports, not only the files you edited.
- **Canary the load set before laying out instructions** (obs 0089). Before deciding where shared instructions and harness deltas live, establish with a fresh session from each harness's real launch path which files it loads together. Put shared text in exactly one file per load set; guard any delta in a shared file with "If running in X".
- **Behavioural gates are replayed before they are wired** (obs 0081). See `writing-plans`: rule as a function, replay over transcripts, trigger and false-block rates before the hook.
- **Hash-pinned records are not edited** (obs 0090). Before editing an existing file in a folder that holds manifests, preimages or sealed returns, search for its sha256 in that folder's `*.json`; if anything matches, write a new file.
- **Current projection safety** (obs 0063). The primary checkout runs the C04 preservation skill materializer (integrated from PR41 and C04 into `instruction-reset-2026-11-20`, `bf48912`); its `--check` reports ADOPT, INSTALL, UPDATE and KEEP-DIVERGED per target. It applies only INSTALL and ADOPT: every UPDATE becomes `UPDATE_DEFERRED` (a report, live bytes kept), so a corpus change does not reach installed copies through a write run until the C04 publication path lands (checked 2026-12-01, `scripts/materialize_shared_skill_surface.py` around lines 945-983).
- Keep shared surface changes additive and reversible.
- Prefer portable markdown and JSON manifests over agent-specific one-offs.
- Agent memory is shared-surface state: write durable learnings to `FLOSS/docs/agent-memory/`, then materialize projections. Do not treat Claude/Codex/Gemini private memory dirs as canonical.
- Runtime event queues under `.agent-surface/events/` are generated state, not the source of truth.

## References

Open only what you need:

- `references/surface-map.md`
