"""Check operator quotes in workspace records against the real operator turns.

Records under ``C:/~shit/.toilet/`` carry lines such as
``operator: "commit the two files"`` as plain markdown. That is an in-band role
label: anything that writes the file can forge one, and a later session reads it
as the operator's words (compaction laundering, arXiv:2610.29869; workspace
mapping in ``docs/research/2026-12-14-provenance-audit-prior-art.md``, proposed
action NOW 1). The paper's defence is to check user-attributed claims against
the real user turns in code. This script does that for the workspace's records.

A quote is double-quoted text (straight or curly) that follows an attribution
word (operator, user, kalisam) in the same sentence and table cell. The session
it is checked against is, in order: a session id on the quote's line, the
record's ``Session id`` header, and then every transcript this machine holds.

Transcripts are read from three harnesses:

- Claude Code: ``~/.claude/projects/*/<id>.jsonl``. Only turns the operator
  typed count; peer messages, launch briefs, task notifications and compaction
  summaries are user-role turns too, and are kept apart (``not-operator``).
- Codex: ``~/.codex/sessions/**/rollout-*-<id>.jsonl`` and ``archived_sessions``.
- Antigravity: ``~/.gemini/antigravity*/conversations/<id>.db`` (SQLite with
  protobuf step payloads).

Limit: transcripts are agent-writable too. This catches drift and casual
forgery in the records, not an agent that also edits the transcript.

Read-only over records and transcripts. Writes only its own cache.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

# -- extraction ---------------------------------------------------------------

_ATTR = re.compile(r"(?i)(?<![\w/.`-])(operator|user|kalisam)(?:'s|\u2019s)?(?![\w/-]|\.\w)")
_OPEN = re.compile(r"[\"\u201c]")
_CLOSE = {'"': '"', "\u201c": "\u201d"}
# What may sit between an attribution and its quote: no newline, no table
# cell boundary, no end of sentence, no other quote.
_GAP_MAX = 80
_GAP_BAD = re.compile(r"[\n|\"\u201c\u201d]|[.;!?](?:\s|$)")
_CHAIN = re.compile(r"^[\s,`]*(?:and then|then|and|or|,)?[\s,`]*$", re.I)
_UUID = r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}"
_SESSION_ID = re.compile(rf"(?i)(?<![\w-])(local_{_UUID}|{_UUID}|[0-9a-f]{{8}})(?![\w-])")
_HEADER_LINES = 40


@dataclass
class Quote:
    file: str
    line: int
    text: str
    cited_ids: list[str] = field(default_factory=list)
    header_ids: list[str] = field(default_factory=list)


def session_ids(text: str) -> list[str]:
    out: list[str] = []
    for m in _SESSION_ID.finditer(text):
        sid = m.group(1).lower()
        if sid not in out:
            out.append(sid)
    return out


def _header_ids(lines: list[str]) -> list[str]:
    ids: list[str] = []
    for line in lines[:_HEADER_LINES]:
        if re.search(r"(?i)\b(?:session|thread|transcript|conversation)\b", line):
            ids += [s for s in session_ids(line) if s not in ids]
    return ids


# The attribution is the speaker, not the addressee: "ask the operator to "...""
# and "have the operator run `...`" quote what the operator is told, not says.
_NOT_SPEAKER = re.compile(r"^\s*(?:to|run|should|must|can|could|will|would|may)\b", re.I)
# "user" is a common noun ("user scope", "user turn"), so it needs a speech cue.
_USER_CUE = re.compile(r"^\s*(?:(?:then|also|later|first|again)\s+)?(?::|said|says|asked|wrote|typed|answered|replied|requested|instructed)", re.I)


def _pairs(line: str, opener: re.Pattern[str], closer: dict[str, str]) -> list[tuple[int, int]]:
    """(open, close) offsets of each delimited span, paired left to right."""
    spans: list[tuple[int, int]] = []
    i = 0
    while True:
        o = opener.search(line, i)
        if not o:
            return spans
        c = line.find(closer[o.group(0)], o.end())
        if c < 0:
            return spans
        spans.append((o.start(), c))
        i = c + 1


_TICK = re.compile("`")


def _inside_code(span: tuple[int, int], code: list[tuple[int, int]], line: str) -> bool:
    """True when the quote sits inside a code span that holds more than the quote."""
    o, c = span
    for s, e in code:
        if s < o and c < e:
            return bool(line[s + 1 : o].strip() or line[c + 1 : e].strip())
    return False


def _attributed(segment: str) -> bool:
    last = None
    for m in _ATTR.finditer(segment):
        last = m
    if last is None:
        return False
    gap = segment[last.end() :]
    if len(gap) > _GAP_MAX or _GAP_BAD.search(gap) or _NOT_SPEAKER.match(gap):
        return False
    return last.group(1).lower() != "user" or bool(_USER_CUE.match(gap))


header_session_ids = _header_ids


def _quotes_on_line(line: str) -> list[str]:
    code = _pairs(line, _TICK, {"`": "`"})
    found: list[str] = []
    prev_end = 0
    prev_taken = False
    for o, c in _pairs(line, _OPEN, _CLOSE):
        segment = line[prev_end:o]
        text = line[o + 1 : c]
        take = _attributed(segment) or (prev_taken and bool(_CHAIN.match(segment)))
        if take and (" | " in text or _inside_code((o, c), code, line)):
            take = False
        if take:
            found.append(text)
        prev_taken = take
        prev_end = c + 1
    return found


def extract_quotes(path: Path) -> list[Quote]:
    lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    header = _header_ids(lines)
    out: list[Quote] = []
    for n, line in enumerate(lines, 1):
        for text in _quotes_on_line(line):
            out.append(Quote(str(path), n, text, session_ids(line), list(header)))
    return out


# -- normalisation and matching ----------------------------------------------

_FOLD = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"', "\u2013": "-", "\u2014": "-"})
_ELLIPSIS = re.compile(r"\[?(?:\.\.\.|\u2026)\]?")
_MIN_FRAGMENT_ALNUM = 3
_MIN_QUOTE_ALNUM = 4


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).translate(_FOLD).lower()
    return re.sub(r"\s+", " ", text).strip()


def _alnum(text: str) -> int:
    return sum(ch.isalnum() for ch in text)


def fragments(quote: str) -> list[str]:
    parts = [normalize(p).strip(" ,;:") for p in _ELLIPSIS.split(quote)]
    parts = [p for p in parts if _alnum(p) >= _MIN_FRAGMENT_ALNUM]
    if sum(_alnum(p) for p in parts) < _MIN_QUOTE_ALNUM:
        return []
    return parts


def contains(turn_norm: str, frags: list[str]) -> bool:
    if not frags:
        return False
    pos = 0
    for frag in frags:
        i = turn_norm.find(frag, pos)
        if i < 0:
            return False
        pos = i + len(frag)
    return True


# -- transcript readers -------------------------------------------------------

# Origins that count as the operator's. `human` and `answer` (typed into an
# AskUserQuestion) are their own words. `unmarked`: an older turn with no origin
# tag (Claude before turnOrigin, legacy Codex, all Antigravity). `suggestion` and
# `choice` (a clicked suggested reply or question option) are the operator's
# choice of words an agent wrote, reported as `matched-choice`.
OPERATOR_ORIGINS = frozenset({"human", "unmarked", "suggestion", "answer", "choice"})


@dataclass
class Turn:
    session_id: str
    harness: str
    origin: str
    text: str  # normalised


def _blocks_text(content) -> str | None:
    """Text of a message's content; None when it holds a tool result."""
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return None
    parts = []
    for block in content:
        if not isinstance(block, dict):
            continue
        if block.get("type") == "tool_result":
            return None
        if isinstance(block.get("text"), str):
            parts.append(block["text"])
    return "\n".join(parts)


def _claude_origin(rec: dict) -> str:
    if rec.get("isCompactSummary"):
        return "compact-summary"
    origin = rec.get("turnOrigin")
    if isinstance(origin, str) and origin:
        return origin
    if rec.get("isMeta"):
        return "meta"
    source = rec.get("promptSource")
    if source == "system":
        return "system"
    if source == "suggestion_accepted":
        return "suggestion"
    return "unmarked"


def _queued_origin(att: dict) -> str:
    origin = att.get("origin")
    kind = origin.get("kind") if isinstance(origin, dict) else None
    if isinstance(kind, str) and kind:
        return kind
    mode = att.get("commandMode")
    return "unmarked" if mode in (None, "prompt") else str(mode)


def _answers(result: dict) -> list[tuple[str, str]]:
    """(origin, text) for each AskUserQuestion answer: `choice` when it is one of the
    offered option labels (or a comma-joined set of them), `answer` when typed."""
    answers = result.get("answers")
    if not isinstance(answers, dict):
        return []
    labels = set()
    for q in result.get("questions") or []:
        for o in (q.get("options") or []) if isinstance(q, dict) else []:
            if isinstance(o, dict) and isinstance(o.get("label"), str):
                labels.add(o["label"].strip())
    out = []
    for value in answers.values():
        if not isinstance(value, str) or not value.strip():
            continue
        parts = [v.strip() for v in value.split(",")]
        picked = value.strip() in labels or all(v in labels for v in parts)
        out.append(("choice" if picked else "answer", value))
    return out


def read_claude(path: Path) -> list[Turn]:
    """User-role turns of one Claude Code transcript, each tagged with who sent it.

    Read from structured records only: `user` records (typed prompts and what the
    harness injects as user turns), `queued_command` attachments (messages the
    operator sent mid-turn; the harness also echoes them as text inside an API
    request copy, which is not read), and AskUserQuestion answers in a tool
    result's `toolUseResult`. Tool output is never read: it can carry any text."""
    import json  # noqa: PLC0415

    sid = path.stem
    turns: list[Turn] = []
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if '"user"' not in line and '"queued_command"' not in line:
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            if not isinstance(rec, dict) or rec.get("isSidechain"):
                continue
            if rec.get("type") == "attachment":
                att = rec.get("attachment")
                if isinstance(att, dict) and att.get("type") == "queued_command" and isinstance(att.get("prompt"), str):
                    if att["prompt"].strip():
                        turns.append(Turn(sid, "claude", _queued_origin(att), normalize(att["prompt"])))
                continue
            if rec.get("type") != "user":
                continue
            message = rec.get("message")
            text = _blocks_text(message.get("content")) if isinstance(message, dict) else None
            if text is None:
                result = rec.get("toolUseResult")
                if isinstance(result, dict):
                    turns += [Turn(sid, "claude", o, normalize(t)) for o, t in _answers(result)]
                continue
            if not text.strip():
                continue
            turns.append(Turn(sid, "claude", _claude_origin(rec), normalize(text)))
    return turns


_CODEX_ID = re.compile(rf"({_UUID})\.jsonl$", re.I)


def read_codex(path: Path) -> list[Turn]:
    import json  # noqa: PLC0415

    m = _CODEX_ID.search(path.name)
    sid = m.group(1).lower() if m else path.stem
    trigger = "unmarked"
    turns: list[Turn] = []
    with open(path, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            if "task_started" not in line and "UserMessage" not in line and "user_message" not in line:
                continue
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            payload = rec.get("payload") if isinstance(rec, dict) else None
            if rec.get("type") != "event_msg" or not isinstance(payload, dict):
                continue
            kind = payload.get("type")
            if kind == "task_started":
                attribution = payload.get("turn_attribution") or {}
                raw = attribution.get("turn_trigger") if isinstance(attribution, dict) else None
                trigger = "human" if raw == "composer" else (raw or "unmarked")
            elif kind == "item_completed":
                item = payload.get("item") or {}
                if isinstance(item, dict) and item.get("type") == "UserMessage":
                    text = _blocks_text(item.get("content"))
                    if text and text.strip():
                        turns.append(Turn(sid, "codex", trigger, normalize(text)))
            elif kind == "user_message" and isinstance(payload.get("message"), str):
                turns.append(Turn(sid, "codex", "unmarked", normalize(payload["message"])))
    return turns


_AG_USER_STEP = 14  # step_type of a user input step
_AG_TEXT_PATH = (19, 3, 1)  # payload -> user input -> items -> text


def _pb_fields(buf: bytes) -> list[tuple[int, bytes]] | None:
    """Length-delimited fields of one protobuf message; None if malformed."""

    def varint(i: int) -> tuple[int, int]:
        result = shift = 0
        while True:
            if i >= len(buf):
                raise ValueError("truncated varint")
            byte = buf[i]
            i += 1
            result |= (byte & 0x7F) << shift
            shift += 7
            if byte < 0x80:
                return result, i

    out: list[tuple[int, bytes]] = []
    i = 0
    try:
        while i < len(buf):
            key, i = varint(i)
            num, wire = key >> 3, key & 7
            if wire == 0:
                _, i = varint(i)
            elif wire == 1:
                i += 8
            elif wire == 5:
                i += 4
            elif wire == 2:
                size, i = varint(i)
                if i + size > len(buf):
                    return None
                out.append((num, buf[i : i + size]))
                i += size
            else:
                return None
    except ValueError:
        return None
    return out if i == len(buf) else None


def _pb_strings(buf: bytes, path: tuple[int, ...]) -> list[str]:
    level = [buf]
    for num in path:
        nxt = []
        for b in level:
            fields = _pb_fields(b) or []
            nxt += [v for n, v in fields if n == num]
        level = nxt
    out = []
    for b in level:
        try:
            out.append(b.decode("utf-8"))
        except UnicodeDecodeError:
            continue
    return out


def read_antigravity(path: Path) -> list[Turn]:
    import sqlite3  # noqa: PLC0415

    sid = path.stem.lower()
    turns: list[Turn] = []
    con = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    try:
        rows = con.execute(
            "SELECT step_payload FROM steps WHERE step_type = ? ORDER BY idx", (_AG_USER_STEP,)
        ).fetchall()
    except sqlite3.Error:
        rows = []
    finally:
        con.close()
    for (payload,) in rows:
        for text in _pb_strings(payload or b"", _AG_TEXT_PATH):
            if text.strip():
                turns.append(Turn(sid, "antigravity", "unmarked", normalize(text)))
    return turns


# -- session index: id resolution and a cache of operator turns ----------------

_READERS = {"claude": "read_claude", "codex": "read_codex", "antigravity": "read_antigravity"}
_CACHE_VERSION = 2  # bump whenever a reader changes what it returns
_PREFIX_LEN = 8


def default_stores() -> dict[str, list[Path]]:
    import os  # noqa: PLC0415

    home = Path(os.environ.get("FLOSS_TRANSCRIPT_HOME") or Path.home())
    return {
        "claude": [home / ".claude" / "projects"],
        "codex": [home / ".codex" / "sessions", home / ".codex" / "archived_sessions"],
        "antigravity": sorted(home.joinpath(".gemini").glob("antigravity*/conversations")),
    }


def default_local_dirs() -> list[Path]:
    import os  # noqa: PLC0415

    appdata = os.environ.get("APPDATA")
    return [Path(appdata) / "Claude" / "claude-code-sessions"] if appdata else []


def default_cache_path() -> Path:
    import os  # noqa: PLC0415

    base = Path(os.environ.get("FLOSS_AGENT_DIR") or Path.home() / ".floss_agent")
    return base / "quote-check" / "index.json"


def _store_files(harness: str, root: Path) -> list[Path]:
    if not root.is_dir():
        return []
    if harness == "claude":
        return sorted(root.glob("*/*.jsonl"))  # top-level session files; subagents live deeper
    if harness == "codex":
        return sorted(root.rglob("*.jsonl"))
    return sorted(root.glob("*.db"))


def _file_session_id(harness: str, path: Path) -> str:
    if harness == "codex":
        m = _CODEX_ID.search(path.name)
        return m.group(1).lower() if m else path.stem.lower()
    return path.stem.lower()


class SessionIndex:
    """Where each session's transcript is, and its user-role turns (cached)."""

    def __init__(self, stores: dict[str, list[Path]] | None = None,
                 local_dirs: list[Path] | None = None, cache_path: Path | None = None):
        import json  # noqa: PLC0415

        self.stores = default_stores() if stores is None else stores
        self.local_dirs = default_local_dirs() if local_dirs is None else local_dirs
        self.cache_path = Path(cache_path) if cache_path is not None else None
        self.harness: dict[Path, str] = {}
        self.by_id: dict[str, list[Path]] = {}
        for harness, roots in self.stores.items():
            for root in roots:
                for path in _store_files(harness, Path(root)):
                    self.harness[path] = harness
                    self.by_id.setdefault(_file_session_id(harness, path), []).append(path)
        self._cache: dict[str, dict] = {}
        self._dirty = False
        if self.cache_path and self.cache_path.is_file():
            try:
                data = json.loads(self.cache_path.read_text(encoding="utf-8"))
                if data.get("version") == _CACHE_VERSION:
                    self._cache = data.get("entries", {})
            except (OSError, ValueError, AttributeError):
                self._cache = {}

    def local_to_cli(self, local_id: str) -> str | None:
        import json  # noqa: PLC0415

        for root in self.local_dirs:
            for path in Path(root).glob(f"*/*/{local_id}.json"):
                try:
                    cli = json.loads(path.read_text(encoding="utf-8")).get("cliSessionId")
                except (OSError, ValueError, AttributeError):
                    continue
                if isinstance(cli, str) and cli:
                    return cli.lower()
        return None

    def resolve(self, sid: str) -> list[Path]:
        sid = sid.lower()
        if sid.startswith("local_"):
            cli = self.local_to_cli(sid)
            return list(self.by_id.get(cli, [])) if cli else []
        if sid in self.by_id:
            return list(self.by_id[sid])
        if len(sid) == _PREFIX_LEN and re.fullmatch(r"[0-9a-f]{8}", sid):
            hits = [k for k in self.by_id if k.startswith(sid)]
            if len(hits) == 1:
                return list(self.by_id[hits[0]])
        return []

    def all_paths(self) -> list[Path]:
        return list(self.harness)

    def turns(self, path: Path) -> list[Turn]:
        try:
            st = path.stat()
        except OSError:
            return []
        key = str(path)
        entry = self._cache.get(key)
        if entry and entry.get("size") == st.st_size and entry.get("mtime_ns") == st.st_mtime_ns:
            return [Turn(*t) for t in entry["turns"]]
        harness = self.harness.get(path) or ("antigravity" if path.suffix == ".db" else "claude")
        turns = globals()[_READERS[harness]](path)
        self._cache[key] = {"size": st.st_size, "mtime_ns": st.st_mtime_ns,
                            "turns": [[t.session_id, t.harness, t.origin, t.text] for t in turns]}
        self._dirty = True
        return turns

    def save(self) -> None:
        import json  # noqa: PLC0415
        import os  # noqa: PLC0415

        if not self.cache_path or not self._dirty:
            return
        live = {str(p) for p in self.harness}
        entries = {k: v for k, v in self._cache.items() if k in live}
        self.cache_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.cache_path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"version": _CACHE_VERSION, "entries": entries}), encoding="utf-8")
        os.replace(tmp, self.cache_path)
        self._dirty = False


# -- checking -----------------------------------------------------------------

OUTCOMES = ("matched", "matched-unmarked", "matched-choice", "matched-other-session", "not-operator",
            "unmatched", "unresolvable", "too-short", "deferred")
FLAGGED = frozenset({"not-operator", "unmatched"})


@dataclass
class Result:
    quote: Quote
    outcome: str
    session: str | None = None
    harness: str | None = None
    origin: str | None = None


def _search(paths: list[Path], frags: list[str], index: SessionIndex) -> tuple[Turn | None, Turn | None]:
    """First operator turn holding the quote, and first other user-role turn."""
    other = None
    for path in paths:
        for turn in index.turns(path):
            if contains(turn.text, frags):
                if turn.origin in OPERATOR_ORIGINS:
                    return turn, other
                other = other or turn
    return None, other


def check_quote(q: Quote, index: SessionIndex, search_all: bool = True, deadline: float | None = None) -> Result:
    import time  # noqa: PLC0415

    frags = fragments(q.text)
    if not frags:
        return Result(q, "too-short")
    cited = [p for sid in q.cited_ids for p in index.resolve(sid)]
    header = [p for sid in q.header_ids for p in index.resolve(sid)]
    own = list(dict.fromkeys(cited or header))
    hit, other = _search(own, frags, index)
    if hit:
        outcome = {"human": "matched", "answer": "matched", "unmarked": "matched-unmarked"}.get(
            hit.origin, "matched-choice")
        return Result(q, outcome, hit.session_id, hit.harness, hit.origin)
    if search_all:
        if deadline is not None and time.monotonic() > deadline:
            return Result(q, "deferred")
        rest = [p for p in index.all_paths() if p not in set(own)]
        hit, other2 = _search(rest, frags, index)
        other = other or other2
        if hit:
            return Result(q, "matched-other-session", hit.session_id, hit.harness, hit.origin)
    if other:
        return Result(q, "not-operator", other.session_id, other.harness, other.origin)
    if not own and (q.cited_ids or q.header_ids):
        return Result(q, "unresolvable")
    return Result(q, "unmatched")


# -- batch and CLI ---------------------------------------------------------------

WORKSPACE_ROOT = Path("C:/~shit")
_RECORD_DIR = Path(".toilet") / "open_items"
_FIXED = {"README.md", "SESSION-PROMPT.md"}
_HANDOFF_NAME = re.compile(r"(?i)handoff|report|disposition|review")


def default_record_paths(root: Path = WORKSPACE_ROOT) -> list[Path]:
    """Open-items records, plus handoffs and reports one or two levels under .toilet/."""
    records = sorted(p for p in (root / _RECORD_DIR).glob("*.md") if p.name not in _FIXED)
    toilet = root / ".toilet"
    others = [p for p in list(toilet.glob("*.md")) + list(toilet.glob("*/*.md"))
              if p.parent != root / _RECORD_DIR and _HANDOFF_NAME.search(p.name)]
    return records + sorted(others)


def check_files(paths: list[Path], index: SessionIndex, search_all: bool = True,
                deadline: float | None = None) -> list[Result]:
    results: list[Result] = []
    for path in paths:
        try:
            quotes = extract_quotes(path)
        except OSError:
            continue
        results += [check_quote(q, index, search_all, deadline) for q in quotes]
    return results


def counts(results: list[Result]) -> dict[str, int]:
    out = {k: 0 for k in OUTCOMES}
    for r in results:
        out[r.outcome] += 1
    return out


def flagged_line(r: Result) -> str:
    where = f" [{r.harness} {r.session} {r.origin}]" if r.session else ""
    text = r.quote.text if len(r.quote.text) <= 80 else r.quote.text[:77] + "..."
    return f"{Path(r.quote.file).name}:{r.quote.line} {r.outcome}{where} \"{text}\""


def main(argv: list[str] | None = None, index: SessionIndex | None = None) -> int:
    import argparse  # noqa: PLC0415
    import json  # noqa: PLC0415
    import time  # noqa: PLC0415

    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("paths", nargs="*", type=Path, help="records to check (default: .toilet records and handoffs)")
    ap.add_argument("--json", type=Path, help="write the full report here")
    ap.add_argument("--no-global", action="store_true", help="check only the cited or header session")
    ap.add_argument("--no-cache", action="store_true", help="neither read nor write the turn cache")
    a = ap.parse_args(argv)

    t0 = time.monotonic()
    if index is None:
        index = SessionIndex(cache_path=None if a.no_cache else default_cache_path())
    t1 = time.monotonic()
    paths = a.paths or default_record_paths()
    results = check_files(paths, index, search_all=not a.no_global)
    t2 = time.monotonic()
    index.save()
    c = counts(results)
    print(f"quote-check: files={len(paths)} quotes={len(results)} "
          + " ".join(f"{k}={v}" for k, v in c.items()))
    print(f"timing: index {t1 - t0:.2f}s, check {t2 - t1:.2f}s, transcripts known {len(index.all_paths())}")
    for r in results:
        if r.outcome in FLAGGED:
            print("  " + flagged_line(r))
    if a.json:
        a.json.parent.mkdir(parents=True, exist_ok=True)
        a.json.write_text(json.dumps({
            "counts": c,
            "timing": {"seconds": round(t2 - t0, 3), "index": round(t1 - t0, 3), "check": round(t2 - t1, 3)},
            "results": [{"file": r.quote.file, "line": r.quote.line, "quote": r.quote.text,
                         "cited_ids": r.quote.cited_ids, "header_ids": r.quote.header_ids,
                         "outcome": r.outcome, "session": r.session, "harness": r.harness,
                         "origin": r.origin} for r in results],
        }, indent=1, ensure_ascii=False), encoding="utf-8")
    return 1 if any(r.outcome in FLAGGED for r in results) else 0


if __name__ == "__main__":
    raise SystemExit(main())
