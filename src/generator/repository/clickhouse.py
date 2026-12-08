"""ClickHouse-реализация репозитория.

Батчевая вставка заказов одним запросом INSERT и идемпотентная
инициализация таблиц при первом запуске. Соединение создаётся
лениво и переиспользуется.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any, cast

import clickhouse_connect

from generator.config import ClickHouseSettings
from generator.models import Order, Product, User


_USERS_COLUMNS = [
    "user_id",
    "city",
    "registered_at",
]

_PRODUCTS_COLUMNS = [
    "product_id",
    "name",
    "category",
    "price",
]

_ORDERS_COLUMNS = [
    "order_id",
    "timestamp",
    "user_id",
    "product_id",
    "product",
    "category",
    "price",
    "quantity",
    "city",
    "is_anomaly",
    "anomaly_type",
    "anomaly_group_id",
]


def _as_utc(value: datetime) -> datetime:
    """Привести datetime к UTC."""
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)

    return value.astimezone(UTC)


class ClickHouseRepository:
    """Пишет данные интернет-магазина в ClickHouse."""

    def __init__(self, settings: ClickHouseSettings) -> None:
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", settings.database):
            raise ValueError("Недопустимое имя базы данных ClickHouse")

        self._settings = settings
        self._client: Any | None = None

    def _conn(self) -> Any:
        """Создать соединение при первом обращении и переиспользовать его."""
        if self._client is None:
            self._client = clickhouse_connect.get_client(
                host=self._settings.host,
                port=self._settings.port,
                username=self._settings.user,
                password=self._settings.password,
            )

        return self._client

    def ensure_schema(self) -> None:
        """Создать базу данных и таблицы, если их ещё нет."""
        db = self._settings.database
        conn = self._conn()

        conn.command(f"CREATE DATABASE IF NOT EXISTS `{db}`")

        conn.command(
            f"""
            CREATE TABLE IF NOT EXISTS `{db}`.users (
                user_id UInt32,
                city String,
                registered_at DateTime64(6, 'UTC')
            )
            ENGINE = ReplacingMergeTree
            ORDER BY user_id
            """
        )

        conn.command(
            f"""
            CREATE TABLE IF NOT EXISTS `{db}`.products (
                product_id UInt32,
                name String,
                category String,
                price Decimal(12, 2)
            )
            ENGINE = ReplacingMergeTree
            ORDER BY product_id
            """
        )

        conn.command(
            f"""
            CREATE TABLE IF NOT EXISTS `{db}`.orders (
                order_id UInt64,
                timestamp DateTime64(6, 'UTC'),
                user_id UInt32,
                product_id UInt32,
                product String,
                category String,
                price Decimal(12, 2),
                quantity UInt32,
                city String,
                is_anomaly UInt8,
                anomaly_type LowCardinality(String),
                anomaly_group_id UInt64
            )
            ENGINE = ReplacingMergeTree
            PARTITION BY toYYYYMM(timestamp)
            ORDER BY order_id
            """
        )

    def upsert_users(self, users: list[User]) -> None:
        """Вставка справочника пользователей."""
        if not users:
            return

        rows = [
            (
                user.user_id,
                user.city,
                _as_utc(user.registered_at),
            )
            for user in users
        ]

        self._conn().insert(
            f"{self._settings.database}.users",
            rows,
            column_names=_USERS_COLUMNS,
        )

    def upsert_products(self, products: list[Product]) -> None:
        """Вставка справочника товаров."""
        if not products:
            return

        rows = [
            (
                product.product_id,
                product.name,
                product.category,
                product.price,
            )
            for product in products
        ]

        self._conn().insert(
            f"{self._settings.database}.products",
            rows,
            column_names=_PRODUCTS_COLUMNS,
        )

    def insert_orders(self, orders: list[Order]) -> None:
        """Батчевая вставка заказов."""
        if not orders:
            return

        rows = [
            (
                order.order_id,
                _as_utc(order.timestamp),
                order.user_id,
                order.product_id,
                order.product,
                order.category,
                order.price,
                order.quantity,
                order.city,
                int(order.is_anomaly),
                order.anomaly_type,
                order.anomaly_group_id,
            )
            for order in orders
        ]

        self._conn().insert(
            f"{self._settings.database}.orders",
            rows,
            column_names=_ORDERS_COLUMNS,
        )

    def max_timestamp(self) -> datetime | None:
        """Получить время последнего заказа."""
        result = self._conn().query(
            f"SELECT maxOrNull(timestamp) FROM `{self._settings.database}`.orders"
        )

        value = result.result_rows[0][0]

        if value is None:
            return None

        return _as_utc(cast(datetime, value))

    def max_order_id(self) -> int | None:
        """Получить максимальный идентификатор заказа."""
        result = self._conn().query(
            f"SELECT maxOrNull(order_id) FROM `{self._settings.database}`.orders"
        )

        value = result.result_rows[0][0]

        if value is None:
            return None

        return int(value)

    def close(self) -> None:
        """Закрыть соединение с ClickHouse."""
        if self._client is not None:
            self._client.close()
            self._client = None