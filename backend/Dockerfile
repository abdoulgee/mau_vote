FROM python:3.13-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY pyproject.toml ./
COPY app ./app
RUN pip install .

COPY alembic.ini ./
COPY migrations ./migrations

RUN useradd --system --uid 10001 --no-create-home mauvote \
    && mkdir -p /app/media && chown mauvote /app/media
USER mauvote

EXPOSE 8000

# --proxy-headers trusts X-Forwarded-For from any peer. That is safe only
# because this container is reachable solely from Nginx on the internal
# Docker network; never publish port 8000.
CMD ["uvicorn", "app.asgi:app", "--host", "0.0.0.0", "--port", "8000", \
     "--workers", "4", "--proxy-headers", "--forwarded-allow-ips", "*", "--no-access-log"]
