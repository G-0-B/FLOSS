"""Writer locks: the anchor directory (filelock) and the activity log (native)."""

import errno
import os
import sys
import time
from contextlib import contextmanager
from pathlib import Path

from filelock import FileLock, Timeout

if sys.platform == "win32":
    import msvcrt

    def _lock(fd: int) -> None:
        # Match the preserved writer protocol, including its diagnostic byte offset.
        os.lseek(fd, 1 << 20, os.SEEK_SET)
        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
else:
    import fcntl

    def _lock(fd: int) -> None:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)


class AnchorWriterBusy(TimeoutError):
    """The lock file is held by another writer."""


@contextmanager
def hold_anchor_writer(anchor: Path, *, timeout_seconds: float):
    """Serialize cooperating writers in one anchor output directory."""
    anchor.parent.mkdir(parents=True, exist_ok=True)
    path = anchor.parent / ".anchor-publish.lock"
    # Below zero means "wait forever" to the library; here it means the time is already up.
    lock = FileLock(path, timeout=max(0.0, timeout_seconds), mode=0o600)
    try:
        lock.acquire()
    except Timeout as exc:
        raise AnchorWriterBusy(
            f"timed out waiting for anchor writer lock {path}"
        ) from exc
    try:
        yield
    finally:
        lock.release()


@contextmanager
def hold_file_lock(path: Path, *, timeout_seconds: float, what: str = "writer"):
    """Hold an OS lock on `path`, which is created and never removed.

    Still ours, for the live activity log only: every running hook holds this
    exact byte range, so changing it needs all of them stopped (RFC-004, point 3,
    covers four other locks and not this one).
    """
    deadline = time.monotonic() + timeout_seconds
    fd = os.open(path, os.O_CREAT | os.O_RDWR, 0o600)
    try:
        while True:
            try:
                _lock(fd)
            except OSError as exc:
                if exc.errno not in (errno.EACCES, errno.EAGAIN, errno.EDEADLK):
                    raise
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise AnchorWriterBusy(
                        f"timed out waiting for {what} lock {path}"
                    ) from exc
                time.sleep(min(0.05, remaining))
            else:
                break
        yield
    finally:
        # Closing releases the OS lock. Keep the file so all writers use the same handle.
        os.close(fd)
