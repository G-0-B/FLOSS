"""Spec-gate — the "-1 layer" check (decision D7, adopted by Anthony 2026-06-12).

Root cause being fixed (metaharness inventory §4, 2026-06-09): artifacts were
built before being spec'd/committed as deliberate artifacts. This gate makes
that visible: every artifact on a GATED surface must carry a one-line spec
stub in the registry, or `--check` fails closed.

Scope (v0.1) — friction lands ONLY where canon status is claimed:
    GATED:  FLOSS/scripts/*, FLOSS/hooks/*, FLOSS/docs/specs/*, FLOSS/docs/adr/*
    EXEMPT: workspace root, docs/research/ (incl. intake_raw), docs/agent-memory/,
            .agent-surface/, tests/, caches — intake mouths and continuation/seed
            artifacts are definitionally pre-spec and NEVER gated.

Registry: FLOSS/docs/specs/spec-registry.json (hand-edited source of truth).

Reuse gate (ADR-18, operator-approved 2026-07-16, shape B+C): entries carrying
`"tier": 1|2` must also carry a `reuse` block (adopt/extend/compose/build
evidence per docs/specs/reuse-gate.schema.json); `--check` fails closed on
missing/invalid blocks and on new records where nothing was tried. `"emergency": true` downgrades to a warning
until promotion. Tier-2 compose/build verdicts require >=1 direct probe.

Wiring (both, per Anthony 2026-06-12):
    1. Audit path  — `python FLOSS/scripts/spec_gate.py --check` (exit 1 on any
       unregistered gated artifact; run alongside materializer --check sweeps;
       CI canary candidate per orient-handoff deferred decision #10).
    2. Runtime path — hook_post_write.py calls `advisory_note()` on every
       mutating tool call into a gated surface and surfaces the warning as
       hook additionalContext. Advisory only: the hook never blocks (exit 0).

Modes:
    --check               fail-closed audit (default)
    --path <p>            print advisory for one path; always exit 0 (hook use)
    --add <p> --spec "…"  register an artifact [--spec-ref <doc>] [--tier 1|2]
    --list                dump registry entries
"""

from __future__ import annotations

import argparse
import datetime as _dt
import hashlib
import json
import re
from pathlib import Path, PurePosixPath
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
REGISTRY_PATH = REPO_ROOT / "docs" / "specs" / "spec-registry.json"
CANONICAL_REPO_PREFIX = "FLOSS"

# Keep in sync with `gated_surfaces` in FLOSS/docs/specs/spec-registry.json.
# That field is documentation; THIS tuple is what --check actually walks. They
# drifted once already: hooks moved out of scripts/ in cc216f8 (2026-07-26) and
# their four registry entries went silently unenforced until 2026-08-10.
GATED_SURFACES = (
    "FLOSS/scripts",
    "FLOSS/hooks",
    "FLOSS/docs/specs",
    "FLOSS/docs/adr",
)
EXEMPT_SEGMENTS = (
    "/__pycache__/",
    "/scripts/tests/",
    "/.venv/",
    "/venv/",
    "/archive/",
)
EXEMPT_NAMES = ("INDEX.md", ".gitignore", "__init__.py")

# ADR-18 Prior-Art & Reuse Gate (shape B+C, operator-approved 2026-07-16).
# Schema: docs/specs/reuse-gate.schema.json · Spec: docs/specs/reuse-gate.spec.md
# Records searched from this day on must show that an outside candidate was tried
# (operator, 2026-12-28). It replaced an expiry of 120 days.
TRIED_RULE_FROM = _dt.date(2026, 12, 29)
RULED_OUT_REASONS = ("licence", "platform", "gone")
REUSE_REQUIRED_KEYS = (
    "capability",
    "search_date",
    "candidates",
    "verdict",
    "irreducible_delta",
)
REUSE_VERDICTS = ("adopt", "extend", "compose", "build")
# Mirrors the `truth_status` enum in docs/specs/reuse-gate.schema.json, which is
# the project's own truth-label vocabulary minus Blocked (a blocked candidate is
# not prior art you evaluated, it is one you could not).
REUSE_TRUTH_STATUSES = ("Verified", "Specified", "Unverified")


_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _iso_date_problems(
    label: str, value: Any, *, allow_future: bool = False
) -> list[str]:
    """One rule for every date the gate reads. Fourth time is the charm.

    `str(20260825)` is `"20260825"`, and `date.fromisoformat()` accepts that as
    2026-08-25 -- so a JSON number, and the compact string form, both cleared a
    check advertising YYYY-MM-DD. That defect was fixed in `reviewer.date`, then
    again in `probe.date`, then found a third time in `reuse.search_date`.
    Fixing it once more in isolation would have guaranteed a fourth site.

    The type is checked before the shape, and the shape before the parse:
    `bool` is an `int` in Python and would otherwise stringify to "True".
    """
    if isinstance(value, bool) or not isinstance(value, str):
        return [f"{label} must be a YYYY-MM-DD string, got {type(value).__name__}"]
    if not _ISO_DATE_RE.match(value):
        return [f"{label} {value!r} is not YYYY-MM-DD"]
    try:
        parsed = _dt.date.fromisoformat(value)
    except ValueError:
        return [f"{label} {value!r} is not a real date"]
    # `search_date` already rejected future dates and `reviewer.date` /
    # `probe.date` did not, so `2099-01-01` was a real date that let a tier-2
    # entry claim a review or a passing probe had concluded decades before it
    # can occur. That is the fourth instance of one structure fixed at one
    # reader and not its siblings, which is exactly what this helper exists to
    # stop -- so the rule lives here and every caller inherits it.
    #
    # `search_date` opts out only because it carries its own message naming the
    # freshness window; it still rejects the future at its own call site.
    if not allow_future and parsed > _dt.date.today():
        return [
            f"{label} {value!r} is in the future "
            f"({(parsed - _dt.date.today()).days}d ahead); evidence cannot "
            f"predate the event it records"
        ]
    return []


def _registration_hint(rel: str) -> str:
    """The remediation command, which must be one an operator can actually run.

    `--add` refuses to register without an explicit `--tier` -- an omitted tier
    is an exemption, not a default -- so guidance that omitted it pointed at a
    command guaranteed to fail. Tier 1 is the evidence-record default; anything
    architecture-class wants tier 2 and an independent review.
    """
    script_path = Path(__file__).resolve()
    return f'python "{script_path}" --add "{rel}" --spec "<one-line intent>" --tier 1'


def _normalize(path_str: str | Path) -> str | None:
    """Return a canonical FLOSS-prefixed path for a file inside this worktree."""
    canonical_parts = PurePosixPath(str(path_str).replace("\\", "/")).parts
    try:
        if canonical_parts and canonical_parts[0] == CANONICAL_REPO_PREFIX:
            physical_path = _physical_path("/".join(canonical_parts))
            if physical_path is None:
                return None
            resolved = physical_path.resolve()
        else:
            candidate = Path(path_str)
            resolved = (
                candidate if candidate.is_absolute() else REPO_ROOT / candidate
            ).resolve()
    except OSError:
        return None
    try:
        relative = resolved.relative_to(REPO_ROOT.resolve()).as_posix()
    except ValueError:
        return None
    return f"{CANONICAL_REPO_PREFIX}/{relative}"


def _physical_path(canonical_path: str) -> Path | None:
    """Resolve a canonical registry key inside the current physical worktree."""
    parts = PurePosixPath(canonical_path).parts
    if not parts or parts[0] != CANONICAL_REPO_PREFIX:
        return None
    return REPO_ROOT.joinpath(*parts[1:])


def is_gated(path_str: str | Path) -> bool:
    rel = _normalize(path_str)
    if rel is None:
        return False
    norm = "/" + rel.lower() + ("/" if not rel.endswith("/") else "")
    if any(seg in norm for seg in EXEMPT_SEGMENTS):
        return False
    if Path(rel).name in EXEMPT_NAMES:
        return False
    return any(
        rel == surface or rel.startswith(surface + "/") for surface in GATED_SURFACES
    )


def load_registry() -> dict:
    try:
        registry = json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))
        if not isinstance(registry, dict):
            raise ValueError("registry must be a JSON object")
        entries = registry.get("entries", {})
        if not isinstance(entries, dict):
            raise ValueError("registry entries must be a JSON object")
        if any(not isinstance(entry, dict) for entry in entries.values()):
            raise ValueError("every registry entry must be a JSON object")
    except (OSError, ValueError, RecursionError) as exc:
        return {"version": "missing", "entries": {}, "load_error": str(exc)}
    return registry


def advisory_note(path_str: str | Path) -> str | None:
    """One-line advisory for hooks. None when the path is fine. Never raises."""
    try:
        if not is_gated(path_str):
            return None
        rel = _normalize(path_str)
        registry = load_registry()
        if "load_error" in registry:
            return f"spec-gate: registry unreadable ({registry['load_error']})"
        entry = registry.get("entries", {}).get(rel)
        if entry is not None:
            tier = entry.get("tier")
            if tier in (1, 2) and "reuse" not in entry and not entry.get("emergency"):
                return (
                    f"reuse-gate (ADR-18): `{rel}` is tier {tier} but carries no "
                    f"reuse block — record adopt/extend/compose/build evidence in "
                    f"spec-registry.json (schema: docs/specs/reuse-gate.schema.json)"
                )
            return None
        # The tier-2 note sits BEFORE the command, not after it: the command is
        # the last thing in the string so it stays copy-pasteable, and callers
        # that parse the advisory can take everything after the colon.
        return (
            f"spec-gate: `{rel}` is on a gated surface but has no spec stub in "
            f"docs/specs/spec-registry.json — register it (use --tier 2 for "
            f"architecture-class work, which adds an independent reuse review) "
            f"before it ossifies: " + _registration_hint(rel)
        )
    except Exception:  # noqa: BLE001 — advisory must never break a hook
        return None


def _gated_artifacts() -> list[str]:
    found: list[str] = []
    for surface in GATED_SURFACES:
        root = _physical_path(surface)
        if root is None:
            continue
        if not root.exists():
            continue
        for path in sorted(root.rglob("*")):
            if path.is_file() and is_gated(path):
                rel = _normalize(path)
                if rel:
                    found.append(rel)
    return found


# Operator decision 2026-12-18: the manual review protocol sets the rule
# (docs/governance/manual-review-protocol-v1.0.md, Lane A: two to four
# reviewers, each on a different harness, none seeing another's work).
# Families are recorded as a redundancy signal and have no minimum.
REVIEWER_REQUIRED_KEYS = (
    "author_harness",
    "harnesses",
    "families",
    "artifact_sha256",
    "record",
    "record_sha256",
    "outcome",
    "date",
)
REVIEWER_MIN_HARNESSES = 2
REVIEWER_PASSING_OUTCOMES = ("APPROVED",)
# Canonical name -> other spellings. A name outside this table is refused, so
# an invented reviewer cannot raise the count. Add a harness here when the
# project starts using it.
KNOWN_HARNESSES: dict[str, tuple[str, ...]] = {
    "claude-code": ("claude", "claude code cli", "claude code desktop"),
    "codex": ("codex cli", "codex app", "openai codex"),
    "opencode": ("open code", "opencode cli"),
    "antigravity": ("antigravity cli", "antigravity ide"),
    "hermes": ("hermes cli", "hermes agent"),
    "grok": ("grok cli", "grok build"),
    "perplexity": (),
    "chatgpt": (),
    "gemini": ("gemini app", "gemini cli"),
    "github-copilot": ("copilot",),
}
# Tier-2 reviews recorded under the rule before 2026-12-18 (three surfaces,
# four families). Pinned one by one to the sha256 of the recorded block, not
# by date: a date is self-declared, so a cutoff let a new review claim the old
# rule. Never add to this table; re-review and delete the line instead.
LEGACY_REVIEWS: dict[str, str] = {
    "FLOSS/docs/specs/provenance-anchor.spec.md": (
        "a59a29e0eccf164024d98ffa91f645c74c2891ae711925d3c8ab38a328a53378"
    ),
    "FLOSS/docs/specs/reuse-gate.spec.md": (
        "90dcd8c7353567869295565a9b3a7fa240acebbfb23fa1355bd2e0404eed4373"
    ),
    "FLOSS/scripts/preservation_spine.py": (
        "cde1ab2c6e99cca92a097dc2db08e6ca2ceb481173c005731f108aa8c126edca"
    ),
    "FLOSS/scripts/provenance_anchor.py": (
        "a59a29e0eccf164024d98ffa91f645c74c2891ae711925d3c8ab38a328a53378"
    ),
    "FLOSS/scripts/spec_gate.py": (
        "90dcd8c7353567869295565a9b3a7fa240acebbfb23fa1355bd2e0404eed4373"
    ),
}


def _harness_name(value: Any) -> str | None:
    """The canonical harness name, or None if it is not a known one."""
    if not isinstance(value, str):
        return None
    key = " ".join(re.sub(r"[-_\s]+", " ", value).split()).lower()
    for name, aliases in KNOWN_HARNESSES.items():
        if key == name.replace("-", " ") or key in aliases:
            return name
    return None


def _review_block_digest(reviewer: dict) -> str:
    canonical = json.dumps(
        reviewer, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _is_legacy_review(rel: str, reviewer: Any) -> bool:
    expected = LEGACY_REVIEWS.get(rel)
    return (
        expected is not None
        and isinstance(reviewer, dict)
        and _review_block_digest(reviewer) == expected
    )


def _harness_problems(rel: str, reviewer: dict) -> list[str]:
    """Who reviewed: known harnesses, at least two, and never the author's."""
    problems: list[str] = []
    author = _harness_name(reviewer.get("author_harness"))
    if "author_harness" in reviewer and author is None:
        problems.append(
            f"{rel}: reuse.reviewer.author_harness "
            f"{reviewer['author_harness']!r} is an unknown harness"
        )
    if "harnesses" not in reviewer:
        return problems
    values = reviewer["harnesses"]
    if not isinstance(values, list) or not values:
        return [*problems, f"{rel}: reuse.reviewer.harnesses must be a list of names"]
    names = [_harness_name(v) for v in values]
    for value, name in zip(values, names):
        if name is None:
            problems.append(
                f"{rel}: reuse.reviewer.harnesses has unknown harness {value!r}; "
                f"known: {', '.join(KNOWN_HARNESSES)}"
            )
    if author is not None and author in names:
        problems.append(
            f"{rel}: reuse.reviewer.harnesses includes the author's own "
            f"harness ({author}); an author does not review its own work"
        )
    distinct = {n for n in names if n is not None}
    if len(distinct) < REVIEWER_MIN_HARNESSES:
        problems.append(
            f"{rel}: reuse.reviewer.harnesses has {len(distinct)} distinct, "
            f"needs >={REVIEWER_MIN_HARNESSES} (ADR-18 independence rule)"
        )
    return problems


def _record_content_problems(rel: str, reviewer: dict, record: str) -> list[str]:
    """The record must name the artifact, its hash and every reviewer.

    Existence was enough before, so any file in the repository passed as a
    review. This does not prove a review happened; someone can still write a
    false record. It does mean the lie has to be written down, in a file that
    is pinned and can be read.
    """
    if record.strip().replace("\\", "/").removeprefix("FLOSS/") == rel.removeprefix(
        "FLOSS/"
    ):
        return [f"{rel}: reuse.reviewer.record is the artifact; it cannot be its own review"]
    path = _physical_path(record.strip()) or (REPO_ROOT / record.strip())
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []  # _record_problems already reports an unreadable record
    missing: list[str] = []
    if PurePosixPath(rel).name not in text:
        missing.append(PurePosixPath(rel).name)
    sha = reviewer.get("artifact_sha256")
    if isinstance(sha, str) and sha not in text:
        missing.append(f"artifact_sha256 {sha[:16]}...")
    flat = re.sub(r"[-_\s]+", " ", text).lower()
    harnesses = reviewer.get("harnesses")
    for value in harnesses if isinstance(harnesses, list) else []:
        name = _harness_name(value)
        if name and name.replace("-", " ") not in flat:
            missing.append(name)
    if missing:
        return [
            f"{rel}: reuse.reviewer.record {record!r} does not contain "
            f"{', '.join(missing)} — it does not describe this review"
        ]
    return []


def review_drift(rel: str, reviewer: Any) -> str | None:
    """A warning when the artifact changed after the version reviewed.

    Not a failure: a fix after review is normal, and failing here would push
    people to re-stamp the hash without another look.
    """
    if not isinstance(reviewer, dict) or not isinstance(
        reviewer.get("artifact_sha256"), str
    ):
        return None
    current = record_digest(_physical_path(rel) or (REPO_ROOT / rel))
    if current is None or current == reviewer["artifact_sha256"]:
        return None
    return f"{rel}: changed since the version its review covered"


def _reviewer_problems(rel: str, reviewer: Any) -> list[str]:
    """Validate tier-2 independent-review evidence (ADR-18).

    A string is not accepted. The review either happened, in which case naming
    who ran it, what they read and what they concluded costs nothing, or it did
    not, in which case the entry should fail rather than read as done.
    """
    if reviewer is None or (isinstance(reviewer, str) and not reviewer.strip()):
        return [
            f"{rel}: tier 2 requires an independent reuse review "
            f"(`reuse.reviewer`), ADR-18"
        ]
    if not isinstance(reviewer, dict):
        return [
            f"{rel}: tier 2 `reuse.reviewer` must be an object with "
            f"{', '.join(REVIEWER_REQUIRED_KEYS)} — prose does not establish "
            f"that a >={REVIEWER_MIN_HARNESSES}-harness review happened, ADR-18"
        ]
    problems: list[str] = []
    legacy = _is_legacy_review(rel, reviewer)
    if not legacy:
        missing = [k for k in REVIEWER_REQUIRED_KEYS if k not in reviewer]
        if missing:
            problems.append(f"{rel}: reuse.reviewer missing keys: {', '.join(missing)}")
        problems.extend(_harness_problems(rel, reviewer))
        families = reviewer.get("families")
        if "families" in reviewer and (
            not isinstance(families, list)
            or not families
            or not all(isinstance(v, str) and v.strip() for v in families)
        ):
            problems.append(f"{rel}: reuse.reviewer.families must be a list of names")
        sha = reviewer.get("artifact_sha256")
        if "artifact_sha256" in reviewer and not (
            isinstance(sha, str) and re.fullmatch(r"[0-9a-f]{64}", sha)
        ):
            problems.append(
                f"{rel}: reuse.reviewer.artifact_sha256 must be 64 lowercase hex chars"
            )
        if "outcome" in reviewer and reviewer["outcome"] not in REVIEWER_PASSING_OUTCOMES:
            problems.append(
                f"{rel}: reuse.reviewer.outcome {reviewer['outcome']!r} is not "
                f"{' or '.join(REVIEWER_PASSING_OUTCOMES)}; a review that did not "
                f"approve does not clear the gate"
            )
    # Typed, not stringified. This is the same defect as the candidate fields
    # one function above, repeated while fixing them: `str(7).strip()` is
    # non-empty, so `{"outcome": 7, "date": 20260825}` cleared a check whose
    # entire purpose is establishing that a review happened.
    if "outcome" in reviewer:
        outcome = reviewer.get("outcome")
        if not isinstance(outcome, str) or not outcome.strip():
            problems.append(f"{rel}: reuse.reviewer.outcome must be a non-empty string")
    if "date" in reviewer:
        problems.extend(
            _iso_date_problems(f"{rel}: reuse.reviewer.date", reviewer.get("date"))
        )
    if "record" in reviewer:
        record = reviewer.get("record")
        if not isinstance(record, str) or not record.strip():
            problems.append(f"{rel}: reuse.reviewer.record must be a path or ref")
        else:
            problems.extend(_record_problems(rel, record))
            problems.extend(_record_digest_problems(rel, reviewer, record))
            if not legacy:
                problems.extend(_record_content_problems(rel, reviewer, record))
    return problems


PROBE_POSITIVE_PREFIX = "probed:"
PROBE_STATUSES = ("passed", "failed")


def _probe_shape_problems(rel: str, position: int, probe: Any) -> list[str]:
    """Validate a probe against BOTH documented shapes.

    reuse-gate.schema.json declares `probe` as a string or an object with a
    required `status` in passed/failed. Keeping the string-only field rule while
    teaching `_is_direct_probe` the object form made the two disagree, so no
    structured probe could satisfy both the schema and `--check`.
    """
    where = f"{rel}: reuse.candidates[{position}].probe"
    if isinstance(probe, str):
        return []
    if not isinstance(probe, dict):
        return [f"{where} must be a string or a {{status, detail, date}} object"]
    problems: list[str] = []
    status = probe.get("status")
    if status not in PROBE_STATUSES:
        problems.append(f"{where}.status {status!r} not in {'/'.join(PROBE_STATUSES)}")
    # `detail` and `date` are REQUIRED by reuse-gate.schema.json for every
    # structured probe, and were checked only when present -- so {"status":
    # "failed"} passed, recording neither what was exercised nor when. A failed
    # probe is evidence too: "we tried X on date Y and it did not work" is the
    # finding that stops the next agent trying X again.
    detail = probe.get("detail")
    if not isinstance(detail, str) or not detail.strip():
        problems.append(
            f"{where}.detail must be a non-empty string — a probe that records "
            f"neither what was exercised nor what happened is not evidence"
        )
    if "date" not in probe:
        problems.append(f"{where}.date is required — an undated probe cannot go stale")
    else:
        problems.extend(_iso_date_problems(f"{where}.date", probe["date"]))
    return problems


def _is_direct_probe(candidate: Any) -> bool:
    """True only for POSITIVE evidence that a probe actually ran.

    The old test was negative -- any truthy string not literally beginning with
    `not_probed` counted -- so `"probe": "done"`, `"pending"`, `"TBD"` and even
    `"not probed: unavailable"` (a space instead of the underscore) all
    satisfied the tier-2 anti-gaming requirement. A rule that can be passed by
    typing a word is not an anti-gaming rule.

    Two accepted shapes, both asserting rather than merely failing to deny:

      {"probe": "probed: ran --check live 2026-08-25, fail-closed verified"}
      {"probe": {"status": "passed", "detail": "...", "date": "2026-08-25"}}

    Everything else, including every honest `not_probed:` declaration, is a
    candidate that was reasoned about rather than exercised. Those belong in the
    block -- ADR-18 wants the rejected alternatives recorded -- they just do not
    discharge the compose/build probe obligation.
    """
    if not isinstance(candidate, dict):
        return False
    probe = candidate.get("probe")
    if isinstance(probe, dict):
        if str(probe.get("status", "")).strip().lower() != "passed":
            return False
        # `status: passed` is an assertion, not evidence of one. Without a
        # detail and a real date the object says a probe happened while
        # identifying neither what was exercised nor when -- the same shape as
        # `"probe": "done"`, one layer up.
        detail = probe.get("detail")
        if not isinstance(detail, str) or not detail.strip():
            return False
        date = probe.get("date")
        if not isinstance(date, str):
            return False
        try:
            _dt.date.fromisoformat(date.strip())
        except ValueError:
            return False
        return True
    if not isinstance(probe, str):
        return False
    # The prefix is a marker, not the evidence. `probed:` with nothing after it
    # is the string-form equivalent of a bare `status: passed`.
    text = probe.strip()
    if not text.lower().startswith(PROBE_POSITIVE_PREFIX):
        return False
    return bool(text[len(PROBE_POSITIVE_PREFIX) :].strip())


def _outside_candidates(reuse: dict) -> list[dict]:
    """The candidates that are not our own code (`"license": "project"`)."""
    named = reuse.get("candidates")
    found = [c for c in named if isinstance(c, dict)] if isinstance(named, list) else []
    return [c for c in found if str(c.get("license") or "").strip().lower() != "project"]


def _was_tried(candidate: dict) -> bool:
    """A trial that failed is a trial, if it says what was run and when."""
    probe = candidate.get("probe")
    if isinstance(probe, dict) and str(probe.get("status", "")).strip().lower() == "failed":
        probe = {**probe, "status": "passed"}
    return _is_direct_probe({"probe": probe})


def _is_ruled_out(candidate: dict) -> bool:
    """By a fact that makes a trial pointless, not by an opinion about fit."""
    value = candidate.get("ruled_out")
    return isinstance(value, str) and re.match(rf"(?:{'|'.join(RULED_OUT_REASONS)}): \S", value) is not None


def _one_was_tried(outside: list[dict]) -> bool:
    return any(_was_tried(c) for c in outside) or all(_is_ruled_out(c) for c in outside)


def untried_candidates(entries: dict) -> dict[str, list[str]]:
    """Outside candidates that nobody ran or ruled out, by record. Printed, never a failure."""
    out = {}
    for rel, entry in entries.items():
        reuse = entry.get("reuse")
        if isinstance(reuse, dict):
            names = [str(c.get("name")) for c in _outside_candidates(reuse) if not _was_tried(c) and not _is_ruled_out(c)]
            if names:
                out[rel] = names
    return out


def record_digest(path: Path) -> str | None:
    """SHA-256 of a review record, with line endings normalised to LF.

    Normalised on purpose. `.gitattributes` declares `*.md text eol=lf`, so a
    worktree file on Windows differs byte-for-byte from the blob git stores, and
    a raw hash would be stable on one machine and wrong everywhere else. That is
    CF-8 in the failure-mode register: a published hash that verifies only for
    the author is not evidence.
    """

    try:
        raw = path.read_bytes()
        return hashlib.sha256(raw.replace(b"\r\n", b"\n")).hexdigest()
    except OSError:
        return None


def _record_digest_problems(rel: str, reviewer: Any, record: str) -> list[str]:
    """If the reviewer block pins a digest, the record must still match it.

    Existence was the only check. A record could therefore be replaced wholesale
    after the gate passed, and the gate would keep passing -- the same shape an
    external audit named on this project's own multi-model attribution: an
    unsigned attestation by an unknown key.

    Required for new entries (`REVIEWER_REQUIRED_KEYS`). This check itself passes
    over an entry without the field, so that the five pinned legacy reviews
    (`LEGACY_REVIEWS`) are not broken after the fact.
    """

    if not isinstance(reviewer, dict):
        return []
    pinned = reviewer.get("record_sha256")
    if pinned is None:
        return []
    if not isinstance(pinned, str) or not re.fullmatch(r"[0-9a-f]{64}", pinned):
        return [
            f"{rel}: reuse.reviewer.record_sha256 must be 64 lowercase hex chars"
        ]
    resolved = _physical_path(record.strip()) or (REPO_ROOT / record.strip())
    actual = record_digest(resolved)
    if actual is None:
        return [f"{rel}: reuse.reviewer.record {record!r} could not be read to verify its digest"]
    if actual != pinned:
        return [
            f"{rel}: reuse.reviewer.record {record!r} no longer matches its "
            f"pinned digest (pinned {pinned[:16]}..., actual {actual[:16]}...) "
            f"— the evidence changed after the review was recorded"
        ]
    return []


def _record_problems(rel: str, record: str) -> list[str]:
    """A reviewer record must be a regular file inside this repository.

    Checking `exists()` alone accepted `.` (a directory that exists) and
    `/etc/passwd` (a file that exists and is not a poll record). Absolute paths
    and `..` traversal both escaped the checkout, because joining an absolute
    path onto REPO_ROOT discards REPO_ROOT entirely. An evidence pointer that
    can resolve to any of those is a truthy string with extra steps.
    """
    candidate = record.strip()
    if PurePosixPath(candidate.replace("\\", "/")).is_absolute() or (
        len(candidate) > 1 and candidate[1] == ":"
    ):
        return [f"{rel}: reuse.reviewer.record {record!r} must be repository-relative"]
    try:
        resolved = (_physical_path(candidate) or (REPO_ROOT / candidate)).resolve()
        root = REPO_ROOT.resolve()
    except (OSError, ValueError):
        return [f"{rel}: reuse.reviewer.record {record!r} is not a usable path"]
    if root not in resolved.parents:
        return [
            f"{rel}: reuse.reviewer.record {record!r} resolves outside the "
            f"repository — evidence must live in the repository it governs"
        ]
    if not resolved.exists():
        return [
            f"{rel}: reuse.reviewer.record {record!r} does not exist — "
            f"an unresolvable record is not evidence"
        ]
    if not resolved.is_file():
        return [
            f"{rel}: reuse.reviewer.record {record!r} is not a regular file — "
            f"a directory identifies no poll record"
        ]
    return []


def _reuse_problems(rel: str, entry: dict) -> tuple[list[str], list[str]]:
    """Validate an entry's reuse block (ADR-18). Returns (fails, warns)."""
    # An ABSENT tier is the grandfather exemption: 100 of the 104 registry
    # entries predate ADR-18 and carry no tier at all. A PRESENT tier outside
    # 1/2 is something else entirely -- a hand-edited `"2"` or `3` used to hit
    # the same early return and exempt the entry from every reuse, reviewer and
    # probe check. A fail-closed gate cannot be opened by a typo in the field
    # that decides whether it applies.
    if "tier" in entry:
        tier = entry.get("tier")
        if isinstance(tier, bool) or not isinstance(tier, int):
            return [
                f"{rel}: tier must be integer 1 or 2, got "
                f"{type(tier).__name__} {tier!r}"
            ], []
        if tier not in (1, 2):
            return [f"{rel}: tier {tier!r} is not 1 or 2"], []
    else:
        return [], []
    reuse = entry.get("reuse")
    if not isinstance(reuse, dict):
        # `entry.get("emergency")` was a truthiness test, so the string "false"
        # -- schema-invalid, and the most likely way a human writes it wrong --
        # read as an active emergency and downgraded a wholly missing reuse
        # block to a warning that `--check` exits 0 on. Only the boolean waives
        # the gate.
        emergency = entry.get("emergency")
        if "emergency" in entry and not isinstance(emergency, bool):
            return [
                f"{rel}: emergency must be a boolean, got "
                f"{type(emergency).__name__} {emergency!r}"
            ], []
        if emergency is True:
            return [], [
                f"{rel}: emergency artifact without reuse record — retrospective "
                f"audit required before promotion/generalization"
            ]
        return [f"{rel}: tier {tier} artifact has no reuse block"], []
    fails: list[str] = []
    missing_keys = [k for k in REUSE_REQUIRED_KEYS if k not in reuse]
    if missing_keys:
        fails.append(f"{rel}: reuse block missing keys: {', '.join(missing_keys)}")
    # Key PRESENCE is not evidence. `{"capability": "", "candidates": [],
    # "irreducible_delta": ""}` satisfied the check above while violating
    # reuse-gate.schema.json, which requires a non-empty candidate array and
    # `name`/`truth_status` on each candidate. A gate that accepts an empty
    # reuse block enforces paperwork, not prior art.
    #
    # These constraints are restated here rather than validated with a
    # jsonschema library on purpose: adding a runtime dependency to the gate
    # that enforces ADR-18 would itself need to clear ADR-18, and this repo has
    # already been bitten by jsonschema `format` keywords silently no-opping
    # without the format extra installed. The authority is still
    # docs/specs/reuse-gate.schema.json; keep the two in step.
    for key in ("capability", "irreducible_delta"):
        value = reuse.get(key)
        if key in reuse and (not isinstance(value, str) or not value.strip()):
            fails.append(f"{rel}: reuse.{key} must be a non-empty string")
    if "candidates" in reuse:
        candidates = reuse.get("candidates")
        if not isinstance(candidates, list) or not candidates:
            fails.append(
                f"{rel}: reuse.candidates must list >=1 prior-art candidate "
                f"(reuse-gate.schema.json minItems: 1) — an empty search is not "
                f"a search, ADR-18"
            )
        else:
            for position, candidate in enumerate(candidates):
                if not isinstance(candidate, dict):
                    fails.append(
                        f"{rel}: reuse.candidates[{position}] is not an object"
                    )
                    continue
                # Types and the enum, not just presence. Stringifying first
                # meant {"name": 7, "truth_status": "Trusted"} passed: 7 has a
                # non-empty str() and "Trusted" is not one of the three truth
                # labels this project actually uses. Malformed prior-art
                # evidence that type-checks as present is still not evidence.
                name = candidate.get("name")
                if not isinstance(name, str) or not name.strip():
                    fails.append(
                        f"{rel}: reuse.candidates[{position}].name must be a "
                        f"non-empty string"
                    )
                truth_status = candidate.get("truth_status")
                if truth_status not in REUSE_TRUTH_STATUSES:
                    fails.append(
                        f"{rel}: reuse.candidates[{position}].truth_status "
                        f"{truth_status!r} not in "
                        f"{'/'.join(REUSE_TRUTH_STATUSES)}"
                    )
                for field in (
                    "version",
                    "license",
                    "maintenance",
                    "platform_fit",
                ):
                    if field in candidate and not isinstance(candidate[field], str):
                        fails.append(
                            f"{rel}: reuse.candidates[{position}].{field} must "
                            f"be a string"
                        )
                if "ruled_out" in candidate and not _is_ruled_out(candidate):
                    fails.append(
                        f"{rel}: reuse.candidates[{position}].ruled_out must give a "
                        f"fact, as in 'licence: PolyForm Noncommercial' "
                        f"({', '.join(RULED_OUT_REASONS)})"
                    )
                # `probe` is deliberately NOT in that list: the schema documents
                # two shapes and this check knew only one, so a structured probe
                # satisfied `_is_direct_probe` and was rejected here in the same
                # pass -- no value could satisfy both.
                if "probe" in candidate:
                    fails.extend(
                        _probe_shape_problems(rel, position, candidate["probe"])
                    )
    verdict = reuse.get("verdict")
    if verdict is not None and verdict not in REUSE_VERDICTS:
        fails.append(f"{rel}: verdict {verdict!r} not in {'/'.join(REUSE_VERDICTS)}")
    raw_date = reuse.get("search_date")
    date_problems = _iso_date_problems(
        f"{rel}: reuse search_date", raw_date, allow_future=True
    )
    if date_problems:
        fails.extend(date_problems)
    else:
        searched = _dt.date.fromisoformat(raw_date)
        ahead = (searched - _dt.date.today()).days
        if ahead > 0:
            fails.append(
                f"{rel}: reuse search_date {raw_date!r} is in the future "
                f"({ahead}d ahead); evidence cannot predate its own search"
            )
        # A record does not expire (operator, 2026-12-28). The 120 days made people
        # renew records without trying anything: 36 of 67 outside candidates had
        # never been run. What counts is whether one was tried.
        outside = _outside_candidates(reuse)
        if searched >= TRIED_RULE_FROM and outside and not _one_was_tried(outside):
            fails.append(
                f"{rel}: no outside candidate was tried. Run one on the need this "
                f"record states and write down how it went, passed or failed, or rule "
                f"every one of them out by fact ({', '.join(RULED_OUT_REASONS)})"
            )
    if tier == 2 and not _is_reviewer_grandfathered(rel):
        # ADR-18 / reuse-gate.spec.md require an INDEPENDENT reuse review for
        # every tier-2 entry, not only for compose/build. Nothing enforced it,
        # and the registry demonstrated the bypass: the one entry carrying a
        # reuse block had `"reviewer": "pending first reuse-review poll..."`
        # while run_check reported 0 reuse violations. A placeholder that
        # satisfies a gate is worse than an empty field, because it reads as
        # done.
        # Prose is not evidence. Rejecting a list of placeholder words left
        # `"reviewer": "done"` passing a gate that claims to enforce a
        # >=3-surface / >=4-family independent review -- it names no reviewing
        # surface, no family, no poll, no outcome. Structured evidence is
        # required instead, and the `record` must actually resolve on disk, so
        # the claim is checkable rather than merely well-worded.
        fails.extend(_reviewer_problems(rel, reuse.get("reviewer")))
    if tier == 2 and verdict in ("compose", "build"):
        candidates = reuse["candidates"] if isinstance(reuse.get("candidates"), list) else []
        probed = [c for c in candidates if _is_direct_probe(c)]
        if not probed:
            fails.append(
                f"{rel}: tier 2 {verdict!r} verdict requires >=1 direct probe "
                f"(anti-gaming, ADR-18)"
            )
    drift = review_drift(rel, reuse.get("reviewer")) if tier == 2 else None
    return fails, [drift] if drift else []


# Entries that predate reviewer enforcement (added 2026-08-21 after PR41 review
# found the requirement stated but unchecked). Fail-closed for everything NEW,
# grandfathered here for what already existed -- the same ratchet the CI green
# set uses. This list only ever shrinks.
#
# A first reuse-review poll WAS attempted for this entry on 2026-08-21 (claim
# 01a02666-ad63-71db-a187-4968e67699fa, profile-equivalent 4 surfaces / 4
# families). It came back REJECTED, mean -0.5375, variance 0.0092 -- but all
# four voters rejected on the same procedural ground, an empty evidence list,
# and none engaged the substantive verdict question. A governed SpecChange needs
# provenance packets, which the claim did not carry. That is a valid negative on
# procedure, not a reuse review, so it is NOT recorded as one.
#
# To clear this entry: re-run the poll with provenance evidence attached, then
# record the outcome in `reuse.reviewer` and delete the line below.
#
# PINNED TO CONTENT. A path-only exemption covers the artifact forever, so any
# future rewrite of reuse-gate.spec.md would inherit an exemption granted to
# text nobody has read. The hash is the version that was grandfathered; edit the
# file and the exemption lapses, which is the correct moment to require the
# review that was deferred.
#
# Retired 2026-12-16 after 4-family/3-surface review (docs/reviews/2026-12-16-reuse-gate-refresh/RECORD.md).
REVIEWER_GRANDFATHERED: dict[str, str] = {}


def _is_reviewer_grandfathered(rel: str) -> bool:
    """True only while the artifact still hashes to the grandfathered version."""
    expected = REVIEWER_GRANDFATHERED.get(rel)
    if expected is None:
        return False
    physical = _physical_path(rel)
    if physical is None or not physical.exists():
        return False
    import hashlib

    digest = hashlib.sha256(physical.read_bytes()).hexdigest()
    return digest == expected


def reuse_coverage(entries: dict) -> dict:
    """How much of the registry ADR-18's reuse gate actually reaches.

    The gate is fail-closed *inside an opt-in scope*: `_reuse_problems` only
    fires on entries carrying `tier` 1 or 2, and an omitted tier is an
    exemption rather than a default. So `SPEC-GATE OK` was compatible with the
    gate examining 9 of 109 registered artifacts, and nothing said so. Derived
    here rather than recorded anywhere, because a hand-maintained coverage
    number is the next thing to drift.
    """
    total = len(entries)
    tiered = sum(1 for entry in entries.values() if entry.get("tier") in (1, 2))
    untiered = total - tiered
    untiered_entries = [e for e in entries.values() if e.get("tier") not in (1, 2)]
    not_grandfathered = sum(1 for e in untiered_entries if not e.get("grandfathered"))
    grandfathered = sum(1 for e in untiered_entries if e.get("grandfathered"))
    exempt = sum(
        1
        for e in untiered_entries
        if not e.get("grandfathered")
        and isinstance(e.get("tier_exempt"), str)
        and e["tier_exempt"].strip()
    )
    return {
        "total": total,
        "tiered": tiered,
        "untiered": untiered,
        "untiered_not_grandfathered": not_grandfathered,
        "grandfathered": grandfathered,
        "exempt_with_reason": exempt,
        "undecided": not_grandfathered - exempt,
        "percent": round(100 * tiered / total) if total else 0,
    }


_PROMISE_HEADING = re.compile(
    r"^#{2,4}\s+.*(accepted but not implemented|not implemented here"
    r"|deferred|\(LATER)",
    re.IGNORECASE | re.MULTILINE,
)


def _promise_label(filename: str) -> str:
    """`ADR-20-provenance-validator-reconciliation.md` -> `ADR-20`."""
    stem = filename[:-3] if filename.endswith(".md") else filename
    match = re.match(r"(ADR-[0-9.]+)", stem)
    return match.group(1) if match else stem


def deferred_promises(adr_dir: Path | None = None) -> list[tuple[str, str]]:
    """ADR sections recording work that was accepted or deferred, never done.

    The third ungated class. `--check` verifies that evidence exists for
    artifacts that were built; nothing verifies that artifacts get built for
    decisions that were accepted. ADR-20's "Accepted but not implemented here"
    listed `filelock` adoption on 2026-08-25; eight days later the hand-rolled
    lock was still accruing review rounds while py-filelock sat installed.

    Heuristic by construction -- it reads headings, so it under-reports a
    promise buried in prose and over-reports a heading that was since
    satisfied. Reported, never fatal: the point is that the number stops being
    zero-by-invisibility.
    """
    adr_dir = adr_dir if adr_dir is not None else REPO_ROOT / "docs" / "adr"
    if not adr_dir.exists():
        return []
    found: list[tuple[str, str]] = []
    for path in sorted(adr_dir.glob("*.md")):
        try:
            text = path.read_text(encoding="utf-8")
        except OSError:
            continue
        match = _PROMISE_HEADING.search(text)
        if match:
            found.append((path.name, match.group(0).strip()))
    return found


def tier_decision_problems(entries: dict) -> list[str]:
    """Every registry entry must record a tier decision, including "no tier".

    Before 2026-09-02 an omitted `tier` was an exemption, which is why ADR-18's
    reuse gate reached 9 of 109 registered artifacts while reporting OK -- and
    why `ADR-18-prior-art-reuse-gate.md` was itself exempt from the prior-art
    gate. Absence of a decision is now the failure. Three things satisfy it:

      tier: 1 | 2          the entry is gated
      tier_exempt: "why"   a non-empty reason it is not
      grandfathered: hash  the pre-existing hash-pinned exemption

    `tier_exempt` is deliberately a reason and not a boolean: a bare flag is an
    omitted tier wearing a hat.
    """
    problems: list[str] = []
    for rel, entry in sorted(entries.items()):
        if not isinstance(entry, dict):
            continue
        if entry.get("tier") in (1, 2):
            continue
        if entry.get("grandfathered"):
            continue
        exempt = entry.get("tier_exempt")
        if isinstance(exempt, str) and exempt.strip():
            continue
        problems.append(
            f"tier decision missing: `{rel}` records neither a tier nor a "
            f"`tier_exempt` reason. An omitted tier is no longer an exemption "
            f"(R2, 2026-09-02). Use --tier 1|2, or set tier_exempt to why not."
        )
    return problems


def run_check() -> int:
    registry = load_registry()
    if "load_error" in registry:
        print(f"SPEC-GATE FAIL: registry unreadable: {registry['load_error']}")
        return 1
    entries = registry.get("entries", {})
    missing = [rel for rel in _gated_artifacts() if rel not in entries]
    # PR38's worktree-aware resolution: _physical_path handles registry keys that
    # do not map into this checkout, which WORKSPACE_ROOT / rel mis-resolved.
    stale = [
        rel
        for rel in entries
        if (path := _physical_path(rel)) is None or not path.exists()
    ]
    reuse_fails: list[str] = []
    reuse_warns: list[str] = []
    for rel, entry in entries.items():
        fails, warns = _reuse_problems(rel, entry)
        reuse_fails.extend(fails)
        reuse_warns.extend(warns)
    for rel in missing:
        print(f"SPEC-GATE MISSING {rel}")
    for rel in stale:
        print(f"SPEC-GATE STALE   {rel} (registered but absent — prune or restore)")
    for msg in reuse_warns:
        print(f"SPEC-GATE REUSE-WARN {msg}")
    for msg in reuse_fails:
        print(f"SPEC-GATE REUSE-FAIL {msg}")
    # Printed before the verdict, and on the fail path too: a red gate is
    # exactly when its blind spots matter most.
    cov = reuse_coverage(entries)
    print(
        f"SPEC-GATE COVERAGE: reuse gate active on {cov['tiered']}/{cov['total']} "
        f"registered artifact(s) ({cov['percent']}%); {cov['exempt_with_reason']} "
        f"exempt with a reason, {cov['grandfathered']} grandfathered, "
        f"{cov['undecided']} undecided"
    )
    untried = untried_candidates(entries)
    print(
        f"SPEC-GATE UNTRIED: {sum(map(len, untried.values()))} outside candidate(s) in "
        f"{len(untried)} record(s) were named and never tried"
    )
    undecided = tier_decision_problems(entries)
    for msg in undecided:
        print(f"SPEC-GATE TIER-UNDECIDED {msg}")
    promises = deferred_promises()
    if promises:
        names = ", ".join(_promise_label(name) for name, _ in promises)
        print(
            f"SPEC-GATE PROMISES: {len(promises)} ADR section(s) record accepted or "
            f"deferred work that nothing gates -- {names}"
        )
    else:
        print("SPEC-GATE PROMISES: 0 ADR sections record ungated accepted work")
    if missing or reuse_fails or undecided:
        parts = []
        if missing:
            parts.append(
                f"{len(missing)} unregistered gated artifact(s) — the tier is "
                f"required (an omitted tier is an exemption, not a default; use "
                f"--tier 2 for architecture-class work). Register with: "
                f"python FLOSS/scripts/spec_gate.py --add <path> "
                f'--spec "<one-liner>" --tier 1'
            )
        if undecided:
            parts.append(
                f"{len(undecided)} entry(ies) with no tier decision (R2) — an "
                f"omitted tier is no longer an exemption"
            )
        if reuse_fails:
            parts.append(
                f"{len(reuse_fails)} reuse-gate violation(s) (ADR-18) — see "
                f"docs/specs/reuse-gate.spec.md"
            )
        print("\nSPEC-GATE FAIL: " + "; ".join(parts))
        return 1
    print(
        f"SPEC-GATE OK: {len(entries)} registered, 0 missing, 0 reuse violations"
        + (f", {len(stale)} stale (non-fatal)" if stale else "")
        + (f", {len(reuse_warns)} reuse warning(s)" if reuse_warns else "")
    )
    return 0


def run_add(
    path_str: str, spec: str, spec_ref: str | None, tier: int | None = None
) -> int:
    rel = _normalize(path_str)
    if rel is None:
        print(f"spec-gate: {path_str} is outside the workspace")
        return 1
    if not is_gated(path_str):
        print(f"spec-gate: {rel} is not on a gated surface — nothing to register")
        return 1
    registry = load_registry()
    if "load_error" in registry:
        print(f"spec-gate: registry unreadable: {registry['load_error']}")
        return 1
    if tier is None:
        # Omitting --tier used to register the artifact as untiered, and
        # _reuse_problems returns immediately for anything not tier 1 or 2 --
        # so the omission silently exempted the entry from ADR-18 entirely.
        # 106 of the 107 entries already in the registry are untiered, which is
        # why `--check` reports 0 reuse violations across the whole surface.
        #
        # Fail closed for anything NEW. Pre-existing entries are not
        # retroactively broken: they carry either `grandfathered` (hash-pinned)
        # or, since the R2 sweep of 2026-09-02, an explicit `tier_exempt`
        # reason. `tier_decision_problems` is the enforcement point.
        #
        # This comment previously cited `REUSE_TIER_GRANDFATHERED below`, which
        # does not exist anywhere in this file -- a pointer to an authority that
        # was never built, which is the same drift this module's tests were
        # written to catch.
        print(
            f"spec-gate: {rel} needs an explicit --tier (1 = evidence record, "
            "2 = + independent reuse review). ADR-18 has no untiered category; "
            "an omitted tier is an exemption, not a default."
        )
        return 1
    entry: dict = {"spec": spec.strip()}
    if spec_ref:
        entry["spec_ref"] = spec_ref
    entry["tier"] = tier
    registry.setdefault("entries", {})[rel] = entry
    registry["entries"] = dict(sorted(registry["entries"].items()))
    REGISTRY_PATH.write_text(
        json.dumps(registry, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(f"spec-gate: registered {rel}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Spec-gate (-1 layer) check")
    parser.add_argument(
        "--check", action="store_true", help="Fail-closed audit (default)"
    )
    parser.add_argument("--path", help="Print advisory for one path; always exit 0")
    parser.add_argument("--add", help="Register a gated artifact")
    parser.add_argument("--spec", help="One-line spec stub for --add")
    parser.add_argument("--spec-ref", help="Optional pointer to a fuller spec doc")
    parser.add_argument(
        "--tier",
        type=int,
        choices=(1, 2),
        help="Reuse-gate tier for --add (ADR-18): 1 = evidence record, 2 = + review",
    )
    parser.add_argument("--list", action="store_true", help="Dump registry entries")
    args = parser.parse_args()

    if args.path:
        note = advisory_note(args.path)
        if note:
            print(note)
        return 0
    if args.add:
        if not args.spec:
            print('spec-gate: --add requires --spec "<one-line intent>"')
            return 1
        return run_add(args.add, args.spec, args.spec_ref, args.tier)
    if args.list:
        registry = load_registry()
        if "load_error" in registry:
            print(f"spec-gate: registry unreadable: {registry['load_error']}")
            return 1
        for rel, entry in registry.get("entries", {}).items():
            ref = f"  [{entry['spec_ref']}]" if "spec_ref" in entry else ""
            print(f"{rel}: {entry.get('spec', '?')}{ref}")
        return 0
    return run_check()


if __name__ == "__main__":
    raise SystemExit(main())
