#!/usr/bin/env python3
import json
import logging
import subprocess
import sys
import time
from pathlib import Path

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from packages.activity_log.atomic_replace import write_bytes_atomically  # noqa: E402

WORKSPACE_ROOT = REPO_ROOT.parent
EVENT_ROOT = WORKSPACE_ROOT / ".agent-surface" / "events"
DIGEST_OUTPUT_DIR = WORKSPACE_ROOT / ".agent-surface" / "knowledge_log" / "digests"

TOTAL_BUDGET_SECONDS = 240.0
PER_ARTIFACT_TIMEOUT_SECONDS = 75.0


def resolve_workspace_artifact(target: str) -> Path | None:
    """Return an absolute regular-file path inside the workspace."""
    if not isinstance(target, str) or not target:
        return None
    path = Path(target)
    if not path.is_absolute():
        return None

    try:
        resolved = path.resolve(strict=True)
        resolved.relative_to(WORKSPACE_ROOT.resolve())
        return resolved if resolved.is_file() else None
    except (OSError, RuntimeError, ValueError):
        return None


def parse_digest_result(output: str) -> dict | None:
    try:
        value = json.loads(output)
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, dict) else None


def main() -> int:
    start_time = time.monotonic()
    processed_dir = EVENT_ROOT / "processed"
    if not processed_dir.exists():
        logger.info(f"No processed events dir: {processed_dir}")
        return 0

    DIGEST_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    
    event_files = sorted(processed_dir.glob("*.json"), reverse=True)
    scan_marker = DIGEST_OUTPUT_DIR / "scan_deferred_filename"
    try:
        deferred = scan_marker.read_text(encoding="utf-8")
    except FileNotFoundError:
        deferred = None
    except (OSError, UnicodeError) as error:
        logger.warning("Could not read digest scan marker: %s", error)
        deferred = None
    if deferred is not None:
        for index, filepath in enumerate(event_files):
            if filepath.name == deferred:
                event_files = event_files[index + 1:] + event_files[:index + 1]
                break

    latest_worker_start = start_time + TOTAL_BUDGET_SECONDS - PER_ARTIFACT_TIMEOUT_SECONDS
    events_to_digest = []
    if time.monotonic() > latest_worker_start:
        logger.info("Deferring digest queue before admission because the worker budget is exhausted")
        return 0
    for filepath in event_files:
        if filepath.name == deferred and events_to_digest:
            # Give the admitted peers this tick, then retry the deferred event next tick.
            break
        # The processed filename carries the queue's event identity.
        event_id = filepath.stem
        digest_file = DIGEST_OUTPUT_DIR / f"{event_id}_digest.json"
        try:
            if not (digest_file.exists()):
                event = json.loads(filepath.read_text(encoding="utf-8"))
                if "digest_artifact" in event.get("recommended_actions", []):
                    artifact = resolve_workspace_artifact(event.get("abs_path"))
                    if artifact is not None:
                        events_to_digest.append((artifact, digest_file))
        except Exception as error:
            logger.warning("Error reading %s: %s", filepath, error)

        if time.monotonic() > latest_worker_start:
            # Resume after the event that consumed the worker window.
            try:
                write_bytes_atomically(scan_marker, filepath.name.encode("utf-8"))
            except OSError as error:
                logger.warning("Could not save digest scan marker: %s", error)
            return 0
    if deferred is not None:
        try:
            scan_marker.unlink(missing_ok=True)
        except OSError as error:
            logger.warning("Could not clear digest scan marker: %s", error)

    if not events_to_digest:
        logger.info("No new artifacts to digest.")
        return 0

    # Process up to 3 artifacts per heartbeat tick to prevent unbounded load
    processed_count = 0
    for artifact, digest_file in events_to_digest[:3]:
        remaining = TOTAL_BUDGET_SECONDS - (time.monotonic() - start_time)
        if remaining < PER_ARTIFACT_TIMEOUT_SECONDS:
            logger.info("Deferring digest queue with %.1fs left in the tick", remaining)
            break

        abs_path = str(artifact)
        logger.info(f"Digesting {abs_path}")
        
        try:
            proc = subprocess.run(
                [sys.executable, str(REPO_ROOT / "scripts" / "digest_worker.py"), abs_path],
                cwd=str(REPO_ROOT),
                capture_output=True,
                text=True,
                timeout=PER_ARTIFACT_TIMEOUT_SECONDS,
            )
        except subprocess.TimeoutExpired:
            logger.warning("Digest worker timed out for %s; leaving it queued", abs_path)
            continue
        
        if proc.returncode == 0:
            if parse_digest_result(proc.stdout) is None:
                logger.warning("Digest worker returned an invalid JSON object for %s", abs_path)
                continue
            logger.info(f"Successfully digested {abs_path}")
            write_bytes_atomically(digest_file, proc.stdout.encode("utf-8"))
        else:
            logger.error(f"Failed to digest {abs_path}: {proc.stderr}")
            
        processed_count += 1

    return 0

if __name__ == "__main__":
    sys.exit(main())
