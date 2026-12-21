"""Everything logged for a person, newest first, grouped by day."""

import datetime as dt
from dataclasses import dataclass
from itertools import groupby

from django.utils import timezone

from pyrexia.core.models import Diagnosis, Dose, HouseholdSettings, Note, Person, Reading

PAGE = 50


@dataclass(frozen=True)
class Entry:
    kind: str
    record: Reading | Dose | Note | Diagnosis
    day: dt.date
    at: dt.datetime | None  # None for a diagnosis, which has only a date
    level: str = ""


def page(person: Person, number: int) -> tuple[list[tuple[dt.date, list[Entry]]], bool]:
    """The days on one page (counted from 1), and whether older entries follow."""
    # The newest entries overall are among the newest of each kind.
    end = number * PAGE
    enough = end + 1
    limits = HouseholdSettings.load()
    entries = [
        *(
            _timed("reading", reading, limits.level(reading.celsius))
            for reading in person.readings.all()[:enough]
        ),
        *(
            _timed("dose", dose)
            for dose in person.doses.select_related("medicine", "given_by")[:enough]
        ),
        *(_timed("note", note) for note in person.notes.all()[:enough]),
        *(Entry("diagnosis", d, d.on, None) for d in person.diagnoses.all()[:enough]),
    ]
    entries.sort(key=_order, reverse=True)
    shown = entries[end - PAGE : end]
    days = [(day, list(group)) for day, group in groupby(shown, key=lambda entry: entry.day)]
    return days, len(entries) > end


def _timed(kind: str, record: Reading | Dose | Note, level: str = "") -> Entry:
    return Entry(kind, record, timezone.localdate(record.at), record.at, level)


def _order(entry: Entry) -> tuple:
    # A diagnosis heads its day.
    return entry.day, entry.at is None, entry.at.timestamp() if entry.at else 0, entry.record.pk
