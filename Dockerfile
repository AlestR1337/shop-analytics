# Генератор данных — образ приложения.
FROM python:3.12-slim

WORKDIR /app

ENV PYTHONPATH=/app/src \
    PYTHONUNBUFFERED=1

# Зависимости проекта (см. pyproject.toml).
COPY pyproject.toml ./
COPY src ./src

RUN pip install --no-cache-dir \
        "clickhouse-connect>=0.8.0" \
        "pydantic-settings>=2.6.0"

# Точка входа генератора.
CMD ["python", "-m", "generator.cli", "--repository", "clickhouse"]