# Superset с драйвером ClickHouse и PostgreSQL.
FROM apache/superset:6.0.0
# Устанавливаем драйверы в виртуальное окружение Superset (/app/.venv).
# clickhouse-connect несёт собственный SQLAlchemy-диалект clickhousedb://.
# psycopg2-binary используется для подключения к БД метаданных PostgreSQL.
# redis используется для кэширования результатов запросов и фильтров.

USER root

RUN /app/.venv/bin/python -m pip --version >/dev/null 2>&1 || true
RUN uv pip install --python /app/.venv/bin/python \
        "clickhouse-connect>=0.8.0,<1.0" \
        "psycopg2-binary>=2.9,<3.0" \
        "redis>=4.6,<6.0"
# Конфигурация Superset и автоматическая инициализация подключения.
COPY --chown=superset:superset superset_config.py /app/pythonpath/superset_config.py
COPY --chown=superset:superset ensure_db.py /app/ensure_db.py

# Исправление подписей горизонтальных диаграмм с накоплением.
COPY patch_frontend.py /app/patch_frontend.py
RUN /app/.venv/bin/python /app/patch_frontend.py

# Готовый дашборд и его автоматический импорт при инициализации.
COPY --chown=superset:superset import_dashboard.py /app/import_dashboard.py
COPY --chown=superset:superset assets/shop_dashboard.zip /app/assets/shop_dashboard.zip

ENV SUPERSET_CONFIG_PATH=/app/pythonpath/superset_config.py \
    SUPERSET_LOAD_EXAMPLES=no

USER superset

EXPOSE 8088

CMD ["/app/docker/entrypoints/run-server.sh"]