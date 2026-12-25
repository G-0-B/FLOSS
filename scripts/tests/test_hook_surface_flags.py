"""Every FLOSS hook registration in the manifest declares its harness.

Since the coord-claim hooks (Worktree A, folded at c53c53a), the pre hook
builds the claim identity as `<surface>-<session id>`. With no surface (no
--surface/--harness flag, no FLOSS_HARNESS_NAME, no FLOSS_AGENT_ID) it refuses
every write inside a FLOSS worktree with E_AGENT_ID_MISSING. The live hook
configs are generated from this manifest, so a registration without
--surface would block that harness's writes once the hooks land.
"""

from __future__ import annotations

import ast
import importlib.util
import json
import shlex
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ("hook_pre_write.py", "hook_post_write.py", "session_start_inject.py")

# One surface per target. `claude-code` matches the label hook_post_write.py
# infers for Claude's Write/Edit tools, so declared and inferred Claims carry
# the same origin.
EXPECTED = {
    "claude_user": "claude-code",
    "codex": "codex",
    "hermes_user": "hermes",
    "grok": "grok",
    "grok_user": "grok",
    "antigravity": "antigravity",
    # Plugin surface: .opencode/plugins/floss-write-hooks.ts reads these
    # commands from the manifest at runtime.
    "opencode": "opencode",
}


def manifest() -> dict:
    return json.loads((ROOT / "shared-hook-surface.json").read_text(encoding="utf-8"))


def registrations(cfg: dict):
    """Yield (event, script, argv-after-script) for each FLOSS hook command."""
    for event, entries in (cfg.get("hooks") or {}).items():
        for entry in entries:
            for hook in entry.get("hooks") or [entry]:
                command = (hook or {}).get("command", "")
                for script in SCRIPTS:
                    # Quoted form ("...script.py" --surface x) everywhere but
                    # Codex, which needs the unquoted form (canary 4, 2026-11-30).
                    for marker in (f"{script}\"", f"{script} "):
                        if marker in command:
                            tail = command.split(marker, 1)[1]
                            # Codex commands end `; exit $LASTEXITCODE` (exit
                            # code passthrough under PowerShell): not argv.
                            tail = tail.split(";", 1)[0]
                            yield event, script, shlex.split(tail)
                            break


def load(name: str, rel: str):
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    module = importlib.util.module_from_spec(spec)
    assert spec is not None and spec.loader is not None
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def known_surfaces(script: str) -> frozenset[str]:
    tree = ast.parse((ROOT / "hooks" / script).read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "KNOWN_SURFACES" for t in node.targets
        ):
            call = node.value
            assert isinstance(call, ast.Call)
            return frozenset(ast.literal_eval(call.args[0]))
    raise AssertionError(f"{script} defines no KNOWN_SURFACES")


def surface_values(argv: list[str]) -> list[str]:
    values = []
    for i, token in enumerate(argv):
        if token in ("--surface", "--harness") and i + 1 < len(argv):
            values.append(argv[i + 1])
        elif token.startswith(("--surface=", "--harness=")):
            values.append(token.split("=", 1)[1])
    return values


def test_targets_with_floss_hooks_are_exactly_the_mapped_ones():
    targets = {
        name
        for name, cfg in manifest()["targets"].items()
        if cfg.get("enabled") and any(True for _ in registrations(cfg))
    }
    assert targets == set(EXPECTED)


@pytest.mark.parametrize("target", sorted(EXPECTED))
def test_every_floss_hook_registration_declares_the_expected_surface(target):
    cfg = manifest()["targets"][target]
    seen = list(registrations(cfg))
    assert seen
    for event, script, argv in seen:
        assert surface_values(argv) == [EXPECTED[target]], (target, event, script, argv)
        assert "--harness" not in " ".join(argv), (target, event, script)


def test_each_declared_surface_is_known_to_all_three_scripts():
    known = known_surfaces(SCRIPTS[0]) & known_surfaces(SCRIPTS[1]) & known_surfaces(SCRIPTS[2])
    assert set(EXPECTED.values()) <= known


def test_the_pre_hook_derives_an_identity_from_every_manifest_command(monkeypatch):
    monkeypatch.delenv("FLOSS_AGENT_ID", raising=False)
    monkeypatch.delenv("FLOSS_HARNESS_NAME", raising=False)
    hp = load("hook_pre_write_surface_flags", "hooks/hook_pre_write.py")
    checked = 0
    for target, surface in EXPECTED.items():
        for _event, script, argv in registrations(manifest()["targets"][target]):
            if script != "hook_pre_write.py":
                continue
            harness = hp._parse_harness_arg(argv)
            assert harness == surface, (target, argv)
            assert hp.extract_agent_id({"session_id": "s-1"}, harness=harness) == f"{surface}-s-1"
            checked += 1
    assert checked == len(EXPECTED)


def test_session_start_registrations_parse_to_their_surface(monkeypatch):
    monkeypatch.delenv("FLOSS_HARNESS_NAME", raising=False)
    ss = load("session_start_inject_surface_flags", "hooks/session_start_inject.py")
    checked = 0
    for target, surface in EXPECTED.items():
        for _event, script, argv in registrations(manifest()["targets"][target]):
            if script == "session_start_inject.py":
                assert ss._parse_harness_arg(argv) == surface, (target, argv)
                checked += 1
    # claude_user, codex and antigravity carry a SessionStart registration.
    assert checked == 3


def test_antigravity_speaks_its_stdout_contract(monkeypatch):
    cfg = manifest()["targets"]["antigravity"]
    by_script = {script: argv for _e, script, argv in registrations(cfg)}
    assert "--stdout-json" in by_script["hook_pre_write.py"]
    assert "--stdout-json" in by_script["hook_post_write.py"]
    assert "session_start_inject.py" in by_script

    materializer = load(
        "materialize_shared_hook_surface_flags", "scripts/materialize_shared_hook_surface.py"
    )
    monkeypatch.setenv("FLOSS_HOOKS_DIR", str(ROOT / "hooks"))
    data = manifest()
    variables = materializer.resolve_variables(data, ROOT)
    block = materializer.build_target_payload({}, cfg, variables)[cfg["hook_name"]]
    session_start = block["SessionStart"]
    assert isinstance(session_start, list) and len(session_start) == 1
    assert "matcher" not in session_start[0] and "hooks" not in session_start[0]
    assert session_start[0]["command"].endswith("session_start_inject.py\" --surface antigravity")


def test_every_rendered_command_has_its_templates_expanded(monkeypatch):
    """No target ships a literal ${NAME}: the expander walks only nested entries."""
    materializer = load(
        "materialize_shared_hook_surface_expand", "scripts/materialize_shared_hook_surface.py"
    )
    monkeypatch.setenv("FLOSS_HOOKS_DIR", str(ROOT / "hooks"))
    data = manifest()
    variables = materializer.resolve_variables(data, ROOT)
    for target, cfg in data["targets"].items():
        if not cfg.get("enabled") or not cfg.get("hooks"):
            continue
        if cfg.get("format", "json") != "json":
            mapped = materializer.expand_hook_commands(
                materializer.resolve_target_hooks(cfg), variables
            )
            rendered = json.dumps(mapped)
        else:
            rendered = json.dumps(materializer.build_target_payload({}, cfg, variables))
        assert "${" not in rendered, target
