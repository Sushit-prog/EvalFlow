FROM python:3.12-slim

WORKDIR /app

# Build deps needed only by hatchling; kept small for the runtime image.
COPY pyproject.toml README.md ./
COPY cli ./cli
COPY service ./service
COPY alembic ./alembic
COPY alembic.ini ./

RUN pip install --no-cache-dir .

EXPOSE 8000

# Migrations run before serving; DB URL comes from EVALFLOW_DATABASE_URL.
CMD ["sh", "-c", "alembic upgrade head && uvicorn service.main:app --host 0.0.0.0 --port 8000"]
