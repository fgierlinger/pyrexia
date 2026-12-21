"""The first screen: what each person had recently."""

import datetime as dt
from dataclasses import dataclass

from pyrexia.core.models import Dose, HouseholdSettings, Person, Reading

RECENT = dt.timedelta(hours=24)


@dataclass(frozen=True)
class Card:
    person: Person
    reading: Reading | None
    level: str  # normal | subfebrile | febrile; empty if the reading is not recent
    doses: list[Dose]  # the last one per active ingredient, newest first


def cards(now: dt.datetime) -> list[Card]:
    limits = HouseholdSettings.load()
    return [_card(person, limits, now) for person in Person.objects.filter(hidden=False)]


def _card(person: Person, limits: HouseholdSettings, now: dt.datetime) -> Card:
    reading = person.readings.first()
    recent = reading is not None and reading.at >= now - RECENT
    last: dict[str, Dose] = {}
    for dose in person.doses.filter(at__gte=now - RECENT).select_related("medicine", "given_by"):
        last.setdefault(dose.medicine.substance.casefold(), dose)
    return Card(
        person=person,
        reading=reading,
        level=limits.level(reading.celsius) if recent else "",
        doses=list(last.values()),
    )
