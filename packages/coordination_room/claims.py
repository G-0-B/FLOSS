"""In-process exclusive file-claim table.

One holder per file. Not the computer-use surface lease table.
"""

from __future__ import annotations

from packages.coordination_room.paths import same_file_key


class ClaimConflict(Exception):
    """Path already held, or release holder mismatch."""

    def __init__(self, path: str, holder: str, message: str | None = None) -> None:
        self.path = path
        self.holder = holder
        super().__init__(message or f"path {path!r} held by {holder}")


class ClaimTable:
    """Exclusive map path -> agent_id.

    Entries keep the spelling they were claimed under, and are compared by
    same_file_key(). A log written before that comparison existed can hold one
    file under two spellings. Replay keeps both entries, so that each holder
    can still release its own.
    """

    def __init__(self) -> None:
        self._holders: dict[str, str] = {}

    def _spellings(self, path: str) -> list[str]:
        """The held spellings of this file, the one asked for first."""
        key = same_file_key(path)
        held = [p for p in self._holders if same_file_key(p) == key]
        return sorted(held, key=lambda p: p != path)

    def claim(self, agent_id: str, path: str) -> str | None:
        """Take the path. Returns the spelling the agent already held, if any."""
        if not agent_id.strip():
            raise ValueError("empty agent_id")
        held = self._spellings(path)
        for spelling in held:
            if self._holders[spelling] != agent_id:
                raise ClaimConflict(spelling, self._holders[spelling])
        if held:
            return held[0]
        self._holders[path] = agent_id
        return None

    def release(self, agent_id: str, path: str) -> str | None:
        """Drop one claim. Returns the spelling it was held under, if any."""
        held = self._spellings(path)
        if not held:
            return None
        for spelling in held:
            if self._holders[spelling] == agent_id:
                del self._holders[spelling]
                return spelling
        raise ClaimConflict(
            held[0], self._holders[held[0]], f"holder mismatch on release of {held[0]!r}"
        )

    def force_set(self, path: str, agent_id: str) -> None:
        """Replay helper. Log already recorded a successful claim."""
        self._holders[path] = agent_id

    def force_drop(self, path: str) -> None:
        """Replay helper. Log already recorded a successful release."""
        self._holders.pop(path, None)

    def snapshot(self) -> dict[str, str]:
        return dict(self._holders)
