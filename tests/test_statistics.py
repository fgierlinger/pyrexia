import datetime as dt
from decimal import Decimal
from zoneinfo import ZoneInfo

import pytest

from pyrexia.core import curve, statistics
from pyrexia.core.models import Dose, HouseholdSettings, Person, Reading

pytestmark = pytest.mark.django_db

VIENNA = ZoneInfo("Europe/Vienna")


@pytest.fixture(autouse=True)
def in_vienna(now):
    """It is 03:00 on 15 January 2027 in every test here."""


def local(text):
    return dt.datetime.fromisoformat(text).replace(tzinfo=VIENNA)


@pytest.fixture
def fever(mia):
    def log(*readings):
        for at, celsius in readings:
            Reading.objects.create(person=mia, at=local(at), celsius=celsius)

    return log


@pytest.fixture
def give(mia, user):
    def log(medicine, *times):
        for at in times:
            Dose.objects.create(person=mia, medicine=medicine, at=local(at), given_by=user)

    return log


def test_the_highest_reading_makes_the_sick_day(mia, fever):
    fever(
        ("2026-03-01T08:00", "37.6"),
        ("2026-03-01T20:00", "38.4"),
        ("2026-03-02T08:00", "37.4"),
        ("2026-03-03T08:00", "37.5"),
    )

    assert [(d.day.day, d.high, d.level) for d in statistics.sick_days(mia)] == [
        (1, Decimal("38.4"), "febrile"),
        (3, Decimal("37.5"), "subfebrile"),
    ]


def test_days_change_at_local_midnight(mia, fever):
    fever(("2026-07-01T23:59", "38.5"), ("2026-07-02T00:01", "38.5"))

    assert [day.day.day for day in statistics.sick_days(mia)] == [1, 2]


def test_medicine_notes_and_diagnoses_make_no_sick_day(mia, give, cream):
    give(cream, "2026-07-01T08:00")
    mia.notes.create(text="vomited", at=local("2026-07-01T09:00"))
    mia.diagnoses.create(name="Flu", on=dt.date(2026, 7, 1))

    report = statistics.year_report(mia, 2026)

    assert report.sick_days == report.episodes == []
    day = report.months[6].weeks[0][2]
    assert (day.day.day, day.level, day.logged, day.remark) == (1, "", True, True)


def test_changed_limits_apply_to_the_past(mia, fever):
    fever(("2026-03-01T08:00", "37.6"))
    HouseholdSettings(subfebrile_from="37.7", febrile_from="38.5").save()

    assert statistics.sick_days(mia) == []


def test_episodes_bridge_two_days_but_not_three(mia, fever):
    fever(
        ("2026-03-01T08:00", "38.0"),
        ("2026-03-04T08:00", "39.1"),
        ("2026-03-08T08:00", "38.0"),
    )

    episodes = statistics.year_report(mia, 2026).episodes

    assert [(e.start.day, e.end.day, len(e.sick_days), str(e.high)) for e in episodes] == [
        (1, 4, 2, "39.1"),
        (8, 8, 1, "38.0"),
    ]


def test_an_episode_over_new_year_counts_in_both_years(mia, fever):
    fever(("2025-12-31T23:30", "38.0"), ("2026-01-01T08:00", "38.0"))

    for year in (2025, 2026):
        report = statistics.year_report(mia, year)
        assert (len(report.sick_days), len(report.episodes)) == (1, 1)
    assert list(statistics.years(mia)) == [2025, 2026, 2027]


def test_sick_days_per_month(mia, fever):
    fever(
        ("2026-03-01T08:00", "38.0"),
        ("2026-03-02T08:00", "37.5"),
        ("2026-12-31T08:00", "38.0"),
    )

    report = statistics.year_report(mia, 2026)

    counts = {m.first.month: (m.febrile, m.subfebrile) for m in report.months if m.total}
    assert counts == {3: (1, 1), 12: (1, 0)}
    assert (report.febrile, report.subfebrile, report.most_sick_days) == (2, 1, 2)


def test_medicine_use(mia, give, nurofen, cream):
    # Days 1, 1, 4 and 11 of July: gaps of 3 and 7 days.
    give(cream, "2026-07-01T08:00", "2026-07-01T20:00", "2026-07-04T08:00", "2026-07-11T08:00")
    give(cream, "2025-07-01T08:00")
    give(nurofen, "2026-08-01T08:00")

    first, second = statistics.year_report(mia, 2026).medicines

    assert (first.medicine, first.doses, first.days, first.gap) == (cream, 4, 3, Decimal("5.0"))
    assert [count for _, count in first.months] == [0] * 6 + [4] + [0] * 5
    assert (second.medicine, second.doses, second.gap) == (nurofen, 1, None)


def test_curve_places_readings_and_doses(mia, fever, give, nurofen, cream):
    fever(("2026-03-01T00:00", "36.0"), ("2026-03-01T12:00", "40.0"), ("2026-03-03T00:00", "38.0"))
    give(nurofen, "2026-03-02T00:00")
    give(cream, "2026-03-02T00:00")

    c = curve.curve(mia, dt.date(2026, 3, 1), dt.date(2026, 3, 4))

    assert [(p.x, p.y, p.level) for p in c.points] == [
        (30, 194, "normal"),
        (70, 14, "febrile"),
        (190, 104, "febrile"),
    ]
    # The third reading came 36 hours later: no line leads there.
    assert c.lines == ["30.0,194.0 70.0,14.0"]
    assert [(lane.name, lane.doses[0][0]) for lane in c.lanes] == [
        ("Ibuprofen", 110),
        ("Rash cream", 110),
    ]
    assert [(d.day.day, d.high, d.readings, d.doses) for d in c.days] == [
        (3, Decimal("38.0"), 1, 0),
        (2, None, 0, 2),
        (1, Decimal("40.0"), 2, 0),
    ]


def test_extreme_temperatures_stay_inside_the_curve(mia, fever):
    fever(("2026-03-01T08:00", "34.2"), ("2026-03-01T12:00", "41.8"))

    c = curve.curve(mia, dt.date(2026, 3, 1), dt.date(2026, 3, 1))

    assert all(c.top <= point.y <= c.bottom for point in c.points)


@pytest.mark.parametrize("day", ["2026-03-29", "2026-10-25"])
def test_curve_on_the_days_the_clock_changes(alex, mia, fever, day):
    fever((f"{day}T01:30", "38.0"), (f"{day}T12:00", "38.5"))

    response = alex.get(f"/persons/{mia.pk}/curve/?from={day}&to={day}")

    assert len(response.context["curve"].points) == 2


@pytest.mark.parametrize(
    ("query", "first", "last"),
    [
        ("", "2027-01-09", "2027-01-15"),
        ("?from=2026-03-01&to=2026-03-04", "2026-03-01", "2026-03-04"),
        ("?to=2999-01-01", "2027-01-09", "2027-01-15"),
        ("?from=2000-01-01&to=2026-12-31", "2026-10-01", "2026-12-31"),
        ("?from=2026-05-01&to=2026-03-04", "2026-03-04", "2026-03-04"),
        ("?from=2026-02-30&to=nonsense", "2027-01-09", "2027-01-15"),
        ("?to=0001-01-01", "2027-01-09", "2027-01-15"),
    ],
)
def test_curve_period(alex, mia, query, first, last):
    context = alex.get(f"/persons/{mia.pk}/curve/{query}").context

    assert (str(context["first"]), str(context["last"])) == (first, last)


@pytest.mark.parametrize("year", ["2026", "", "1800", "abc", "²"])
def test_pages_render_for_any_year(alex, mia, fever, give, nurofen, year):
    fever(("2026-03-01T08:00", "38.0"))
    give(nurofen, "2026-03-01T08:00")
    expected = "2026" if year == "2026" else "2027"

    for url in (f"/persons/{mia.pk}/statistics/", "/statistics/"):
        response = alex.get(url, {"year": year})
        assert response.context["year"] == int(expected)
        assert "Mia" in response.content.decode()


def test_hidden_persons_stay_in_years_with_entries(alex, fever, mia):
    Person.objects.filter(pk=mia.pk).update(hidden=True)
    fever(("2026-03-01T08:00", "38.0"))

    assert "Mia" in alex.get("/statistics/?year=2026").content.decode()
    assert "Mia" not in alex.get("/statistics/?year=2027").content.decode()
