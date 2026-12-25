"""Exercise the CLI's writer guard across processes without live anchor data."""

import subprocess
import sys
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

REPO = Path(__file__).resolve().parents[3]
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))

from packages.activity_log.anchor_lock import hold_anchor_writer
from scripts import provenance_anchor as cli


@pytest.mark.parametrize("operation", [cli._publish, cli._witness_upgrade])
def test_writer_waits_before_reading_head_and_recovers_after_exit(
    tmp_path, monkeypatch, operation,
):
    anchor = tmp_path / "anchor.json"
    anchor.write_bytes(b"predecessor fixture")
    ready = tmp_path / "ready"
    owner = """
import os
import sys
from pathlib import Path
from packages.activity_log.anchor_lock import hold_anchor_writer

with hold_anchor_writer(Path(sys.argv[1]), timeout_seconds=1):
    Path(sys.argv[2]).touch()
    sys.stdin.read(1)
    os._exit(0)
"""

    def short_lock(path, *, timeout_seconds):
        return hold_anchor_writer(path, timeout_seconds=0.1)

    monkeypatch.setattr(cli, "hold_anchor_writer", short_lock, raising=False)
    reads = []

    def read_head(path):
        reads.append(path)
        return None

    monkeypatch.setattr(cli.anchor_lib, "load_anchor", read_head)
    args = SimpleNamespace(anchor=anchor, witness_timeout=0, force=False)
    with subprocess.Popen(
        [sys.executable, "-B", "-c", owner, str(anchor), str(ready)],
        stdin=subprocess.PIPE,
        cwd=REPO,
    ) as child:
        try:
            deadline = time.monotonic() + 5
            while not ready.exists():
                assert child.poll() is None
                assert time.monotonic() < deadline
                time.sleep(0.01)
            with pytest.raises(TimeoutError, match="anchor writer lock"):
                operation(args)
            assert reads == []
            assert anchor.read_bytes() == b"predecessor fixture"
        finally:
            child.stdin.close()
            child.wait(timeout=5)
        assert child.returncode == 0

    # The owner died without releasing, and a new writer can enter at once.
    assert operation(args) == (2 if operation is cli._publish else 3)
    assert reads == [anchor]


def test_a_timeout_below_zero_does_not_wait_forever(tmp_path):
    """`--witness-timeout -200` gives a negative total, which filelock reads as no limit."""
    from packages.activity_log.anchor_lock import AnchorWriterBusy

    anchor = tmp_path / "anchor.json"
    with hold_anchor_writer(anchor, timeout_seconds=1):
        with pytest.raises(AnchorWriterBusy):
            with hold_anchor_writer(anchor, timeout_seconds=-80):
                pass
