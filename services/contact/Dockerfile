# Build context: repository root (see docker-compose.yml)
FROM python:3.11-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY services/contact/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY services/contact/app.py services/contact/wsgi.py ./

# MAIL_USERNAME, MAIL_PASSWORD and CONTACT_RECIPIENT come from the environment
EXPOSE 8000

CMD ["gunicorn", "--workers", "1", "--bind", "0.0.0.0:8000", "wsgi:app"]
