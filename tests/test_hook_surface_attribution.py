"""Harness attribution and Antigravity 2.0 tests for hooks/hook_post_write.py."""

from __future__ import annotations

import copy
import importlib.util
import io
import json
import re
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
HOOK_PATH = REPO_ROOT / "hooks" / "hook_post_write.py"


def load_hook():
    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
    spec = importlib.util.spec_from_file_location("hook_post_write_under_test", HOOK_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec is not None and spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_hermes_patch_is_attributed_to_hermes():
    """`patch` is Hermes-only and must not fall through to generic `agent-tool`."""
    hook = load_hook()

    assert hook.infer_surface("patch", "post_tool_call") == "hermes"


def test_hermes_write_file_is_not_attributed_to_gemini():
    """`write_file` is shared; Hermes events must win over the Gemini fallback."""
    hook = load_hook()

    assert hook.infer_surface("write_file", "post_tool_call") == "hermes"
    assert hook.infer_surface("write_file", "pre_tool_call") == "hermes"


def test_gemini_is_still_gemini():
    """Ordering the Hermes branch first preserves legacy AfterTool fallback."""
    hook = load_hook()

    assert hook.infer_surface("write_file", "AfterTool") == "gemini-cli"
    assert hook.infer_surface("replace", "AfterTool") == "gemini-cli"
    assert hook.infer_surface("write_file", "") == "gemini-cli"


def test_claude_code_is_still_claude_code():
    hook = load_hook()

    for tool in ("Write", "Edit", "MultiEdit"):
        assert hook.infer_surface(tool, "PostToolUse") == "claude-code"


def test_the_hermes_events_match_the_manifest_event_map():
    """Hermes manifest event_map must stay aligned with infer_surface()."""
    manifest = json.loads(
        (REPO_ROOT / "shared-hook-surface.json").read_text(encoding="utf-8")
    )
    event_map = manifest["targets"]["hermes_user"]["event_map"]
    hook = load_hook()

    for hermes_event in event_map.values():
        assert hook.infer_surface("write_file", hermes_event) == "hermes", hermes_event


def test_a_declared_surface_beats_inference(monkeypatch):
    hook = load_hook()

    monkeypatch.setattr(sys, "argv", ["hook_post_write.py", "--surface", "codex"])
    assert hook.infer_surface("Write", "PostToolUse") == "codex"
    assert hook.infer_surface("Edit", "PostToolUse") == "codex"
    assert hook.infer_surface("MultiEdit", "PostToolUse") == "codex"


def test_the_declaration_is_read_from_the_flag_the_manifest_writes(monkeypatch):
    hook = load_hook()

    assert hook.declared_surface(["--surface", "codex"]) == "codex"
    assert hook.declared_surface(["--surface=hermes"]) == "hermes"
    assert hook.declared_surface(["--harness", "antigravity"]) == "antigravity"
    assert hook.declared_surface([]) == ""

    monkeypatch.setenv(hook.DECLARED_SURFACE_ENV, "antigravity")
    assert hook.declared_surface([]) == "antigravity"


def test_any_declared_surface_in_manifest_is_known():
    """Every hook_post_write.py registration declares a surface the hook knows.

    Tightened 2026-11-25 once the manifest carries --surface (item 43): a
    registration without one is now a failure, not a skip.
    """
    hook = load_hook()
    manifest = json.loads(
        (REPO_ROOT / "shared-hook-surface.json").read_text(encoding="utf-8")
    )
    seen = []
    missing = []
    for target, cfg in manifest["targets"].items():
        for event, entries in (cfg.get("hooks") or {}).items():
            for entry in entries:
                for h in entry.get("hooks") or [entry]:
                    command = (h or {}).get("command", "")
                    if "hook_post_write.py" not in command:
                        continue
                    found = re.search(r"--surface[= ]([^\s\";]+)", command)
                    if found:
                        seen.append((f"{target}.{event}", found.group(1)))
                    else:
                        missing.append(f"{target}.{event}")

    assert not missing, f"hook_post_write.py registrations without --surface: {missing}"
    assert seen, "no hook_post_write.py registration found in the manifest"
    unknown = [
        (where, value) for where, value in seen if value not in hook.KNOWN_SURFACES
    ]
    assert not unknown, (
        f"surfaces the hook does not recognise: {unknown}; "
        f"known: {sorted(hook.KNOWN_SURFACES)}"
    )


def test_an_unrecognised_surface_is_refused_rather_than_stamped(monkeypatch, capsys):
    hook = load_hook()

    assert hook.declared_surface(["--surface", "codexx"]) == ""
    assert "unrecognised --surface" in capsys.readouterr().err

    assert hook.declared_surface(["--surface", "gemini-cli"]) == ""
    assert "unrecognised --surface" in capsys.readouterr().err

    assert hook.declared_surface(["--surface", "codex", "--harness", "claude"]) == ""
    assert "conflicting" in capsys.readouterr().err

    monkeypatch.setattr(sys, "argv", ["hook_post_write.py", "--surface", "codexx"])
    monkeypatch.delenv(hook.DECLARED_SURFACE_ENV, raising=False)
    assert hook.infer_surface("Write", "PostToolUse") == "claude-code"


def test_inference_still_covers_an_unmanaged_install(monkeypatch):
    hook = load_hook()

    monkeypatch.setattr(sys, "argv", ["hook_post_write.py"])
    monkeypatch.delenv(hook.DECLARED_SURFACE_ENV, raising=False)

    assert hook.infer_surface("Write", "PostToolUse") == "claude-code"
    assert hook.infer_surface("write_file", "AfterTool") == "gemini-cli"


def test_the_declaration_survives_materialization_for_every_target(monkeypatch):
    """Verify --surface flags survive materializer rendering across all active shapes."""
    import os

    spec = importlib.util.spec_from_file_location(
        "materialize_shared_hook_surface_under_test",
        REPO_ROOT / "scripts" / "materialize_shared_hook_surface.py",
    )
    module = importlib.util.module_from_spec(spec)
    assert spec is not None and spec.loader is not None
    spec.loader.exec_module(module)

    manifest = copy.deepcopy(
        json.loads((REPO_ROOT / "shared-hook-surface.json").read_text(encoding="utf-8"))
    )
    monkeypatch.setenv("FLOSS_HOOKS_DIR", str(REPO_ROOT / "hooks"))
    variables = module.resolve_variables(manifest, REPO_ROOT)

    expected = {
        "codex": "codex",
        "claude_user": "claude-code",
        "hermes_user": "hermes",
        "grok": "grok",
        "antigravity": "antigravity",
    }
    for target, label in expected.items():
        if target not in manifest["targets"]:
            continue
        cfg = manifest["targets"][target]
        for event_entries in (cfg.get("hooks") or {}).values():
            for entry in event_entries:
                for h in entry.get("hooks") or [entry]:
                    cmd = (h or {}).get("command", "")
                    if "hook_post_write.py" in cmd and "--surface" not in cmd:
                        h["command"] = f"{cmd} --surface {label}"

        rendered = json.dumps(module.build_target_payload({}, cfg, variables))
        assert f"--surface {label}" in rendered, (
            f"{target}: declared surface did not survive materialization"
        )


def test_antigravity_write_tools_are_attributed_to_antigravity():
    hook = load_hook()

    for name in (
        "edit_file",
        "write_to_file",
        "replace_file_content",
        "multi_replace_file_content",
    ):
        assert hook.infer_surface(name, "") == "antigravity"


def test_antigravity_write_tools_are_gated_by_both_hooks():
    post = load_hook()
    spec = importlib.util.spec_from_file_location(
        "hook_pre_write_gate_test", REPO_ROOT / "hooks" / "hook_pre_write.py"
    )
    pre = importlib.util.module_from_spec(spec)
    assert spec is not None and spec.loader is not None
    spec.loader.exec_module(pre)

    for name in (
        "write_file",
        "edit_file",
        "write_to_file",
        "replace_file_content",
        "multi_replace_file_content",
        "search_replace",
        "apply_patch",
    ):
        assert name in post.MUTATING_TOOL_NAMES
        assert name in pre.MUTATING_TOOL_NAMES


def test_grok_search_replace_and_camelcase_post_write(tmp_path, monkeypatch, capsys):
    hook = load_hook()

    assert hook.infer_surface("search_replace", "post_tool_use") == "grok"

    snake_rendered = hook._render_change_section(
        "search_replace",
        {"old_string": "old snake", "new_string": "new snake"},
    )
    assert "--- old ---\nold snake" in snake_rendered
    assert "--- new ---\nnew snake" in snake_rendered

    camel_rendered = hook._render_change_section(
        "search_replace",
        {"oldString": "old camel", "newString": "new camel"},
    )
    assert "--- old ---\nold camel" in camel_rendered
    assert "--- new ---\nnew camel" in camel_rendered

    non_substantive = tmp_path / "notes.md"
    non_substantive.write_text("old", encoding="utf-8")
    monkeypatch.setattr(
        sys,
        "argv",
        ["hook_post_write.py", "--surface", "grok", "--stdout-json"],
    )
    monkeypatch.setattr(hook, "EMIT_STDOUT_JSON", True)
    payload = {
        "hookEventName": "post_tool_use",
        "sessionId": "grok-post-1",
        "toolName": "search_replace",
        "toolInput": {
            "filePath": str(non_substantive),
            "old_string": "old",
            "new_string": "new",
        },
    }
    monkeypatch.setattr(hook.sys, "stdin", io.StringIO(json.dumps(payload)))
    assert hook.main() == 0
    assert json.loads(capsys.readouterr().out.strip()) == {}


def test_antigravity_change_sections_carry_the_edit():
    hook = load_hook()

    edit_file_rendered = hook._render_change_section(
        "edit_file",
        {"Target": "old val", "Replacement": "new val"},
    )
    assert "--- old ---\nold val" in edit_file_rendered
    assert "--- new ---\nnew val" in edit_file_rendered

    write_file_cap = hook._render_change_section("write_file", {"Content": "print(42)"})
    assert "full new file content):\nprint(42)" in write_file_cap

    replaced = hook._render_change_section(
        "replace_file_content",
        {"TargetContent": "old line", "ReplacementContent": "new line", "Instruction": "rename"},
    )
    assert "--- replacement ---\nnew line" in replaced
    assert "old line" in replaced and "rename" in replaced

    written = hook._render_change_section("write_to_file", {"CodeContent": "print(1)"})
    assert "full new file content):\nprint(1)" in written

    multi = hook._render_change_section(
        "multi_replace_file_content",
        {
            "replacements": [
                {
                    "TargetContent": "old snippet 1",
                    "ReplacementContent": "new snippet 1",
                    "Instruction": "refactor a",
                },
                {
                    "TargetContent": "old snippet 2",
                    "ReplacementContent": "new snippet 2",
                },
            ]
        },
    )
    assert "CHANGE (multi_replace_file_content, 2 sub-edits):" in multi
    assert "-- sub-edit 1 target (refactor a) --" in multi
    assert "old snippet 1" in multi
    assert "-- sub-edit 1 replacement --\nnew snippet 1" in multi


def test_antigravity_post_tool_use_stdout_and_capital_path(tmp_path, monkeypatch, capsys):
    hook = load_hook()
    non_substantive = tmp_path / "notes.md"
    non_substantive.write_text("hello", encoding="utf-8")

    monkeypatch.setattr(
        sys,
        "argv",
        ["hook_post_write.py", "--surface", "antigravity", "--stdout-json"],
    )
    monkeypatch.setattr(hook, "EMIT_STDOUT_JSON", True)
    hook._HOOK_CONTEXT.clear()
    hook._HOOK_CONTEXT.append("advisory warning should not emit hookSpecificOutput")

    payload = {
        "hookEventName": "PostToolUse",
        "conversationId": "agy-post-1",
        "toolCall": {
            "id": "call-post-1",
            "name": "edit_file",
            "args": {
                "Path": str(non_substantive),
                "Target": "hello",
                "Replacement": "world",
            },
        },
    }
    monkeypatch.setattr(hook.sys, "stdin", io.StringIO(json.dumps(payload)))
    assert hook.main() == 0
    out = capsys.readouterr().out.strip()
    assert json.loads(out) == {}
    hook._HOOK_CONTEXT.clear()
