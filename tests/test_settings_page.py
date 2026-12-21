from decimal import Decimal

import pytest

from pyrexia.core.models import HouseholdSettings

pytestmark = pytest.mark.django_db


def limits():
    household = HouseholdSettings.load()
    return household.subfebrile_from, household.febrile_from


def test_default_limits(alex):
    page = alex.get("/settings/").content.decode()

    assert limits() == (Decimal("37.5"), Decimal("38.0"))
    assert 'value="37.5"' in page
    assert 'value="38.0"' in page


def test_limits_can_be_changed_repeatedly(alex):
    alex.post("/settings/", {"subfebrile_from": "37.3", "febrile_from": "38.2"})
    response = alex.post(
        "/settings/", {"subfebrile_from": "37.4", "febrile_from": "38.5"}, follow=True
    )

    assert limits() == (Decimal("37.4"), Decimal("38.5"))
    assert HouseholdSettings.objects.count() == 1
    assert "Settings saved." in response.content.decode()


@pytest.mark.parametrize(
    ("subfebrile", "febrile"),
    [("38.0", "38.0"), ("38.5", "38.0"), ("3.75", "38.0"), ("37.5", "100"), ("", "38.0")],
)
def test_implausible_limits_are_refused(alex, subfebrile, febrile):
    response = alex.post("/settings/", {"subfebrile_from": subfebrile, "febrile_from": febrile})

    assert 'class="error"' in response.content.decode()
    assert limits() == (Decimal("37.5"), Decimal("38.0"))
