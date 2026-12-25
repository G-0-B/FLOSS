from __future__ import annotations

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("voa", ROOT / "scripts" / "verify_observation_actioned.py")
voa = importlib.util.module_from_spec(spec)
spec.loader.exec_module(voa)


def entry(status: str, resolution: str, commands: str = "") -> str:
    return (f"---\nid: 1\ntitle: \"t\"\nstatus: {status}\nresolution: \"{resolution}\"\n"
            f"commands_verified: \"{commands}\"\n---\n\nbody\n")


def test_staged_only_resolution_is_refused():
    why = voa.judge("Staged to skill-updates/2026-10-12/test-driven-development (weekly review)")
    assert any("staged copy" in w for w in why)


def test_principles_only_resolution_is_refused():
    why = voa.judge("Added to cross-cutting-principles.md as principle 4", "run - grep found it")
    assert any("staged copy or the principles file" in w for w in why)


def test_runtime_place_with_command_passes():
    res = ("Now in C:/~shit/.toilet/open_items/SESSION-PROMPT.md step 5 lines 22 and 25; "
           "show with `grep -n raw C:/~shit/.toilet/open_items/SESSION-PROMPT.md`")
    assert voa.judge(res) == []


def test_runtime_place_without_command_evidence_fails():
    why = voa.judge("Installed in C:/Users/x/.codex/skills/tdd/SKILL.md")
    assert any("command evidence" in w for w in why)


def test_commands_verified_run_counts_as_evidence():
    assert voa.judge("Fixed in scripts/foo.py at commit `abc1234`", "run 2026-12-04 - pytest passed") == []


def test_empty_resolution_fails():
    assert voa.judge("") == ["empty resolution"]


def test_check_log_counts_only_actioned(tmp_path, capsys):
    (tmp_path / "0001-a.md").write_text(entry("actioned", "Staged to skill-updates/x/y"), encoding="utf-8")
    (tmp_path / "0002-b.md").write_text(entry("open", ""), encoding="utf-8")
    (tmp_path / "0003-c.md").write_text(
        entry("actioned", "Lives in scripts/check.py; `python scripts/check.py` exits 0"), encoding="utf-8")
    rc = voa.check_log(tmp_path)
    out = capsys.readouterr().out
    assert rc == 1
    assert "FAIL 0001-a.md" in out and "PASS 0003-c.md" in out
    assert "examined 3, actioned 2, failed 1" in out


def test_empty_log_dir_is_a_usage_error_not_a_pass(tmp_path):
    assert voa.check_log(tmp_path) == 2


def test_plan_mode_refuses_staged_actioned(tmp_path, capsys):
    plan = tmp_path / "plan.tsv"
    plan.write_text(
        "set\t0001-a.md\tstatus\tactioned\n"
        "set\t0001-a.md\tresolution\t\"staged at skill-updates/2026-12-01/tdd\"\n"
        "set\t0002-b.md\tstatus\tactioned\n"
        "set\t0002-b.md\tresolution\t\"hook in FLOSS/hooks/guard.py; `pytest tests/test_guard.py` passes\"\n",
        encoding="utf-8")
    rc = voa.check_plan(plan)
    out = capsys.readouterr().out
    assert rc == 1
    assert "FAIL 0001-a.md" in out and "PASS 0002-b.md" in out


def test_bare_runner_word_is_not_a_place():
    why = voa.judge("Added to cross-cutting-principles.md; the test-driven-development hook covers it",
                    "run - grep found it")
    assert any("staged copy or the principles file" in w for w in why)


def test_test_command_path_cannot_be_the_running_location():
    why = voa.judge(
        "Staged in skill-updates/example/SKILL.md. "
        "Checked with `pytest tests/test_example.py`."
    )
    assert any("staged copy" in reason for reason in why)
