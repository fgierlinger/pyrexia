"""The API for shortcuts and home automation: read everything, log new entries.

It uses the forms of the web pages, so the same rules apply to both. Changing and
deleting entries, and managing users, is left to the web pages.
"""

import datetime as dt
from typing import Annotated, Any

from django.db.models import QuerySet
from django.http import Http404
from django.utils import timezone
from ninja import Field, NinjaAPI, Query, Schema, Status
from ninja.errors import HttpError, ValidationError
from ninja.security import HttpBearer

from pyrexia.core import forms, overview, statistics
from pyrexia.core.models import (
    ApiToken,
    Diagnosis,
    Dose,
    HouseholdSettings,
    Medicine,
    Note,
    Person,
    Reading,
    User,
)


class TokenAuth(HttpBearer):
    def authenticate(self, request, token):
        found = (
            ApiToken.objects.filter(token_hash=ApiToken.hash(token), user__is_active=True)
            .select_related("user")
            .first()
        )
        if found and request.method not in ("GET", "HEAD") and not found.can_write:
            raise HttpError(403, "This token can only read.")
        return found


api = NinjaAPI(
    title="PyRexia",
    version="1.0.0",
    description="Log and read the health of your household. "
    "Create a token under Settings and send it as `Authorization: Bearer <token>`.",
    auth=TokenAuth(),
)


def api_urls():
    """The operations check tokens themselves; the documentation needs a login."""
    urls = api.urls
    for pattern in urls[0]:
        if not pattern.name.startswith("openapi"):
            pattern.callback.login_required = False
    return urls


# What the API returns


class LocalTimes(Schema):
    """Times are in the household's time zone."""

    at: dt.datetime

    @staticmethod
    def resolve_at(entry):
        return timezone.localtime(entry.at)


class PersonOut(Schema):
    id: int
    name: str


class MedicineOut(Schema):
    id: int
    name: str
    unit: str
    active_ingredient: str


class ReadingOut(LocalTimes):
    id: int
    celsius: float
    level: str = Field(description="normal, subfebrile or febrile")

    @staticmethod
    def resolve_level(reading, context):
        return _limits(context["request"]).level(reading.celsius)


class DoseOut(LocalTimes):
    id: int
    medicine: MedicineOut
    amount: float | None
    given_by: str
    comment: str

    @staticmethod
    def resolve_given_by(dose):
        return dose.given_by.get_username()


class NoteOut(LocalTimes):
    id: int
    text: str


class DiagnosisOut(Schema):
    id: int
    name: str
    on: dt.date


class OverviewOut(Schema):
    person: PersonOut
    reading: ReadingOut | None = Field(description="The latest one, however old")
    doses: list[DoseOut] = Field(
        description="The last one per active ingredient in the past 24 hours, newest first"
    )


class EpisodeOut(Schema):
    start: dt.date
    end: dt.date
    sick_days: int
    high: float

    @staticmethod
    def resolve_sick_days(episode):
        return len(episode.sick_days)


class MedicineUseOut(Schema):
    medicine: MedicineOut
    doses: int
    days: int
    gap: float | None = Field(description="Average days from one day with a dose to the next")


class StatisticsOut(Schema):
    year: int
    sick_days: int
    febrile: int
    subfebrile: int
    high: float | None
    episodes: list[EpisodeOut]
    medicines: list[MedicineUseOut]


def _limits(request) -> HouseholdSettings:
    if not hasattr(request, "temperature_limits"):
        request.temperature_limits = HouseholdSettings.load()
    return request.temperature_limits


# What it accepts

NameOrId = Annotated[int | str, Field(description="Name or id")]
# Text as well, because a phone set to German may send "38,5".
Number = Annotated[float | str, Field(description="A number, or text such as 38,5")]
At = Annotated[
    dt.datetime | None,
    Field(description="Now if left out. In the household's time zone unless it has an offset."),
]


class ReadingIn(Schema):
    person: NameOrId
    celsius: Number
    at: At = None


class DoseIn(Schema):
    person: NameOrId
    medicine: NameOrId
    amount: Number | None = None
    at: At = None
    given_by: str | None = Field(None, description="Username; the token's user if left out")
    comment: str = ""


class NoteIn(Schema):
    person: NameOrId
    text: str
    at: At = None


class DiagnosisIn(Schema):
    person: NameOrId
    name: str
    on: dt.date | None = Field(None, description="Today if left out")


class Period(Schema):
    first: dt.date | None = Field(None, alias="from", description="First day")
    last: dt.date | None = Field(None, alias="to", description="Last day")
    limit: int = Field(100, ge=1, le=1000)

    def of(self, entries: QuerySet, field: str = "at__date") -> QuerySet:
        if self.first:
            entries = entries.filter(**{f"{field}__gte": self.first})
        if self.last:
            entries = entries.filter(**{f"{field}__lte": self.last})
        return entries[: self.limit]


# Reading


@api.get("/persons", response=list[PersonOut], summary="All persons who are not hidden")
def persons(request):
    return Person.objects.filter(hidden=False)


@api.get("/medicines", response=list[MedicineOut], summary="All medicines that are not hidden")
def medicines(request):
    return Medicine.objects.filter(hidden=False)


@api.get("/overview", response=list[OverviewOut], summary="The first screen, for everyone")
def everyone(request):
    return overview.cards(timezone.now())


@api.get("/persons/{person}/overview", response=OverviewOut, summary="The first screen")
def one_person(request, person: str):
    return overview.card(_person_or_404(person), timezone.now())


@api.get("/persons/{person}/readings", response=list[ReadingOut], summary="Newest first")
def readings(request, person: str, period: Query[Period]):
    return period.of(_person_or_404(person).readings.all())


@api.get("/persons/{person}/doses", response=list[DoseOut], summary="Newest first")
def doses(request, person: str, period: Query[Period]):
    return period.of(_person_or_404(person).doses.select_related("medicine", "given_by"))


@api.get("/persons/{person}/notes", response=list[NoteOut], summary="Newest first")
def notes(request, person: str, period: Query[Period]):
    return period.of(_person_or_404(person).notes.all())


@api.get("/persons/{person}/diagnoses", response=list[DiagnosisOut], summary="Newest first")
def diagnoses(request, person: str, period: Query[Period]):
    return period.of(_person_or_404(person).diagnoses.all(), "on")


@api.get("/persons/{person}/statistics", response=StatisticsOut, summary="One year")
def year_statistics(
    request, person: str, year: Annotated[int | None, Query(ge=2000, le=2100)] = None
):
    year = year or timezone.localdate().year
    report = statistics.year_report(_person_or_404(person), year)
    return {
        "year": year,
        "sick_days": len(report.sick_days),
        "febrile": report.febrile,
        "subfebrile": report.subfebrile,
        "high": report.high,
        "episodes": report.episodes,
        "medicines": report.medicines,
    }


# Logging


@api.post("/readings", response={201: ReadingOut}, summary="Log a temperature")
def log_reading(request, entry: ReadingIn):
    return _log(request, Reading, forms.ReadingForm, entry)


@api.post("/doses", response={201: DoseOut}, summary="Log a dose of medicine")
def log_dose(request, entry: DoseIn):
    user = request.auth.user
    if entry.given_by is not None:
        user = User.objects.filter(username=entry.given_by).first()
        if user is None:
            raise _invalid({"given_by": ["There is no user with this name."]})
    medicine = _find(Medicine, entry.medicine)
    if medicine is None:
        raise _invalid({"medicine": ["There is no medicine with this name or id."]})
    return _log(request, Dose, forms.DoseForm, entry, medicine=medicine.pk, given_by=user.pk)


@api.post("/notes", response={201: NoteOut}, summary="Log a note")
def log_note(request, entry: NoteIn):
    return _log(request, Note, forms.NoteForm, entry)


@api.post("/diagnoses", response={201: DiagnosisOut}, summary="Log a diagnosis")
def log_diagnosis(request, entry: DiagnosisIn):
    return _log(request, Diagnosis, forms.DiagnosisForm, entry)


def _log(request, model, form_class, entry: Schema, **found: Any):
    person = _find(Person, entry.person)
    if person is None:
        raise _invalid({"person": ["There is no person with this name or id."]})
    data = entry.dict(exclude={"person"}, exclude_none=True) | found
    if "on" in form_class.base_fields:
        data["on"] = str(data.get("on") or timezone.localdate())
    else:
        data["at"] = (data.get("at") or timezone.now()).isoformat()
    form = form_class(data, instance=model(person=person), user=request.auth.user)
    if not form.is_valid():
        raise _invalid(form.errors)
    return Status(201, form.save())


def _invalid(errors: dict[str, list[str]]) -> ValidationError:
    """The same shape as the errors Django Ninja reports itself."""
    return ValidationError(
        [
            {"type": "value_error", "loc": ["body", "entry", name], "msg": str(message)}
            for name, messages in errors.items()
            for message in messages
        ]
    )


def _find(model: type[Person] | type[Medicine], name_or_id: int | str):
    """By id, or by name in any case."""
    text = str(name_or_id).strip()
    if text.isdecimal() and (found := model.objects.filter(pk=int(text)).first()):
        return found
    return model.objects.filter(name__iexact=text).first()


def _person_or_404(name_or_id: str) -> Person:
    person = _find(Person, name_or_id)
    if person is None:
        raise Http404
    return person
