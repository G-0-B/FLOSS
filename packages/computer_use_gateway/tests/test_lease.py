"""RED tests for Workstation Surface Lease (Plane A computer-use router).

Production change that would make these fail: exclusive lease not enforced,
SendInput allowed by default, or observe-only granted actuation.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

_THIS_DIR = Path(__file__).parent
_REPO_ROOT = _THIS_DIR.parent.parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from packages.computer_use_gateway.lease import (  # noqa: E402
    ActuationDenied,
    LeaseConflict,
    SurfaceLeaseManager,
)


def test_second_exclusive_lease_on_same_surface_is_rejected():
    mgr = SurfaceLeaseManager()
    first = mgr.acquire(agent_id="codex", surface="desktop", mode="exclusive")
    assert first.mode == "exclusive"
    with pytest.raises(LeaseConflict):
        mgr.acquire(agent_id="claude", surface="desktop", mode="exclusive")


def test_observe_only_may_share_surface_with_another_observer():
    mgr = SurfaceLeaseManager()
    a = mgr.acquire(agent_id="codex", surface="desktop", mode="observe-only")
    b = mgr.acquire(agent_id="grok", surface="desktop", mode="observe-only")
    assert a.lease_id != b.lease_id
    assert a.mode == "observe-only"
    assert b.mode == "observe-only"


def test_observe_only_cannot_actuate():
    mgr = SurfaceLeaseManager()
    lease = mgr.acquire(agent_id="codex", surface="desktop", mode="observe-only")
    with pytest.raises(ActuationDenied):
        mgr.require_ticket(lease.lease_id, tool="uia.invoke")


def test_observe_only_may_snapshot():
    mgr = SurfaceLeaseManager()
    lease = mgr.acquire(agent_id="codex", surface="desktop", mode="observe-only")
    mgr.require_ticket(lease.lease_id, tool="uia.snapshot")


def test_sendinput_denied_even_with_exclusive_lease():
    mgr = SurfaceLeaseManager()
    lease = mgr.acquire(agent_id="codex", surface="desktop", mode="exclusive")
    with pytest.raises(ActuationDenied) as exc:
        mgr.require_ticket(lease.lease_id, tool="sendinput")
    assert "default-deny" in str(exc.value).lower() or "denied" in str(exc.value).lower()


def test_exclusive_holder_may_invoke_named_uia_control():
    mgr = SurfaceLeaseManager()
    lease = mgr.acquire(agent_id="codex", surface="hwnd:notepad", mode="exclusive")
    mgr.require_ticket(lease.lease_id, tool="uia.invoke")


def test_human_preempt_freezes_exclusive_leases():
    mgr = SurfaceLeaseManager()
    lease = mgr.acquire(agent_id="codex", surface="desktop", mode="exclusive")
    mgr.preempt_human()
    with pytest.raises(ActuationDenied):
        mgr.require_ticket(lease.lease_id, tool="uia.invoke")


def test_release_frees_surface_for_next_holder():
    mgr = SurfaceLeaseManager()
    first = mgr.acquire(agent_id="codex", surface="desktop", mode="exclusive")
    mgr.release(first.lease_id, agent_id="codex")
    second = mgr.acquire(agent_id="grok", surface="desktop", mode="exclusive")
    assert second.agent_id == "grok"


def test_screenshot_is_privileged_and_off_by_default():
    mgr = SurfaceLeaseManager()
    lease = mgr.acquire(agent_id="codex", surface="desktop", mode="exclusive")
    with pytest.raises(ActuationDenied):
        mgr.require_ticket(lease.lease_id, tool="screenshot")


def test_browser_surface_does_not_conflict_with_desktop_exclusive():
    mgr = SurfaceLeaseManager()
    mgr.acquire(agent_id="codex", surface="desktop", mode="exclusive")
    browser = mgr.acquire(
        agent_id="playwright", surface="browser:ctx-1", mode="exclusive"
    )
    assert browser.surface == "browser:ctx-1"
