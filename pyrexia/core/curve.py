"""The fever curve: a person's readings over a few days, with their doses below."""

import datetime as dt
from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal
from math import ceil, floor

from django.utils import timezone

from pyrexia.core.models import Dose, HouseholdSettings, Person, Reading

MAX_DAYS = 92
# A line across a longer pause would suggest temperatures nobody measured.
CONNECT_WITHIN = dt.timedelta(hours=24)

# In SVG units; close to pixels on a phone.
WIDTH, LEFT, RIGHT = 360, 30, 350
TOP, BOTTOM = 14, 194
LANE = 34


@dataclass(frozen=True)
class Point:
    x: float
    y: float
    level: str
    reading: Reading


@dataclass(frozen=True)
class Lane:
    """The doses of one active ingredient."""

    name: str
    y: float
    doses: list[tuple[float, Dose]] = field(default_factory=list)


@dataclass(frozen=True)
class Limit:
    y: float
    celsius: Decimal
    level: str


@dataclass(frozen=True)
class Day:
    day: dt.date
    high: Decimal | None
    level: str
    readings: int
    doses: int


@dataclass(frozen=True)
class Curve:
    points: list[Point]
    lines: list[str]  # SVG point lists
    lanes: list[Lane]
    limits: list[Limit]
    degrees: list[tuple[float, int]]
    times: list[tuple[float, str]]
    days: list[Day]  # newest first
    height: float
    width: int = WIDTH
    left: int = LEFT
    right: int = RIGHT
    top: int = TOP
    bottom: int = BOTTOM


def curve(person: Person, first: dt.date, last: dt.date) -> Curve:
    start, end = _midnight(first), _midnight(last + dt.timedelta(days=1))
    readings = list(person.readings.filter(at__gte=start, at__lt=end).order_by("at", "pk"))
    doses = list(
        person.doses.filter(at__gte=start, at__lt=end)
        .select_related("medicine", "given_by")
        .order_by("at", "pk")
    )
    limits = HouseholdSettings.load()

    # Today ends now, not in an empty evening.
    right = max([min(end, timezone.now()), *(entry.at for entry in [*readings, *doses])])
    right = max(right, start + dt.timedelta(hours=6))
    low = min([36, *(floor(r.celsius) for r in readings)])
    high = max([40, ceil(limits.febrile_from), *(ceil(r.celsius) for r in readings)])

    def x(at: dt.datetime) -> float:
        return round(LEFT + (RIGHT - LEFT) * ((at - start) / (right - start)), 1)

    def y(celsius) -> float:
        return round(BOTTOM - (BOTTOM - TOP) * float(celsius - low) / (high - low), 1)

    lanes: dict[str, Lane] = {}
    for dose in doses:
        name = dose.medicine.substance
        lane = lanes.setdefault(name.casefold(), Lane(name, BOTTOM + 48 + LANE * len(lanes)))
        lane.doses.append((x(dose.at), dose))

    return Curve(
        points=[Point(x(r.at), y(r.celsius), limits.level(r.celsius), r) for r in readings],
        lines=[" ".join(f"{x(r.at)},{y(r.celsius)}" for r in run) for run in _runs(readings)],
        lanes=list(lanes.values()),
        limits=[
            Limit(y(celsius), celsius, level)
            for celsius, level in [
                (limits.febrile_from, "febrile"),
                (limits.subfebrile_from, "subfebrile"),
            ]
        ],
        degrees=[(y(degree), degree) for degree in range(low, high + 1)],
        times=[(x(at), label) for at, label in _times(first, last) if at < right],
        days=_days(readings, doses, limits),
        height=BOTTOM + 26 + LANE * len(lanes),
    )


def _midnight(day: dt.date) -> dt.datetime:
    return timezone.make_aware(dt.datetime.combine(day, dt.time()))


def _runs(readings: list[Reading]) -> list[list[Reading]]:
    """The stretches of readings that one line connects."""
    runs: list[list[Reading]] = []
    for reading in readings:
        if runs and reading.at - runs[-1][-1].at <= CONNECT_WITHIN:
            runs[-1].append(reading)
        else:
            runs.append([reading])
    return [run for run in runs if len(run) > 1]


def _times(first: dt.date, last: dt.date) -> list[tuple[dt.datetime, str]]:
    count = (last - first).days + 1
    if count <= 2:
        return [
            (
                timezone.make_aware(dt.datetime.combine(first + dt.timedelta(days=n), dt.time(h))),
                f"{h:02}:00",
            )
            for n in range(count)
            for h in range(0, 24, 6 * count)
        ]
    days = [first + dt.timedelta(days=n) for n in range(0, count, ceil(count / 7))]
    return [(_midnight(d), f"{d:%a} {d.day}" if count <= 7 else f"{d.day} {d:%b}") for d in days]


def _days(readings: list[Reading], doses: list[Dose], limits: HouseholdSettings) -> list[Day]:
    highs: dict[dt.date, Decimal] = {}
    for reading in readings:
        day = timezone.localdate(reading.at)
        highs[day] = max(reading.celsius, highs.get(day, reading.celsius))
    reading_count = Counter(timezone.localdate(reading.at) for reading in readings)
    dose_count = Counter(timezone.localdate(dose.at) for dose in doses)
    return [
        Day(
            day,
            highs.get(day),
            limits.level(highs[day]) if day in highs else "",
            reading_count[day],
            dose_count[day],
        )
        for day in sorted(reading_count | dose_count, reverse=True)
    ]
