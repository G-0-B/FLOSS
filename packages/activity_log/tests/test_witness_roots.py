"""Which certificate roots the OpenTimestamps calendars are checked against.

On some Windows machines Python takes an expired ISRG Root X2 from the Windows
store and refuses every calendar, although the servers are healthy. certifi's
roots accept them. `opentimestamps` keeps one opener, built when it is imported.

Neither package is a project requirement, so stand-ins take their place here:
these tests run the same with and without them. The network is never touched.

Production change that would make these fail: leaving the library's own opener
in place, checking certificates less strictly, losing the library's same-host
redirect rule, or raising when certifi is missing or broken.
"""

from __future__ import annotations

import ssl
import sys
import urllib.request
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from packages.activity_log import witness as witness_lib  # noqa: E402

# ISRG Root X1, public and valid until 2035: one real root is enough to tell
# "certifi's file" from "whatever this machine trusts".
ONE_ROOT = Path(__file__).with_name("isrg_root_x1.pem")


class SameHostRedirect(urllib.request.HTTPRedirectHandler):
    """Stands for the library's own redirect rule."""


@pytest.fixture
def calendar(monkeypatch: pytest.MonkeyPatch) -> ModuleType:
    """An importable stand-in for opentimestamps 0.5.0."""
    modules = {
        "opentimestamps": {},
        "opentimestamps.core": {},
        "opentimestamps.calendar": {
            "RemoteCalendar": object,
            "_opener": urllib.request.build_opener(SameHostRedirect),
        },
        "opentimestamps.core.op": {"OpSHA256": object},
        "opentimestamps.core.serialize": {
            "BytesDeserializationContext": object,
            "BytesSerializationContext": object,
        },
        "opentimestamps.core.timestamp": {
            "DetachedTimestampFile": object,
            "Timestamp": object,
        },
    }
    for name, attributes in modules.items():
        module = ModuleType(name)
        vars(module).update(attributes)
        monkeypatch.setitem(sys.modules, name, module)
    return sys.modules["opentimestamps.calendar"]


def _certifi(monkeypatch: pytest.MonkeyPatch, path: object) -> None:
    monkeypatch.setitem(sys.modules, "certifi", SimpleNamespace(where=lambda: str(path)))


def _https(opener: urllib.request.OpenerDirector) -> list[urllib.request.HTTPSHandler]:
    return [h for h in opener.handlers if isinstance(h, urllib.request.HTTPSHandler)]


def test_calendars_are_checked_against_certifi_roots_only(calendar, monkeypatch):
    _certifi(monkeypatch, ONE_ROOT)
    assert witness_lib.available()

    (handler,) = _https(calendar._opener)
    context = handler._context
    names = [dict(pair[0] for pair in ca["subject"]).get("commonName") for ca in context.get_ca_certs()]
    assert names == ["ISRG Root X1"]
    assert context.verify_mode == ssl.CERT_REQUIRED
    assert context.check_hostname is True


def test_the_library_redirect_rule_is_kept(calendar, monkeypatch):
    _certifi(monkeypatch, ONE_ROOT)
    witness_lib.available()

    redirects = [
        h for h in calendar._opener.handlers
        if isinstance(h, urllib.request.HTTPRedirectHandler)
    ]
    assert [type(h) for h in redirects] == [SameHostRedirect]
    # A handler follows a redirect through its parent, so that must be the new one.
    assert redirects[0].parent is calendar._opener


def test_the_opener_is_replaced_once(calendar, monkeypatch):
    library_opener = calendar._opener
    _certifi(monkeypatch, ONE_ROOT)
    witness_lib.available()
    first = calendar._opener
    assert first is not library_opener
    witness_lib.available()
    assert calendar._opener is first


def test_without_certifi_the_library_opener_stays(calendar, monkeypatch):
    before = calendar._opener
    monkeypatch.setitem(sys.modules, "certifi", None)  # makes the import fail
    assert witness_lib.available()
    assert calendar._opener is before


def test_a_broken_certifi_leaves_the_library_opener_working(calendar, monkeypatch, tmp_path):
    before = calendar._opener
    _certifi(monkeypatch, tmp_path / "missing.pem")
    assert witness_lib.available()
    assert calendar._opener is before
    assert all(h.parent is before for h in before.handlers)


def test_a_library_without_that_opener_is_left_alone(calendar, monkeypatch):
    del calendar._opener
    _certifi(monkeypatch, ONE_ROOT)
    assert witness_lib.available()
    assert not hasattr(calendar, "_opener")


def test_without_the_library_it_reports_unavailable(monkeypatch):
    monkeypatch.setitem(sys.modules, "opentimestamps", None)
    monkeypatch.setitem(sys.modules, "opentimestamps.calendar", None)
    _certifi(monkeypatch, ONE_ROOT)
    assert witness_lib.available() is False
    assert witness_lib.stamp_root("root")["status"] == witness_lib.WITNESS_UNAVAILABLE
