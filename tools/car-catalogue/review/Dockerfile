# Review UI for the car catalogue (stage 4). Build context: tools/car-catalogue
# (see docker-compose.review.yml). Only the review server runs here; the GPU
# stages (ingest, blur, label, export) still run from the .venv.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    CAR_CATALOGUE_DATA=/data \
    REVIEW_HOST=0.0.0.0 \
    REVIEW_PORT=8790

RUN pip install --no-cache-dir "pillow==13.0.0"

WORKDIR /app
COPY common.py classes.json ./
COPY review/ ./review/

EXPOSE 8790
CMD ["python", "review/serve.py"]
