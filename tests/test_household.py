import pytest

from pyrexia.core.models import Dose, Medicine, Person

pytestmark = pytest.mark.django_db


def test_add_and_rename_a_person(alex):
    alex.post("/settings/person/new/", {"name": "Mia"})
    mia = Person.objects.get()
    alex.post(f"/settings/person/{mia.pk}/", {"name": "Mia Sofie"})

    assert "Mia Sofie" in alex.get("/settings/").content.decode()


def test_names_are_unique_whatever_their_case(alex, mia):
    response = alex.post("/settings/person/new/", {"name": "mia"})

    assert "There is already a person with this name." in response.content.decode()
    assert Person.objects.count() == 1


def test_hidden_ones_are_not_offered_but_stay_on_their_entries(alex, user, mia, nurofen, cream):
    dose = Dose.objects.create(person=mia, medicine=nurofen, given_by=user)
    alex.post(f"/settings/medicine/{nurofen.pk}/", {"name": nurofen.name, "hidden": "on"})

    new = alex.get(f"/persons/{mia.pk}/dose/new/").context["form"]
    edit = alex.get(f"/entries/dose/{dose.pk}/").context["form"]

    assert list(new.fields["medicine"].queryset) == [cream]
    assert list(edit.fields["medicine"].queryset) == [nurofen, cream]


def test_only_unused_ones_can_be_deleted(alex, user, mia, nurofen, cream):
    Dose.objects.create(person=mia, medicine=nurofen, given_by=user)

    refused = alex.post(f"/settings/medicine/{nurofen.pk}/delete/", follow=True)
    alex.post(f"/settings/medicine/{cream.pk}/delete/")
    alex.post(f"/settings/person/{mia.pk}/delete/")

    assert "Hide it instead." in refused.content.decode()
    assert list(Medicine.objects.all()) == [nurofen]
    assert Person.objects.exists()


def test_an_active_ingredient_keeps_one_spelling(alex, nurofen):
    alex.post("/settings/medicine/new/", {"name": "Tablet", "active_ingredient": "ibuprofen"})
    assert Medicine.objects.get(name="Tablet").active_ingredient == "Ibuprofen"

    alex.post(
        f"/settings/medicine/{nurofen.pk}/",
        {"name": nurofen.name, "active_ingredient": "IBUPROFEN"},
    )
    nurofen.refresh_from_db()
    assert nurofen.active_ingredient == "IBUPROFEN"
