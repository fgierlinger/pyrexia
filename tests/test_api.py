import datetime as dt
from decimal import Decimal

import pytest

from pyrexia.core.api import api
from pyrexia.core.models import ApiToken, Dose, Note, Reading

pytestmark = pytest.mark.django_db

HOUR = dt.timedelta(hours=1)


@pytest.fixture
def bearer(client, user):
    """Calls the API with a token of alex: bearer("get", "/persons")."""

    def call(method, path, data=None, can_write=True, token=None):
        token = token or ApiToken(user=user, name="test", can_write=can_write).issue()
        return getattr(client, method)(
            f"/api{path}",
            data,
            content_type="application/json",
            headers={"Authorization": f"Bearer {token}"},
        )

    return call


def errors(response):
    assert response.status_code == 422, response.content
    return {error["loc"][-1]: error["msg"] for error in response.json()["detail"]}


def operations():
    return [
        (method, path.replace("{person}", "1"))
        for path, methods in api.get_openapi_schema()["paths"].items()
        for method in methods
    ]


@pytest.mark.parametrize(("method", "path"), operations())
def test_every_operation_needs_a_token(client, alex, mia, method, path):
    """A login in the browser is not enough, so other sites cannot misuse it."""
    for headers in ({}, {"Authorization": "Bearer wrong"}):
        response = getattr(alex, method)(path, content_type="application/json", headers=headers)
        assert response.status_code == 401


@pytest.mark.parametrize("path", [path for method, path in operations() if method == "post"])
def test_a_read_only_token_cannot_log(bearer, mia, path):
    assert bearer("post", path.removeprefix("/api"), {}, can_write=False).status_code == 403


def test_tokens_of_disabled_users_stop_working(bearer, user):
    user.is_active = False
    user.save()

    assert bearer("get", "/persons").status_code == 401


def test_the_documentation_needs_a_login_and_loads_nothing_from_elsewhere(client, user):
    assert client.get("/api/docs").status_code == 302
    client.force_login(user)

    page = client.get("/api/docs").content.decode()

    assert "/static/ninja/" in page
    assert "https://" not in page
    assert client.get("/api/openapi.json").status_code == 200


def test_log_a_reading_now(bearer, mia, now):
    response = bearer("post", "/readings", {"person": "mia", "celsius": 38.5})

    assert response.status_code == 201
    assert response.json() | {"id": 0} == {
        "id": 0,
        "at": "2027-01-15T03:00:00+01:00",
        "celsius": 38.5,
        "level": "febrile",
    }
    assert Reading.objects.get().person == mia


@pytest.mark.parametrize(
    ("at", "utc"),
    [
        ("2027-01-15T01:30:00", "2027-01-15T00:30"),
        ("2027-01-15T01:30:00+01:00", "2027-01-15T00:30"),
        ("2027-01-15T01:30:00Z", "2027-01-15T01:30"),
    ],
)
def test_times_with_and_without_offset(bearer, mia, now, at, utc):
    data = {"person": mia.pk, "celsius": "38,5", "at": at}

    assert bearer("post", "/readings", data).status_code == 201

    reading = Reading.objects.get()
    assert (reading.celsius, f"{reading.at:%Y-%m-%dT%H:%M}") == (Decimal("38.5"), utc)


def test_the_rules_of_the_web_forms_apply(bearer, mia, now):
    data = {"person": "Nobody", "celsius": 38.5}
    assert errors(bearer("post", "/readings", data)) == {
        "person": "There is no person with this name or id."
    }

    data = {"person": "Mia", "celsius": 385, "at": "2027-01-15T12:00:00"}
    assert errors(bearer("post", "/readings", data)).keys() == {"celsius", "at"}
    assert errors(bearer("post", "/readings", {"person": "Mia"})).keys() == {"celsius"}
    assert not Reading.objects.exists()


def test_log_a_dose(bearer, user, mia, nurofen, now):
    response = bearer("post", "/doses", {"person": "Mia", "medicine": "nurofen syrup", "amount": 5})

    body = response.json()
    assert (body["medicine"]["active_ingredient"], body["amount"], body["given_by"]) == (
        "Ibuprofen",
        5,
        "alex",
    )
    assert Dose.objects.get().given_by == user


def test_a_dose_given_by_someone_else(bearer, mia, cream, django_user_model):
    sam = django_user_model.objects.create_user("sam")
    data = {"person": "Mia", "medicine": cream.pk}

    assert bearer("post", "/doses", data | {"given_by": "sam"}).json()["amount"] is None
    assert Dose.objects.get().given_by == sam
    assert errors(bearer("post", "/doses", data | {"given_by": "x"})).keys() == {"given_by"}
    assert errors(bearer("post", "/doses", data | {"medicine": "x"})).keys() == {"medicine"}


def test_log_a_note_and_a_diagnosis(bearer, mia, now):
    bearer("post", "/notes", {"person": "Mia", "text": "vomited"})
    bearer("post", "/diagnoses", {"person": "Mia", "name": "Flu"})

    assert bearer("get", "/persons/Mia/notes").json()[0]["text"] == "vomited"
    assert bearer("get", "/persons/Mia/diagnoses").json()[0]["on"] == "2027-01-15"
    assert Note.objects.get().at == now


def test_overview(bearer, user, mia, nurofen, now):
    assert bearer("get", "/persons/mia/overview").json() == {
        "person": {"id": mia.pk, "name": "Mia"},
        "reading": None,
        "doses": [],
    }
    Reading.objects.create(person=mia, celsius="37.6", at=now - HOUR)
    Dose.objects.create(person=mia, medicine=nurofen, amount="2.5", at=now, given_by=user)

    (card,) = bearer("get", "/overview").json()

    assert (card["reading"]["celsius"], card["reading"]["level"]) == (37.6, "subfebrile")
    assert card["doses"][0]["amount"] == 2.5
    assert bearer("get", "/persons/nobody/overview").status_code == 404


def test_entries_of_a_period(bearer, mia, now):
    for days in range(5):
        Reading.objects.create(person=mia, celsius=36 + days, at=now - days * 24 * HOUR)

    def celsius(query):
        return [r["celsius"] for r in bearer("get", f"/persons/Mia/readings?{query}").json()]

    assert celsius("") == [36, 37, 38, 39, 40]
    assert celsius("from=2027-01-12&to=2027-01-14") == [37, 38, 39]
    assert celsius("limit=2") == [36, 37]
    assert bearer("get", "/persons/Mia/readings?limit=0").status_code == 422
    assert celsius("from=0001-01-01&limit=1") == [36]


def test_statistics(bearer, user, mia, cream, now):
    Reading.objects.create(person=mia, celsius="38.0", at=now)
    Dose.objects.create(person=mia, medicine=cream, at=now, given_by=user)

    body = bearer("get", "/persons/Mia/statistics").json()

    assert (body["year"], body["sick_days"], body["febrile"], body["high"]) == (2027, 1, 1, 38)
    assert body["episodes"] == [
        {"start": "2027-01-15", "end": "2027-01-15", "sick_days": 1, "high": 38}
    ]
    assert (body["medicines"][0]["doses"], body["medicines"][0]["gap"]) == (1, None)
    assert bearer("get", "/persons/Mia/statistics?year=2026").json()["sick_days"] == 0


def test_create_use_and_delete_a_token(alex, bearer, mia):
    page = alex.post("/settings/tokens/new/", {"name": "Shortcut", "can_write": "on"})
    token = page.context["token"]
    stored = ApiToken.objects.get()

    assert token in page.content.decode()
    assert page["Cache-Control"] == "no-store"
    assert token not in (stored.token_hash, alex.get("/settings/").content.decode())
    assert bearer("get", "/persons", token=token).json() == [{"id": mia.pk, "name": "Mia"}]

    alex.post(f"/settings/tokens/{stored.pk}/delete/")
    assert bearer("get", "/persons", token=token).status_code == 401


def test_users_only_see_their_own_tokens(alex, django_user_model):
    sam = django_user_model.objects.create_user("sam")
    ApiToken(user=sam, name="Sam's shortcut").issue()
    token = ApiToken.objects.get()

    assert "Sam&#x27;s shortcut" not in alex.get("/settings/").content.decode()
    assert alex.post(f"/settings/tokens/{token.pk}/delete/").status_code == 404
    assert ApiToken.objects.exists()
