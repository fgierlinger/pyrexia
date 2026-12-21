import datetime as dt

import pytest

from pyrexia.core import overview
from pyrexia.core.models import Dose, Medicine, Note, Person, Reading
from pyrexia.core.templatetags.pyrexia import ago

pytestmark = pytest.mark.django_db

HOUR = dt.timedelta(hours=1)


@pytest.mark.parametrize(
    ("minutes", "expected"),
    [
        (-3, "just now"),
        (0.5, "just now"),
        (59, "59 min ago"),
        (60, "1 h ago"),
        (250, "4 h 10 min ago"),
        (47 * 60 + 59, "47 h 59 min ago"),
        (48 * 60, "2 days ago"),
    ],
)
def test_time_since(now, minutes, expected):
    assert ago(now - dt.timedelta(minutes=minutes)) == expected


@pytest.mark.parametrize(
    ("celsius", "level"),
    [("37.4", "normal"), ("37.5", "subfebrile"), ("37.9", "subfebrile"), ("38.0", "febrile")],
)
def test_the_latest_reading_sets_the_level(mia, now, celsius, level):
    Reading.objects.create(person=mia, celsius="39.5", at=now - 5 * HOUR)
    Reading.objects.create(person=mia, celsius=celsius, at=now - HOUR)

    (card,) = overview.cards(now)

    assert (str(card.reading), card.level) == (f"{celsius} °C", level)


def test_an_old_fever_is_shown_without_a_level(mia, now):
    Reading.objects.create(person=mia, celsius="39.5", at=now - 25 * HOUR)

    (card,) = overview.cards(now)

    assert (str(card.reading), card.level) == ("39.5 °C", "")


def test_last_dose_per_active_ingredient_in_24_hours(mia, user, nurofen, cream, now):
    tablet = Medicine.objects.create(name="Ibuprofen 400", active_ingredient="ibuprofen")
    mexalen = Medicine.objects.create(name="Mexalen", active_ingredient="Paracetamol")
    for medicine, hours in [(nurofen, 9), (tablet, 4), (cream, 2), (mexalen, 25)]:
        Dose.objects.create(person=mia, medicine=medicine, at=now - hours * HOUR, given_by=user)

    (card,) = overview.cards(now)

    assert [dose.medicine for dose in card.doses] == [cream, tablet]


def test_first_screen(alex, user, mia, nurofen, now):
    Person.objects.create(name="Grandpa", hidden=True)
    Reading.objects.create(person=mia, celsius="38.5", at=now - HOUR)
    Dose.objects.create(person=mia, medicine=nurofen, amount=5, at=now - 4 * HOUR, given_by=user)

    page = alex.get("/").content.decode()

    for part in ["Mia", "38.5 °C", "febrile", "1 h ago", "Ibuprofen", "4 h ago", "5 ml", "alex"]:
        assert part in page
    assert "Grandpa" not in page


def test_first_screen_without_persons(alex):
    assert "Add a person" in alex.get("/").content.decode()


def test_history_groups_all_kinds_by_local_day(alex, user, mia, nurofen, now):
    # 23:30 UTC on the 13th is already the 14th in Vienna.
    Reading.objects.create(
        person=mia, celsius="38.5", at=dt.datetime(2027, 1, 13, 23, 30, tzinfo=dt.UTC)
    )
    Dose.objects.create(person=mia, medicine=nurofen, at=now - 20 * HOUR, given_by=user)
    mia.diagnoses.create(name="Flu", on=dt.date(2027, 1, 14))
    Note.objects.create(person=mia, text="<b>tired</b>", at=now)

    response = alex.get(f"/persons/{mia.pk}/")

    assert [(day.day, [e.kind for e in entries]) for day, entries in response.context["days"]] == [
        (15, ["note"]),
        (14, ["diagnosis", "dose", "reading"]),
    ]
    assert "&lt;b&gt;tired&lt;/b&gt;" in response.content.decode()


def test_history_pages_show_every_entry_once(alex, mia, now):
    for number in range(70):
        Note.objects.create(person=mia, text=f"note {number}", at=now - number * HOUR)
        Reading.objects.create(person=mia, celsius="37.0", at=now - number * HOUR)
    seen = []

    for page in (1, 2, 3):
        response = alex.get(f"/persons/{mia.pk}/?page={page}")
        assert response.context["older"] == (page < 3)
        seen += [(e.kind, e.record.pk) for _, day in response.context["days"] for e in day]

    assert len(seen) == len(set(seen)) == 140
