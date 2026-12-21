import pytest


@pytest.fixture
def user(django_user_model):
    return django_user_model.objects.create_user("alex", password="pw")


@pytest.fixture
def alex(client, user):
    """A client logged in as alex."""
    client.force_login(user)
    return client
