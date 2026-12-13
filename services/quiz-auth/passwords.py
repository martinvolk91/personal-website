"""scrypt password hashes for quiz-auth. Standard library only.

hash_password.py imports this module and must run with a plain python3, so
nothing outside the standard library may be imported here.

Format: scrypt:<n>:<r>:<p>:<salt_b64url>:<hash_b64url>

The format contains no "$": Docker Compose interpolates "$" in .env files.
Base64url is used without "=" padding.
"""

import base64
import hashlib
import hmac
import os
import re
from typing import NamedTuple

SCHEME = "scrypt"
N = 2**14
R = 8
P = 1
SALT_BYTES = 16
KEY_BYTES = 32

# Accepted ranges when parsing, so a typo in .env cannot make every login
# allocate gigabytes or take minutes.
_MAX_N = 2**20
_MAX_R = 32
_MAX_P = 16

_B64URL = re.compile(r"[A-Za-z0-9_-]+")
_INT = re.compile(r"[0-9]{1,8}")


class PasswordHash(NamedTuple):
    n: int
    r: int
    p: int
    salt: bytes
    key: bytes


def _b64encode(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64decode(text):
    # urlsafe_b64decode silently skips characters outside the alphabet, so
    # check them first.
    if not _B64URL.fullmatch(text):
        raise ValueError("not base64url")
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def _derive(password, n, r, p, salt, length):
    # OpenSSL needs about 128 * r * (n + p + 2) bytes; hashlib's default
    # limit (32 MiB) is too small for larger n.
    maxmem = 128 * r * (n + p + 2) + 1024 * 1024
    return hashlib.scrypt(
        password.encode("utf-8"), salt=salt, n=n, r=r, p=p, maxmem=maxmem, dklen=length
    )


def hash_password(password, salt=None):
    """Return the hash string for a password, with a random salt by default."""
    if salt is None:
        salt = os.urandom(SALT_BYTES)
    key = _derive(password, N, R, P, salt, KEY_BYTES)
    return f"{SCHEME}:{N}:{R}:{P}:{_b64encode(salt)}:{_b64encode(key)}"


def parse_hash(text):
    """Parse a hash string. Raises ValueError with a short reason if malformed."""
    if not isinstance(text, str):
        raise ValueError("not a string")
    parts = text.strip().split(":")
    if len(parts) != 6:
        raise ValueError(
            "expected scrypt:<n>:<r>:<p>:<salt>:<hash> (6 fields separated by ':')"
        )
    scheme, n_text, r_text, p_text, salt_text, key_text = parts
    if scheme != SCHEME:
        raise ValueError(f"unknown scheme {scheme!r}, expected {SCHEME!r}")
    if not all(_INT.fullmatch(x) for x in (n_text, r_text, p_text)):
        raise ValueError("n, r and p must be whole numbers")
    n, r, p = int(n_text), int(r_text), int(p_text)
    if n < 2 or n > _MAX_N or n & (n - 1):
        raise ValueError(f"n must be a power of two between 2 and {_MAX_N}")
    if not 1 <= r <= _MAX_R or not 1 <= p <= _MAX_P:
        raise ValueError(f"r must be 1..{_MAX_R} and p must be 1..{_MAX_P}")
    try:
        salt = _b64decode(salt_text)
        key = _b64decode(key_text)
    except ValueError:
        raise ValueError("salt and hash must be base64url without padding") from None
    if len(salt) < SALT_BYTES:
        raise ValueError(f"salt must be at least {SALT_BYTES} bytes")
    if len(key) != KEY_BYTES:
        raise ValueError(f"hash must be {KEY_BYTES} bytes")
    return PasswordHash(n, r, p, salt, key)


def verify_password(password, parsed):
    """Check a password against a parsed hash in constant time."""
    candidate = _derive(password, parsed.n, parsed.r, parsed.p, parsed.salt, len(parsed.key))
    return hmac.compare_digest(candidate, parsed.key)
