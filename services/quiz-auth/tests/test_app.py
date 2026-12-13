import json
import logging
from urllib.parse import parse_qs, urlsplit

import pytest

import app as quiz_app
import passwords
from conftest import PASSWORD, SECRET

IP = "203.0.113.10"
BROWSER_ACCEPT = "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8"
SIXTY_DAYS = 60 * 24 * 60 * 60


# --- helpers ---------------------------------------------------------------


def login(client, password=PASSWORD, ip=IP, next_path=None, https=False):
    data = {"username": "autoquiz", "password": password}
    if next_path is not None:
        data["next"] = next_path
    headers = {"X-Forwarded-For": ip}
    if https:
        headers["X-Forwarded-Proto"] = "https"
    return client.post("/quiz/login", data=data, headers=headers)


def set_cookie_header(response):
    """The Set-Cookie header for quiz_session, or None."""
    for header in response.headers.getlist("Set-Cookie"):
        if header.startswith(quiz_app.COOKIE_NAME + "="):
            return header
    return None


def cookie_attributes(header):
    """Set-Cookie header -> (value, {lower-case attribute: value or True})."""
    first, *rest = [part.strip() for part in header.split(";")]
    attributes = {}
    for part in rest:
        name, _, value = part.partition("=")
        attributes[name.lower()] = value if value else True
    return first.split("=", 1)[1], attributes


def logged_in_cookie(client, **kwargs):
    response = login(client, **kwargs)
    assert response.status_code == 303
    return cookie_attributes(set_cookie_header(response))[0]


def verify(client, cookie=None, html=True, method="GET", uri="/quiz/runde/1"):
    headers = {
        "X-Forwarded-Method": method,
        "X-Forwarded-Uri": uri,
        "X-Forwarded-Proto": "https",
        "X-Forwarded-Host": "martinvolk.me",
        "X-Forwarded-For": IP,
        "Accept": BROWSER_ACCEPT if html else "application/json",
    }
    if cookie is not None:
        headers["Cookie"] = f"{quiz_app.COOKIE_NAME}={cookie}"
    return client.get("/verify", headers=headers)


def signing_key(password_hash, secret=SECRET):
    return quiz_app.derive_signing_key(secret, password_hash)


# --- login page ------------------------------------------------------------


def test_login_page_content(client):
    response = client.get("/quiz/login")
    assert response.status_code == 200
    assert response.mimetype == "text/html"
    html = response.get_data(as_text=True)
    assert '<html lang="de">' in html
    assert "<title>Autoquiz</title>" in html
    assert "<h1>Autoquiz</h1>" in html
    assert "Privater Zugang" in html
    assert '<label for="password">Passwort</label>' in html
    assert ">Anmelden</button>" in html
    assert '<meta name="robots" content="noindex, nofollow">' in html
    assert 'name="username" value="autoquiz" autocomplete="username" hidden' in html
    assert 'type="password"' in html and 'autocomplete="current-password"' in html
    assert 'action="/quiz/login"' in html
    assert "prefers-color-scheme: dark" in html
    assert "<script" not in html
    assert "polizei" not in html.lower() and "police" not in html.lower()
    assert 'name="next"' not in html


def test_login_page_headers(client):
    response = client.get("/quiz/login")
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert "frame-ancestors 'none'" in response.headers["Content-Security-Policy"]


def test_login_page_logged_out_message(client):
    response = client.get("/quiz/login?abgemeldet=1")
    assert response.status_code == 200
    assert "Du bist abgemeldet." in response.get_data(as_text=True)


def test_login_page_keeps_safe_next_and_escapes_it(client):
    html = client.get("/quiz/login?next=/quiz/a%3Fb%3D%27x%27%26c%3D1").get_data(as_text=True)
    assert 'name="next" value="/quiz/a?b=&#39;x&#39;&amp;c=1"' in html


def test_login_page_drops_unsafe_next(client):
    html = client.get("/quiz/login?next=https://evil.example/").get_data(as_text=True)
    assert 'name="next"' not in html
    assert "evil" not in html


def test_login_page_redirects_when_logged_in(client):
    cookie = logged_in_cookie(client)
    headers = {"Cookie": f"quiz_session={cookie}"}
    response = client.get("/quiz/login", headers=headers)
    assert response.status_code == 302
    assert response.headers["Location"] == "/quiz/"
    response = client.get("/quiz/login?next=/quiz/runde/3", headers=headers)
    assert response.headers["Location"] == "/quiz/runde/3"


# --- login form ------------------------------------------------------------


def test_login_success_sets_cookie_and_redirects(client):
    response = login(client)
    assert response.status_code == 303
    assert response.headers["Location"] == "/quiz/"
    assert response.headers["Cache-Control"] == "no-store"
    value, attributes = cookie_attributes(set_cookie_header(response))
    assert value.startswith("v1.")
    assert attributes["path"] == "/quiz"
    assert attributes["httponly"] is True
    assert attributes["samesite"] == "Lax"
    assert attributes["max-age"] == str(SIXTY_DAYS)
    assert "expires" in attributes
    assert "secure" not in attributes
    assert "domain" not in attributes


def test_login_success_over_https_sets_secure(client):
    response = login(client, https=True)
    _, attributes = cookie_attributes(set_cookie_header(response))
    assert attributes["secure"] is True
    assert attributes["samesite"] == "Lax"
    assert attributes["httponly"] is True


def test_session_days_setting(make_client, env, clock):
    client = make_client({**env, "QUIZ_SESSION_DAYS": "7"})
    response = login(client)
    value, attributes = cookie_attributes(set_cookie_header(response))
    assert attributes["max-age"] == str(7 * 86400)
    assert int(value.split(".")[1]) == int(clock.now) + 7 * 86400


def test_invalid_session_days_falls_back_to_default(make_client, env, caplog):
    client = make_client({**env, "QUIZ_SESSION_DAYS": "lots"})
    _, attributes = cookie_attributes(set_cookie_header(login(client)))
    assert attributes["max-age"] == str(SIXTY_DAYS)
    assert "QUIZ_SESSION_DAYS" in caplog.text


@pytest.mark.parametrize("password", ["falsch", "", PASSWORD + " ", PASSWORD.lower()])
def test_login_failure(client, password):
    response = login(client, password=password)
    assert response.status_code == 401
    assert response.mimetype == "text/html"
    assert "Falsches Passwort." in response.get_data(as_text=True)
    assert set_cookie_header(response) is None
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Cache-Control"] == "no-store"


def test_login_failure_keeps_next(client):
    html = login(client, password="falsch", next_path="/quiz/runde/2").get_data(as_text=True)
    assert 'name="next" value="/quiz/runde/2"' in html


@pytest.mark.parametrize(
    "next_path",
    ["/quiz/", "/quiz/runde/2", "/quiz/runde/2?frage=5&modus=schnell", "/quiz/bilder/a%20b.jpg"],
)
def test_login_redirects_to_safe_next(client, next_path):
    response = login(client, next_path=next_path)
    assert response.status_code == 303
    assert response.headers["Location"] == next_path


@pytest.mark.parametrize(
    "next_path",
    [
        "",
        "https://evil.example/quiz/",
        "//evil.example/quiz/",
        "/\\evil.example",
        "\\\\evil.example",
        "javascript:alert(1)",
        "/quiz//evil.example",
        "/quiz/\\evil.example",
        "/quiz/%5C%5Cevil.example",
        "/quiz/%2F%2Fevil.example",
        "/quiz/../admin",
        "/quiz/%2e%2e/admin",
        "/quiz/\r\nSet-Cookie: x=1",
        "/quiz/%0d%0aSet-Cookie:%20x=1",
        "/quiz/login",
        "/quiz/logout",
        "/quiz",
        "/quizzes/",
        "/",
    ],
)
def test_login_ignores_unsafe_next(client, next_path):
    response = login(client, next_path=next_path)
    assert response.status_code == 303
    assert response.headers["Location"] == "/quiz/"


def test_oversized_request_is_rejected(client):
    response = client.post("/quiz/login", data={"password": "x" * 20000})
    assert response.status_code == 413
    assert response.headers["Cache-Control"] == "no-store"


# --- next sanitising -------------------------------------------------------


@pytest.mark.parametrize(
    "value",
    [
        "/quiz/",
        "/quiz/runde/1",
        "/quiz/runde/1?frage=2&antwort=Golf%20GTI",
        "/quiz/index.html#ende",
        "/quiz/login-hilfe",
        "/quiz/loginseite/",
    ],
)
def test_safe_next_accepts(value):
    assert quiz_app.safe_next(value) == value


@pytest.mark.parametrize(
    "value",
    [
        None,
        "",
        "/",
        "/quiz",
        "quiz/",
        "/quizzes/",
        "/other/",
        "//evil.example",
        "///evil.example",
        "/\\evil.example",
        "\\/evil.example",
        "https://evil.example/quiz/",
        "http:/quiz/",
        "javascript:alert(1)//",
        "data:text/html,<script>alert(1)</script>",
        "/quiz//evil.example",
        "/quiz/a//b",
        "/quiz/\\evil.example",
        "/quiz/%5Cevil.example",
        "/quiz/%2f%2fevil.example",
        "/quiz/?u=https%3A%2F%2Fevil.example",
        "/quiz/..",
        "/quiz/../",
        "/quiz/../admin",
        "/quiz/%2e%2e/admin",
        "/quiz/.%2E/admin",
        "/quiz/./",
        "/quiz/\x00",
        "/quiz/\t",
        "/quiz/\x7f",
        "/quiz/%00",
        "/quiz/%0A",
        "/quiz/\r\nLocation: https://evil.example",
        "/quiz/ a",
        " /quiz/",
        '/quiz/"><script>',
        "/quiz/<script>",
        "/quiz/ä",
        "/quiz/login",
        "/quiz/login/",
        "/quiz/login?next=/quiz/",
        "/quiz/LOGIN",
        "/quiz/%6Cogin",
        "/quiz/logout",
        "/quiz/logout?x=1",
        "/quiz/" + "a" * 3000,
    ],
)
def test_safe_next_rejects(value):
    assert quiz_app.safe_next(value) is None


# --- verify ----------------------------------------------------------------


@pytest.mark.parametrize("html", [True, False])
@pytest.mark.parametrize("method", ["GET", "HEAD", "POST"])
def test_verify_valid_cookie(client, html, method):
    cookie = logged_in_cookie(client)
    response = verify(client, cookie, html=html, method=method)
    assert response.status_code == 204
    assert response.get_data() == b""
    assert response.headers["Cache-Control"] == "no-store"


def test_verify_cookie_valid_until_expiry(client, clock):
    cookie = logged_in_cookie(client)
    clock.advance(SIXTY_DAYS - 1)
    assert verify(client, cookie).status_code == 204
    clock.advance(1)
    assert verify(client, cookie).status_code == 302


def bad_cookies(password_hash, clock):
    """Cookies that must be rejected, by name."""
    key = signing_key(password_hash)
    now = int(clock.now)
    good = quiz_app.make_session_value(key, now + 3600)
    version, expires, signature = good.split(".")
    flipped = ("A" if signature[0] != "A" else "B") + signature[1:]
    return {
        "missing": None,
        "empty": "",
        "expired": quiz_app.make_session_value(key, now - 1),
        "expires_now": quiz_app.make_session_value(key, now),
        "too_far_in_future": quiz_app.make_session_value(key, now + 10 * 365 * 86400),
        "tampered_signature": f"{version}.{expires}.{flipped}",
        "tampered_expiry": f"{version}.{int(expires) + 86400}.{signature}",
        "wrong_version": f"v2.{expires}.{signature}",
        "no_signature": f"{version}.{expires}",
        "wrong_key": quiz_app.make_session_value(b"k" * 32, now + 3600),
        "garbage": "hallo",
        "extra_part": good + ".x",
    }


BAD_COOKIE_NAMES = [
    "missing",
    "empty",
    "expired",
    "expires_now",
    "too_far_in_future",
    "tampered_signature",
    "tampered_expiry",
    "wrong_version",
    "no_signature",
    "wrong_key",
    "garbage",
    "extra_part",
]


@pytest.mark.parametrize("name", BAD_COOKIE_NAMES)
def test_verify_bad_cookie_html_redirects_to_login(client, password_hash, clock, name):
    cookie = bad_cookies(password_hash, clock)[name]
    response = verify(client, cookie, html=True, uri="/quiz/runde/1?frage=2&x=y")
    assert response.status_code == 302
    assert response.headers["Location"] == (
        "/quiz/login?next=%2Fquiz%2Frunde%2F1%3Ffrage%3D2%26x%3Dy"
    )
    query = parse_qs(urlsplit(response.headers["Location"]).query)
    assert query == {"next": ["/quiz/runde/1?frage=2&x=y"]}
    assert response.headers["Cache-Control"] == "no-store"


@pytest.mark.parametrize("name", BAD_COOKIE_NAMES)
def test_verify_bad_cookie_non_html_gets_401_json(client, password_hash, clock, name):
    cookie = bad_cookies(password_hash, clock)[name]
    response = verify(client, cookie, html=False)
    assert response.status_code == 401
    assert response.mimetype == "application/json"
    assert response.get_json() == {"error": "Nicht angemeldet"}
    assert response.headers["Cache-Control"] == "no-store"


def test_verify_head_html_redirects(client):
    response = verify(client, html=True, method="HEAD")
    assert response.status_code == 302


@pytest.mark.parametrize("method", ["POST", "PUT", "DELETE", ""])
def test_verify_non_get_gets_401_even_for_html(client, method):
    response = verify(client, html=True, method=method)
    assert response.status_code == 401
    assert response.get_json() == {"error": "Nicht angemeldet"}


@pytest.mark.parametrize("accept", ["*/*", "", "application/json", "text/html;q=0", "image/*"])
def test_verify_without_html_accept_gets_401(client, accept):
    headers = {"X-Forwarded-Method": "GET", "X-Forwarded-Uri": "/quiz/", "Accept": accept}
    response = client.get("/verify", headers=headers)
    assert response.status_code == 401


@pytest.mark.parametrize(
    "uri",
    [
        "/quiz/login",
        "/quiz/login?next=/quiz/x",
        "/quiz/logout",
        "//evil.example/",
        "/quiz/../admin",
        "/quiz//evil.example",
        "/quiz",
        "",
    ],
)
def test_verify_redirect_without_unsafe_next(client, uri):
    response = verify(client, html=True, uri=uri)
    assert response.status_code == 302
    assert response.headers["Location"] == "/quiz/login"


def test_verify_redirect_without_forwarded_uri(client):
    headers = {"X-Forwarded-Method": "GET", "Accept": BROWSER_ACCEPT}
    response = client.get("/verify", headers=headers)
    assert response.status_code == 302
    assert response.headers["Location"] == "/quiz/login"


# --- logout ----------------------------------------------------------------


@pytest.mark.parametrize("method", ["get", "post"])
def test_logout_clears_cookie(client, method):
    response = getattr(client, method)("/quiz/logout")
    assert response.status_code == 303
    assert response.headers["Location"] == "/quiz/login?abgemeldet=1"
    assert response.headers["Cache-Control"] == "no-store"
    value, attributes = cookie_attributes(set_cookie_header(response))
    assert value == ""
    assert attributes["max-age"] == "0"
    assert attributes["path"] == "/quiz"
    assert "1970" in attributes["expires"]
    assert "secure" not in attributes


def test_logout_over_https_clears_secure_cookie(client):
    response = client.get("/quiz/logout", headers={"X-Forwarded-Proto": "https"})
    _, attributes = cookie_attributes(set_cookie_header(response))
    assert attributes["secure"] is True


def test_logout_then_login_page_shows_message(client):
    location = client.get("/quiz/logout").headers["Location"]
    assert "Du bist abgemeldet." in client.get(location).get_data(as_text=True)


# --- rate limiting ---------------------------------------------------------


def test_ip_is_blocked_after_five_failures(client, clock):
    for _ in range(4):
        assert login(client, password="falsch").status_code == 401
    fifth = login(client, password="falsch")
    assert fifth.status_code == 429
    assert "Zu viele Versuche. Bitte versuche es in 15 Minuten noch einmal." in fifth.get_data(
        as_text=True
    )
    assert fifth.headers["Retry-After"] == "900"

    # Even the right password is refused while blocked, without being checked
    blocked = login(client)
    assert blocked.status_code == 429
    assert set_cookie_header(blocked) is None
    clock.advance(600)
    assert login(client).headers["Retry-After"] == "300"

    # Other IPs are not affected
    assert login(client, ip="198.51.100.20").status_code == 303

    clock.advance(300)
    assert login(client).status_code == 303


def test_failures_outside_the_window_do_not_count(client, clock):
    for _ in range(4):
        assert login(client, password="falsch").status_code == 401
    clock.advance(15 * 60 + 1)
    for _ in range(4):
        assert login(client, password="falsch").status_code == 401
    assert login(client).status_code == 303


def test_success_clears_the_ip_counter(client):
    for _ in range(4):
        assert login(client, password="falsch").status_code == 401
    assert login(client).status_code == 303
    for _ in range(4):
        assert login(client, password="falsch").status_code == 401
    assert login(client).status_code == 303


def test_rate_limit_uses_first_forwarded_for_address(client):
    for i in range(5):
        login(client, password="falsch", ip=f"198.51.100.7, 10.0.0.{i}")
    assert login(client, ip="198.51.100.7").status_code == 429
    assert login(client, ip="10.0.0.1").status_code == 303


def test_global_brake(client, clock):
    # 50 failures from 25 IPs (2 each, so no IP is blocked): still allowed
    for i in range(50):
        assert login(client, password="falsch", ip=f"192.0.2.{i // 2}").status_code == 401
    assert login(client, ip="198.51.100.1").status_code == 303

    # The 51st failure pauses every login, also with the right password
    clock.advance(60)
    assert login(client, password="falsch", ip="192.0.2.200").status_code == 401
    braked = login(client, ip="198.51.100.2")
    assert braked.status_code == 429
    assert "Zu viele Versuche" in braked.get_data(as_text=True)
    assert set_cookie_header(braked) is None
    # It lifts once the oldest failure leaves the 15-minute window
    assert braked.headers["Retry-After"] == str(15 * 60 - 60)

    clock.advance(15 * 60 - 60)
    assert login(client, ip="198.51.100.2").status_code == 303


# --- configuration ---------------------------------------------------------


UNCONFIGURED_ENVS = {
    "nothing": {},
    "no_secret": {"QUIZ_PASSWORD_HASH": None},
    "no_hash": {"QUIZ_SECRET": SECRET},
    "short_secret": {"QUIZ_PASSWORD_HASH": None, "QUIZ_SECRET": "x" * 31},
    "werkzeug_style_hash": {
        "QUIZ_PASSWORD_HASH": "scrypt:32768:8:1$abcdefgh$" + "0" * 64,
        "QUIZ_SECRET": SECRET,
    },
    "truncated_hash": {"QUIZ_PASSWORD_HASH": "truncate", "QUIZ_SECRET": SECRET},
    "plain_password": {"QUIZ_PASSWORD_HASH": PASSWORD, "QUIZ_SECRET": SECRET},
}


@pytest.fixture(params=list(UNCONFIGURED_ENVS))
def unconfigured_env(request, password_hash):
    environ = dict(UNCONFIGURED_ENVS[request.param])
    if "QUIZ_PASSWORD_HASH" in environ and environ["QUIZ_PASSWORD_HASH"] is None:
        environ["QUIZ_PASSWORD_HASH"] = password_hash
    if environ.get("QUIZ_PASSWORD_HASH") == "truncate":
        environ["QUIZ_PASSWORD_HASH"] = password_hash[:-10]
    return environ


def test_unconfigured_service_fails_closed(make_client, unconfigured_env, password_hash, clock, caplog):
    with caplog.at_level(logging.WARNING, logger="quiz-auth"):
        client = make_client(unconfigured_env)
    assert "NOT configured" in caplog.text

    health = client.get("/healthz")
    assert health.status_code == 200
    assert health.get_data(as_text=True) == '{"status":"ok","configured":false}'

    page = client.get("/quiz/login")
    assert "Der Zugang ist noch nicht eingerichtet." in page.get_data(as_text=True)

    response = login(client)
    assert response.status_code == 503
    assert "Der Zugang ist noch nicht eingerichtet." in response.get_data(as_text=True)
    assert set_cookie_header(response) is None

    # A cookie that would be valid with the real configuration is still denied
    cookie = quiz_app.make_session_value(signing_key(password_hash), clock.now + 3600)
    assert verify(client, cookie, html=False).status_code == 401
    assert verify(client, cookie, html=True).status_code == 302


def test_healthz_configured(client):
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.mimetype == "application/json"
    assert response.get_data(as_text=True) == '{"status":"ok","configured":true}'
    assert response.headers["Cache-Control"] == "no-store"


def test_hash_and_secret_whitespace_is_ignored(make_client, env):
    client = make_client({k: f"  {v}\n" for k, v in env.items()})
    assert login(client).status_code == 303


def test_password_change_invalidates_old_cookies(make_client, env):
    old_client = make_client(env)
    cookie = logged_in_cookie(old_client)
    assert verify(old_client, cookie).status_code == 204

    # Same secret, new hash (even of the same password: new salt)
    new_client = make_client({**env, "QUIZ_PASSWORD_HASH": passwords.hash_password(PASSWORD)})
    assert verify(new_client, cookie).status_code == 302
    assert verify(new_client, cookie, html=False).status_code == 401
    assert login(new_client).status_code == 303


def test_secret_change_invalidates_old_cookies(make_client, env):
    cookie = logged_in_cookie(make_client(env))
    new_client = make_client({**env, "QUIZ_SECRET": SECRET + "-neu"})
    assert verify(new_client, cookie, html=False).status_code == 401


def test_restart_with_same_config_keeps_sessions(make_client, env):
    cookie = logged_in_cookie(make_client(env))
    assert verify(make_client(env), cookie).status_code == 204


# --- headers, errors, logging ----------------------------------------------


@pytest.mark.parametrize(
    "method, path",
    [("get", "/nirgendwo"), ("delete", "/quiz/login"), ("post", "/verify"), ("post", "/healthz")],
)
def test_errors_are_json_and_not_cached(client, method, path):
    response = getattr(client, method)(path)
    assert response.status_code in (404, 405)
    assert response.mimetype == "application/json"
    assert "error" in json.loads(response.get_data(as_text=True))
    assert response.headers["Cache-Control"] == "no-store"


def test_logs_ip_but_never_the_password(client, caplog):
    with caplog.at_level(logging.INFO, logger="quiz-auth"):
        login(client, password="ganz-falsches-geheimnis", ip="198.51.100.77")
        login(client, ip="198.51.100.78")
    assert "Login failed from 198.51.100.77" in caplog.text
    assert "Login succeeded from 198.51.100.78" in caplog.text
    assert "ganz-falsches-geheimnis" not in caplog.text
    assert PASSWORD not in caplog.text


def test_settings_repr_hides_secrets(env):
    settings = quiz_app.load_settings(env)
    assert settings.configured
    assert "signing_key" not in repr(settings)
    assert "password" not in repr(settings)
