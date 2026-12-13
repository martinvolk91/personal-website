# Build context: repository root (see docker-compose.yml)
# python:3.11 because numpy 1.25 has no wheels for 3.12
FROM python:3.11-slim

# OPENBLAS_NUM_THREADS=1: implicit recommends disabling OpenBLAS's own thread pool
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    OPENBLAS_NUM_THREADS=1

WORKDIR /app

# implicit's compiled extensions need the OpenMP runtime, which the slim image lacks
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

COPY services/movie-recommender/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY services/movie-recommender/app.py services/movie-recommender/wsgi.py ./

# The model and movies.parquet are not baked in: they are mounted
# read-only at /app/artifacts (override with MODEL_PATH / MOVIES_PATH).
EXPOSE 8000

# One process (the model is ~80 MB in memory) with 4 threads; requests don't
# modify the model, so they can run concurrently.
CMD ["gunicorn", "--worker-class", "gthread", "--workers", "1", "--threads", "4", "--bind", "0.0.0.0:8000", "wsgi:app"]
