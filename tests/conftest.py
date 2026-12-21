import datetime as dt

import pytest

from pyrexia.core.models import Medicine, Person


@pytest.fixture(autouse=True)
def data_dir(settings, tmp_path):
    """Snapshots go to a fresh directory per test."""
    settings.DATA_DIR = tmp_path
    return tmp_path


@pytest.fixture
def user(django_user_model):
    return django_user_model.objects.create_user("alex", password="pw")


@pytest.fixture
def alex(client, user):
    """A client logged in as alex."""
    client.force_login(user)
    return client


@pytest.fixture
def mia(db):
    return Person.objects.create(name="Mia")


@pytest.fixture
def nurofen(db):
    return Medicine.objects.create(name="Nurofen syrup", unit="ml", active_ingredient="Ibuprofen")


@pytest.fixture
def cream(db):
    return Medicine.objects.create(name="Rash cream")


@pytest.fixture
def now(monkeypatch, settings):
    """It is 03:00 in Vienna on 15 January 2027."""
    settings.TIME_ZONE = "Europe/Vienna"
    moment = dt.datetime(2027, 1, 15, 2, 0, tzinfo=dt.UTC)
    monkeypatch.setattr("django.utils.timezone.now", lambda: moment)
    return moment
