#!/usr/bin/env python3
"""Print QUIZ_PASSWORD_HASH (and optionally QUIZ_SECRET) lines for the .env file.

Usage:
    python3 services/quiz-auth/hash_password.py            # asks twice
    python3 services/quiz-auth/hash_password.py --secret   # also a new secret
    printf '%s\\n' "$PW" | python3 services/quiz-auth/hash_password.py

Runs with a plain python3: standard library only.
"""

import argparse
import getpass
import secrets
import sys

from passwords import hash_password

MIN_RECOMMENDED_LENGTH = 10


def read_password():
    """Ask twice on a terminal; otherwise read one line from stdin."""
    if sys.stdin.isatty():
        password = getpass.getpass("Password: ")
        if getpass.getpass("Repeat password: ") != password:
            sys.exit("Error: the passwords do not match.")
    else:
        password = sys.stdin.readline().rstrip("\r\n")
    if not password:
        sys.exit("Error: the password is empty.")
    return password


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Print a QUIZ_PASSWORD_HASH line for the quiz-auth .env file."
    )
    parser.add_argument(
        "--secret",
        action="store_true",
        help="also print a freshly generated QUIZ_SECRET line",
    )
    args = parser.parse_args(argv)

    password = read_password()
    if len(password) < MIN_RECOMMENDED_LENGTH:
        print(
            f"Warning: passwords shorter than {MIN_RECOMMENDED_LENGTH} characters "
            "are easy to guess.",
            file=sys.stderr,
        )
    print(f"QUIZ_PASSWORD_HASH={hash_password(password)}")
    if args.secret:
        print(f"QUIZ_SECRET={secrets.token_urlsafe(48)}")


if __name__ == "__main__":
    main()
