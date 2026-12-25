"""Workstation Surface Lease.

One exclusive holder per surface. Observe-only may share. Human preemption
freezes actuation. SendInput and screenshot are privileged and off by default.

The manager does not decide what to click. It decides whether anyone may act.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from uuid import uuid4


class LeaseConflict(Exception):
    """Surface already has an exclusive holder."""


class ActuationDenied(Exception):
    """Tool is not permitted for this lease, policy, or freeze state."""


_OBSERVE_TOOLS = frozenset({"uia.snapshot"})
_EXCLUSIVE_TOOLS = frozenset({"uia.invoke", "uia.set_value"})
_PRIVILEGED_DENIED = frozenset({"sendinput", "screenshot"})


@dataclass(frozen=True)
class Lease:
    lease_id: str
    agent_id: str
    surface: str
    mode: str
    frozen: bool = False
    tools: frozenset[str] = field(default_factory=frozenset)


class SurfaceLeaseManager:
    """In-process lease table. One writer per surface for exclusive mode."""

    def __init__(self) -> None:
        self._leases: dict[str, Lease] = {}
        self._human_preempted: bool = False

    def acquire(self, agent_id: str, surface: str, mode: str) -> Lease:
        if mode not in {"exclusive", "observe-only"}:
            raise ValueError(f"unknown lease mode: {mode}")
        if not agent_id.strip() or not surface.strip():
            raise ValueError("a lease names an agent and a surface")
        if mode == "exclusive":
            for existing in self._leases.values():
                if existing.surface == surface and existing.mode == "exclusive":
                    raise LeaseConflict(
                        f"surface {surface!r} held exclusively by {existing.agent_id}"
                    )
        lease = Lease(
            lease_id=str(uuid4()),
            agent_id=agent_id,
            surface=surface,
            mode=mode,
            frozen=self._human_preempted and mode == "exclusive",
        )
        self._leases[lease.lease_id] = lease
        return lease

    def release(self, lease_id: str, agent_id: str) -> bool:
        """True when a lease was released, False when there was none."""
        lease = self._leases.get(lease_id)
        if lease is None:
            return False
        if lease.agent_id != agent_id:
            raise ActuationDenied("holder mismatch on release")
        del self._leases[lease_id]
        return True

    def preempt_human(self) -> None:
        """Real keyboard/mouse: freeze exclusive actuation."""
        self._human_preempted = True
        frozen: dict[str, Lease] = {}
        for lease_id, lease in self._leases.items():
            if lease.mode == "exclusive":
                frozen[lease_id] = Lease(
                    lease_id=lease.lease_id,
                    agent_id=lease.agent_id,
                    surface=lease.surface,
                    mode=lease.mode,
                    frozen=True,
                    tools=lease.tools,
                )
            else:
                frozen[lease_id] = lease
        self._leases = frozen

    def require_ticket(self, lease_id: str, tool: str) -> Lease:
        lease = self._leases.get(lease_id)
        if lease is None:
            raise ActuationDenied("no such lease")
        tool_key = tool.strip().lower()
        if tool_key in _PRIVILEGED_DENIED:
            raise ActuationDenied(
                f"{tool_key} is default-deny; operator must enable via policy"
            )
        if lease.frozen:
            raise ActuationDenied("lease frozen by human-priority preemption")
        if lease.mode == "observe-only":
            if tool_key not in _OBSERVE_TOOLS:
                raise ActuationDenied(
                    f"observe-only lease cannot run {tool_key}; snapshot only"
                )
            return lease
        if lease.mode == "exclusive" and tool_key in _EXCLUSIVE_TOOLS:
            return lease
        raise ActuationDenied(f"tool {tool_key} not permitted on {lease.mode} lease")
