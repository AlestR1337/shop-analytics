"""Конфигурация Apache Superset для платформы Shop Analytics.

PostgreSQL используется для хранения метаданных Superset:
пользователей, подключений к БД, датасетов, графиков и дашбордов.

Redis используется для кэширования результатов запросов,
состояния фильтров и параметров визуализаций.
"""

import os

from sqlalchemy.engine import URL


# --- Безопасность -----------------------------------------------------------

SECRET_KEY = os.environ["SUPERSET_SECRET_KEY"]

WTF_CSRF_ENABLED = True


# --- Метаданные Superset ----------------------------------------------------

SQLALCHEMY_DATABASE_URI = URL.create(
    drivername="postgresql+psycopg2",
    username=os.environ["POSTGRES_USER"],
    password=os.environ["POSTGRES_PASSWORD"],
    host="postgres",
    port=5432,
    database=os.environ["POSTGRES_DB"],
).render_as_string(hide_password=False)

SQLALCHEMY_TRACK_MODIFICATIONS = False


# --- Кэширование через Redis ------------------------------------------------

REDIS_URL = os.environ.get("REDIS_URL", "redis://redis:6379/0")


def redis_cache(prefix: str, timeout: int) -> dict:
    """Создаёт конфигурацию Redis-кэша с отдельным префиксом ключей."""
    return {
        "CACHE_TYPE": "RedisCache",
        "CACHE_DEFAULT_TIMEOUT": timeout,
        "CACHE_KEY_PREFIX": prefix,
        "CACHE_REDIS_URL": REDIS_URL,
    }


# Кэш метаданных.
CACHE_CONFIG = redis_cache("shop_metadata_", 300)

# Кэш результатов запросов для графиков.
DATA_CACHE_CONFIG = redis_cache("shop_data_", 30)

# Состояние интерактивных фильтров дашборда.
FILTER_STATE_CACHE_CONFIG = redis_cache("shop_filters_", 86400)

# Параметры построения визуализаций.
EXPLORE_FORM_DATA_CACHE_CONFIG = redis_cache("shop_explore_", 86400)


# --- Настройки интерфейса и запросов ----------------------------------------

APP_NAME = "Shop Analytics"

ROW_LIMIT = 10000
SQLLAB_TIMEOUT = 60
SUPERSET_WEBSERVER_TIMEOUT = 60


# --- Дополнительные возможности --------------------------------------------

FEATURE_FLAGS = {
    "ALERT_REPORTS": False,
    "GLOBAL_ASYNC_QUERIES": False,
    "THUMBNAILS": False,
    "ENABLE_JAVASCRIPT_CONTROLS": False,
    # Динамическая сегментация: фильтры применяются до агрегации.
    # Только для доверенных редакторов локальной платформы.
    "ENABLE_TEMPLATE_PROCESSING": True,
}

# --- Цветовые палитры -------------------------------------------------------

EXTRA_CATEGORICAL_COLOR_SCHEMES = [
    {
        "id": "shopMapTeal",
        "label": "Shop Analytics — Map",
        "description": "Единый цвет для всех графиков",
        "isDefault": False,
        "colors": ["#007A87"] * 32,
    },
]