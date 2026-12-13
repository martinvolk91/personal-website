import base64
import re
import subprocess
import sys

import pytest

import app as quiz_app
import hash_password
import passwords
from conftest import SERVICE_DIR

SCRIPT = f"{SERVICE_DIR}/hash_password.py"
HASH_FORMAT = re.compile(r"scrypt:16384:8:1:[A-Za-z0-9_-]{22}:[A-Za-z0-9_-]{43}")


def run_cli(*args, stdin):
    """Run hash_password.py with -S (no site-packages): proves it needs only
    the standard library."""
    return subprocess.run(
        [sys.executable, "-S", SCRIPT, *args],
        input=stdin,
        capture_output=True,
        text=True,
        timeout=60,
        cwd="/",
    )


def output_lines(result):
    return dict(line.split("=", 1) for line in result.stdout.splitlines())


# --- passwords module ------------------------------------------------------


def test_hash_format(password_hash):
    assert HASH_FORMAT.fullmatch(password_hash)
    assert "$" not in password_hash
    parsed = passwords.parse_hash(password_hash)
    assert (parsed.n, parsed.r, parsed.p) == (2**14, 8, 1)
    assert len(parsed.salt) == 16
    assert len(parsed.key) == 32


def test_hash_is_salted():
    assert passwords.hash_password("geheim") != passwords.hash_password("geheim")


def test_verify_password(password_hash):
    from conftest import PASSWORD

    parsed = passwords.parse_hash(password_hash)
    assert passwords.verify_password(PASSWORD, parsed)
    assert not passwords.verify_password(PASSWORD + "x", parsed)
    assert not passwords.verify_password("", parsed)


def test_unicode_password():
    parsed = passwords.parse_hash(passwords.hash_password("Größe ß €"))
    assert passwords.verify_password("Größe ß €", parsed)
    assert not passwords.verify_password("Grosse ss €", parsed)


def b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


SALT = b64(b"s" * 16)
KEY = b64(b"k" * 32)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "scrypt",
        f"pbkdf2:16384:8:1:{SALT}:{KEY}",
        f"scrypt:16384:8:1:{SALT}",
        f"scrypt:16384:8:1:{SALT}:{KEY}:extra",
        f"scrypt:16384:8:1${SALT}${KEY}",
        f"scrypt:10000:8:1:{SALT}:{KEY}",  # n not a power of two
        f"scrypt:{2**21}:8:1:{SALT}:{KEY}",  # n too large
        f"scrypt:16384:0:1:{SALT}:{KEY}",
        f"scrypt:16384:8:99:{SALT}:{KEY}",
        f"scrypt:-16384:8:1:{SALT}:{KEY}",
        f"scrypt:16384:8:1:{b64(b's' * 8)}:{KEY}",  # salt too short
        f"scrypt:16384:8:1:{SALT}:{b64(b'k' * 16)}",  # key too short
        f"scrypt:16384:8:1:{SALT}:{KEY}==",  # padding
        f"scrypt:16384:8:1:{SALT}:{KEY[:-1]}+",  # standard, not url-safe, base64
        f"scrypt:16384:8:1:{SALT}:{KEY[:-1]}$",
    ],
)
def test_parse_hash_rejects_malformed(text):
    with pytest.raises(ValueError):
        passwords.parse_hash(text)


# --- hash_password.py CLI --------------------------------------------------


def test_cli_round_trip_from_stdin():
    result = run_cli(stdin="mein langes Passwort\n")
    assert result.returncode == 0, result.stderr
    lines = output_lines(result)
    assert list(lines) == ["QUIZ_PASSWORD_HASH"]
    hash_text = lines["QUIZ_PASSWORD_HASH"]
    assert HASH_FORMAT.fullmatch(hash_text)
    parsed = passwords.parse_hash(hash_text)
    assert passwords.verify_password("mein langes Passwort", parsed)
    assert not passwords.verify_password("mein langes Passwort\n", parsed)
    assert "mein langes Passwort" not in result.stdout + result.stderr


def test_cli_keeps_spaces_and_strips_only_the_line_ending():
    result = run_cli(stdin="  mit Leerzeichen  \r\n")
    parsed = passwords.parse_hash(output_lines(result)["QUIZ_PASSWORD_HASH"])
    assert passwords.verify_password("  mit Leerzeichen  ", parsed)


def test_cli_secret():
    first = output_lines(run_cli("--secret", stdin="mein langes Passwort\n"))
    second = output_lines(run_cli("--secret", stdin="mein langes Passwort\n"))
    assert list(first) == ["QUIZ_PASSWORD_HASH", "QUIZ_SECRET"]
    assert re.fullmatch(r"[A-Za-z0-9_-]{64}", first["QUIZ_SECRET"])
    assert first["QUIZ_SECRET"] != second["QUIZ_SECRET"]
    assert first["QUIZ_PASSWORD_HASH"] != second["QUIZ_PASSWORD_HASH"]


def test_cli_output_configures_the_app(make_client):
    lines = output_lines(run_cli("--secret", stdin="mein langes Passwort\n"))
    client = make_client(lines)
    assert client.get("/healthz").get_json() == {"status": "ok", "configured": True}
    response = client.post("/quiz/login", data={"password": "mein langes Passwort"})
    assert response.status_code == 303
    assert quiz_app.COOKIE_NAME in response.headers["Set-Cookie"]


def test_cli_rejects_empty_password():
    result = run_cli(stdin="\n")
    assert result.returncode != 0
    assert result.stdout == ""
    assert "empty" in result.stderr


def test_cli_warns_about_short_password():
    result = run_cli(stdin="kurz\n")
    assert result.returncode == 0
    assert "Warning" in result.stderr
    assert result.stdout.startswith("QUIZ_PASSWORD_HASH=scrypt:")


def fake_terminal(monkeypatch, answers):
    answers = iter(answers)
    monkeypatch.setattr(sys.stdin, "isatty", lambda: True, raising=False)
    monkeypatch.setattr(hash_password.getpass, "getpass", lambda prompt="": next(answers))


def test_cli_terminal_asks_twice(monkeypatch, capsys):
    fake_terminal(monkeypatch, ["mein langes Passwort", "mein langes Passwort"])
    hash_password.main([])
    hash_text = capsys.readouterr().out.strip().split("=", 1)[1]
    assert passwords.verify_password("mein langes Passwort", passwords.parse_hash(hash_text))


def test_cli_terminal_mismatch_fails(monkeypatch, capsys):
    fake_terminal(monkeypatch, ["mein langes Passwort", "mein langes Passwor"])
    with pytest.raises(SystemExit) as exit_info:
        hash_password.main([])
    assert "do not match" in str(exit_info.value.code)
    assert capsys.readouterr().out == ""
