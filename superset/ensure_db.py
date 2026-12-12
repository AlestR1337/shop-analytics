"""Гарантирует наличие администратора, подключения ClickHouse и дашборда.

Вызывается при инициализации Superset после миграций PostgreSQL.
Идемпотентно: повторный запуск не создаёт дубликаты пользователей
и подключений к базе данных.

Использует диалект clickhouse-connect по URI clickhousedb://.
"""

import os

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

from superset import db, security_manager
from superset.app import create_app
from superset.utils.database import get_or_create_db

from import_dashboard import ensure_dashboard


def ensure_admin() -> None:
    """Создаёт администратора, если он ещё не существует."""
    username = os.environ["SUPERSET_ADMIN_USER"]

    user = security_manager.find_user(username=username)

    if user is not None:
        if not any(role.name == "Admin" for role in user.roles):
            raise RuntimeError("У существующего пользователя отсутствует роль Admin")

        print(f"[ensure_admin] Администратор '{username}' уже существует.")
        return

    role = security_manager.find_role("Admin")

    if role is None:
        raise RuntimeError("Роль Admin не найдена")

    user = security_manager.add_user(
        username=username,
        first_name="Admin",
        last_name="User",
        email=os.environ["SUPERSET_ADMIN_EMAIL"],
        role=role,
        password=os.environ["SUPERSET_ADMIN_PASSWORD"],
    )

    if not user:
        raise RuntimeError("Не удалось создать администратора Superset")

    print(f"[ensure_admin] Администратор '{username}' создан.")


def ensure_clickhouse() -> None:
    """Создаёт или обновляет подключение к ClickHouse."""
    name = "Shop ClickHouse"

    uri = URL.create(
        drivername="clickhousedb",
        username=os.environ["CLICKHOUSE_USER"],
        password=os.environ["CLICKHOUSE_PASSWORD"],
        host=os.environ["CLICKHOUSE_HOST"],
        port=int(os.environ["CLICKHOUSE_PORT"]),
        database=os.environ["CLICKHOUSE_DATABASE"],
    )

    # Проверяем подключение к ClickHouse и наличие аналитического слоя.
    engine = create_engine(uri)

    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
            connection.execute(text("SELECT count() FROM shop.mv_sales_hourly"))

        print("[ensure_db] Подключение к ClickHouse проверено.")
    finally:
        engine.dispose()

    # Используем штатный механизм Superset для хранения подключения.
    database = get_or_create_db(
        name,
        uri.render_as_string(hide_password=False),
    )

    # Разрешаем аналитические запросы в SQL Lab.
    database.expose_in_sqllab = True

    # Отключаем изменение данных через интерфейс Superset.
    database.allow_dml = False
    database.allow_ctas = False
    database.allow_cvas = False
    database.allow_run_async = False

    db.session.commit()

    print(f"[ensure_db] Подключение '{name}' готово.")


def main() -> None:
    """Инициализация пользователя, аналитического подключения и дашборда."""
    app = create_app()

    with app.app_context():
        ensure_admin()
        ensure_clickhouse()
        ensure_dashboard()

    print("[superset-init] Инициализация успешно завершена.")


if __name__ == "__main__":
    main()