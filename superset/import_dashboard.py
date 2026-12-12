"""Импортирует готовый дашборд магазина при первом запуске Superset.

Подключение к ClickHouse уже создано ensure_db.py из переменных окружения.
UUID подключения заменяется только в памяти; архив не содержит пароль.
Существующий дашборд не перезаписывается.
"""

import os
from pathlib import Path
from zipfile import ZipFile

import yaml


DASHBOARD_ARCHIVE = Path("/app/assets/shop_dashboard.zip")
DATABASE_NAME = "Shop ClickHouse"


def bind_database(contents: dict[str, str], database_uuid: str) -> dict[str, str]:
    """Привязывает экспортированные датасеты к существующему подключению."""
    result = contents.copy()
    database_files = [name for name in contents if name.startswith("databases/")]

    if len(database_files) != 1:
        raise RuntimeError("В архиве ожидается одно подключение ClickHouse")

    name = database_files[0]
    config = yaml.safe_load(contents[name])

    if config["database_name"] != DATABASE_NAME:
        raise RuntimeError("Неожиданное имя подключения в архиве")

    old_uuid = str(config["uuid"])
    config["uuid"] = database_uuid
    result[name] = yaml.safe_dump(config, allow_unicode=True, sort_keys=False)

    for name, content in contents.items():
        if name.startswith("datasets/"):
            config = yaml.safe_load(content)

            if str(config["database_uuid"]) != old_uuid:
                raise RuntimeError("Датасет ссылается на неизвестное подключение")

            config["database_uuid"] = database_uuid
            result[name] = yaml.safe_dump(config, allow_unicode=True, sort_keys=False)

    return result


def ensure_dashboard() -> None:
    """Импортирует дашборд один раз через штатную команду Superset."""
    from superset import db, security_manager
    from superset.commands.dashboard.importers.v1 import ImportDashboardsCommand
    from superset.commands.importers.v1.utils import get_contents_from_bundle
    from superset.models.core import Database
    from superset.models.dashboard import Dashboard
    from superset.utils.core import override_user

    with ZipFile(DASHBOARD_ARCHIVE) as bundle:
        contents = get_contents_from_bundle(bundle)

    dashboards = [yaml.safe_load(content) for name, content in contents.items() if name.startswith("dashboards/")]

    if len(dashboards) != 1:
        raise RuntimeError("В архиве ожидается ровно один дашборд")

    dashboard_uuid = dashboards[0]["uuid"]
    existing = db.session.query(Dashboard).filter_by(uuid=dashboard_uuid).one_or_none()

    if existing is not None:
        print(f"[import_dashboard] Дашборд уже существует (ID {existing.id}); импорт пропущен.")
        return

    database = db.session.query(Database).filter_by(database_name=DATABASE_NAME).one()
    admin = security_manager.find_user(username=os.environ["SUPERSET_ADMIN_USER"])

    if admin is None:
        raise RuntimeError("Администратор Superset не найден")

    contents = bind_database(contents, str(database.uuid))

    # Импорт выполняется от имени созданного администратора без перезаписи.
    with override_user(admin):
        ImportDashboardsCommand(contents, overwrite=False).run()

    imported = db.session.query(Dashboard).filter_by(uuid=dashboard_uuid).one()
    print(f"[import_dashboard] Дашборд импортирован (ID {imported.id}, графиков: {len(imported.slices)}).")
