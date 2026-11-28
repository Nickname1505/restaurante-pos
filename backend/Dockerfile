FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY alembic.ini ./
COPY alembic ./alembic
COPY app ./app

RUN useradd --create-home pos

FROM base AS tests
COPY pyproject.toml ./
COPY tests ./tests
RUN pip install --no-cache-dir 'httpx>=0.28,<1' 'pytest>=8.3,<9'
USER pos
CMD ["python", "-m", "pytest", "-q", "-p", "no:cacheprovider"]

FROM base AS production
USER pos
EXPOSE 8000
# Bind interno del contenedor. Compose publica exclusivamente en 127.0.0.1.
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-proxy-headers"]
