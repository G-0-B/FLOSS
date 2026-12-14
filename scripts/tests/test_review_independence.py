"""Review report input filtering."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "review_independence.py"


def load_module():
    if str(REPO_ROOT) not in sys.path:
        sys.path.insert(0, str(REPO_ROOT))
    spec = importlib.util.spec_from_file_location("review_independence", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    "payload",
    [
        b"\xff\xfe not utf-8",
        b'{"reviewer": ' + b"9" * 5000 + b"}",
        b"[" * 100_000 + b"]" * 100_000,
        b"[]",
        b"null",
        b'"a string"',
    ],
    ids=[
        "invalid-utf8",
        "integer-past-the-digit-limit",
        "nesting-past-the-recursion-limit",
        "list",
        "null",
        "string",
    ],
)
def test_an_unreadable_review_file_is_skipped_not_raised(tmp_path, capsys, payload):
    module = load_module()
    bad = tmp_path / "bad.json"
    bad.write_bytes(payload)

    assert module.main([str(bad)]) == 2
    assert "skipping" in capsys.readouterr().err


def test_a_valid_review_still_reaches_the_report(tmp_path, monkeypatch):
    module = load_module()
    good = tmp_path / "good.json"
    good.write_text('{"reviewer": {"model_selected": "fixture"}, "findings": []}')
    bad = tmp_path / "bad.json"
    bad.write_bytes(b"\xff")
    seen = []

    def report(reviews, adjudication):
        seen.extend(review["label"] for review in reviews)
        assert adjudication is None
        return 0

    monkeypatch.setattr(module, "report", report)

    assert module.main([str(bad), str(good)]) == 0
    assert seen == ["fixture"]


def _review(label: str, keys: list[str]) -> dict:
    """A record with the shape load_review() produces, not a two-key stub.

    report() reads label/harness/tools/saw_prior/self_reported as well as
    findings, so a stub raises KeyError from the reporting section long after
    the accounting under test has already run.
    """
    return {
        "label": label,
        "path": Path(f"{label}.json"),
        "harness": "test",
        "self_reported": None,
        "saw_prior": False,
        "tools": [],
        "findings": [{"_key": key} for key in keys],
        "predicted_majority": None,
        "expects_to_be_alone": None,
    }


def test_a_reviewer_who_raised_everything_is_excluded(capsys):
    """Constant is constant. phi is NaN against every other reviewer, so this
    one contributes nothing to the mean while still counting in k."""
    module = load_module()

    reviews = [
        _review("everything", ["a", "b", "c"]),
        _review("narrow-1", ["a"]),
        _review("narrow-2", ["b"]),
    ]

    module.report(reviews, None)
    err = capsys.readouterr().err

    assert "excluding everything" in err
    assert "raised all 3 findings in the union" in err


def test_a_reviewer_who_raised_nothing_is_still_excluded(capsys):
    """The half that was already guarded must keep working."""
    module = load_module()

    reviews = [
        _review("silent", []),
        _review("narrow-1", ["a", "b"]),
        _review("narrow-2", ["b", "c"]),
    ]

    module.report(reviews, None)

    assert "excluding silent" in capsys.readouterr().err


def test_exclusion_is_iterated_because_it_can_create_new_constants(capsys):
    """Removing a reviewer removes the keys only IT raised, which can leave a
    survivor constant. One pass fixed the reviewer in front of it and left the
    panel it had just created unexamined."""
    module = load_module()

    # `wide` raises everything; once it goes, `only-x` is left raising every
    # key still in the union.
    reviews = [
        _review("wide", ["x", "y"]),
        _review("only-x", ["x"]),
        _review("also-x", ["x"]),
    ]

    code = module.report(reviews, None)
    err = capsys.readouterr().err

    assert "excluding wide" in err
    assert "excluding only-x" in err or "excluding also-x" in err
    assert code == 2, "a panel with no measurable variance must not report n_eff"


def test_the_refusal_reaches_the_exit_code(capsys):
    """The branch printed 'meaningless' and returned 0, so nothing reading the
    exit code could tell a refusal from a measurement."""
    module = load_module()

    # Near-disjoint reviewers are anti-correlated by construction, which is the
    # negative-mean-phi case the tool refuses on.
    reviews = [
        _review("a", ["k1", "k2", "k3"]),
        _review("b", ["k4", "k5", "k6"]),
        _review("c", ["k1", "k4", "k7"]),
    ]

    code = module.report(reviews, None)
    out = capsys.readouterr().out

    assert "REFUSED" in out
    assert code == 2


def test_a_measurable_panel_still_reports(capsys):
    """Fail-closed must not refuse every corpus."""
    module = load_module()

    reviews = [
        _review("a", ["k1", "k2", "k3", "k4"]),
        _review("b", ["k1", "k2", "k3", "k5"]),
        _review("c", ["k1", "k2", "k6", "k7"]),
    ]

    code = module.report(reviews, None)
    out = capsys.readouterr().out

    assert code == 0
    assert "n_eff" in out


def test_zero_mean_phi_reports_the_full_panel(capsys):
    module = load_module()
    reviews = [
        _review("a", ["shared", "a"]),
        _review("b", ["shared", "b"]),
        _review("c", ["shared", "c"]),
    ]

    assert module.report(reviews, None) == 0
    assert "n_eff (Kish):         3.00" in capsys.readouterr().out


def test_near_zero_negative_roundoff_does_not_inflate_n_eff(monkeypatch):
    module = load_module()
    correlations = iter([0.3, -0.1, -0.2])
    monkeypatch.setattr(module, "phi", lambda *_: next(correlations))

    n_eff, mean_phi, pair_count = module.kish_neff([[0], [1], [0]])

    assert mean_phi < 0
    assert n_eff == 3.0
    assert pair_count == 3


# --- co-failure rate with an exact (Clopper-Pearson) interval -----------------
# Known answers come from arXiv:2606.27288, which reports exact 95% intervals:
# 17 all-wrong of 330 -> [0.030, 0.081]; 10 of 79 -> [0.062, 0.220].


@pytest.mark.parametrize(
    "k, n, lower, upper",
    [(17, 330, 0.030, 0.081), (10, 79, 0.062, 0.220)],
    ids=["paper-math500", "paper-gpqa-open"],
)
def test_clopper_pearson_matches_published_intervals(k, n, lower, upper):
    module = load_module()

    lo, hi = module.clopper_pearson(k, n)

    assert lo == pytest.approx(lower, abs=0.0015)
    assert hi == pytest.approx(upper, abs=0.0015)


def test_clopper_pearson_edges_are_closed_form():
    module = load_module()

    assert module.clopper_pearson(0, 10) == (0.0, pytest.approx(1 - 0.025 ** (1 / 10)))
    assert module.clopper_pearson(10, 10) == (pytest.approx(0.025 ** (1 / 10)), 1.0)


def test_clopper_pearson_refuses_an_empty_sample():
    module = load_module()

    with pytest.raises(ValueError):
        module.clopper_pearson(0, 0)


def _panel():
    return [
        _review("a", ["k1", "k2", "k3", "k4"]),
        _review("b", ["k1", "k2", "k3", "k5"]),
        _review("c", ["k1", "k2", "k6", "k7"]),
    ]


def test_adjudication_reports_the_missed_by_all_rate_and_interval(capsys):
    module = load_module()
    adjudication = {
        "accepted": ["k1", "k2", "k3", "k4", "k5", "k6", "k7", "k8"],
        "missed_by_all": ["m1", "m2"],
    }

    code = module.report(_panel(), adjudication)
    out = capsys.readouterr().out

    assert code == 0
    assert "Missed-by-all rate:   2/10 = 0.200" in out
    lo, hi = module.clopper_pearson(2, 10)
    assert f"95% exact CI [{lo:.3f}, {hi:.3f}]" in out
    assert "ceiling" in out


def test_adjudication_with_no_true_defects_says_the_rate_is_unmeasurable(capsys):
    module = load_module()

    code = module.report(_panel(), {"accepted": [], "missed_by_all": []})
    out = capsys.readouterr().out

    assert code == 0
    assert "Missed-by-all rate: unmeasurable" in out


def test_an_item_in_both_lists_is_counted_once_and_flagged(capsys):
    module = load_module()

    module.report(_panel(), {"accepted": ["k1", "m1"], "missed_by_all": ["m1"]})
    captured = capsys.readouterr()

    assert "Missed-by-all rate:   1/2 = 0.500" in captured.out
    assert "both accepted and missed_by_all" in captured.err


def test_an_adjudication_without_an_accepted_list_does_not_invent_a_rate(capsys):
    """A real adjudication (2026-10-22 stabilization review) carries claim rows
    and missed_by_all but no `accepted` list. Treating the absent list as empty
    printed 2/2 = 1.000, a rate with no true denominator."""
    module = load_module()

    module.report(_panel(), {"rows": 37, "missed_by_all": ["m1", "m2"]})
    out = capsys.readouterr().out

    assert "2/2" not in out
    assert "Missed-by-all rate: unmeasurable" in out
    assert "no `accepted` list" in out
