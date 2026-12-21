import datetime as dt
from dataclasses import dataclass

from django.contrib import messages
from django.contrib.auth.decorators import login_not_required
from django.db import connection, models
from django.db.models import ProtectedError
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.dateparse import parse_date
from django.utils.http import url_has_allowed_host_and_scheme

from pyrexia.core import backup, curve, forms, history, overview, statistics
from pyrexia.core.models import (
    ApiToken,
    Diagnosis,
    Dose,
    HouseholdSettings,
    Medicine,
    Note,
    Person,
    Reading,
)


@dataclass(frozen=True)
class Kind:
    label: str
    model: type[models.Model]
    form: type


ENTRIES = {
    "reading": Kind("temperature", Reading, forms.ReadingForm),
    "dose": Kind("medicine", Dose, forms.DoseForm),
    "note": Kind("note", Note, forms.NoteForm),
    "diagnosis": Kind("diagnosis", Diagnosis, forms.DiagnosisForm),
}
ITEMS = {
    "person": Kind("person", Person, forms.PersonForm),
    "medicine": Kind("medicine", Medicine, forms.MedicineForm),
}


def find(kinds: dict[str, Kind], name: str) -> Kind:
    if name not in kinds:
        raise Http404
    return kinds[name]


def home(request):
    context = {"cards": overview.cards(timezone.now()), "backup_late": backup.is_late()}
    return render(request, "pyrexia/home.html", context)


def person(request, pk):
    person = get_object_or_404(Person, pk=pk)
    number = request.GET.get("page", "1")
    # No household fills 1000 pages; larger numbers would only make the queries slow.
    number = int(number) if number.isdecimal() and 1 <= int(number) <= 1000 else 1
    days, older = history.page(person, number)
    context = {"person": person, "days": days, "number": number, "older": older}
    return render(request, "pyrexia/person.html", context)


def new_entry(request, person_pk, kind):
    entry = find(ENTRIES, kind)
    person = get_object_or_404(Person, pk=person_pk)
    initial = {}
    if kind == "dose" and request.GET.get("medicine", "").isdecimal():
        initial["medicine"] = int(request.GET["medicine"])
    form = entry.form(
        request.POST or None,
        instance=entry.model(person=person),
        initial=initial,
        user=request.user,
    )
    if request.method == "POST" and form.is_valid():
        messages.success(request, f"Saved for {person}: {form.save()}")
        return redirect("home")
    context = {"form": form, "kind": kind, "label": entry.label, "person": person}
    return render(request, "pyrexia/entry_form.html", context)


def edit_entry(request, kind, pk):
    entry = find(ENTRIES, kind)
    record = get_object_or_404(entry.model, pk=pk)
    person = record.person
    form = entry.form(request.POST or None, instance=record, user=request.user)
    if request.method == "POST" and form.is_valid():
        record = form.save()
        messages.success(request, f"Saved for {record.person}: {record}")
        return redirect("person", record.person_id)
    context = {"form": form, "kind": kind, "label": entry.label, "person": person, "entry": record}
    return render(request, "pyrexia/entry_form.html", context)


def delete_entry(request, kind, pk):
    record = get_object_or_404(find(ENTRIES, kind).model, pk=pk)
    if request.method == "POST":
        text = str(record)
        record.delete()
        messages.success(request, f"Deleted for {record.person}: {text}")
        return redirect("person", record.person_id)
    context = {
        "record": record,
        "person": record.person,
        "back": reverse("edit_entry", args=[kind, pk]),
    }
    return render(request, "pyrexia/delete.html", context)


def household_statistics(request):
    years = statistics.years()
    year = chosen_year(request, years)
    rows = [(person, statistics.year_report(person, year)) for person in Person.objects.all()]
    # Hidden persons only appear in the years they have something to show for.
    rows = [(p, report) for p, report in rows if not p.hidden or report.sick_days or report.doses]
    context = {"rows": rows, "year": year, "years": years}
    return render(request, "pyrexia/household_statistics.html", context)


def person_statistics(request, pk):
    person = get_object_or_404(Person, pk=pk)
    years = statistics.years(person)
    year = chosen_year(request, years)
    context = {
        "person": person,
        "report": statistics.year_report(person, year),
        "year": year,
        "years": years,
    }
    return render(request, "pyrexia/person_statistics.html", context)


def chosen_year(request, years: range) -> int:
    year = request.GET.get("year", "")
    return int(year) if year in map(str, years) else years[-1]


def fever_curve(request, pk):
    person = get_object_or_404(Person, pk=pk)
    today = timezone.localdate()
    last = min(chosen_date(request, "to") or today, today)
    first = chosen_date(request, "from") or last - dt.timedelta(days=6)
    first = min(max(first, last - dt.timedelta(days=curve.MAX_DAYS - 1)), last)
    length = last - first + dt.timedelta(days=1)
    context = {
        "person": person,
        "curve": curve.curve(person, first, last),
        "first": first,
        "last": last,
        "earlier": (first - length, last - length),
        "later": (first + length, last + length) if last < today else None,
        "presets": [(days, today - dt.timedelta(days=days - 1)) for days in (3, 7, 30)],
        "today": today,
    }
    return render(request, "pyrexia/curve.html", context)


def chosen_date(request, name: str) -> dt.date | None:
    try:
        date = parse_date(request.GET.get(name, ""))
    except ValueError:  # such as 30 February
        return None
    return date if date and date.year >= 2000 else None


def household_settings(request):
    form = forms.HouseholdSettingsForm(request.POST or None, instance=HouseholdSettings.load())
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Settings saved.")
        return redirect("settings")
    context = {
        "form": form,
        "persons": Person.objects.all(),
        "medicines": Medicine.objects.all(),
        "last_snapshot": backup.last_snapshot(),
        "snapshots": len(backup.snapshots()),
        "backup_late": backup.is_late(),
        "tokens": request.user.api_tokens.all(),
    }
    return render(request, "pyrexia/settings.html", context)


def new_token(request):
    form = forms.ApiTokenForm(request.POST or None, instance=ApiToken(user=request.user))
    if request.method == "POST" and form.is_valid():
        token = form.save(commit=False)
        response = render(
            request, "pyrexia/token.html", {"name": token.name, "token": token.issue()}
        )
        response["Cache-Control"] = "no-store"
        return response
    context = {"form": form, "label": "API token", "back": reverse("settings")}
    return render(request, "pyrexia/item_form.html", context)


def delete_token(request, pk):
    token = get_object_or_404(request.user.api_tokens, pk=pk)
    if request.method == "POST":
        token.delete()
        messages.success(request, f"Deleted the API token {token}. It no longer works.")
        return redirect("settings")
    return render(request, "pyrexia/delete.html", {"record": token, "back": reverse("settings")})


def new_item(request, kind):
    item = find(ITEMS, kind)
    form = item.form(request.POST or None)
    # Someone who misses a medicine while logging a dose comes back to that dose.
    back = request.GET.get("next", "")
    if not url_has_allowed_host_and_scheme(back, {request.get_host()}, request.is_secure()):
        back = ""
    if request.method == "POST" and form.is_valid():
        record = form.save()
        messages.success(request, f"Added {record}.")
        return redirect(f"{back}?{kind}={record.pk}" if back else "settings")
    context = {"form": form, "label": item.label, "back": back or reverse("settings")}
    return render(request, "pyrexia/item_form.html", context)


def edit_item(request, kind, pk):
    item = find(ITEMS, kind)
    record = get_object_or_404(item.model, pk=pk)
    form = item.form(request.POST or None, instance=record)
    if request.method == "POST" and form.is_valid():
        messages.success(request, f"Saved {form.save()}.")
        return redirect("settings")
    context = {
        "form": form,
        "label": item.label,
        "back": reverse("settings"),
        "delete": reverse("delete_item", args=[kind, pk]),
    }
    return render(request, "pyrexia/item_form.html", context)


def delete_item(request, kind, pk):
    record = get_object_or_404(find(ITEMS, kind).model, pk=pk)
    if request.method == "POST":
        name = str(record)
        try:
            record.delete()
        except ProtectedError:
            messages.error(request, f"{name} has entries and cannot be deleted. Hide it instead.")
            return redirect("edit_item", kind, pk)
        messages.success(request, f"Deleted {name}.")
        return redirect("settings")
    context = {"record": record, "back": reverse("edit_item", args=[kind, pk])}
    return render(request, "pyrexia/delete.html", context)


@login_not_required
def healthz(request):
    """For the container healthcheck: answers only if the database does."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return JsonResponse({"status": "ok"})
