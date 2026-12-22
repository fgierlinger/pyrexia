import pytest
from django.urls import URLPattern, get_resolver, reverse

PUBLIC = {"login", "healthz", "logout"}
ARGUMENTS = {"pk": 1, "person_pk": 1, "kind": "dose"}
PATTERNS = get_resolver().url_patterns
PAGES = [p for p in PATTERNS if isinstance(p, URLPattern) and p.name not in PUBLIC]


@pytest.mark.django_db
@pytest.mark.parametrize("page", PAGES, ids=lambda page: page.name)
def test_pages_need_a_login(client, page):
    url = reverse(page.name, kwargs={name: ARGUMENTS[name] for name in page.pattern.converters})

    for response in (client.get(url), client.post(url)):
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


@pytest.mark.django_db
def test_footer_shows_the_love_line_and_after_login_the_version(client, user):
    love = 'made with <span class="heart">♥</span> by'

    login_page = client.get("/login/").content.decode()
    assert love in login_page
    assert "logged in as" not in login_page

    client.force_login(user)
    home = client.get("/").content.decode()
    assert love in home
    assert "logged in as alex" in home
