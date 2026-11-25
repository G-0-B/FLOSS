"""Antigravity hook target: the `named_hook` payload shape.

Open items 40 and 45, step 1 (materializer session, 2026-11-24), from the
Antigravity AD4M-audit handoff. Antigravity's hooks file is not
`{"hooks": {...}}`. It is a top-level map of NAMED hooks, each with an
`enabled` flag and its events. PreToolUse and PostToolUse are matcher-grouped
(`[{"matcher", "hooks": [...]}]`); SessionStart, PreInvocation,
PostInvocation and Stop are flat lists of hook objects. Several named hooks
from different owners share one file. The user-scope
`~/.gemini/config/hooks.json` already carries Orca's `orca-status`.

So the target owns exactly one named key (`hook_name`), rebuilds that block
from the manifest, keeps every other key untouched, keeps an `enabled: false`
an operator set, and refuses (never deletes) a foreign entry found inside its
own block.
"""

from __future__ import annotations

import copy
import importlib.util
import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
MODULE_PATH = REPO_ROOT / "scripts" / "materialize_shared_hook_surface.py"
REAL_MANIFEST = REPO_ROOT / "shared-hook-surface.json"

NAME = "flossi0ullk-consensus-hooks"
ORCA_BLOCK = {
    "PreToolUse": [
        {
            "matcher": "*",
            "hooks": [{"type": "command", "command": "C:/x/.orca/antigravity-pre.cmd"}],
        }
    ],
    "Stop": [{"type": "command", "command": "C:/x/.orca/antigravity-stop.cmd"}],
}
FOREIGN = "C:/x/some-other-tool.exe"


def load_module():
    spec = importlib.util.spec_from_file_location(
        "materialize_shared_hook_surface_antigravity_test", MODULE_PATH
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def mod():
    return load_module()


@pytest.fixture()
def workspace(tmp_path: Path) -> Path:
    hooks_dir = tmp_path / "FLOSS" / "hooks"
    hooks_dir.mkdir(parents=True)
    for name in ("hook_pre_write.py", "hook_post_write.py", "session_start_inject.py"):
        (hooks_dir / name).write_text("# stub\n", encoding="utf-8")
    return tmp_path


def cmd(script: str) -> str:
    return f'"${{PYTHON}}" "${{FLOSS_HOOKS}}/{script}"'


def target(**extra) -> dict:
    cfg = {
        "enabled": True,
        "scope": "repo",
        "settings_path": ".agents/hooks.json",
        "payload_shape": "named_hook",
        "hook_name": NAME,
        "flat_events": ["SessionStart", "PreInvocation", "PostInvocation", "Stop"],
        "hooks": {
            "PreToolUse": [
                {
                    "matcher": "write_file|edit_file",
                    "hooks": [{"type": "command", "command": cmd("hook_pre_write.py")}],
                }
            ],
            "SessionStart": [
                {"hooks": [{"type": "command", "command": cmd("session_start_inject.py")}]}
            ],
        },
    }
    cfg.update(extra)
    return cfg


def manifest_for(cfg: dict) -> dict:
    return {
        "manifest_version": 1,
        "workspace_id": "t",
        "workspace_name": "t",
        "rules": [],
        "variables": {"PYTHON": "python", "FLOSS_HOOKS": "${WORKSPACE_ROOT}/FLOSS/hooks"},
        "hook_scripts": [
            "FLOSS/hooks/hook_pre_write.py",
            "FLOSS/hooks/hook_post_write.py",
            "FLOSS/hooks/session_start_inject.py",
        ],
        "targets": {"antigravity": cfg},
    }


def build(mod, workspace, existing, cfg=None):
    cfg = cfg or target()
    manifest = manifest_for(cfg)
    variables = mod.resolve_variables(manifest, workspace)
    tokens = mod.managed_command_tokens(manifest, workspace, variables)
    return mod.build_target_payload(existing, cfg, variables, tokens)


def test_named_block_is_written_and_other_named_hooks_are_untouched(mod, workspace):
    existing = {"orca-status": copy.deepcopy(ORCA_BLOCK)}
    payload = build(mod, workspace, existing)

    assert payload["orca-status"] == ORCA_BLOCK
    block = payload[NAME]
    assert block["enabled"] is True
    pre = block["PreToolUse"]
    assert pre[0]["matcher"] == "write_file|edit_file"
    assert pre[0]["hooks"][0]["type"] == "command"
    assert pre[0]["hooks"][0]["command"].endswith('hook_pre_write.py"')
    assert "hooks" not in payload, "Antigravity has no top-level `hooks` wrapper"


def test_flat_events_are_written_as_flat_hook_objects(mod, workspace):
    payload = build(mod, workspace, {})
    start = payload[NAME]["SessionStart"]
    assert len(start) == 1
    assert set(start[0]) == {"type", "command"}
    assert start[0]["command"].endswith('session_start_inject.py"')


def test_operator_disabled_block_stays_disabled(mod, workspace):
    stale = f'"python" "{workspace.as_posix()}/FLOSS/hooks/hook_pre_write.py"'
    existing = {
        NAME: {
            "enabled": False,
            "PreToolUse": [{"matcher": "x", "hooks": [{"type": "command", "command": stale}]}],
        }
    }
    payload = build(mod, workspace, existing)
    assert payload[NAME]["enabled"] is False
    assert payload[NAME]["PreToolUse"][0]["matcher"] == "write_file|edit_file"


def test_stale_owned_entries_in_the_block_are_replaced(mod, workspace):
    stale = '"C:/Python313/python.exe" "C:/old/FLOSS/hooks/hook_pre_write.py"'
    existing = {
        NAME: {
            "enabled": True,
            "PreToolUse": [{"matcher": "write_to_file", "hooks": [{"type": "command", "command": stale}]}],
            "PostToolUse": [{"matcher": "write_to_file", "hooks": [{"type": "command", "command": stale.replace("pre", "post")}]}],
        }
    }
    payload = build(mod, workspace, existing)
    assert "PostToolUse" not in payload[NAME], "an event the manifest drops is dropped"
    assert stale not in json.dumps(payload)


def test_foreign_entry_inside_the_block_is_refused(mod, workspace):
    existing = {
        NAME: {
            "enabled": True,
            "Stop": [{"type": "command", "command": FOREIGN}],
        }
    }
    with pytest.raises(mod.ForeignHooksInOwnedFile):
        build(mod, workspace, existing)


def test_materialize_refuses_before_writing_and_writes_cleanly_otherwise(mod, workspace):
    manifest_path = workspace / "shared-hook-surface.json"
    manifest_path.write_text(json.dumps(manifest_for(target())), encoding="utf-8")
    hooks_file = workspace / ".agents" / "hooks.json"
    hooks_file.parent.mkdir()
    out_dir = workspace / ".agent-surface" / "hooks"

    bad = json.dumps({NAME: {"enabled": True, "Stop": [{"type": "command", "command": FOREIGN}]}})
    hooks_file.write_text(bad, encoding="utf-8")
    results, drift = mod.materialize(workspace, manifest_path, out_dir, check=False, dry_run=False)
    assert drift and results and results[0].startswith("REFUSED"), results
    assert hooks_file.read_text(encoding="utf-8") == bad
    assert not out_dir.exists(), "nothing is written when a target is refused"

    hooks_file.write_text(json.dumps({"orca-status": ORCA_BLOCK}), encoding="utf-8")
    mod.materialize(workspace, manifest_path, out_dir, check=False, dry_run=False)
    written = json.loads(hooks_file.read_text(encoding="utf-8"))
    assert written["orca-status"] == ORCA_BLOCK and NAME in written
    results, drift = mod.materialize(workspace, manifest_path, out_dir, check=True, dry_run=False)
    assert f"CHECK OK {hooks_file}" in results and not drift, results


def test_named_hook_requires_a_hook_name(mod, workspace):
    cfg = target()
    del cfg["hook_name"]
    with pytest.raises(mod.HookSurfaceError, match="hook_name"):
        build(mod, workspace, {}, cfg)


def test_real_manifest_has_antigravity_and_no_retired_gemini_target():
    manifest = json.loads(REAL_MANIFEST.read_text(encoding="utf-8"))
    targets = manifest["targets"]
    assert "gemini" not in targets, "Gemini CLI was retired 2026-11-22"
    ag = targets["antigravity"]
    assert ag["settings_path"] == ".agents/hooks.json"
    assert ag["payload_shape"] == "named_hook"
    assert ag["hook_name"] == NAME
    assert ag.get("scope") == "repo"
    for event in ("PreToolUse", "PostToolUse"):
        matcher = ag["hooks"][event][0]["matcher"]
        for tool in (
            "write_file",
            "edit_file",
            "write_to_file",
            "replace_file_content",
            "multi_replace_file_content",
        ):
            assert tool in matcher.split("|"), (event, tool)
