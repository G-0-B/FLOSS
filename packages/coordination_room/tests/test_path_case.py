"""On Windows, one file has one holder however its name is capitalised.

resolve() gives a file that exists the capitals it has on disk, but keeps a
path that does not exist yet as it was typed. So `new_file.py` and
`NEW_FILE.py` were two claims on one future file, and a claim could not be
released once the file had been created with other capitals.

The Windows rule is put in place by hand here, so these also run on Linux, where
CI runs. Tests marked `windows_only` need the real file system.

Production change that would make these fail: comparing claims by their exact
spelling on Windows, ignoring case anywhere else, merging two claims an older
version logged, or logging a release under another spelling than its claim.
"""

from __future__ import annotations

import json
import ntpath
import posixpath
import sys
from pathlib import Path

import pytest

_THIS_DIR = Path(__file__).parent
_REPO_ROOT = _THIS_DIR.parent.parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from packages.coordination_room import paths  # noqa: E402
from packages.coordination_room.board import live_claims  # noqa: E402
from packages.coordination_room.claims import ClaimConflict  # noqa: E402
from packages.coordination_room.gateway import CoordinationRoomTools  # noqa: E402
from packages.coordination_room.room import CoordinationRoom  # noqa: E402

windows_only = pytest.mark.skipif(sys.platform != "win32", reason="needs Windows")


@pytest.fixture
def windows(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(paths, "normcase", ntpath.normcase)


@pytest.fixture
def posix(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(paths, "normcase", posixpath.normcase)


def _room(root: Path) -> CoordinationRoom:
    return CoordinationRoom(root=root, log_path=root / "events.jsonl")


def _old_log(root: Path, *rows: tuple[str, str, str]) -> None:
    """A log as an older version wrote it: (type, agent, path) per row."""
    text = "".join(
        json.dumps({"seq": n, "type": kind, "agent_id": agent, "path": path}) + "\n"
        for n, (kind, agent, path) in enumerate(rows, 1)
    )
    (root / "events.jsonl").write_text(text, encoding="utf-8")


def _paths_logged(room: CoordinationRoom) -> list[tuple[str, str]]:
    return [(e["type"], e["path"]) for e in room.read()]


@windows_only
def test_real_windows_refuses_the_second_claim_on_a_new_file(tmp_path: Path):
    room = _room(tmp_path)
    room.claim("grok", "new_file.py")
    with pytest.raises(ClaimConflict):
        room.claim("claude", "NEW_FILE.py")


@windows_only
def test_real_windows_releases_after_the_file_appears_with_other_capitals(tmp_path: Path):
    room = _room(tmp_path)
    room.claim("grok", "new_file.py")
    (tmp_path / "New_File.py").write_text("x", encoding="utf-8")
    room.release("grok", "new_file.py")
    assert room.state()["claims"] == {}


def test_second_agent_conflicts_and_is_told_the_claimed_spelling(tmp_path: Path, windows):
    tools = CoordinationRoomTools(root=tmp_path, log_path=tmp_path / "events.jsonl")
    tools.room_claim("grok", "Src/New_File.py")
    reply = json.loads(tools.room_claim("claude", "src/NEW_FILE.py"))
    assert reply == {
        "ok": False, "error": "conflict", "holder": "grok", "path": "Src/New_File.py",
    }
    assert json.loads(tools.room_state())["claims"] == {"Src/New_File.py": "grok"}


def test_same_agent_reclaim_in_other_capitals_adds_no_row(tmp_path: Path, windows):
    room = _room(tmp_path)
    first = room.claim("grok", "New_File.py")
    assert room.claim("grok", "new_file.py") == first
    assert _paths_logged(room) == [("claim", "New_File.py")]


def test_release_in_other_capitals_is_logged_under_the_claimed_spelling(tmp_path: Path, windows):
    """An older version, and the board, replay rows by exact spelling."""
    room = _room(tmp_path)
    room.claim("grok", "New_File.py")
    assert room.release("grok", "NEW_FILE.py")["path"] == "New_File.py"
    assert _paths_logged(room) == [("claim", "New_File.py"), ("release", "New_File.py")]
    assert live_claims(room.read()) == {}
    assert _room(tmp_path).state()["claims"] == {}


def test_another_agent_cannot_release_it_in_other_capitals(tmp_path: Path, windows):
    room = _room(tmp_path)
    room.claim("grok", "New_File.py")
    with pytest.raises(ClaimConflict) as exc:
        room.release("claude", "new_file.py")
    assert exc.value.holder == "grok"
    assert room.state()["claims"] == {"New_File.py": "grok"}


def test_two_holders_in_an_old_log_can_each_release(tmp_path: Path, windows):
    _old_log(tmp_path, ("claim", "grok", "new_file.py"), ("claim", "claude", "NEW_FILE.py"))
    room = _room(tmp_path)
    assert room.state()["claims"] == {"new_file.py": "grok", "NEW_FILE.py": "claude"}

    room.release("grok", "NEW_FILE.py")
    assert room.state()["claims"] == {"NEW_FILE.py": "claude"}
    with pytest.raises(ClaimConflict):
        room.claim("grok", "new_file.py")

    room.release("claude", "NEW_FILE.py")
    assert room.state()["claims"] == {}
    assert room.claim("grok", "new_file.py")["ok"] is True


def test_two_holders_in_an_old_log_are_not_told_ok_again(tmp_path: Path, windows):
    _old_log(tmp_path, ("claim", "grok", "new_file.py"), ("claim", "claude", "NEW_FILE.py"))
    with pytest.raises(ClaimConflict) as exc:
        _room(tmp_path).claim("grok", "new_file.py")
    assert exc.value.holder == "claude"


def test_one_agent_holding_both_spellings_releases_the_one_it_names(tmp_path: Path, windows):
    _old_log(tmp_path, ("claim", "grok", "a.py"), ("claim", "grok", "A.py"))
    room = _room(tmp_path)
    room.release("grok", "A.py")
    assert room.state()["claims"] == {"a.py": "grok"}
    room.release("grok", "A.py")
    assert room.state()["claims"] == {}


def test_a_failed_release_row_keeps_the_claim_as_it_was(tmp_path: Path, windows, monkeypatch):
    room = _room(tmp_path)
    room.claim("grok", "New_File.py")

    def full_disk(*_args, **_kwargs):
        raise OSError("disk full")

    monkeypatch.setattr(room._log, "append", full_disk)
    with pytest.raises(OSError):
        room.release("grok", "new_file.py")
    assert room.state()["claims"] == {"New_File.py": "grok"}


def test_capitals_still_tell_two_files_apart_elsewhere(tmp_path: Path, posix):
    room = _room(tmp_path)
    room.claim("grok", "Makefile")
    room.claim("claude", "makefile")
    assert room.state()["claims"] == {"Makefile": "grok", "makefile": "claude"}
    room.release("grok", "Makefile")
    assert room.state()["claims"] == {"makefile": "claude"}
