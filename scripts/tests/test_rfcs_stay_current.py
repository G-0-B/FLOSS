"""Every RFC opens with a summary that somebody checked after the last change to it (operator, 2026-12-30:
"the rfcs need to be frontloaded with an always current summary"), and lists every research section that names it
("or they will never be known about").

What this cannot do: tell whether a summary is right, or notice that code or a pull request has moved on.
"""
from __future__ import annotations

import hashlib
import re
from pathlib import Path

DOCS = Path(__file__).resolve().parents[2] / "docs"
SUMMARY = re.compile(r"(?ms)^## Where this stands \(\d{4}-\d{2}-\d{2}\)\n.*?(?=^## )")
STAMP = re.compile(r"<!-- summary checked against: ([0-9a-f]{12}|TODO) -->")
STATUS = re.compile(r"(?m)^\*\*Status:\*\* (.+?)\s*$")


def stamp_of(text: str) -> str:
    """A fingerprint of everything except the summary itself."""
    return hashlib.sha256(SUMMARY.sub("", text, count=1).encode("utf-8")).hexdigest()[:12]


def anchor(heading: str) -> str:
    """The link GitHub gives a heading."""
    return re.sub(r"[^\w\- ]", "", heading.strip().lower()).replace(" ", "-")


def problems(docs: Path) -> list[str]:
    out = []
    index = (docs / "RFCs" / "README.md").read_text(encoding="utf-8")
    texts = {p.name[:7]: (p.name, p.read_text(encoding="utf-8")) for p in sorted((docs / "RFCs").glob("RFC-*.md"))}
    for rfc, (name, text) in texts.items():
        status = STATUS.search(text)
        if not status:
            out.append(f"{name}: no '**Status:** ...' line")
        elif not re.search(rf"(?m)^\| \[{rfc[4:]}\]\({re.escape(name)}\) \|.*\| {re.escape(status[1])} \|$", index):
            out.append(f"{name}: the list in RFCs/README.md does not give the same status: {status[1]}")
        summary, first = SUMMARY.search(text), re.search(r"(?m)^## ", text)
        if not summary or summary.start() != first.start():
            out.append(f"{name}: the first section must be '## Where this stands (YYYY-MM-DD)'")
            continue
        found, now = STAMP.search(summary[0]), stamp_of(text)
        if not found or found[1] != now:
            out.append(f"{name}: the text changed after its summary was last checked. Read 'Where this stands' against "
                       f"the change, correct it and its date, then write <!-- summary checked against: {now} -->")
    for note in sorted((docs / "research").glob("*.md")):
        seen: dict[str, int] = {}
        for section in re.split(r"(?m)^(?=## )", note.read_text(encoding="utf-8"))[1:]:
            to = anchor(section.split("\n", 1)[0][3:])
            seen[to] = seen.get(to, -1) + 1    # GitHub numbers a repeated heading: new, new-1
            link = f"](../research/{note.name}#{to}{f'-{seen[to]}' if seen[to] else ''})"
            for rfc in sorted(set(re.findall(r"RFC-\d{3}", section)) & set(texts)):
                name, text = texts[rfc]
                if link not in text and not (STATUS.search(text) or [""])[0].startswith("**Status:** Retired"):
                    out.append(f"{name}: does not list a research section that names it: [...{link}")
    return out


def test_every_rfc_is_current():
    found = problems(DOCS)
    assert not found, "\n" + "\n".join(found)


def write(tmp_path: Path, body: str = "Body.\n", status: str = "Accepted", listed: str = "Accepted", note: str = "",
          stamp: str | None = None) -> Path:
    (tmp_path / "RFCs").mkdir()
    (tmp_path / "research").mkdir()
    head, tail = f"# RFC-002: X\n\n**Status:** {status}\n\n", f"## Problem\n\n{body}"
    summary = "## Where this stands (2026-12-30)\n\n<!-- summary checked against: {} -->\n\n"
    right = stamp_of(head + summary.format("TODO") + tail)
    (tmp_path / "RFCs/RFC-002-x.md").write_text(head + summary.format(stamp or right) + tail, encoding="utf-8")
    (tmp_path / "RFCs/README.md").write_text(f"| [002](RFC-002-x.md) | X | {listed} |\n", encoding="utf-8")
    (tmp_path / "research/n.md").write_text(note, encoding="utf-8")
    return tmp_path


def test_a_checked_summary_passes(tmp_path):
    assert problems(write(tmp_path)) == []


def test_a_change_below_needs_a_new_look_at_the_summary(tmp_path):
    docs = write(tmp_path)
    rfc = docs / "RFCs/RFC-002-x.md"
    rfc.write_text(rfc.read_text(encoding="utf-8") + "The rule is gone.\n", encoding="utf-8")
    (found,) = problems(docs)
    assert "summary was last checked" in found and stamp_of(rfc.read_text(encoding="utf-8")) in found


def test_the_summary_comes_first(tmp_path):
    docs = write(tmp_path)
    rfc = docs / "RFCs/RFC-002-x.md"
    rfc.write_text(rfc.read_text(encoding="utf-8").replace("## Where", "## Facts\n\n## Where"), encoding="utf-8")
    assert any("first section" in p for p in problems(docs))


def test_the_list_gives_the_same_status(tmp_path):
    assert any("same status" in p for p in problems(write(tmp_path, listed="Being built")))


def test_a_research_section_that_names_an_rfc_must_be_listed_there(tmp_path):
    note = "# N\n\n## Old\n\nNothing.\n\n## Delta 2026-12-30: \"a\" or b\n\nThis matters for RFC-002's record.\n"
    (found,) = problems(write(tmp_path, note=note))
    assert "../research/n.md#delta-2026-12-30-a-or-b)" in found


def test_a_listed_section_passes(tmp_path):
    body = "[n](../research/n.md#new)\n"
    assert problems(write(tmp_path, body=body, note="## New\n\nFor RFC-002.\n")) == []


def test_a_retired_rfc_needs_no_new_findings(tmp_path):
    docs = write(tmp_path, status="Retired 2026-12-30", listed="Retired 2026-12-30", note="## New\n\nRFC-002 again.\n")
    assert problems(docs) == []


def test_a_second_section_with_the_same_heading_has_its_own_link(tmp_path):
    body = "[n](../research/n.md#new)\n"
    (found,) = problems(write(tmp_path, body=body, note="## New\n\nFor RFC-002.\n\n## New\n\nAlso for RFC-002.\n"))
    assert "../research/n.md#new-1)" in found


def test_the_address_as_plain_text_is_no_link(tmp_path):
    assert problems(write(tmp_path, body="(../research/n.md#new)\n", note="## New\n\nFor RFC-002.\n"))
