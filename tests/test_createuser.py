import pytest
from django.core.management import CommandError, call_command

pytestmark = pytest.mark.django_db


def test_creates_a_user_who_can_log_in(client, monkeypatch):
    monkeypatch.setenv("PYREXIA_PASSWORD", "a long password")

    call_command("createuser", "sam")

    assert client.login(username="sam", password="a long password")


def test_refuses_an_existing_name(user):
    with pytest.raises(CommandError, match="alex already exists"):
        call_command("createuser", "alex")


def test_refuses_passwords_that_differ(monkeypatch, django_user_model):
    monkeypatch.delenv("PYREXIA_PASSWORD", raising=False)
    answers = iter(["one", "two"])
    monkeypatch.setattr(
        "pyrexia.core.management.commands.createuser.getpass", lambda prompt: next(answers)
    )

    with pytest.raises(CommandError, match="do not match"):
        call_command("createuser", "sam")

    assert not django_user_model.objects.exists()
