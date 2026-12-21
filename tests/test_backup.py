import datetime as dt
import os
import sqlite3

import pytest
from django.core.management import call_command

from pyrexia.core import backup
from pyrexia.core.management.commands import scheduler
from pyrexia.core.models import Person

DAY = dt.timedelta(days=1)
# SQLite cannot back up from inside the transaction that tests normally run in.
outside_transaction = pytest.mark.django_db(transaction=True)


def snapshot_from(data_dir, at):
    """An existing snapshot taken at this time."""
    file = data_dir / "backups" / f"db-{at:%Y-%m-%d}.sqlite3"
    file.parent.mkdir(exist_ok=True)
    file.touch()
    os.utime(file, (at.timestamp(), at.timestamp()))
    return file


@outside_transaction
def test_a_snapshot_is_one_complete_file(data_dir, mia, now):
    target = backup.take_snapshot()

    assert os.listdir(data_dir / "backups") == ["db-2027-01-15.sqlite3"]
    db = sqlite3.connect(target)
    assert db.execute("SELECT name FROM core_person").fetchall() == [("Mia",)]
    db.close()


@outside_transaction
def test_a_second_snapshot_on_the_same_day_replaces_the_first(data_dir, mia, now):
    backup.take_snapshot()
    Person.objects.create(name="Ben")

    db = sqlite3.connect(backup.take_snapshot())

    assert db.execute("SELECT count(*) FROM core_person").fetchone() == (2,)
    db.close()
    assert len(backup.snapshots()) == 1


@outside_transaction
def test_only_the_newest_14_are_kept_and_other_files_stay(data_dir, now):
    old = [snapshot_from(data_dir, now - days * DAY) for days in range(1, 16)]
    other = data_dir / "backups" / "db-before-update.sqlite3"
    other.touch()

    backup.take_snapshot()

    assert len(backup.snapshots()) == 14
    assert [file.exists() for file in old] == [True] * 13 + [False] * 2
    assert other.exists()


@pytest.mark.parametrize(
    ("now_utc", "last_utc", "due"),
    [
        # 03:00 in Vienna is 02:00 UTC in January.
        ("2027-01-15T01:59", "2027-01-14T02:00", False),
        ("2027-01-15T02:00", "2027-01-14T02:00", True),
        ("2027-01-15T12:00", "2027-01-15T02:00", False),
        ("2027-01-15T12:00", "2027-01-11T02:00", True),
        ("2027-01-15T12:00", None, True),
    ],
)
def test_when_a_snapshot_is_due(data_dir, settings, monkeypatch, now_utc, last_utc, due):
    settings.TIME_ZONE = "Europe/Vienna"
    now = dt.datetime.fromisoformat(f"{now_utc}+00:00")
    monkeypatch.setattr("django.utils.timezone.now", lambda: now)
    monkeypatch.setattr(backup, "take_snapshot", lambda: "taken")
    if last_utc:
        snapshot_from(data_dir, dt.datetime.fromisoformat(f"{last_utc}+00:00"))

    assert backup.snapshot_if_due() == ("taken" if due else None)


def test_the_scheduler_survives_a_failure(monkeypatch, caplog):
    results = iter([OSError("disk full"), "db.sqlite3", KeyboardInterrupt])

    def snapshot():
        result = next(results)
        if isinstance(result, str):
            return result
        raise result

    monkeypatch.setattr(backup, "snapshot_if_due", snapshot)
    monkeypatch.setattr(scheduler, "close_old_connections", lambda: None)
    monkeypatch.setattr(scheduler.time, "sleep", lambda seconds: None)

    with pytest.raises(KeyboardInterrupt):
        call_command("scheduler")

    assert "disk full" in caplog.text


@pytest.mark.django_db
@pytest.mark.parametrize(("age", "late"), [(DAY, False), (3 * DAY, True), (None, True)])
def test_missing_backups_are_reported(alex, data_dir, now, age, late):
    if age:
        snapshot_from(data_dir, now - age)

    assert ("There is no recent backup." in alex.get("/").content.decode()) == late
    page = alex.get("/settings/").content.decode()
    assert ("The nightly snapshot is missing." in page) == late
    assert ("1 kept" in page) == bool(age)
