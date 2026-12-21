import pytest
from django.urls import get_resolver

PUBLIC = {"login", "healthz"}
PAGES = [p.name for p in get_resolver().url_patterns if p.name not in PUBLIC | {"logout"}]


@pytest.mark.django_db
@pytest.mark.parametrize("name", PAGES)
def test_pages_need_a_login(client, name):
    from django.urls import reverse

    response = client.get(reverse(name))

    assert response.status_code == 302
    assert response.url.startswith("/login/")


@pytest.mark.django_db
def test_healthcheck_needs_no_login(client):
    assert client.get("/healthz").json() == {"status": "ok"}


@pytest.mark.django_db
def test_login_leads_to_the_requested_page_and_lasts(client, user):
    response = client.post("/login/", {"username": "alex", "password": "pw", "next": "/settings/"})

    assert response.url == "/settings/"
    assert client.cookies["sessionid"]["max-age"] == 180 * 24 * 60 * 60


@pytest.mark.django_db
def test_wrong_password_is_refused(client, user):
    response = client.post("/login/", {"username": "alex", "password": "wrong"})

    assert "The username or password is wrong." in response.content.decode()
    assert "sessionid" not in client.cookies


def test_logout(alex):
    alex.post("/logout/")

    assert alex.get("/").status_code == 302
