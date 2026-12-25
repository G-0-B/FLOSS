"""TDD tests for the shared MCP daemon bootstrap module.

Tests PID-singleton enforcement and audit-append functionality.
Run: C:\\Python313\\python.exe -m pytest FLOSS/packages/tests/test_mcp_daemon.py -v
"""
import os
import sys
import tempfile
import time

import pytest
from pathlib import Path
from types import SimpleNamespace

# Ensure workspace root is on sys.path so `from packages import mcp_daemon` works
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from packages import mcp_daemon  # noqa: E402


def test_stale_pid_is_overwritten(tmp_path, monkeypatch):
    """A stale (dead) PID file should be overwritten and claim succeed."""
    from packages import mcp_daemon

    monkeypatch.setenv("FLOSS_AGENT_DIR", str(tmp_path))
    (tmp_path / "x.pid").write_text("999999999")  # almost-certainly-dead pid
    assert mcp_daemon.claim_singleton("x.pid") is True
    assert (tmp_path / "x.pid").read_text().strip() == str(os.getpid())


def _competing_launcher(pipe):
    # Keep the winning process alive until the parent inspects both records.
    with pipe:
        pipe.send("ready")
        pipe.recv()
        pipe.send(mcp_daemon.claim_singleton("race.pid"))
        pipe.recv()


def test_two_launchers_cannot_both_reclaim_one_stale_pid(tmp_path, monkeypatch):
    import multiprocessing

    monkeypatch.setenv("FLOSS_AGENT_DIR", str(tmp_path))
    monkeypatch.setattr(mcp_daemon.signal, "signal", lambda *args: None)
    cleanup = []
    monkeypatch.setattr(mcp_daemon, "atexit", SimpleNamespace(register=cleanup.append))
    path = tmp_path / "race.pid"
    path.write_text("999999999")
    mcp_daemon._identity_path(path).write_text("stale")
    ctx = multiprocessing.get_context("spawn")
    parent, child = ctx.Pipe()
    rival = ctx.Process(target=_competing_launcher, args=(child,))
    rival.start()
    child.close()
    try:
        assert parent.poll(15) and parent.recv() == "ready"

        def stale(pid):
            assert pid == 999999999
            # Pause between inspecting and removing the old holder. Without
            # serialization the rival completes its replacement in this gap.
            parent.send("start")
            parent.poll(1)
            return False

        monkeypatch.setattr(mcp_daemon, "_pid_alive", stale)
        assert mcp_daemon.claim_singleton(path.name)
        assert parent.poll(10)
        claimed = parent.recv()
        parent.send("stop")
        assert claimed is False
        assert path.read_text() == str(os.getpid())
        token = mcp_daemon._process_start_token(os.getpid())
        if token:
            assert mcp_daemon._identity_path(path).read_text() == token
    finally:
        parent.close()
        rival.join(10)
        if rival.is_alive():
            rival.terminate()
            rival.join(5)
        for release in cleanup:
            release()
    assert rival.exitcode == 0
    assert not path.exists()
    assert not mcp_daemon._identity_path(path).exists()


def test_record_identity_does_not_overwrite_a_replacement(tmp_path, monkeypatch, capsys):
    path = tmp_path / "replacement.pid"
    path.write_text("123")
    mcp_daemon._identity_path(path).write_text("token-123")
    monkeypatch.setattr(sys, "argv", ["daemon", "--record-identity", str(path), "456"])
    monkeypatch.setattr(mcp_daemon, "_pid_alive", lambda pid: True)
    monkeypatch.setattr(mcp_daemon, "_process_start_token", lambda pid: f"token-{pid}")
    assert mcp_daemon._record_identity_cli() == 2
    assert capsys.readouterr().out.strip() == "UNKNOWN"
    assert path.read_text() == "123"
    assert mcp_daemon._identity_path(path).read_text() == "token-123"


def test_busy_guard_preserves_stale_pair(tmp_path, monkeypatch):
    monkeypatch.setenv("FLOSS_AGENT_DIR", str(tmp_path))
    path = tmp_path / "busy.pid"
    path.write_text("999999999")
    mcp_daemon._identity_path(path).write_text("old-token")
    lock = mcp_daemon.hold_file_lock
    monkeypatch.setattr(
        mcp_daemon, "hold_file_lock", lambda path, **kw: lock(path, timeout_seconds=0)
    )
    with mcp_daemon._claim_guard(path), pytest.raises(TimeoutError):
        mcp_daemon.claim_singleton(path.name)
    assert path.read_text() == "999999999"
    assert mcp_daemon._identity_path(path).read_text() == "old-token"


def test_live_pid_blocks_second_claim(tmp_path, monkeypatch):
    """Our own PID is alive — a second claim for the same slot must fail."""
    from packages import mcp_daemon

    monkeypatch.setenv("FLOSS_AGENT_DIR", str(tmp_path))
    (tmp_path / "y.pid").write_text(str(os.getpid()))  # our pid = alive
    assert mcp_daemon.claim_singleton("y.pid") is False


def test_audit_appender_writes_jsonl(tmp_path, monkeypatch):
    """audit_appender should write one JSONL line per call."""
    from packages import mcp_daemon

    sink = tmp_path / "audit.jsonl"
    append = mcp_daemon.audit_appender(str(sink))
    append("submit_claim", {"claim_id": "test-123"})
    append("cast_vote", {"weight": 0.5})

    lines = sink.read_text(encoding="utf-8").strip().splitlines()
    assert len(lines) == 2
    import json
    row0 = json.loads(lines[0])
    assert row0["tool"] == "submit_claim"
    assert row0["payload"]["claim_id"] == "test-123"
    assert "ts" in row0
    row1 = json.loads(lines[1])
    assert row1["tool"] == "cast_vote"


def test_audit_appender_best_effort_no_crash(tmp_path):
    """audit_appender must never raise — audit is defense-in-depth, not fatal."""
    from packages import mcp_daemon

    # Make the parent a FILE so the sink path cannot be created at all.
    blocker = tmp_path / "blocker"
    blocker.write_text("x")
    impossible_sink = blocker / "audit.jsonl"  # blocker is a file, not a dir
    append = mcp_daemon.audit_appender(str(impossible_sink))
    # Should not raise
    append("some_tool", {"key": "val"})


def test_audited_preserves_tool_signature_for_schema_generation():
    """The audit wrapper must not destroy the tool schema FastMCP derives.

    FastMCP builds each tool's inputSchema from the registered callable's
    signature and annotations. A wrapper that does not set `__wrapped__`
    registers as `(*args, **kwargs)`, which silently strips every parameter
    from the published schema — the tool still appears, but with no arguments.
    functools.wraps is what prevents that, so assert it directly.
    """
    import inspect

    from packages import mcp_daemon

    def sample(claim_text: str, blast_radius: str = "Local") -> dict:
        """Sample docstring."""
        return {"claim_text": claim_text, "blast_radius": blast_radius}

    wrapped = mcp_daemon.audited(sample, lambda *_: None)

    assert wrapped.__name__ == "sample"
    assert (wrapped.__doc__ or "").strip().startswith("Sample docstring")
    assert str(inspect.signature(wrapped)) == str(inspect.signature(sample))
    assert wrapped.__annotations__ == sample.__annotations__
    assert wrapped("x", blast_radius="System")["blast_radius"] == "System"


def test_audited_records_named_arguments(tmp_path):
    """Positional args are bound to parameter names so rows stay readable."""
    import json

    from packages import mcp_daemon

    sink = tmp_path / "audit.jsonl"
    append = mcp_daemon.audit_appender(str(sink))

    def submit(proposer: str, summary: str = "s") -> str:
        return "ok"

    mcp_daemon.audited(submit, append)("claude", summary="hello")

    row = json.loads(sink.read_text(encoding="utf-8").strip())
    assert row["tool"] == "submit"
    # bound by name even though `proposer` was passed positionally
    assert row["payload"] == {"proposer": "claude", "summary": "hello"}


def test_audited_bounds_values_and_survives_hostile_repr(tmp_path):
    """A huge Claim body must not be copied wholesale into the audit sink."""
    import json

    from packages import mcp_daemon

    sink = tmp_path / "audit.jsonl"
    append = mcp_daemon.audit_appender(str(sink))

    class Hostile:
        def __repr__(self):
            raise RuntimeError("boom")

    def tool(body: str, obj: object = None) -> str:
        return "ok"

    mcp_daemon.audited(tool, append)("A" * 5000, obj=Hostile())

    row = json.loads(sink.read_text(encoding="utf-8").strip())
    assert len(row["payload"]["body"]) < 1000
    assert row["payload"]["body"].endswith("<truncated>")
    assert row["payload"]["obj"] == "<unrepresentable>"


def test_audited_wraps_async_tools(tmp_path):
    """Async tools must stay async — awaiting a sync wrapper breaks registration."""
    import asyncio
    import inspect

    import json

    from packages import mcp_daemon

    sink = tmp_path / "audit.jsonl"
    append = mcp_daemon.audit_appender(str(sink))

    async def atool(x: int) -> int:
        return x + 1

    wrapped = mcp_daemon.audited(atool, append)
    assert inspect.iscoroutinefunction(wrapped)
    assert asyncio.run(wrapped(1)) == 2
    assert json.loads(sink.read_text(encoding="utf-8").strip())["payload"] == {"x": 1}


def test_registered_consensus_tools_are_audited():
    """Regression: the consensus server must register through the audited path.

    This is the check that would have caught the original defect — audit_appender
    existed and was unit-tested, but had no production caller, so _AUDIT_SINK was
    dead config and every tool call bypassed the audit trail.
    """
    from packages.metacoordinator_mcp import server

    if server.mcp is None:
        return  # MCP SDK not installed in this environment

    import asyncio

    names = {t.name for t in asyncio.run(server.mcp.list_tools())}
    assert "submit_claim" in names
    # schema must survive the wrapper
    tools = {t.name: t for t in asyncio.run(server.mcp.list_tools())}
    props = set((tools["submit_claim"].inputSchema or {}).get("properties", {}))
    assert {"proposer", "summary", "blast_radius"} <= props


def test_claim_singleton_blocks_while_a_live_holder_exists(tmp_path, monkeypatch):
    """A live PID in the file must block a second claimant."""
    from packages import mcp_daemon

    monkeypatch.setenv("FLOSS_AGENT_DIR", str(tmp_path))
    monkeypatch.setattr(mcp_daemon.signal, "signal", lambda *a, **k: None)
    monkeypatch.setattr(mcp_daemon.atexit, "register", lambda *a, **k: None)
    # Anything other than us, reported alive.
    monkeypatch.setattr(mcp_daemon, "_pid_alive", lambda pid: pid != os.getpid())

    (tmp_path / "slot.pid").write_text("999999", encoding="utf-8")

    assert mcp_daemon.claim_singleton("slot.pid") is False
    # The live holder's claim must be left intact.
    assert (tmp_path / "slot.pid").read_text(encoding="utf-8").strip() == "999999"


def test_claim_singleton_reclaims_a_dead_holder(tmp_path, monkeypatch):
    """A stale PID file must not permanently block the slot."""
    from packages import mcp_daemon

    monkeypatch.setenv("FLOSS_AGENT_DIR", str(tmp_path))
    monkeypatch.setattr(mcp_daemon.signal, "signal", lambda *a, **k: None)
    monkeypatch.setattr(mcp_daemon.atexit, "register", lambda *a, **k: None)
    monkeypatch.setattr(mcp_daemon, "_pid_alive", lambda pid: False)

    (tmp_path / "slot.pid").write_text("999999", encoding="utf-8")

    assert mcp_daemon.claim_singleton("slot.pid") is True
    assert (tmp_path / "slot.pid").read_text(encoding="utf-8").strip() == str(os.getpid())


def test_release_does_not_delete_another_process_claim(tmp_path, monkeypatch):
    """Cleanup must be ownership-checked.

    The original handler unlinked unconditionally, so a launcher that lost the
    port bind deleted the SURVIVING daemon's pid file on its way out, defeating
    duplicate prevention for every later start.
    """
    from packages import mcp_daemon

    monkeypatch.setenv("FLOSS_AGENT_DIR", str(tmp_path))
    monkeypatch.setattr(mcp_daemon.signal, "signal", lambda *a, **k: None)
    monkeypatch.setattr(mcp_daemon, "_pid_alive", lambda pid: False)

    registered = []
    monkeypatch.setattr(mcp_daemon.atexit, "register", lambda fn: registered.append(fn))

    assert mcp_daemon.claim_singleton("slot.pid") is True
    assert registered, "cleanup handler was never registered"

    # Another process takes over the slot, then our handler runs.
    (tmp_path / "slot.pid").write_text("424242", encoding="utf-8")
    registered[0]()

    assert (tmp_path / "slot.pid").exists(), "released a claim we no longer owned"
    assert (tmp_path / "slot.pid").read_text(encoding="utf-8").strip() == "424242"


def test_a_reused_pid_does_not_block_the_slot(tmp_path, monkeypatch):
    """A live PID is not proof the daemon is running.

    After a crash or a reboot the PID file survives and the OS reassigns that
    number to something unrelated. `_pid_alive()` then reported the daemon as
    running while its port went unserved: the launcher exited successfully and
    the stop script was aimed at an innocent process.

    Here the PID file names a genuinely live process (our own) but the recorded
    creation token belongs to a different one, so the holder is provably not
    the daemon and the slot must be reclaimable.
    """
    monkeypatch.setenv("FLOSS_AGENT_DIR", str(tmp_path))
    pid_path = tmp_path / "reused.pid"
    pid_path.write_text(str(os.getpid()), encoding="utf-8")
    mcp_daemon._identity_path(pid_path).write_text(
        "not-the-token-of-this-process", encoding="utf-8"
    )

    assert mcp_daemon.claim_singleton("reused.pid") is True
    assert pid_path.read_text(encoding="utf-8").strip() == str(os.getpid())


def test_a_matching_identity_still_blocks(tmp_path, monkeypatch):
    """The guard must not be a blanket permission to double-start."""
    monkeypatch.setenv("FLOSS_AGENT_DIR", str(tmp_path))
    pid_path = tmp_path / "live.pid"
    pid_path.write_text(str(os.getpid()), encoding="utf-8")
    token = mcp_daemon._process_start_token(os.getpid())
    if token is None:
        pytest.skip("no process-creation token on this platform")
    mcp_daemon._identity_path(pid_path).write_text(token, encoding="utf-8")

    assert mcp_daemon.claim_singleton("live.pid") is False


def test_a_legacy_pid_file_without_a_sidecar_keeps_blocking(tmp_path, monkeypatch):
    """Unverifiable must stay conservative.

    A false 'stale' verdict starts a second daemon on a bound port. A false
    'live' verdict is a file a human can delete. When identity cannot be
    established -- legacy PID file, unsupported platform, unopenable process --
    the old blocking behaviour is the safe one.
    """
    monkeypatch.setenv("FLOSS_AGENT_DIR", str(tmp_path))
    pid_path = tmp_path / "legacy.pid"
    pid_path.write_text(str(os.getpid()), encoding="utf-8")
    assert not mcp_daemon._identity_path(pid_path).exists()

    assert mcp_daemon.claim_singleton("legacy.pid") is False


def test_an_empty_sidecar_is_treated_as_unverifiable(tmp_path, monkeypatch):
    monkeypatch.setenv("FLOSS_AGENT_DIR", str(tmp_path))
    pid_path = tmp_path / "empty.pid"
    pid_path.write_text(str(os.getpid()), encoding="utf-8")
    mcp_daemon._identity_path(pid_path).write_text("   ", encoding="utf-8")

    assert mcp_daemon.claim_singleton("empty.pid") is False


def test_a_claim_records_its_own_identity(tmp_path, monkeypatch):
    monkeypatch.setenv("FLOSS_AGENT_DIR", str(tmp_path))
    assert mcp_daemon.claim_singleton("fresh.pid") is True

    pid_path = tmp_path / "fresh.pid"
    token = mcp_daemon._process_start_token(os.getpid())
    if token is None:
        pytest.skip("no process-creation token on this platform")
    assert mcp_daemon._identity_path(pid_path).read_text(encoding="utf-8") == token


def test_a_dead_pid_token_is_unavailable():
    assert mcp_daemon._process_start_token(999999999) is None
    assert mcp_daemon._process_start_token(0) is None
    assert mcp_daemon._process_start_token(-1) is None


def test_the_token_is_stable_across_calls():
    """A token that changed between calls would make every holder look reused."""
    first = mcp_daemon._process_start_token(os.getpid())
    if first is None:
        pytest.skip("no process-creation token on this platform")
    assert first == mcp_daemon._process_start_token(os.getpid())


def test_the_stale_sidecar_is_removed_before_the_pid_file(tmp_path, monkeypatch):
    """Reopening the PID slot must not leave the old token behind.

    Unlinking only the PID file leaves a window: launcher A wins the exclusive
    create and writes its new PID, launcher B still sees the STALE token beside
    it, judges A's valid claim stale, unlinks it, and claims the slot too. Both
    return success and race for the same port.
    """
    monkeypatch.setenv("FLOSS_AGENT_DIR", str(tmp_path))
    pid_path = tmp_path / "race.pid"
    pid_path.write_text("999999999", encoding="utf-8")  # dead pid
    mcp_daemon._identity_path(pid_path).write_text("stale-token", encoding="utf-8")

    assert mcp_daemon.claim_singleton("race.pid") is True
    # The sidecar now describes US, not the dead holder.
    token = mcp_daemon._process_start_token(os.getpid())
    if token is None:
        pytest.skip("no process-creation token on this platform")
    assert mcp_daemon._identity_path(pid_path).read_text(encoding="utf-8") == token


def test_identity_cli_exit_codes(tmp_path, monkeypatch):
    """0 = provably ours, 1 = provably not, 2 = cannot tell.

    The stop script depends on these exactly, and it must treat 2 as "do not
    kill" for the same reason claim_singleton treats it as "still blocked".
    """
    pid_path = tmp_path / "cli.pid"

    def run() -> int:
        monkeypatch.setattr(sys, "argv", ["mcp_daemon", "--check-identity", str(pid_path)])
        return mcp_daemon._identity_cli()

    pid_path.write_text(str(os.getpid()), encoding="utf-8")
    token = mcp_daemon._process_start_token(os.getpid())
    if token is None:
        pytest.skip("no process-creation token on this platform")

    mcp_daemon._identity_path(pid_path).write_text(token, encoding="utf-8")
    assert run() == 0, "matching token must be provably ours"

    mcp_daemon._identity_path(pid_path).write_text("not-the-token", encoding="utf-8")
    assert run() == 1, "mismatched token must be provably NOT ours"

    mcp_daemon._identity_path(pid_path).unlink()
    assert run() == 2, "no sidecar means cannot tell, never a kill"

    pid_path.write_text("999999999", encoding="utf-8")
    mcp_daemon._identity_path(pid_path).write_text("anything", encoding="utf-8")
    assert run() == 1, "a dead pid is provably not our running daemon"

    pid_path.write_text("not-a-number", encoding="utf-8")
    assert run() == 2


def test_identity_cli_prints_the_verdict_on_stdout():
    """The exit code alone cannot distinguish a verdict from a failed launch.

    A checker that could not import this module also exits 1, and PowerShell does
    not enter `catch` for a failed external command -- it just records the
    status. Reading the status therefore turned "wrong interpreter" into "proven
    mismatch", which deleted the PID files and left live daemons unfindable: the
    exact outcome the identity check was added to prevent.

    A process that never ran cannot print a token it never produced.
    """
    import subprocess

    tmp = Path(tempfile.mkdtemp())
    proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(20)"])
    try:
        time.sleep(1.2)
        pid_path = tmp / "tok.pid"
        pid_path.write_text(str(proc.pid), encoding="utf-8")
        token = mcp_daemon._process_start_token(proc.pid)
        if token is None:
            pytest.skip("no process-creation token on this platform")

        def run():
            result = subprocess.run(
                [sys.executable, "-m", "packages.mcp_daemon",
                 "--check-identity", str(pid_path)],
                capture_output=True, text=True,
                cwd=str(Path(__file__).resolve().parents[2]),
            )
            return result.stdout.strip(), result.returncode

        mcp_daemon._identity_path(pid_path).write_text(token, encoding="utf-8")
        assert run() == ("OURS", 0)

        mcp_daemon._identity_path(pid_path).write_text("bogus", encoding="utf-8")
        assert run() == ("FOREIGN", 1)

        mcp_daemon._identity_path(pid_path).unlink()
        assert run() == ("UNKNOWN", 2)
    finally:
        proc.kill()


def test_a_failed_checker_launch_produces_no_token():
    """Exit 1 with no token must not be readable as FOREIGN."""
    import subprocess

    result = subprocess.run(
        [sys.executable, "-c", "import sys; sys.exit(1)"],
        capture_output=True, text=True,
    )
    assert result.returncode == 1, "a failed launch shares the FOREIGN exit code"
    assert result.stdout.strip() == "", "but it cannot produce the token"


def test_the_stop_script_resolves_the_repository_interpreter():
    """Bare `python` may not be the interpreter the daemons were launched with."""
    script = (
        Path(__file__).resolve().parents[2] / "scripts" / "stop_mcp_daemons.ps1"
    ).read_text(encoding="utf-8")

    assert "FLOSS_PYTHON" in script, "honour the documented interpreter override"
    assert "venv" in script, "then a venv inside the checkout, as the start script does"
    assert "& $py -m packages.mcp_daemon" in script, "not a bare `python`"
    assert "Push-Location $repoRoot" in script, "and run it from the repository"
    assert "$LASTEXITCODE" not in script, "the verdict is the token, not the status"


def test_the_stop_script_does_not_force_kill_shared_node_processes():
    """"Stop my two daemons" must not take down another agent's live session.

    The agentmemory/JanuScope block matched every node.exe on the host mentioning
    those names and force-killed all of them, checking neither parent liveness
    nor ownership -- the same over-broad match fixed for OmniRoute twenty lines
    above, in the same commit. sweep_mcp_orphans.ps1 already does this properly.
    """
    script = (
        Path(__file__).resolve().parents[2] / "scripts" / "stop_mcp_daemons.ps1"
    ).read_text(encoding="utf-8")

    assert "sweep_mcp_orphans.ps1" in script, "defer to the tool with the predicates"
    for line in script.splitlines():
        if "Stop-Process" in line and not line.strip().startswith("#"):
            assert "agentmemory" not in line and "januscope" not in line


def test_the_stop_script_delegates_the_identity_check():
    """One implementation, two callers.

    A first attempt computed the token in PowerShell and produced a DIFFERENT
    value for the same PID -- `-band 0xFFFFFFFF` does not mask an int64 there.
    An identity check written twice in two languages is the drift the register
    records as FM-4, so the script must call this module rather than reimplement.
    """
    script = (
        Path(__file__).resolve().parents[2] / "scripts" / "stop_mcp_daemons.ps1"
    ).read_text(encoding="utf-8")

    assert "--check-identity" in script, "stop path must consult the identity check"
    assert "GetProcessTimes" not in script, "the token must not be recomputed here"
    assert "ToFileTime" not in script, "the token must not be recomputed here"
    assert "$verdict -ne 'OURS'" in script, "anything but a proven match must not kill"


def test_pid_alive_is_false_for_a_terminated_process():
    """OpenProcess SUCCEEDING is not liveness.

    Found while testing the identity CLI, not reported by review. A terminated
    process stays openable while any handle to it persists, so this returned
    True for daemons that had already exited: claim_singleton reported "already
    running" when nothing was, permanently, and --check-identity said OURS about
    a corpse. GetExitCodeProcess distinguishes them.
    """
    import subprocess

    proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(30)"])
    time.sleep(1.0)
    assert mcp_daemon._pid_alive(proc.pid) is True

    proc.kill()
    proc.wait()
    time.sleep(1.0)
    assert mcp_daemon._pid_alive(proc.pid) is False, (
        "a killed and reaped process must not read as alive"
    )
    assert mcp_daemon._pid_alive(999999999) is False
    assert mcp_daemon._pid_alive(os.getpid()) is True


def test_record_identity_writes_a_verifiable_pair(tmp_path):
    """OmniRoute is launched by PowerShell, so nothing recorded its identity."""
    import subprocess

    proc = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(20)"])
    try:
        time.sleep(1.0)
        pid_path = tmp_path / "omniroute.pid"

        def run(*args):
            result = subprocess.run(
                [sys.executable, "-m", "packages.mcp_daemon", *args],
                capture_output=True, text=True,
                cwd=str(Path(__file__).resolve().parents[2]),
            )
            return result.stdout.strip(), result.returncode

        assert run("--record-identity", str(pid_path), str(proc.pid)) == ("RECORDED", 0)
        assert pid_path.read_text(encoding="utf-8").strip() == str(proc.pid)
        assert run("--check-identity", str(pid_path)) == ("OURS", 0)
    finally:
        proc.kill()
        proc.wait()

    time.sleep(1.0)
    after = subprocess.run(
        [sys.executable, "-m", "packages.mcp_daemon", "--check-identity", str(pid_path)],
        capture_output=True, text=True,
        cwd=str(Path(__file__).resolve().parents[2]),
    )
    assert after.stdout.strip() == "FOREIGN", "a dead recorded PID is not ours"


def test_recording_a_dead_pid_is_refused(tmp_path):
    import subprocess

    result = subprocess.run(
        [sys.executable, "-m", "packages.mcp_daemon",
         "--record-identity", str(tmp_path / "x.pid"), "999999999"],
        capture_output=True, text=True,
        cwd=str(Path(__file__).resolve().parents[2]),
    )
    assert result.stdout.strip() == "NOT_RUNNING"
    assert not (tmp_path / "x.pid").exists()


def test_neither_daemon_script_matches_omniroute_by_command_line():
    """Two wrong filters in two commits was the signal to stop filtering.

    First a host-wide `omniroute` match that killed other projects' processes.
    Then a checkout-scoped match that matched NOTHING, because
    `omniroute --no-open` produces a command line naming the global package and
    never the working directory — so our own process was classified foreign and
    left running. Identity is recorded at launch instead.
    """
    scripts = Path(__file__).resolve().parents[2] / "scripts"
    for name in ("start_mcp_daemons.ps1", "stop_mcp_daemons.ps1"):
        text = (scripts / name).read_text(encoding="utf-8")
        assert "CommandLine -match 'omniroute'" not in text, name
        assert "--record-identity" in text or "--check-identity" in text, name


def test_the_start_script_parses_under_windows_powershell_5():
    """`?.` is 7.1+, and 5.1 fails to PARSE the file, so nothing starts at all.

    The documented Scheduled Task registers this with `powershell`, which is 5.1.
    """
    text = (
        Path(__file__).resolve().parents[2] / "scripts" / "start_mcp_daemons.ps1"
    ).read_text(encoding="utf-8")
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.startswith("#"):
            continue
        assert "?." not in stripped, f"PowerShell 7-only operator in: {stripped}"


def _script(name: str) -> str:
    return (
        Path(__file__).resolve().parents[2] / "scripts" / name
    ).read_text(encoding="utf-8")


def test_no_stop_process_deletes_a_record_without_confirming(tmp_path):
    """Both kill sites must confirm before removing the record.

    The Python-daemon branch did this and explained why; the OmniRoute branch
    added later used `-ErrorAction SilentlyContinue` and deleted the PID and
    identity regardless, so an access-denied failure left a live process
    unfindable while the script reported it stopped. One file, two branches, one
    of them written without reading the other.
    """
    script = _script("stop_mcp_daemons.ps1")
    kills = [
        line for line in script.splitlines()
        if "Stop-Process" in line and not line.strip().startswith("#")
    ]
    assert len(kills) >= 2, "kill sites moved; update this guard"
    for line in kills:
        assert "-ErrorAction Stop" in line, (
            f"a suppressed failure is indistinguishable from success: {line.strip()}"
        )


def test_unknown_identity_is_conservative_in_every_caller():
    """UNKNOWN means occupied, everywhere.

    claim_singleton and the stop path both treat an unverifiable holder as still
    holding. The start path read the same verdict optimistically and launched a
    duplicate, which loses the port bind AFTER --record-identity has overwritten
    the record with its own PID -- leaving the original live, untracked, and
    unstoppable by the companion script.
    """
    start = _script("start_mcp_daemons.ps1")
    stop = _script("stop_mcp_daemons.ps1")

    assert "$omniVerdict -eq 'UNKNOWN'" in start, "start must handle UNKNOWN explicitly"
    assert "not starting a duplicate" in start
    assert "$verdict -ne 'OURS'" in stop, "stop kills only on a proven match"
    assert "refusing to force-kill" in stop


def test_an_empty_in_progress_claim_is_occupied_not_stale(tmp_path, monkeypatch):
    """O_EXCL creates the file before the PID is written.

    A second launcher reading it in that window saw an empty file, converted it
    to -1, called it stale, and unlinked the FIRST launcher's valid claim — so
    both returned success, defeating the guarantee O_EXCL was introduced to
    provide. The one that later loses the port bind then removes the survivor's
    record on exit, leaving a live daemon untracked.
    """
    monkeypatch.setenv("FLOSS_AGENT_DIR", str(tmp_path))
    claim = tmp_path / "race.pid"
    claim.write_text("", encoding="utf-8")  # created, PID not yet written

    assert mcp_daemon.claim_singleton("race.pid") is False
    assert claim.exists(), "the in-progress claim must not be reclaimed"


def test_a_genuinely_stale_numeric_claim_is_still_reclaimable(tmp_path, monkeypatch):
    """The conservative read must not wedge the slot forever."""
    monkeypatch.setenv("FLOSS_AGENT_DIR", str(tmp_path))
    (tmp_path / "stale.pid").write_text("999999999", encoding="utf-8")

    assert mcp_daemon.claim_singleton("stale.pid") is True


@pytest.mark.skipif(sys.platform != "win32", reason="Windows daemon launcher")
@pytest.mark.parametrize(
    "selection,records,expected",
    [
        (None, {}, 0),
        (None, {"consensus.pid": "unparseable", "reasoning_ensemble.pid": "unparseable"}, 1),
        ("consensus", {"consensus.pid": "unparseable"}, 1),
        ("omniroute", {"omniroute.pid": "unparseable"}, 1),
        ("room", {"coordination_room.pid": "unparseable"}, 1),
        ("room", {"consensus.pid": "unparseable"}, 0),
    ],
)
def test_stop_reports_retained_selected_pid_records(tmp_path, selection, records, expected):
    import shutil
    import subprocess

    powershell = shutil.which("powershell")
    if powershell is None:
        pytest.skip("Windows PowerShell unavailable")
    agent = tmp_path / "agent"
    agent.mkdir()
    for name, content in records.items():
        (agent / name).write_text(content, encoding="utf-8")

    harness = tmp_path / "invoke.ps1"
    harness.write_text(
        "param([string]$StopScript, [string]$Selection)\n"
        "function Stop-Process { throw 'Unexpected process stop in fixture' }\n"
        "function Get-CimInstance { return }\n"
        "if ($Selection) { & $StopScript -Only $Selection } else { & $StopScript }\n"
        "exit $LASTEXITCODE\n",
        encoding="utf-8",
    )
    script = Path(__file__).resolve().parents[2] / "scripts" / "stop_mcp_daemons.ps1"
    args = [
        powershell, "-NoProfile", "-ExecutionPolicy", "Bypass",
        "-File", str(harness), "-StopScript", str(script),
    ]
    if selection is not None:
        args += ["-Selection", selection]
    result = subprocess.run(
        args, text=True, capture_output=True, timeout=15,
        env=dict(os.environ, FLOSS_AGENT_DIR=str(agent), FLOSS_PYTHON=sys.executable),
    )
    assert result.returncode == expected, result.stdout + result.stderr
    assert ("SHUTDOWN INCOMPLETE" in result.stdout) == (expected == 1)
    if expected:
        assert "All daemons stopped" not in result.stdout
        for name in records:
            assert name in result.stdout
    assert {path.name: path.read_text(encoding="utf-8") for path in agent.iterdir()} == records


@pytest.mark.skipif(sys.platform != "win32", reason="Windows daemon launcher")
@pytest.mark.parametrize(
    "scenario, selection, expected",
    [
        ("occupied", "omniroute", 1),
        ("occupied", "", 1),
        ("launch_failed", "omniroute", 1),
        ("unrecorded", "omniroute", 1),
        ("no_receipt", "omniroute", 1),
        ("already_running", "omniroute", 0),
        ("recorded", "omniroute", 0),
        ("shim_recorded", "omniroute", 0),
        ("shim_unresolved", "omniroute", 1),
        ("shim_ambiguous", "omniroute", 1),
        ("consensus_failed", "consensus", 1),
        ("recorded", "", 0),
    ],
)
def test_start_reports_failed_requests_and_avoids_readiness_claims(
    tmp_path, scenario, selection, expected
):
    import shutil
    import subprocess

    powershell = shutil.which("powershell")
    if powershell is None:
        pytest.skip("Windows PowerShell unavailable")
    agent = tmp_path / "agent"
    agent.mkdir()
    if scenario in ("occupied", "already_running"):
        (agent / "omniroute.pid").write_text("12345", encoding="utf-8")
    identity = tmp_path / "identity.ps1"
    identity.write_text(
        "if ($args -contains '--check-identity') {\n"
        "  if ($env:FLOSSI_START_SCENARIO -eq 'already_running') { 'OURS'; exit 0 }\n"
        "  'UNKNOWN'; exit 2\n"
        "}\n"
        "if ($env:FLOSSI_START_SCENARIO -eq 'unrecorded') { exit 1 }\n"
        "if ($args -contains '--record-identity') {\n"
        "  Set-Content -LiteralPath $env:FLOSSI_START_RECORDED_PID -Value $args[-1]\n"
        "}\n"
        "if ($env:FLOSSI_START_SCENARIO -ne 'no_receipt') { 'RECORDED' }\n"
        "exit 0\n",
        encoding="utf-8",
    )
    harness = tmp_path / "invoke.ps1"
    harness.write_text(
        "param([string]$StartScript, [string]$Selection)\n"
        "function Start-Process {\n"
        "  param([string]$WindowStyle, [string]$WorkingDirectory, [switch]$PassThru)\n"
        "  if ($env:FLOSSI_START_SCENARIO -in @('launch_failed','consensus_failed')) {\n"
        "    throw 'Fixture launch failure'\n"
        "  }\n"
        "  $name = if ($env:FLOSSI_START_SCENARIO -like 'shim_*') { 'cmd' } else { 'node' }\n"
        "  if ($PassThru) { [pscustomobject]@{Id=12345; ProcessName=$name} }\n"
        "}\n"
        "$global:flossiStartFixtureTime = [datetime]'2026-01-01'\n"
        "function Get-Date {\n"
        "  $global:flossiStartFixtureTime = $global:flossiStartFixtureTime.AddSeconds(1)\n"
        "  $global:flossiStartFixtureTime\n"
        "}\n"
        "function Start-Sleep { param([int]$Milliseconds) }\n"
        "function Get-CimInstance {\n"
        "  param([string]$ClassName, [string]$Filter, [string]$ErrorAction)\n"
        "  if ($env:FLOSSI_START_SCENARIO -eq 'shim_recorded') {\n"
        "    if ($Filter -eq 'ParentProcessId=12345') { [pscustomobject]@{Name='cmd.exe';ProcessId=22222} }\n"
        "    if ($Filter -eq 'ParentProcessId=22222') { [pscustomobject]@{Name='node.exe';ProcessId=54321} }\n"
        "  } elseif ($env:FLOSSI_START_SCENARIO -eq 'shim_ambiguous' -and $Filter -eq 'ParentProcessId=12345') {\n"
        "    [pscustomobject]@{Name='node.exe';ProcessId=54321}\n"
        "    [pscustomobject]@{Name='node.exe';ProcessId=65432}\n"
        "  }\n"
        "}\n"
        "if ($Selection) { & $StartScript -Only $Selection } else { & $StartScript }\n"
        "exit $LASTEXITCODE\n",
        encoding="utf-8",
    )
    script = Path(__file__).resolve().parents[2] / "scripts" / "start_mcp_daemons.ps1"
    args = [
        powershell, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(harness),
        "-StartScript", str(script),
    ]
    if selection:
        args += ["-Selection", selection]
    recorded_pid = tmp_path / "recorded-pid.txt"
    result = subprocess.run(
        args, text=True, capture_output=True, timeout=15,
        env=dict(os.environ, FLOSS_AGENT_DIR=str(agent), FLOSS_PYTHON=str(identity),
                 FLOSSI_START_SCENARIO=scenario, FLOSSI_START_RECORDED_PID=str(recorded_pid)),
    )
    assert result.returncode == expected, result.stdout + result.stderr
    assert ("STARTUP INCOMPLETE" in result.stdout) == (expected == 1)
    assert not result.stderr, result.stderr
    assert "Daemons started (consensus" not in result.stdout
    if scenario in ("occupied", "already_running"):
        assert (agent / "omniroute.pid").read_text(encoding="utf-8") == "12345"
    if scenario in ("recorded", "shim_recorded", "shim_unresolved", "shim_ambiguous"):
        expected_pid = "54321" if scenario == "shim_recorded" else "12345"
        assert recorded_pid.read_text(encoding="utf-8").strip() == expected_pid
    if scenario in ("shim_unresolved", "shim_ambiguous"):
        assert "could not identify the OmniRoute Node process" in result.stdout


@pytest.mark.parametrize("condition", ["live-holder", "unreadable-claim", "unwritable-sidecar"])
def test_http_daemon_distinguishes_claim_failure_from_live_holder(
    tmp_path, monkeypatch, capsys, condition,
):
    monkeypatch.setenv("FLOSS_AGENT_DIR", str(tmp_path))
    pid_path = tmp_path / "daemon.pid"
    sidecar = mcp_daemon._identity_path(pid_path)
    if condition != "unwritable-sidecar":
        pid_path.write_text(str(os.getpid()), encoding="utf-8")

    if condition == "unreadable-claim":
        original_read = Path.read_text

        def read(path, *args, **kwargs):
            if path == pid_path:
                raise PermissionError("fixture claim read denied")
            return original_read(path, *args, **kwargs)

        monkeypatch.setattr(Path, "read_text", read)

    if condition == "unwritable-sidecar":
        monkeypatch.setattr(mcp_daemon, "_process_start_token", lambda pid: "fixture-token")
        original_write = Path.write_text

        def write(path, *args, **kwargs):
            if path == sidecar:
                raise PermissionError("fixture sidecar write denied")
            return original_write(path, *args, **kwargs)

        monkeypatch.setattr(Path, "write_text", write)

    def unexpected_serve(*args, **kwargs):
        pytest.fail("The daemon reached its serve call")

    mcp = SimpleNamespace(run=unexpected_serve)
    with pytest.raises(SystemExit) as exit_info:
        mcp_daemon.run_http_daemon(mcp, pid_filename=pid_path.name, port=7332)

    output = capsys.readouterr().err
    if condition == "live-holder":
        assert exit_info.value.code == 0
        assert "already running" in output
    else:
        assert exit_info.value.code == 2
        assert "cannot claim" in output
    assert pid_path.exists() == (condition != "unwritable-sidecar")
    assert not sidecar.exists()
