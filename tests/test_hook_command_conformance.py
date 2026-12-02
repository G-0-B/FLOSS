"""Hook command conformance: does a refusal survive each harness's own shell?

Canaries 2-5 (2026-11-27..30) found the FLOSS hooks working but their
refusals lost in transport: Grok and Codex run hook commands through
PowerShell, where a quoted command line is a ParserError and a native exit 2
becomes exit 1. This test runs every target's *materialized* hook command
through the shell that harness actually uses and asserts the refusal reaches
the harness in the form that harness honours.

The trigger is the search guard (hook_session_guards.py --mode search-nudge):
it needs no claims, so the test isolates the transport. A target whose shell
is unavailable on this machine is skipped, not passed.

ADR-18 materializer reuse plan, Phase 2: "fixture-based adapter conformance
tests" (the item that would have caught the transport bugs before canaries).
"""

from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = json.loads((ROOT / "shared-hook-surface.json").read_text(encoding="utf-8"))

PWSH = shutil.which("pwsh") or (
    "C:/apps/PowerShell/7/pwsh.exe" if Path("C:/apps/PowerShell/7/pwsh.exe").exists() else None
)
BASH = shutil.which("bash")

# target -> (runner, how the harness reads a refusal)
#   runner: "pwsh" (Codex, Grok: `pwsh -Command`), "bash" (Claude Code on Windows),
#           "cmd" (OpenCode plugin: node spawn shell:true), "exec" (Hermes:
#           split command line, no shell)
#   signal: "exit2" (exit code 2 blocks), "json" (stdout permissionDecision
#           deny honoured regardless of exit code: Grok) or "decision"
#           (Antigravity: stdout {"decision": "deny"|"allow"}, where anything
#           but an explicit allow denies the tool call)
HARNESSES = {
    "codex": ("pwsh", "exit2"),
    "grok": ("pwsh", "json"),
    "grok_user": ("pwsh", "json"),
    "claude_user": ("bash", "exit2"),
    "hermes_user": ("exec", "exit2"),
    "opencode": ("cmd", "exit2"),
    "antigravity": ("exec", "decision"),
}

# The tool name each harness reports for its shell tool.
SHELL_TOOL = {"hermes_user": "terminal", "opencode": "bash", "antigravity": "run_command"}


def expand(command: str) -> str:
    variables = MANIFEST.get("variables", {})
    values = {}
    for name, spec in variables.items():
        if not isinstance(spec, dict):
            continue
        value = os.environ.get(spec.get("env", "")) or (spec.get("default_by_platform") or {}).get(
            sys.platform, spec.get("default")
        )
        values[name] = value
    values["FLOSS_HOOKS"] = str(ROOT / "hooks").replace("\\", "/")
    for name, value in values.items():
        if isinstance(value, str):
            command = command.replace("${" + name + "}", value)
    return command


def pretool_guard_commands(target: str) -> list[str]:
    """Every session-guard command the manifest runs before a tool call."""
    hooks = MANIFEST["targets"][target].get("hooks", {})
    return [
        expand(hook["command"])
        for definition in hooks.get("PreToolUse", [])
        for hook in definition.get("hooks", [])
        if "hook_session_guards.py" in hook.get("command", "")
    ]


def nudge_command(target: str) -> str | None:
    for command in pretool_guard_commands(target):
        if "search-nudge" in command:
            return command
    return None


def guard_mode(command: str) -> str:
    parts = command.split()
    return parts[parts.index("--mode") + 1] if "--mode" in parts else "?"


PRETOOL_CASES = [
    (target, guard_mode(command))
    for target in sorted(HARNESSES)
    for command in pretool_guard_commands(target)
]


def run(runner: str, command: str, payload: dict, env: dict) -> subprocess.CompletedProcess:
    data = json.dumps(payload)
    if runner == "pwsh":
        args = [PWSH, "-NoProfile", "-Command", command]
    elif runner == "bash":
        args = [BASH, "-c", command]
    elif runner == "cmd":
        # Node's spawn(shell: true) on Windows passes this line verbatim
        # (windowsVerbatimArguments); a Python argv list would re-quote it.
        args = f'cmd.exe /d /s /c "{command}"'
    else:
        args = shlex.split(command, posix=True)
    return subprocess.run(args, input=data, capture_output=True, text=True, env=env, timeout=60)


def last_json(result: subprocess.CompletedProcess) -> dict | None:
    try:
        out = json.loads(result.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        return None
    return out if isinstance(out, dict) else None


def refused(result: subprocess.CompletedProcess, signal: str) -> bool:
    if signal == "exit2":
        return result.returncode == 2
    out = last_json(result) or {}
    if signal == "decision":
        return out.get("decision") != "allow"
    return (out.get("hookSpecificOutput") or {}).get("permissionDecision") == "deny"


def allowed(result: subprocess.CompletedProcess, signal: str) -> bool:
    """Allowed in the form this harness honours. Antigravity denies anything
    but an explicit {"decision": "allow"}: shell-claims once printed {} and
    every run_command was refused (FLOSS e17ce5d, fixed in cd251c2)."""
    if signal == "decision":
        return (last_json(result) or {}).get("decision") == "allow"
    return result.returncode == 0 and not refused(result, signal)


def isolated_env(tmp_path: Path) -> dict:
    env = {k: v for k, v in os.environ.items() if k not in ("FLOSS_AGENT_ID", "PYTHONPATH")}
    env["FLOSS_AGENT_DIR"] = str(tmp_path / "agent")
    return env


def skip_without(runner: str) -> None:
    if runner == "pwsh" and not PWSH:
        pytest.skip("PowerShell 7 not available")
    if runner == "bash" and not BASH:
        pytest.skip("bash not available")


@pytest.mark.skipif(sys.platform != "win32", reason="harness shells are the Windows ones")
@pytest.mark.parametrize("target", sorted(HARNESSES))
def test_a_refusal_survives_the_harness_shell(target, tmp_path):
    runner, signal = HARNESSES[target]
    skip_without(runner)
    command = nudge_command(target)
    assert command, f"{target} declares no search-nudge hook"
    env = isolated_env(tmp_path)
    tool = SHELL_TOOL.get(target, "Bash")
    search = {"session_id": f"conf-{target}", "tool_name": tool, "tool_input": {"command": "grep -rn x ."}}

    first = run(runner, command, search, env)
    assert refused(first, signal), (
        f"{target}: refusal lost in the {runner} transport "
        f"(exit {first.returncode}, stdout {first.stdout[:120]!r}, stderr {first.stderr[:160]!r})"
    )
    again = run(runner, command, search, env)
    assert allowed(again, signal), f"{target}: identical repeat not allowed"

    harmless = dict(search, tool_input={"command": "git status --short"})
    ok = run(runner, command, harmless, env)
    assert allowed(ok, signal), f"{target}: a non-search was refused"


def test_every_pretool_guard_is_covered():
    """A harness target that runs session guards before tool calls must be
    in HARNESSES, or the allow test below silently skips it."""
    for target, spec in MANIFEST["targets"].items():
        if spec.get("hooks") and pretool_guard_commands(target):
            assert target in HARNESSES, f"{target} runs PreToolUse guards but has no transport here"


@pytest.mark.skipif(sys.platform != "win32", reason="harness shells are the Windows ones")
@pytest.mark.parametrize("target,mode", PRETOOL_CASES)
def test_every_pretool_guard_allows_a_harmless_call(target, mode, tmp_path):
    """Each guard that runs before a tool call must let an ordinary command
    through, in the answer form its harness honours. The refusal test above
    only drives search-nudge, so it could not see shell-claims answer {} to
    Antigravity, which denied every run_command (e17ce5d, fixed cd251c2)."""
    runner, signal = HARNESSES[target]
    skip_without(runner)
    command = next(c for c in pretool_guard_commands(target) if guard_mode(c) == mode)
    payload = {
        "session_id": f"conf-allow-{target}-{mode}",
        "tool_name": SHELL_TOOL.get(target, "Bash"),
        "tool_input": {"command": "git status --short"},
    }
    result = run(runner, command, payload, isolated_env(tmp_path))
    assert allowed(result, signal), (
        f"{target} --mode {mode}: harmless call not allowed "
        f"(exit {result.returncode}, stdout {result.stdout[:120]!r}, stderr {result.stderr[:160]!r})"
    )
