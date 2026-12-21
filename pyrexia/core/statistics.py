"""Who was sick when, and how often each medicine was needed.

Everything is worked out from the entries on request, so a corrected entry or a changed
temperature limit corrects every figure.
"""

import calendar
import datetime as dt
from collections import Counter, defaultdict
from dataclasses import dataclass
from decimal import Decimal

from django.db.models.functions import TruncDate
from django.utils import timezone

from pyrexia.core.models import Dose, HouseholdSettings, Medicine, Person

# Sick days belong to one episode with at most this many days without one between them.
EPISODE_GAP = 2


@dataclass(frozen=True)
class SickDay:
    day: dt.date
    high: Decimal
    level: str  # subfebrile | febrile


@dataclass(frozen=True)
class Episode:
    sick_days: list[SickDay]

    @property
    def start(self) -> dt.date:
        return self.sick_days[0].day

    @property
    def end(self) -> dt.date:
        return self.sick_days[-1].day

    @property
    def high(self) -> Decimal:
        return max(day.high for day in self.sick_days)


@dataclass(frozen=True)
class Month:
    first: dt.date
    subfebrile: int
    febrile: int
    weeks: list[list["CalendarDay | None"]]

    @property
    def total(self) -> int:
        return self.subfebrile + self.febrile


@dataclass(frozen=True)
class CalendarDay:
    day: dt.date
    level: str  # empty if it is not a sick day
    logged: bool  # has readings or doses, so there is something to look at
    remark: bool  # has a note or a diagnosis


@dataclass(frozen=True)
class MedicineUse:
    medicine: Medicine
    doses: int
    days: int
    gap: Decimal | None  # average number of days from one day with a dose to the next
    months: list[tuple[dt.date, int]]


@dataclass(frozen=True)
class YearReport:
    sick_days: list[SickDay]
    episodes: list[Episode]
    months: list[Month]
    medicines: list[MedicineUse]

    @property
    def febrile(self) -> int:
        return sum(day.level == "febrile" for day in self.sick_days)

    @property
    def subfebrile(self) -> int:
        return len(self.sick_days) - self.febrile

    @property
    def high(self) -> Decimal | None:
        return max((day.high for day in self.sick_days), default=None)

    @property
    def doses(self) -> int:
        return sum(use.doses for use in self.medicines)

    @property
    def most_sick_days(self) -> int:
        """The highest column of the sick days chart; at least 1 to divide by."""
        return max(1, *(month.total for month in self.months))

    @property
    def most_doses(self) -> int:
        """All medicines share one scale, so that their charts can be compared."""
        return max([1, *(count for use in self.medicines for _, count in use.months)])


def sick_days(person: Person) -> list[SickDay]:
    """All of a person's sick days, oldest first: the highest reading of a day decides."""
    limits = HouseholdSettings.load()
    # Not Max() in the database: SQLite calculates with floats, which are not exact.
    highs: dict[dt.date, Decimal] = {}
    for day, celsius in person.readings.order_by("at").values_list(TruncDate("at"), "celsius"):
        highs[day] = max(celsius, highs.get(day, celsius))
    return [
        SickDay(day, high, limits.level(high))
        for day, high in highs.items()
        if limits.level(high) != "normal"
    ]


def episodes(days: list[SickDay]) -> list[Episode]:
    found: list[list[SickDay]] = []
    for day in days:
        if found and (day.day - found[-1][-1].day).days <= EPISODE_GAP + 1:
            found[-1].append(day)
        else:
            found.append([day])
    return [Episode(group) for group in found]


def year_report(person: Person, year: int) -> YearReport:
    every_sick_day = sick_days(person)
    in_year = [day for day in every_sick_day if day.day.year == year]
    return YearReport(
        sick_days=in_year,
        # An episode over New Year belongs to both years.
        episodes=[
            episode
            for episode in episodes(every_sick_day)
            if any(day.day.year == year for day in episode.sick_days)
        ],
        months=_months(person, year, {day.day: day.level for day in in_year}),
        medicines=_medicines(person, year),
    )


def years(person: Person | None = None) -> range:
    """From the first year with an entry to the current one."""
    this_year = timezone.localdate().year
    first = this_year
    for name in ("readings", "doses"):
        model = Person._meta.get_field(name).related_model
        entries = model.objects.filter(person=person) if person else model.objects.all()
        if oldest := entries.order_by("at").first():
            first = min(first, timezone.localdate(oldest.at).year)
    return range(first, this_year + 1)


def _months(person: Person, year: int, levels: dict[dt.date, str]) -> list[Month]:
    logged = _days(person.readings, year) | _days(person.doses, year)
    remarks = _days(person.notes, year) | set(
        person.diagnoses.filter(on__year=year).values_list("on", flat=True)
    )

    def cell(day: dt.date, month: int) -> CalendarDay | None:
        if day.month != month:
            return None  # fills the first and last week
        return CalendarDay(day, levels.get(day, ""), day in logged, day in remarks)

    months = []
    for month in range(1, 13):
        count = Counter(level for day, level in levels.items() if day.month == month)
        weeks = calendar.Calendar().monthdatescalendar(year, month)
        months.append(
            Month(
                first=dt.date(year, month, 1),
                subfebrile=count["subfebrile"],
                febrile=count["febrile"],
                weeks=[[cell(day, month) for day in week] for week in weeks],
            )
        )
    return months


def _days(entries, year: int) -> set[dt.date]:
    return set(entries.filter(at__year=year).values_list(TruncDate("at"), flat=True))


def _medicines(person: Person, year: int) -> list[MedicineUse]:
    """Most often given first."""
    days_by_medicine: dict[Medicine, list[dt.date]] = defaultdict(list)
    doses = Dose.objects.filter(person=person, at__year=year).select_related("medicine")
    for dose in doses.order_by("at"):
        days_by_medicine[dose.medicine].append(timezone.localdate(dose.at))
    uses = []
    for medicine, dose_days in days_by_medicine.items():
        days = sorted(set(dose_days))
        per_month = Counter(day.month for day in dose_days)
        span = (days[-1] - days[0]).days
        uses.append(
            MedicineUse(
                medicine=medicine,
                doses=len(dose_days),
                days=len(days),
                gap=round(Decimal(span) / (len(days) - 1), 1) if len(days) > 1 else None,
                months=[(dt.date(year, month, 1), per_month[month]) for month in range(1, 13)],
            )
        )
    return sorted(uses, key=lambda use: (-use.doses, use.medicine.name.casefold()))
