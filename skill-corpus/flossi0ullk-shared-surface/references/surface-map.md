# Shared Surface Map

## Canonical sources

- `.mcp.json`
- `FLOSS/shared-agent-surface.json`
- `FLOSS/shared-context-surface.json`
- `FLOSS/shared-skill-surface.json`
- `FLOSS/skill-corpus`

## Materializers

- `FLOSS/scripts/materialize_shared_context_surface.py`
- `FLOSS/scripts/materialize_shared_skill_surface.py`
- `FLOSS/scripts/materialize_shared_agent_surface.py`

## Generated views

- `.agent-surface/CONTEXT_POINTERS.md`
- `.agent-surface/context/CONTEXT_BOOTSTRAP.md`
- `.agent-surface/context/context-registry.json`
- `.agent-surface/skills/SKILL_INDEX.md`
- `.agent-surface/skills/skill-registry.json`
- `FLOSS/.mcp.json`
- `.gemini/settings.json`
- `opworkers/opencode.jsonc`
- `%USERPROFILE%/.codex/skills/flossi0ullk-*`

## Verifying a corpus branch (throwaway workspace)

Recorded from a 2026-10-12 session and re-checked against the C04 materializer on 2026-12-01. Never run it against the real workspace.

1. Check the branch out detached into a short path, `<ws>/FLOSS`, so that `<ws>` becomes the workspace root (or pass `--workspace-root <ws>`). Deep scratch paths can fail on Windows path-length limits.
2. Seed `<ws>/.claude/skills` and the other repo-scope targets from the real ones, plus a copy of `.mcp.json`.
3. Run `--check` at the base commit, run a write, re-check; then repeat at the branch. Comparing the two runs is what makes drift attributable to the branch.
   - Installed copies with legacy markers and no baseline report DIVERGED and are kept. They only become UPDATE after a write run at the base adopts them.
   - Copies that differ from the corpus only in line endings stay DIVERGED.
4. Never pass `--include-user-scope`.
5. Remove the worktree and the directory afterwards.
