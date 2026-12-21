"""A nightly, consistent copy of the database.

Copying the live database file can catch it mid-write, so this uses SQLite's own backup.
The copies are on the same disk; taking them elsewhere is the host's job (docs/setup.md).
"""

import datetime as dt
import sqlite3
from pathlib import Path

from django.conf import settings
from django.db import connection
from django.utils import timezone

AT = dt.time(3, 0)
KEEP = 14
LATE_AFTER = dt.timedelta(days=2)


def snapshots() -> list[Path]:
    """Oldest first. Other files in the folder are left alone."""
    folder = Path(settings.DATA_DIR) / "backups"
    return sorted(folder.glob("db-[0-9][0-9][0-9][0-9]-[0-9][0-9]-[0-9][0-9].sqlite3"))


def last_snapshot() -> dt.datetime | None:
    times = [file.stat().st_mtime for file in snapshots()]
    return dt.datetime.fromtimestamp(max(times), dt.UTC) if times else None


def is_late() -> bool:
    last = last_snapshot()
    return last is None or timezone.now() - last > LATE_AFTER


def snapshot_if_due() -> Path | None:
    """Take a snapshot unless there is one since 03:00 last passed.

    After downtime this catches up once, and a failed attempt is repeated.
    """
    now = timezone.localtime()
    due = now.replace(hour=AT.hour, minute=AT.minute, second=0, microsecond=0)
    if due > now:
        due -= dt.timedelta(days=1)
    last = last_snapshot()
    return None if last and last >= due else take_snapshot()


def take_snapshot() -> Path:
    if connection.in_atomic_block:  # the backup would wait forever for its own transaction
        raise RuntimeError("Take the snapshot outside a transaction.")
    target = Path(settings.DATA_DIR) / "backups" / f"db-{timezone.localdate()}.sqlite3"
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_suffix(".tmp")
    partial.unlink(missing_ok=True)
    connection.ensure_connection()
    copy = sqlite3.connect(partial)
    try:
        connection.connection.backup(copy)
        # One file without a write-ahead log, so that it can be copied on its own.
        copy.execute("PRAGMA journal_mode=DELETE")
        (result,) = copy.execute("PRAGMA quick_check(1)").fetchone()
    finally:
        copy.close()
    if result != "ok":
        raise RuntimeError(f"The snapshot is damaged: {result}")
    partial.replace(target)
    # Only after the new one is in place.
    for old in snapshots()[:-KEEP]:
        old.unlink()
    return target
