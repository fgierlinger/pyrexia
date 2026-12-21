from django.contrib import messages
from django.contrib.auth.decorators import login_not_required
from django.db import connection
from django.http import JsonResponse
from django.shortcuts import redirect, render

from pyrexia.core.forms import HouseholdSettingsForm
from pyrexia.core.models import HouseholdSettings


def home(request):
    return render(request, "pyrexia/home.html")


def household_settings(request):
    form = HouseholdSettingsForm(request.POST or None, instance=HouseholdSettings.load())
    if request.method == "POST" and form.is_valid():
        form.save()
        messages.success(request, "Settings saved.")
        return redirect("settings")
    return render(request, "pyrexia/settings.html", {"form": form})


@login_not_required
def healthz(request):
    """For the container healthcheck: answers only if the database does."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT 1")
    return JsonResponse({"status": "ok"})
