"""The hook materializer must not delete hooks it does not own.

Regression cover for open item 35 (materializer session, 2026-11-24), first
reported by the Antigravity AD4M-audit session and in Muse's batch 2 (item 43a).

`merge_hook_payload` replaced each managed event's whole array
(`merged_hooks[event_name] = definitions`). The live user-scope Claude settings
carry a third-party hook (Orca's `orca-agent-hook.exe claude`) on 16 events, 9
of which the `claude_user` target also manages. A `--include-user-scope` write
would have deleted those 9 entries, and `--check` reported the deletion only as
"DRIFT". The YAML (Hermes) and TOML (Grok user) paths had the same whole-event
replacement.

The merge is now entry-level. A hook entry is FLOSS-owned when its command
references a manifest `hook_scripts` path (resolved, or the workspace-relative
spelling, which also catches a stale copy from another checkout) or equals a
command the target renders. Owned entries are replaced; every other entry is
kept, in place. An explicit empty array still clears the owned entries, which
the repo-scope `claude` target relies on to stop double-fired Claims.

`payload_shape: "hooks_only"` files are rebuilt from the manifest alone, by
design. They now refuse, instead of silently dropping, a foreign entry found in
the existing file.
"""

from __future__ import annotations

import copy
import importlib.util
import io
import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
MODULE_PATH = REPO_ROOT / "scripts" / "materialize_shared_hook_surface.py"

ORCA = "C:/Users/someone/.orca/agent-hooks/orca-agent-hook.exe claude"
OLD_FLOSS_PRE = '"C:/Python313/python.exe" "C:/elsewhere/FLOSS/hooks/hook_pre_write.py"'


def load_module():
    spec = importlib.util.spec_from_file_location(
        "materialize_shared_hook_surface_foreign_test", MODULE_PATH
    )
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module")
def mod():
    return load_module()


def group(command: str, matcher: str | None = None) -> dict:
    entry: dict = {"hooks": [{"type": "command", "command": command}]}
    if matcher is not None:
        entry["matcher"] = matcher
    return entry


def commands(entries: list) -> list[str]:
    out: list[str] = []
    for entry in entries:
        if "hooks" in entry:
            out.extend(h["command"] for h in entry["hooks"])
        else:
            out.append(entry["command"])
    return out


@pytest.fixture()
def workspace(tmp_path: Path) -> Path:
    hooks_dir = tmp_path / "FLOSS" / "hooks"
    hooks_dir.mkdir(parents=True)
    for name in ("hook_pre_write.py", "session_start_inject.py"):
        (hooks_dir / name).write_text("# stub\n", encoding="utf-8")
    return tmp_path


def manifest_for(targets: dict) -> dict:
    return {
        "manifest_version": 1,
        "workspace_id": "test",
        "workspace_name": "test",
        "rules": [],
        "variables": {
            "PYTHON": "python",
            "FLOSS_HOOKS": "${WORKSPACE_ROOT}/FLOSS/hooks",
        },
        "hook_scripts": [
            "FLOSS/hooks/hook_pre_write.py",
            "FLOSS/hooks/session_start_inject.py",
        ],
        "targets": targets,
    }


def target_cfg(**extra) -> dict:
    cfg = {
        "enabled": True,
        "scope": "repo",
        "settings_path": ".claude/settings.json",
        "hooks": {
            "SessionStart": [
                group('"${PYTHON}" "${FLOSS_HOOKS}/session_start_inject.py"')
            ],
            "PreToolUse": [
                group(
                    '"${PYTHON}" "${FLOSS_HOOKS}/hook_pre_write.py"',
                    "Write|Edit|MultiEdit",
                )
            ],
        },
    }
    cfg.update(extra)
    return cfg


def tokens_for(mod, workspace: Path, manifest: dict):
    variables = mod.resolve_variables(manifest, workspace)
    return variables, mod.managed_command_tokens(manifest, workspace, variables)


def test_foreign_hooks_survive_and_owned_hooks_are_replaced(mod, workspace):
    manifest = manifest_for({"claude": target_cfg()})
    variables, tokens = tokens_for(mod, workspace, manifest)
    existing = {
        "model": "keep-me",
        "hooks": {
            "SessionStart": [group(ORCA)],
            "PreToolUse": [
                group(OLD_FLOSS_PRE, "Write|Edit"),
                group(ORCA, "*"),
            ],
            "StopFailure": [group(ORCA)],
        },
    }
    payload = mod.build_target_payload(
        copy.deepcopy(existing), manifest["targets"]["claude"], variables, tokens
    )

    assert payload["model"] == "keep-me"
    pre = commands(payload["hooks"]["PreToolUse"])
    assert ORCA in pre
    assert OLD_FLOSS_PRE not in pre, "a stale copy from another checkout is owned"
    assert sum("hook_pre_write.py" in c for c in pre) == 1
    # The new owned block takes the old owned entry's place, before Orca.
    assert pre.index(ORCA) == len(pre) - 1
    start = commands(payload["hooks"]["SessionStart"])
    assert ORCA in start and any("session_start_inject.py" in c for c in start)
    assert payload["hooks"]["StopFailure"] == existing["hooks"]["StopFailure"]


def test_merge_is_idempotent(mod, workspace):
    manifest = manifest_for({"claude": target_cfg()})
    variables, tokens = tokens_for(mod, workspace, manifest)
    existing = {"hooks": {"PreToolUse": [group(ORCA, "*")]}}
    once = mod.build_target_payload(
        existing, manifest["targets"]["claude"], variables, tokens
    )
    twice = mod.build_target_payload(
        copy.deepcopy(once), manifest["targets"]["claude"], variables, tokens
    )
    assert mod.normalized_json(once) == mod.normalized_json(twice)


def test_empty_array_clears_only_owned_entries(mod, workspace):
    manifest = manifest_for(
        {"claude": target_cfg(hooks={"PreToolUse": [], "SessionStart": []})}
    )
    variables, tokens = tokens_for(mod, workspace, manifest)
    floss_pre = f'"python" "{workspace.as_posix()}/FLOSS/hooks/hook_pre_write.py"'
    existing = {
        "hooks": {
            "PreToolUse": [group(floss_pre, "Write"), group(ORCA, "*")],
            "SessionStart": [group(floss_pre)],
        }
    }
    payload = mod.build_target_payload(
        existing, manifest["targets"]["claude"], variables, tokens
    )
    assert commands(payload["hooks"]["PreToolUse"]) == [ORCA]
    assert payload["hooks"]["SessionStart"] == []


def test_mixed_group_keeps_its_foreign_inner_hook(mod, workspace):
    manifest = manifest_for({"claude": target_cfg()})
    variables, tokens = tokens_for(mod, workspace, manifest)
    mixed = {
        "matcher": "*",
        "hooks": [
            {"type": "command", "command": OLD_FLOSS_PRE},
            {"type": "command", "command": ORCA},
        ],
    }
    payload = mod.build_target_payload(
        {"hooks": {"PreToolUse": [mixed]}},
        manifest["targets"]["claude"],
        variables,
        tokens,
    )
    pre = payload["hooks"]["PreToolUse"]
    assert commands(pre).count(ORCA) == 1
    assert OLD_FLOSS_PRE not in commands(pre)
    assert {"matcher": "*", "hooks": [{"type": "command", "command": ORCA}]} in pre


def test_without_tokens_only_exact_rendered_commands_are_owned(mod, workspace):
    """Direct callers that pass no tokens still never delete a foreign hook."""
    manifest = manifest_for({"claude": target_cfg()})
    variables = mod.resolve_variables(manifest, workspace)
    payload = mod.build_target_payload(
        {"hooks": {"PreToolUse": [group(ORCA, "*")]}},
        manifest["targets"]["claude"],
        variables,
    )
    assert ORCA in commands(payload["hooks"]["PreToolUse"])


def test_hooks_only_target_refuses_a_foreign_entry(mod, workspace):
    cfg = target_cfg(settings_path=".codex/hooks.json", payload_shape="hooks_only")
    manifest = manifest_for({"codex": cfg})
    manifest_path = workspace / "shared-hook-surface.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    codex = workspace / ".codex" / "hooks.json"
    codex.parent.mkdir()
    original = json.dumps({"hooks": {"PreToolUse": [group(ORCA, "*")]}})
    codex.write_text(original, encoding="utf-8")

    for check in (True, False):
        results, _ = mod.materialize(
            workspace,
            manifest_path,
            workspace / ".agent-surface" / "hooks",
            check=check,
            dry_run=False,
        )
        refused = [line for line in results if line.startswith("REFUSED")]
        assert refused and str(codex) in refused[0], results
    assert codex.read_text(encoding="utf-8") == original


def test_hooks_only_target_still_rebuilds_when_all_entries_are_owned(mod, workspace):
    cfg = target_cfg(settings_path=".codex/hooks.json", payload_shape="hooks_only")
    manifest = manifest_for({"codex": cfg})
    variables, tokens = tokens_for(mod, workspace, manifest)
    payload = mod.build_target_payload(
        {"hooks": {"PreToolUse": [group(OLD_FLOSS_PRE)]}, "stray": 1},
        cfg,
        variables,
        tokens,
    )
    assert set(payload) == {"hooks"}
    assert OLD_FLOSS_PRE not in commands(payload["hooks"]["PreToolUse"])


def test_materialize_preserves_foreign_hook_end_to_end(mod, workspace):
    manifest = manifest_for({"claude": target_cfg()})
    manifest_path = workspace / "shared-hook-surface.json"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    settings = workspace / ".claude" / "settings.json"
    settings.parent.mkdir()
    settings.write_text(
        json.dumps({"hooks": {"PreToolUse": [group(ORCA, "*")]}}), encoding="utf-8"
    )
    out_dir = workspace / ".agent-surface" / "hooks"

    mod.materialize(workspace, manifest_path, out_dir, check=False, dry_run=False)
    written = json.loads(settings.read_text(encoding="utf-8"))
    assert ORCA in commands(written["hooks"]["PreToolUse"])

    results, drift = mod.materialize(
        workspace, manifest_path, out_dir, check=True, dry_run=False
    )
    assert f"CHECK OK {settings}" in results, results
    assert not drift


def test_yaml_flat_target_keeps_foreign_entry(mod, workspace):
    ruamel_yaml = pytest.importorskip("ruamel.yaml")
    manifest = manifest_for({"hermes": target_cfg(entry_shape="flat")})
    variables, tokens = tokens_for(mod, workspace, manifest)
    yaml_rt = ruamel_yaml.YAML()
    doc = yaml_rt.load(
        io.StringIO(
            "model: keep\n"
            "hooks:\n"
            "  PreToolUse:\n"
            f"    - command: '{ORCA}'\n"
            f"    - command: '{OLD_FLOSS_PRE}'\n"
        )
    )
    cfg = manifest["targets"]["hermes"]
    mapped = mod.apply_entry_shape(
        mod.expand_hook_commands(mod.resolve_target_hooks(cfg), variables), "flat"
    )
    mod.merge_hook_payload_into_yaml_doc(doc, cfg, mapped, tokens)
    pre = [dict(e) for e in doc["hooks"]["PreToolUse"]]
    assert {"command": ORCA} in pre
    assert OLD_FLOSS_PRE not in commands(pre)
    assert any("hook_pre_write.py" in c for c in commands(pre))
    assert doc["model"] == "keep"


def test_toml_target_keeps_foreign_entry(mod, workspace):
    tomlkit = pytest.importorskip("tomlkit")
    manifest = manifest_for(
        {"grok_user": target_cfg(settings_path="config.toml", format="toml")}
    )
    variables, tokens = tokens_for(mod, workspace, manifest)
    toml_path = workspace / "config.toml"
    toml_path.write_text(
        "[models]\nname = 'keep'\n\n"
        "[[hooks.PreToolUse]]\nmatcher = '*'\n"
        "[[hooks.PreToolUse.hooks]]\ntype = 'command'\n"
        f"command = '{ORCA}'\n\n"
        "[[hooks.PreToolUse]]\nmatcher = 'Write'\n"
        "[[hooks.PreToolUse.hooks]]\ntype = 'command'\n"
        f"command = '{OLD_FLOSS_PRE}'\n",
        encoding="utf-8",
    )
    mod.apply_toml_target(
        toml_path,
        manifest["targets"]["grok_user"],
        check=False,
        dry_run=False,
        variables=variables,
        managed_tokens=tokens,
    )
    doc = tomlkit.parse(toml_path.read_text(encoding="utf-8")).unwrap()
    pre = commands(doc["hooks"]["PreToolUse"])
    assert ORCA in pre and OLD_FLOSS_PRE not in pre
    assert any("hook_pre_write.py" in c for c in pre)
    assert doc["models"]["name"] == "keep"
    results = mod.apply_toml_target(
        toml_path,
        manifest["targets"]["grok_user"],
        check=True,
        dry_run=False,
        variables=variables,
        managed_tokens=tokens,
    )
    assert results == (f"CHECK OK {toml_path}", False)
