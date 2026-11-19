FROM python:3.13-slim AS builder

WORKDIR /app
RUN pip install --no-cache-dir uv

COPY pyproject.toml README.md ./
COPY src ./src
RUN uv pip install --system --no-cache .

FROM python:3.13-slim

WORKDIR /app
RUN useradd --create-home --shell /bin/bash appuser

COPY --from=builder /usr/local/lib/python3.13/site-packages /usr/local/lib/python3.13/site-packages
COPY --from=builder /usr/local/bin /usr/local/bin
COPY src ./src
COPY alembic.ini ./
COPY alembic ./alembic

USER appuser
EXPOSE 8000

CMD ["sh", "-c", "alembic upgrade head && uvicorn docupulse.main:app --host 0.0.0.0 --port 8000"]
