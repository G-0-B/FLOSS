"""Tests for deferral handling in scripts/autonomous_synthesis_loop.py.

Regression cover for a silent data-loss path found on PR41: a file over the
chunk cap returned a plain ``"SKIPPED: ..."`` string, the caller's only guard
checked for ``"LLM Extraction Failed"``, so the skip message fell through and
was staged as though it were extraction output. Staging excluded the file from
later pending runs, and ``--commit`` then recorded it as a completed
``knowledge_distillation`` -- permanently marking large files processed with
nothing extracted from them.
"""

from __future__ import annotations

import importlib.util
import inspect
import json
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "autonomous_synthesis_loop.py"


def load_module():
    """Load the loop module by path; it is a script, not an importable package."""
    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
    spec = importlib.util.spec_from_file_location("autonomous_synthesis_loop", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_oversized_file_is_deferred_not_extracted(tmp_path):
    """A file over the cap returns the deferral sentinel and makes no LLM call."""
    module = load_module()

    oversized = tmp_path / "big.md"
    oversized.write_text("word " * 200_000, encoding="utf-8")

    result = module.extract_semantics(oversized, "groq/irrelevant")

    assert result.startswith(module.DEFERRED_PREFIX)
    assert str(module.MAX_CHUNKS_PER_FILE) in result


def test_deferral_is_not_mistaken_for_an_llm_failure(tmp_path):
    """The deferral must not rely on the caller's LLM-error guard.

    This is the exact hole: the caller checked only for "LLM Extraction Failed",
    which a skip message never contained, so the skip fell through to staging.
    """
    module = load_module()

    oversized = tmp_path / "big.md"
    oversized.write_text("word " * 200_000, encoding="utf-8")

    result = module.extract_semantics(oversized, "groq/irrelevant")

    assert "LLM Extraction Failed" not in result
    assert result.startswith(module.DEFERRED_PREFIX)


def test_caller_skips_staging_before_it_can_stage_a_deferral():
    """main() must test for the deferral sentinel *before* calling stage_draft."""
    module = load_module()
    source = inspect.getsource(module.main)

    assert "DEFERRED_PREFIX" in source, "main() no longer checks for deferrals"
    assert source.index("DEFERRED_PREFIX") < source.index("stage_draft(file_path"), (
        "deferral check must precede staging, or deferred files get recorded as "
        "completed distillations again"
    )


def test_main_actually_runs_the_deferral_branch_without_crashing(tmp_path, capsys, monkeypatch):
    """Execute the deferral path in main() rather than reading its source.

    The source-text assertion above passed while main() was in fact broken:
    the deferral branch appended to a name that was never defined, so every
    deferral raised NameError and aborted the run -- the exact opposite of
    leaving the file pending. Ruff caught it as F821; the test suite did not,
    because no test ever executed that branch. This one does.
    """
    module = load_module()

    doc = tmp_path / "oversized.md"
    doc.write_text("# oversized\n", encoding="utf-8")

    monkeypatch.setattr(module, "_get_files_to_process", lambda *a, **k: [doc])
    monkeypatch.setattr(module, "_get_processed_files", lambda *a, **k: set())
    monkeypatch.setattr(
        module,
        "extract_semantics",
        lambda *a, **k: f"{module.DEFERRED_PREFIX}over the chunk cap",
    )

    def _fail_if_staged(*a, **k):
        raise AssertionError("a deferred file must never be staged")

    monkeypatch.setattr(module, "stage_draft", _fail_if_staged)
    monkeypatch.setattr(module.time, "sleep", lambda *_: None)
    monkeypatch.setattr(sys, "argv", ["autonomous_synthesis_loop.py", "--limit", "1"])

    assert module.main() == 0

    out = capsys.readouterr().out
    assert "DEFERRED" in out
    assert doc.name in out, "the deferred file must be named in the summary"


def test_force_full_flag_exists():
    """The deferral message advertises --force-full; it must actually exist.

    The original message told operators to "use --force-full" while no such flag
    was ever defined, so the documented escape hatch silently did not exist.
    """
    module = load_module()
    source = inspect.getsource(module.main)

    assert "--force-full" in source
    assert "force_full" in inspect.signature(module.extract_semantics).parameters


def test_force_full_bypasses_the_cap_check(tmp_path):
    """With force_full set, the cap must not short-circuit into a deferral.

    Asserted by reading the guard rather than by running extraction: a real run
    would fan out to hundreds of live model calls with rate-limit sleeps.
    """
    module = load_module()
    source = inspect.getsource(module.extract_semantics)

    assert "not force_full" in source, (
        "the chunk-cap guard must honour force_full, or the flag does nothing"
    )


def test_rate_limit_retry_still_defers_an_oversized_file(tmp_path, capsys, monkeypatch):
    """The deferral path must survive the rate-limit retry.

    The first attempt returns a rate-limit failure; the retry returns the
    deferral sentinel. Before this was fixed the retry dropped `force_full`,
    got DEFERRED:: back, and -- because that string is not "LLM Extraction
    Failed" -- fell through to stage_draft(). A later --commit then recorded the
    oversized file as a completed distillation with nothing extracted.
    """
    module = load_module()

    doc = tmp_path / "oversized.md"
    doc.write_text("# oversized" + chr(92) + "n", encoding="utf-8")

    calls = []

    def flaky(path, model, force_full=False):
        calls.append(force_full)
        if len(calls) == 1:
            return "LLM Extraction Failed for chunk 1: RateLimitError"
        return f"{module.DEFERRED_PREFIX}over the chunk cap"

    monkeypatch.setattr(module, "_get_files_to_process", lambda *a, **k: [doc])
    monkeypatch.setattr(module, "_get_processed_files", lambda *a, **k: set())
    monkeypatch.setattr(module, "extract_semantics", flaky)

    def _fail_if_staged(*a, **k):
        raise AssertionError(
            "a file deferred on retry must never be staged -- that is the "
            "silent data loss this whole path exists to prevent"
        )

    monkeypatch.setattr(module, "stage_draft", _fail_if_staged)
    monkeypatch.setattr(module.time, "sleep", lambda *_: None)
    monkeypatch.setattr(
        sys, "argv", ["autonomous_synthesis_loop.py", "--limit", "1", "--force-full"]
    )

    assert module.main() == 0

    assert calls == [True, True], (
        f"force_full must be threaded through the retry; got {calls}"
    )
    out = capsys.readouterr().out
    assert "DEFERRED" in out
    assert doc.name in out


@pytest.mark.parametrize("retry", [False, True])
def test_unreadable_source_never_reaches_staging(tmp_path, monkeypatch, capsys, retry):
    module = load_module()
    unreadable = tmp_path / "unreadable.md"
    unreadable.write_bytes(b"\xff")
    good = tmp_path / "valid.md"
    good.write_text("valid fixture", encoding="utf-8")
    original_extract = module.extract_semantics
    calls = []
    staged = []

    def extract(path, model, force_full=False):
        if path == good:
            return "staged fixture"
        calls.append(force_full)
        if retry and len(calls) == 1:
            return "LLM Extraction Failed for chunk 1: RateLimitError"
        return original_extract(path, model, force_full=force_full)

    monkeypatch.setattr(module, "ENV_PATH", tmp_path / "absent.env")
    monkeypatch.setattr(module, "STAGING_DIR", tmp_path / "staging")
    monkeypatch.setattr(module, "CellDirectory", lambda **kwargs: object())
    monkeypatch.setattr(module, "_get_processed_files", lambda cell: set())
    monkeypatch.setattr(module, "_get_files_to_process", lambda: [unreadable, good])
    monkeypatch.setattr(module, "extract_semantics", extract)
    monkeypatch.setattr(module, "stage_draft", lambda path, model, text: staged.append((path, text)))
    monkeypatch.setattr(module.time, "sleep", lambda _: None)
    monkeypatch.setattr(sys, "argv", ["autonomous_synthesis_loop.py", "--force-full"])

    assert module.main() == 0
    assert calls == ([True, True] if retry else [True])
    assert staged == [(good, "staged fixture")]
    assert "UNREADABLE (still pending)" in capsys.readouterr().out


@pytest.mark.parametrize(
    "replies, dry_run, expected_calls, expected_staged",
    [
        (["DEFERRED:: fixture", "fixture draft"], False, 2, ["1.md"]),
        (["DEFERRED:: fixture"] * 8, False, 5, []),
        (["LLM Extraction Failed for fixture"], False, 1, []),
        (["LLM Extraction Failed: RateLimitError", "UNREADABLE:: fixture"], False, 2, []),
        ([], True, 0, []),
    ],
)
def test_batch_scans_past_pending_sources_with_a_bound(
    tmp_path, monkeypatch, capsys, replies, dry_run, expected_calls, expected_staged
):
    module = load_module()
    docs = [tmp_path / f"{i}.md" for i in range(8)]
    remaining_replies = iter(replies)
    calls = []
    staged = []

    def extract(path, model, force_full=False):
        calls.append(path)
        return next(remaining_replies)

    monkeypatch.setattr(module, "ENV_PATH", tmp_path / "absent.env")
    monkeypatch.setattr(module, "STAGING_DIR", tmp_path / "staging")
    monkeypatch.setattr(module, "CellDirectory", lambda **kwargs: object())
    monkeypatch.setattr(module, "_get_processed_files", lambda cell: set())
    monkeypatch.setattr(module, "_get_files_to_process", lambda: docs)
    monkeypatch.setattr(module, "extract_semantics", extract)
    monkeypatch.setattr(module, "stage_draft", lambda path, model, text: staged.append(path.name))
    monkeypatch.setattr(module.time, "sleep", lambda _: None)
    args = ["autonomous_synthesis_loop.py", "--limit", "1"]
    if dry_run:
        args.append("--dry-run")
    monkeypatch.setattr(sys, "argv", args)

    assert module.main() == 0
    assert len(calls) == expected_calls
    assert staged == expected_staged
    if dry_run:
        assert capsys.readouterr().out.count("[DRY RUN] Would extract") == 1


def test_same_basename_drafts_remain_independently_reviewable(tmp_path, monkeypatch):
    module = load_module()
    from scripts.review_queue import collect_review_items

    staging = tmp_path / "FLOSS" / "docs" / "knowledge_log" / "staging"
    staging.mkdir(parents=True)
    old = staging / "note_draft.json"
    old.write_text(json.dumps({"file_path": "legacy/note.md", "insights": "legacy"}))
    monkeypatch.setattr(module, "STAGING_DIR", staging)
    monkeypatch.setattr(module, "utc_stamp", lambda: "fixed-time")
    actions = []
    monkeypatch.setattr(module, "append_action", actions.append)
    left = tmp_path / "research" / "note.md"
    right = tmp_path / "vision" / "note.md"

    left_draft = module.stage_draft(left, "fixture", "left")
    right_draft = module.stage_draft(right, "fixture", "right")

    assert left_draft != right_draft
    assert json.loads(left_draft.read_bytes())["insights"] == "left"
    assert json.loads(right_draft.read_bytes())["insights"] == "right"
    assert json.loads(old.read_bytes())["insights"] == "legacy"
    assert actions[0].action_id != actions[1].action_id
    reviewed = {item.metadata["source_file"] for item in collect_review_items(tmp_path)}
    assert reviewed == {left.as_posix(), right.as_posix(), "legacy/note.md"}


def test_failed_draft_replacement_preserves_readable_draft(tmp_path, monkeypatch):
    module = load_module()
    from packages.activity_log import atomic_replace

    staging = tmp_path / "staging"
    monkeypatch.setattr(module, "STAGING_DIR", staging)
    actions = []
    monkeypatch.setattr(module, "append_action", actions.append)
    source = tmp_path / "note.md"
    draft = module.stage_draft(source, "fixture", "old draft")
    original = draft.read_bytes()
    assert json.loads(original)["insights"] == "old draft"
    original_write = Path.write_text

    def fail_direct_write(path, text, *args, **kwargs):
        if path == draft:
            original_write(path, text[:1], *args, **kwargs)
            raise OSError("injected draft write failure")
        return original_write(path, text, *args, **kwargs)

    def fail_atomic_replace(source, destination):
        assert destination == draft
        assert json.loads(source.read_bytes())["insights"] == "replacement"
        raise OSError("injected draft write failure")

    monkeypatch.setattr(Path, "write_text", fail_direct_write)
    monkeypatch.setattr(atomic_replace, "replace_with_retry", fail_atomic_replace)

    with pytest.raises(OSError, match="injected draft write failure"):
        module.stage_draft(source, "fixture", "replacement")

    assert draft.read_bytes() == original
    assert len(actions) == 1
    assert list(staging.iterdir()) == [draft]
