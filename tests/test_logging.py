import datetime as dt
from decimal import Decimal

import pytest
from django.utils import timezone

from pyrexia.core.models import Diagnosis, Dose, HouseholdSettings, Medicine, Note, Person, Reading

pytestmark = pytest.mark.django_db


def text(response):
    return response.content.decode()


def test_log_a_reading_that_starts_with_the_local_time(alex, mia, now):
    url = f"/persons/{mia.pk}/reading/new/"

    page = alex.get(url)
    started = timezone.localtime(page.context["form"].instance.at)
    assert f'value="{started:%Y-%m-%dT%H:%M}"' in text(page)
    response = alex.post(url, {"celsius": "38.5", "at": "2027-01-15T02:45"}, follow=True)

    reading = Reading.objects.get()
    assert (reading.person, reading.celsius) == (mia, Decimal("38.5"))
    assert reading.at == dt.datetime(2027, 1, 15, 1, 45, tzinfo=dt.UTC)
    assert "Saved for Mia: 38.5 °C" in text(response)


@pytest.mark.parametrize("separator", [",", "."])
def test_decimals_with_comma_or_point(alex, user, mia, nurofen, separator):
    at = {"at": "2026-01-15T02:00"}
    dose = {"medicine": nurofen.pk, "amount": f"2{separator}5", "given_by": user.pk}

    alex.post(f"/persons/{mia.pk}/reading/new/", {"celsius": f"38{separator}5"} | at)
    alex.post(f"/persons/{mia.pk}/dose/new/", dose | at)
    alex.post(
        "/settings/",
        {"subfebrile_from": f"37{separator}3", "febrile_from": f"38{separator}2"},
    )

    assert Reading.objects.get().celsius == Decimal("38.5")
    assert Dose.objects.get().amount == Decimal("2.5")
    assert HouseholdSettings.load().febrile_from == Decimal("38.2")


def test_decimals_use_a_text_input_with_the_number_keypad(alex, mia):
    """A number input refuses the comma on iPhones."""
    for url in [f"/persons/{mia.pk}/reading/new/", f"/persons/{mia.pk}/dose/new/", "/settings/"]:
        page = text(alex.get(url))
        assert 'type="number"' not in page
        assert 'inputmode="decimal"' in page


@pytest.mark.parametrize("celsius", ["385", "3.85", "", "abc", "38.55", "3,8,5"])
def test_impossible_temperatures_are_refused(alex, mia, now, celsius):
    response = alex.post(
        f"/persons/{mia.pk}/reading/new/", {"celsius": celsius, "at": "2027-01-15T02:45"}
    )

    assert 'class="error"' in text(response)
    assert not Reading.objects.exists()


def test_the_future_is_refused_but_a_fast_phone_clock_is_not(alex, mia, now):
    url = f"/persons/{mia.pk}/note/new/"

    late = alex.post(url, {"text": "x", "at": "2027-01-15T03:30"})
    alex.post(url, {"text": "vomited twice", "at": "2027-01-15T03:02"})

    assert "This time is in the future." in text(late)
    assert Note.objects.get().text == "vomited twice"


def test_the_hour_repeated_when_summer_time_ends(alex, mia, settings, monkeypatch):
    settings.TIME_ZONE = "Europe/Vienna"
    url = f"/persons/{mia.pk}/note/new/"
    # 02:30 happens at 00:30 and again at 01:30 UTC on 25 October 2026.
    for utc in [
        dt.datetime(2026, 10, 25, 0, 30, tzinfo=dt.UTC),
        dt.datetime(2026, 10, 25, 1, 30, tzinfo=dt.UTC),
    ]:
        monkeypatch.setattr("django.utils.timezone.now", lambda utc=utc: utc)
        alex.post(url, {"text": "awake", "at": "2026-10-25T02:30"})
        assert Note.objects.first().at == utc


def test_log_a_dose_given_by_someone_else(alex, mia, nurofen, django_user_model):
    sam = django_user_model.objects.create_user("sam", password="pw")
    data = {"medicine": nurofen.pk, "amount": "2.5", "at": "2026-01-15T02:00", "given_by": sam.pk}

    alex.post(f"/persons/{mia.pk}/dose/new/", data | {"comment": "spat out half"})

    dose = Dose.objects.get()
    assert (dose.given_by, dose.comment, str(dose)) == (
        sam,
        "spat out half",
        "Nurofen syrup 2.5 ml",
    )


def test_a_dose_needs_no_amount(alex, user, mia, cream):
    data = {"medicine": cream.pk, "amount": "", "at": "2026-01-15T02:00", "given_by": user.pk}

    alex.post(f"/persons/{mia.pk}/dose/new/", data)

    assert str(Dose.objects.get()) == "Rash cream"


def test_a_new_dose_starts_with_the_last_one(alex, user, mia, nurofen, cream, now):
    ben = Person.objects.create(name="Ben")
    hour = dt.timedelta(hours=1)
    for person, medicine, amount, at in [
        (mia, nurofen, 4, now - 9 * hour),
        (mia, nurofen, 5, now - 5 * hour),
        (mia, cream, None, now - 6 * hour),
        (ben, nurofen, 10, now - hour),
    ]:
        Dose.objects.create(person=person, medicine=medicine, amount=amount, at=at, given_by=user)

    form = alex.get(f"/persons/{mia.pk}/dose/new/").context["form"]

    assert form["medicine"].value() == nurofen.pk
    assert form["amount"].value() == "5"
    assert form["given_by"].value() == user.pk
    assert form.last_amounts == {nurofen.pk: "5", cream.pk: ""}


def test_a_missing_medicine_can_be_added_while_logging(alex, mia):
    url = f"/persons/{mia.pk}/dose/new/"

    response = alex.post(f"/settings/medicine/new/?next={url}", {"name": "Mexalen"}, follow=True)

    assert response.request["PATH_INFO"] == url
    assert response.context["form"]["medicine"].value() == Medicine.objects.get().pk


def test_adding_never_redirects_to_another_site(alex):
    response = alex.post("/settings/person/new/?next=https://evil.example/", {"name": "Mia"})

    assert response.url == "/settings/"


def test_log_a_diagnosis(alex, mia, now):
    url = f"/persons/{mia.pk}/diagnosis/new/"

    future = alex.post(url, {"name": "Ear infection", "on": "2027-01-16"})
    alex.post(url, {"name": "Ear infection", "on": "2027-01-14"})

    assert "This date is in the future." in text(future)
    assert Diagnosis.objects.get().on == dt.date(2027, 1, 14)


def test_correct_an_entry_logged_for_the_wrong_person(alex, mia):
    ben = Person.objects.create(name="Ben")
    reading = Reading.objects.create(person=mia, celsius="38.5")
    url = f"/entries/reading/{reading.pk}/"

    assert text(alex.get(url)).count("<option") == 3
    alex.post(url, {"person": ben.pk, "celsius": "37.9", "at": "2026-01-15T02:00"})

    reading.refresh_from_db()
    assert (reading.person, reading.celsius) == (ben, Decimal("37.9"))


def test_deleting_asks_first(alex, mia):
    note = Note.objects.create(person=mia, text="vomited")
    url = f"/entries/note/{note.pk}/delete/"

    assert "This cannot be undone." in text(alex.get(url))
    assert Note.objects.exists()
    response = alex.post(url, follow=True)

    assert not Note.objects.exists()
    assert "Deleted for Mia: vomited" in text(response)


@pytest.mark.parametrize("url", ["/persons/{}/fever/new/", "/entries/person/{}/", "/persons/99/"])
def test_unknown_addresses(alex, mia, url):
    assert alex.get(url.format(mia.pk)).status_code == 404


def test_medicines_are_offered_with_their_active_ingredient(alex, mia, nurofen, cream):
    Medicine.objects.create(name="Paracetamol", active_ingredient="paracetamol")

    form = alex.get(f"/persons/{mia.pk}/dose/new/").context["form"]

    labels = [label for value, label in form.fields["medicine"].choices if value]
    assert labels == ["Nurofen syrup (Ibuprofen)", "Paracetamol", "Rash cream"]
