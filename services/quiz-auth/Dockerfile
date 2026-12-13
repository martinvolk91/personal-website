# Build context: repository root (see docker-compose.yml)
#   docker build -f services/quiz-auth/Dockerfile .
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_ROOT_USER_ACTION=ignore

WORKDIR /app

COPY services/quiz-auth/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY services/quiz-auth/app.py services/quiz-auth/passwords.py \
     services/quiz-auth/wsgi.py services/quiz-auth/hash_password.py ./
COPY services/quiz-auth/templates ./templates

RUN useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin quiz
USER quiz

# Configuration comes from the environment: QUIZ_PASSWORD_HASH, QUIZ_SECRET,
# QUIZ_SESSION_DAYS (see README.md). Without the first two every login fails.
EXPOSE 8000

# Exactly ONE worker: the login rate limits are kept in this process's memory.
# Threads are fine. No access log (gunicorn's default); the app logs logins.
# --no-control-socket: gunicorn's runtime control socket (it could also change
# the worker count) is not needed, and the user has no home directory for it.
CMD ["gunicorn", "--worker-class", "gthread", "--workers", "1", "--threads", "4", "--no-control-socket", "--bind", "0.0.0.0:8000", "wsgi:app"]
