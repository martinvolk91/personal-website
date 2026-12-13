# quiz-auth

A tiny password login for the private car quiz under `/quiz/`. Caddy asks it
on every quiz request (`forward_auth`) whether the visitor is logged in. There
is one password and no user accounts. The login page is in German.

- `GET /quiz/login`: login page ("Autoquiz"). Redirects to `/quiz/` if the
  visitor is already logged in.
- `POST /quiz/login`: checks the password. If it is right, it sets the session
  cookie and answers 303 to `next` (only a safe local `/quiz/...` path) or to
  `/quiz/`. If it is wrong, the page comes back with "Falsches Passwort." and
  status 401.
- `GET` or `POST /quiz/logout`: clears the cookie and answers 303 to
  `/quiz/login?abgemeldet=1`.
- `GET /verify`: the `forward_auth` endpoint, described below.
- `GET /healthz`: `{"status":"ok","configured":true|false}`

Every response has `Cache-Control: no-store`. HTML responses also get
`X-Frame-Options: DENY`, a strict `Content-Security-Policy` and
`Referrer-Policy: no-referrer`.

## Files

| File | Purpose |
| --- | --- |
| `app.py` | Flask app (`create_app()`) |
| `wsgi.py` | gunicorn entry point (`wsgi:app`) |
| `passwords.py` | scrypt hashing, standard library only |
| `hash_password.py` | CLI that prints the `.env` lines |
| `templates/login.html` | login page with inline CSS and no JavaScript |
| `tests/` | pytest tests |

## Environment variables

| Variable | Required | Meaning |
| --- | --- | --- |
| `QUIZ_PASSWORD_HASH` | yes | `scrypt:<n>:<r>:<p>:<salt_b64url>:<hash_b64url>`, made with `hash_password.py`. It contains no `$`, so Compose leaves it alone in `.env`. |
| `QUIZ_SECRET` | yes | At least 32 characters. Used to sign session cookies. |
| `QUIZ_SESSION_DAYS` | no | How long a login lasts, in days (default 60, allowed 1 to 3650). |

**Fail closed:** if `QUIZ_PASSWORD_HASH` or `QUIZ_SECRET` is missing or
malformed, the service still starts but logs a warning, and then:
- every login fails with "Der Zugang ist noch nicht eingerichtet." (status 503)
- `/verify` denies every request
- `/healthz` reports `"configured":false`

## Making the hash and the secret

`hash_password.py` needs only the Python standard library, so you can run it
with any `python3`, for example on the server:

```sh
python3 services/quiz-auth/hash_password.py --secret
# Password: ...
# Repeat password: ...
# QUIZ_PASSWORD_HASH=scrypt:16384:8:1:...
# QUIZ_SECRET=...
```

On a terminal it asks for the password twice. Otherwise it reads one line from
stdin, such as `printf '%s\n' "$PW" | python3 hash_password.py`. Leave out
`--secret` to get only the hash. The script is also in the image:
`docker compose run --rm quiz-auth python hash_password.py --secret`.

Paste both lines into the repository's `.env` without quotes. The secret stays
the same from then on.

## Changing the password

1. Run `python3 services/quiz-auth/hash_password.py` and replace the
   `QUIZ_PASSWORD_HASH=` line in `.env`.
2. Run `docker compose up -d quiz-auth`. This recreates the container with
   the new value.

The cookie signing key is derived from `QUIZ_SECRET` *and* the password hash.
So a new password (or a new secret) logs everyone out right away. Restarting
with the same values keeps existing sessions valid.

## Session cookie

The cookie `quiz_session` has `Path=/quiz`, `HttpOnly`, `SameSite=Lax` and
`Max-Age` of `QUIZ_SESSION_DAYS` days. `Secure` is added when Caddy sends
`X-Forwarded-Proto: https`. It uses Lax rather than Strict because the link is
opened from a messenger, and with Strict that first visit would arrive without
the cookie.

The value is stateless: `v1.<expiry unix time>.<HMAC-SHA256>`. The server
checks it with `hmac.compare_digest`. It also rejects expired cookies and
cookies whose expiry is further away than a fresh login would set.

## Rate limits

The limits are kept in memory, behind a lock:
- **Per client IP:** 5 failed logins within 15 minutes block that IP for 15
  minutes (429, "Zu viele Versuche. Bitte versuche es in 15 Minuten noch
  einmal.", with `Retry-After`). While an IP is blocked, its password
  attempts are not even checked.
- **Global brake:** more than 50 failed logins within 15 minutes, from all IPs
  together, pause every login (429) until older failures leave the window.
- A successful login clears that IP's failure counter.

The client IP is the first `X-Forwarded-For` value, which Caddy overwrites
with the real client address.

**gunicorn must run with ONE worker** (threads are fine). With more workers
each process counts separately, and a restart resets the counters. The
Dockerfile runs:

```
gunicorn --worker-class gthread --workers 1 --threads 4 --no-control-socket --bind 0.0.0.0:8000 wsgi:app
```

Access logs are off. The app logs each login success and failure with the
client IP, and never the password.

## Caddy contract

- `/quiz/login` and `/quiz/logout` are reverse-proxied to `quiz-auth:8000`
  with the path unchanged. Use `handle`, not `handle_path`.
- Every other `/quiz/*` request goes through
  `forward_auth quiz-auth:8000 { uri /verify }`. Caddy sends `GET /verify`
  with the original headers (including `Cookie`) plus `X-Forwarded-Method`,
  `X-Forwarded-Uri`, `X-Forwarded-Proto`, `X-Forwarded-Host` and
  `X-Forwarded-For`. `/verify` answers:
  - **204** if the session cookie is valid. Caddy then serves the request.
  - **302** to `/quiz/login?next=<url-encoded X-Forwarded-Uri>` if the original
    method is GET or HEAD and `Accept` contains `text/html`. `next` is added
    only for a safe `/quiz/` path, and never for login or logout.
  - **401** `{"error":"Nicht angemeldet"}` otherwise (fetch/XHR, POST, ...).
  - Caddy passes any non-2xx answer straight to the browser.
- Only Caddy can reach the service. Do not publish port 8000, and do not route
  `/verify` or `/healthz` publicly.

An example of the matching Caddyfile part:

```caddyfile
redir /quiz /quiz/
handle /quiz/login {
	reverse_proxy quiz-auth:8000
}
handle /quiz/logout {
	reverse_proxy quiz-auth:8000
}
handle /quiz/* {
	forward_auth quiz-auth:8000 {
		uri /verify
	}
	# ... serve the quiz
}
```

Here is a matching Compose service. The build context is the repository
root, like the other services:

```yaml
quiz-auth:
  build:
    context: .
    dockerfile: services/quiz-auth/Dockerfile
  environment:
    QUIZ_PASSWORD_HASH: ${QUIZ_PASSWORD_HASH:-}
    QUIZ_SECRET: ${QUIZ_SECRET:-}
    QUIZ_SESSION_DAYS: ${QUIZ_SESSION_DAYS:-60}
  restart: unless-stopped
```

## Health check

The image has no `HEALTHCHECK`. The deploy script can run:

```sh
docker compose exec -T quiz-auth python -c "import json, urllib.request; r = json.load(urllib.request.urlopen('http://127.0.0.1:8000/healthz', timeout=5)); print(r); raise SystemExit(0 if r['configured'] else 1)"
```

## Development

```sh
cd services/quiz-auth
python3 -m venv .venv          # .venv/ is gitignored
.venv/bin/pip install -r requirements-dev.txt
.venv/bin/pytest
```

Build the image from the repository root:

```sh
docker build -f services/quiz-auth/Dockerfile -t quiz-auth .
```
