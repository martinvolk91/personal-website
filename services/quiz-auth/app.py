"""Password login for the private quiz under /quiz/ (a Caddy forward_auth backend).

Routes:
    GET  /quiz/login           German login page
    POST /quiz/login           checks the password, sets the session cookie
    GET/POST /quiz/logout      clears the session cookie
    GET  /verify               for Caddy's forward_auth: 204 when logged in
    GET  /healthz              {"status":"ok","configured":true|false}

Run with ONE gunicorn worker (threads are fine): the login rate limits live
in this process's memory, so every extra worker would count separately.
"""

import base64
import hashlib
import hmac
import ipaddress
import json
import logging
import math
import os
import re
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Optional
from urllib.parse import quote, unquote

from flask import Flask, Response, redirect, render_template, request
from werkzeug.exceptions import HTTPException

import passwords

COOKIE_NAME = "quiz_session"
COOKIE_PATH = "/quiz"
HOME_PATH = "/quiz/"
LOGIN_PATH = "/quiz/login"
LOGOUT_PATH = "/quiz/logout"

DEFAULT_SESSION_DAYS = 60
MIN_SECRET_LENGTH = 32
MAX_NEXT_LENGTH = 2048

# Rate limits for failed logins
WINDOW_SECONDS = 15 * 60
IP_MAX_FAILURES = 5  # failures per IP within the window before it is blocked
IP_BLOCK_SECONDS = 15 * 60
GLOBAL_MAX_FAILURES = 50  # more failures than this (all IPs) pause every login

MSG_WRONG_PASSWORD = "Falsches Passwort."
MSG_TOO_MANY = "Zu viele Versuche. Bitte versuche es in 15 Minuten noch einmal."
MSG_NOT_CONFIGURED = "Der Zugang ist noch nicht eingerichtet."
MSG_LOGGED_OUT = "Du bist abgemeldet."
MSG_NOT_LOGGED_IN = "Nicht angemeldet"

# Session cookie value: "v1.<expiry unix time>.<HMAC-SHA256, base64url>"
SESSION_VERSION = "v1"
_SESSION_PATTERN = re.compile(r"v1\.([0-9]{1,12})\.([A-Za-z0-9_-]{43})")

_URL_CHARS = re.compile(r"[A-Za-z0-9\-._~:/?#\[\]@!$&'()*+,;=%]+")

CONTENT_SECURITY_POLICY = (
    "default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; "
    "frame-ancestors 'none'; base-uri 'none'"
)

logging.basicConfig(
    level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s"
)
log = logging.getLogger("quiz-auth")


# --- Configuration ---------------------------------------------------------


@dataclass(frozen=True)
class Settings:
    password: Optional[passwords.PasswordHash] = field(repr=False)
    signing_key: Optional[bytes] = field(repr=False)
    session_seconds: int

    @property
    def configured(self):
        return self.password is not None and self.signing_key is not None


def derive_signing_key(secret, password_hash):
    """Cookie HMAC key. It depends on the password hash too, so changing the
    password (or the secret) invalidates every existing session."""
    message = b"quiz-auth session key v1\n" + password_hash.encode("utf-8")
    return hmac.new(secret.encode("utf-8"), message, hashlib.sha256).digest()


def _session_days(environ):
    text = environ.get("QUIZ_SESSION_DAYS", "").strip()
    if not text:
        return DEFAULT_SESSION_DAYS
    if text.isascii() and text.isdigit() and 1 <= int(text) <= 3650:
        return int(text)
    log.warning(
        "QUIZ_SESSION_DAYS=%r is not a whole number between 1 and 3650; using %d",
        text,
        DEFAULT_SESSION_DAYS,
    )
    return DEFAULT_SESSION_DAYS


def load_settings(environ):
    """Read the configuration. Problems are logged and leave the service
    unconfigured (every login fails, every request is denied)."""
    problems = []

    hash_text = environ.get("QUIZ_PASSWORD_HASH", "").strip()
    password = None
    if not hash_text:
        problems.append("QUIZ_PASSWORD_HASH is not set")
    else:
        try:
            password = passwords.parse_hash(hash_text)
        except ValueError as exc:
            problems.append(f"QUIZ_PASSWORD_HASH is malformed: {exc}")

    secret = environ.get("QUIZ_SECRET", "").strip()
    if not secret:
        problems.append("QUIZ_SECRET is not set")
    elif len(secret) < MIN_SECRET_LENGTH:
        problems.append(
            f"QUIZ_SECRET is too short ({len(secret)} characters, "
            f"needs at least {MIN_SECRET_LENGTH})"
        )

    session_seconds = _session_days(environ) * 24 * 60 * 60

    if problems:
        for problem in problems:
            log.warning("%s", problem)
        log.warning(
            "quiz-auth is NOT configured: every login fails and every quiz request "
            "is denied. Generate the values with hash_password.py --secret, put "
            "them in .env and restart the container."
        )
        return Settings(None, None, session_seconds)
    return Settings(password, derive_signing_key(secret, hash_text), session_seconds)


# --- Session cookie --------------------------------------------------------


def _session_signature(key, expires_text):
    message = f"quiz-session:{SESSION_VERSION}:{expires_text}".encode("ascii")
    mac = hmac.new(key, message, hashlib.sha256).digest()
    return base64.urlsafe_b64encode(mac).rstrip(b"=").decode("ascii")


def make_session_value(key, expires_at):
    expires_text = str(int(expires_at))
    return f"{SESSION_VERSION}.{expires_text}.{_session_signature(key, expires_text)}"


def session_is_valid(settings, value, now):
    if not settings.configured or not value:
        return False
    match = _SESSION_PATTERN.fullmatch(value)
    if not match:
        return False
    expires_text, signature = match.groups()
    expected = _session_signature(settings.signing_key, expires_text)
    if not hmac.compare_digest(expected, signature):
        return False
    # Also reject expiries further away than a fresh login would set, e.g.
    # cookies issued before QUIZ_SESSION_DAYS was lowered.
    return now < int(expires_text) <= now + settings.session_seconds + 60


# --- Request helpers -------------------------------------------------------


def safe_next(value):
    """Return value if it is a safe local /quiz/ path to send the browser to,
    otherwise None."""
    if not value or len(value) > MAX_NEXT_LENGTH:
        return None
    # Only characters a URL may contain unencoded (RFC 3986): no spaces,
    # quotes, angle brackets, control or non-ASCII characters.
    if not _URL_CHARS.fullmatch(value):
        return None
    # Starting with "/quiz/" rules out schemes, "//host" and "/\host".
    if not value.startswith(HOME_PATH):
        return None
    for text in (value, unquote(value)):
        if "\\" in text or "//" in text:
            return None
        if any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in text):
            return None
    path = value.split("?", 1)[0].split("#", 1)[0]
    # Browsers resolve "." and ".." segments (also as %2e), which could leave /quiz/.
    if any(unquote(segment) in (".", "..") for segment in path.split("/")):
        return None
    # Never send anyone back to the login or logout page.
    if unquote(path).rstrip("/").lower() in (LOGIN_PATH, LOGOUT_PATH):
        return None
    return value


def client_ip():
    """The client's IP. Caddy overwrites X-Forwarded-For, so its first value
    can be trusted; only Caddy can reach this service."""
    first = request.headers.get("X-Forwarded-For", "").split(",")[0].strip()
    if first:
        try:
            return str(ipaddress.ip_address(first))
        except ValueError:
            pass
    return request.remote_addr or "unknown"


def is_https():
    proto = request.headers.get("X-Forwarded-Proto", "")
    return proto.split(",")[0].strip().lower() == "https"


def accepts_html():
    return any(
        value.split(";")[0].strip().lower() == "text/html" and quality > 0
        for value, quality in request.accept_mimetypes
    )


def json_response(data, status=200):
    body = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return Response(body, status=status, mimetype="application/json")


# --- Rate limiting ---------------------------------------------------------


class RateLimiter:
    """Failed-login counters in memory, shared by the threads of one process."""

    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self._lock = threading.Lock()
        self._failures = {}  # ip -> deque of failure times within the window
        self._blocked_until = {}  # ip -> time the block ends
        self._all_failures = deque()  # failure times of all IPs within the window

    def _prune(self, now):
        cutoff = now - WINDOW_SECONDS
        while self._all_failures and self._all_failures[0] <= cutoff:
            self._all_failures.popleft()
        for ip in list(self._failures):
            times = self._failures[ip]
            while times and times[0] <= cutoff:
                times.popleft()
            if not times:
                del self._failures[ip]
        for ip, until in list(self._blocked_until.items()):
            if until <= now:
                del self._blocked_until[ip]

    def check(self, ip):
        """Return (reason, seconds to wait); reason is None if ip may try now."""
        with self._lock:
            now = self._clock()
            self._prune(now)
            if ip in self._blocked_until:
                return "ip", self._blocked_until[ip] - now
            excess = len(self._all_failures) - GLOBAL_MAX_FAILURES
            if excess > 0:
                # Paused until enough old failures have left the window
                return "global", self._all_failures[excess - 1] + WINDOW_SECONDS - now
            return None, 0

    def record_failure(self, ip):
        """Count a failed login. Return the IP's failures within the window
        (IP_MAX_FAILURES means it is now blocked)."""
        with self._lock:
            now = self._clock()
            self._prune(now)
            self._all_failures.append(now)
            times = self._failures.setdefault(ip, deque())
            times.append(now)
            count = len(times)
            if count >= IP_MAX_FAILURES:
                self._blocked_until[ip] = now + IP_BLOCK_SECONDS
                del self._failures[ip]
            return count

    def record_success(self, ip):
        with self._lock:
            self._failures.pop(ip, None)


# --- Application -----------------------------------------------------------

ERROR_MESSAGES = {
    404: "Nicht gefunden.",
    405: "Diese Methode ist hier nicht erlaubt.",
    413: "Die Anfrage ist zu groß.",
    500: "Interner Fehler. Bitte versuche es später noch einmal.",
}


def create_app(environ=None, clock=time.time, limiter=None):
    """Build the app. environ defaults to os.environ; clock (wall time) and
    limiter can be replaced in tests."""
    settings = load_settings(os.environ if environ is None else environ)
    limiter = limiter or RateLimiter()
    log.info(
        "quiz-auth starting: configured=%s, sessions last %d days",
        "yes" if settings.configured else "NO",
        settings.session_seconds // 86400,
    )

    app = Flask(__name__)
    app.config["MAX_CONTENT_LENGTH"] = 8 * 1024  # bytes; larger bodies get a 413
    app.extensions["quiz_auth"] = {"settings": settings, "limiter": limiter}

    def logged_in():
        return session_is_valid(settings, request.cookies.get(COOKIE_NAME), clock())

    def login_page(message=None, kind="error", status=200, next_path=None):
        html = render_template(
            "login.html", message=message, kind=kind, next_path=next_path
        )
        return Response(html, status=status, mimetype="text/html")

    def too_many_attempts(next_path, wait_seconds):
        response = login_page(MSG_TOO_MANY, status=429, next_path=next_path)
        response.headers["Retry-After"] = str(max(1, math.ceil(wait_seconds)))
        return response

    @app.get(LOGIN_PATH)
    def login_form():
        next_path = safe_next(request.args.get("next"))
        if logged_in():
            return redirect(next_path or HOME_PATH)
        if not settings.configured:
            return login_page(MSG_NOT_CONFIGURED, next_path=next_path)
        if request.args.get("abgemeldet") == "1":
            return login_page(MSG_LOGGED_OUT, kind="info", next_path=next_path)
        return login_page(next_path=next_path)

    @app.post(LOGIN_PATH)
    def login_submit():
        ip = client_ip()
        next_path = safe_next(request.form.get("next"))
        if not settings.configured:
            log.warning("Login from %s refused: quiz-auth is not configured", ip)
            return login_page(MSG_NOT_CONFIGURED, status=503, next_path=next_path)

        reason, wait = limiter.check(ip)
        if reason:
            log.warning("Login from %s refused: rate limited (%s)", ip, reason)
            return too_many_attempts(next_path, wait)

        if not passwords.verify_password(request.form.get("password", ""), settings.password):
            count = limiter.record_failure(ip)
            if count >= IP_MAX_FAILURES:
                log.warning(
                    "Login failed from %s (%d failures); blocked for %d minutes",
                    ip,
                    count,
                    IP_BLOCK_SECONDS // 60,
                )
                return too_many_attempts(next_path, IP_BLOCK_SECONDS)
            log.warning("Login failed from %s (%d of %d)", ip, count, IP_MAX_FAILURES)
            return login_page(MSG_WRONG_PASSWORD, status=401, next_path=next_path)

        limiter.record_success(ip)
        log.info("Login succeeded from %s", ip)
        response = redirect(next_path or HOME_PATH, code=303)
        response.set_cookie(
            COOKIE_NAME,
            make_session_value(settings.signing_key, clock() + settings.session_seconds),
            max_age=settings.session_seconds,
            path=COOKIE_PATH,
            secure=is_https(),
            httponly=True,
            samesite="Lax",  # not Strict: the link is opened from a messenger
        )
        return response

    @app.route(LOGOUT_PATH, methods=["GET", "POST"])
    def logout():
        log.info("Logout from %s", client_ip())
        response = redirect(f"{LOGIN_PATH}?abgemeldet=1", code=303)
        response.delete_cookie(
            COOKIE_NAME, path=COOKIE_PATH, secure=is_https(), httponly=True, samesite="Lax"
        )
        return response

    @app.get("/verify")
    def verify():
        if logged_in():
            return Response(status=204)
        method = request.headers.get("X-Forwarded-Method", "").upper()
        if method in ("GET", "HEAD") and accepts_html():
            location = LOGIN_PATH
            next_path = safe_next(request.headers.get("X-Forwarded-Uri"))
            if next_path:
                location += "?next=" + quote(next_path, safe="")
            return redirect(location, code=302)
        return json_response({"error": MSG_NOT_LOGGED_IN}, status=401)

    @app.get("/healthz")
    def healthz():
        return json_response({"status": "ok", "configured": settings.configured})

    @app.after_request
    def add_headers(response):
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        if response.mimetype == "text/html":
            response.headers["X-Frame-Options"] = "DENY"
            response.headers["Content-Security-Policy"] = CONTENT_SECURITY_POLICY
            response.headers["Referrer-Policy"] = "no-referrer"
        return response

    @app.errorhandler(HTTPException)
    def handle_http_error(exc):
        """Return HTTP errors as JSON; unhandled exceptions arrive here as a 500
        after Flask has logged them, so no internals leak."""
        response = exc.get_response()  # keeps headers such as Allow on a 405
        message = ERROR_MESSAGES.get(exc.code, exc.name)
        response.data = json.dumps({"error": message}, ensure_ascii=False)
        response.content_type = "application/json"
        return response

    return app


if __name__ == "__main__":
    create_app().run(port=8000)
