import os
import sys

import pytest

SERVICE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, SERVICE_DIR)

import app as quiz_app  # noqa: E402
import passwords  # noqa: E402

PASSWORD = "Richtiges Passwort 42"
SECRET = "test-secret-0123456789-abcdefghijklmnop"  # 39 characters


class FakeClock:
    """Stands in for both time.time (sessions) and time.monotonic (rate limits)."""

    def __init__(self, now=1_800_000_000.0):
        self.now = now

    def __call__(self):
        return self.now

    def advance(self, seconds):
        self.now += seconds


@pytest.fixture(scope="session")
def password_hash():
    return passwords.hash_password(PASSWORD)


@pytest.fixture
def clock():
    return FakeClock()


@pytest.fixture
def env(password_hash):
    return {"QUIZ_PASSWORD_HASH": password_hash, "QUIZ_SECRET": SECRET}


@pytest.fixture
def make_client(env, clock):
    """Build a test client for an environment. Cookies are handled by hand
    (use_cookies=False) so every test shows exactly what is sent."""

    def make(environ=None):
        application = quiz_app.create_app(
            env if environ is None else environ,
            clock=clock,
            limiter=quiz_app.RateLimiter(clock=clock),
        )
        application.testing = True
        return application.test_client(use_cookies=False)

    return make


@pytest.fixture
def client(make_client):
    return make_client()
