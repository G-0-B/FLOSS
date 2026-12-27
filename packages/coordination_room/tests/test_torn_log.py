"""A write cut off anywhere, even inside a character, must not stop the room.

append() writes UTF-8 with ensure_ascii=False, so a kill or a full disk can
leave half of a multibyte character at the end of the log.

Production change that would make these fail: decoding the whole file in one
step, dropping a damaged record without counting it, or repairing the log.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

_THIS_DIR = Path(__file__).parent
_REPO_ROOT = _THIS_DIR.parent.parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from packages.coordination_room.log import EventLog  # noqa: E402
from packages.coordination_room.room import CoordinationRoom  # noqa: E402


def _row(seq: int, text: str) -> bytes:
    row = {"seq": seq, "type": "broadcast", "agent_id": "grok", "text": text}
    return json.dumps(row, ensure_ascii=False).encode("utf-8")


def _torn(seq: int, char: str, keep: int) -> bytes:
    """A row cut after `keep` bytes of `char`."""
    encoded = char.encode("utf-8")
    whole = _row(seq, char)
    return whole[: whole.index(encoded) + keep]


@pytest.mark.parametrize(
    ("char", "keep"), [("é", 1), ("€", 1), ("€", 2), ("😀", 1), ("😀", 3)]
)
def test_room_starts_on_a_tail_cut_inside_a_character(tmp_path: Path, char: str, keep: int):
    path = tmp_path / "events.jsonl"
    before = _row(1, "ok") + b"\n" + _torn(2, char, keep)
    path.write_bytes(before)

    room = CoordinationRoom(root=tmp_path, log_path=path)

    assert [e["seq"] for e in room.read()] == [1]
    assert room.state()["log_skipped_lines"] == 1
    assert path.read_bytes() == before


def test_a_damaged_record_in_the_middle_costs_only_itself(tmp_path: Path):
    path = tmp_path / "events.jsonl"
    before = b"\n".join([_row(1, "a€"), _torn(2, "€", 2), _row(3, "c€")]) + b"\n"
    path.write_bytes(before)

    log = EventLog(path)

    assert [(e["seq"], e["text"]) for e in log.load()] == [(1, "a€"), (3, "c€")]
    assert log.skipped == 1
    assert path.read_bytes() == before


def test_the_next_append_keeps_the_torn_bytes_and_starts_its_own_line(tmp_path: Path):
    path = tmp_path / "events.jsonl"
    before = _row(1, "ok") + b"\n" + _torn(2, "€", 2)
    path.write_bytes(before)

    log = EventLog(path)
    assert log.append("broadcast", "grok", text="next €")["seq"] == 2

    assert path.read_bytes().startswith(before)
    assert [e["text"] for e in log.load()] == ["ok", "next €"]
    assert log.skipped == 1
