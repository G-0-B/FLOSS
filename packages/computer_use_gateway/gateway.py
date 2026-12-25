"""JSON tool router for computer-use. Does not inject input.

SendInput stays default-deny. Snapshot is observe-only behind a lease ticket.
"""

from __future__ import annotations

import json
from typing import Any, Callable

from packages.computer_use_gateway.lease import (
    ActuationDenied,
    LeaseConflict,
    SurfaceLeaseManager,
)

SnapshotBackend = Callable[..., dict[str, Any]]


def _error(message: str) -> str:
    return json.dumps({"error": message})


def _ok(payload: dict[str, Any]) -> str:
    return json.dumps(payload)


class ComputerUseTools:
    """MCP-facing JSON methods. Router, not controller."""

    def __init__(
        self,
        manager: SurfaceLeaseManager | None = None,
        snapshot_backend: SnapshotBackend | None = None,
    ) -> None:
        self._manager = manager or SurfaceLeaseManager()
        if snapshot_backend is None:
            from packages.computer_use_gateway.window_inventory import (
                snapshot_backend as default_snapshot,
            )

            snapshot_backend = default_snapshot
        self._snapshot_backend = snapshot_backend

    def acquire_lease(self, agent_id: str, surface: str, mode: str) -> str:
        try:
            lease = self._manager.acquire(agent_id=agent_id, surface=surface, mode=mode)
        except (LeaseConflict, ValueError) as exc:
            return _error(str(exc))
        return _ok(
            {
                "lease_id": lease.lease_id,
                "agent_id": lease.agent_id,
                "surface": lease.surface,
                "mode": lease.mode,
                "frozen": lease.frozen,
            }
        )

    def release_lease(self, lease_id: str, agent_id: str) -> str:
        try:
            released = self._manager.release(lease_id, agent_id)
        except ActuationDenied as exc:
            return _error(str(exc))
        return _ok({"released": released, "lease_id": lease_id})

    def preempt_human(self) -> str:
        self._manager.preempt_human()
        return _ok({"preempted": True})

    def snapshot(self, lease_id: str) -> str:
        try:
            lease = self._manager.require_ticket(lease_id, tool="uia.snapshot")
        except ActuationDenied as exc:
            return _error(str(exc))
        if lease.surface != "desktop":   # the inventory lists every window
            return _error(f"snapshot covers the desktop only, not {lease.surface!r}")
        if self._snapshot_backend is None:
            return _error("no snapshot backend configured")
        tree = self._snapshot_backend(lease_id=lease_id)
        return _ok(tree)

    def invoke(self, lease_id: str, automation_id: str) -> str:
        try:
            self._manager.require_ticket(lease_id, tool="uia.invoke")
        except ActuationDenied as exc:
            return _error(str(exc))
        return _error(
            "uia.invoke is leased but no actuator is wired; "
            "live Invoke stays unconfigured until operator probe"
        )

    def sendinput(self, lease_id: str, keys: str) -> str:
        try:
            self._manager.require_ticket(lease_id, tool="sendinput")
        except ActuationDenied as exc:
            return _error(str(exc))
        return _error("sendinput is default-deny")
