"""Тесты ClickHouseRepository с имитацией клиента ClickHouse."""

from datetime import UTC, datetime, timedelta, timezone
from decimal import Decimal
from unittest.mock import Mock

import pytest

from generator.config import ClickHouseSettings
from generator.models import Order, Product, User
from generator.repository.clickhouse import ClickHouseRepository


_AT = datetime(2025, 1, 1, 12, 0, tzinfo=UTC)


def _make_repository(monkeypatch):
    client = Mock()
    factory = Mock(return_value=client)

    monkeypatch.setattr(
        "generator.repository.clickhouse.clickhouse_connect.get_client",
        factory,
    )

    settings = ClickHouseSettings(
        _env_file=None,
        host="localhost",
        port=8123,
        database="shop",
        user="default",
        password="",
    )

    return ClickHouseRepository(settings), client, factory


def test_connection_is_lazy_and_reused(monkeypatch) -> None:
    repo, client, factory = _make_repository(monkeypatch)

    factory.assert_not_called()

    repo.ensure_schema()
    repo.ensure_schema()

    factory.assert_called_once_with(
        host="localhost",
        port=8123,
        username="default",
        password="",
    )


def test_ensure_schema_creates_database_and_tables(monkeypatch) -> None:
    repo, client, _ = _make_repository(monkeypatch)

    repo.ensure_schema()

    assert client.command.call_count == 4

    sql = "\n".join(
        call.args[0]
        for call in client.command.call_args_list
    )

    assert "CREATE DATABASE IF NOT EXISTS" in sql
    assert "CREATE TABLE IF NOT EXISTS `shop`.users" in sql
    assert "CREATE TABLE IF NOT EXISTS `shop`.products" in sql
    assert "CREATE TABLE IF NOT EXISTS `shop`.orders" in sql
    assert "ReplacingMergeTree" in sql
    assert "DateTime64(6, 'UTC')" in sql
    assert "Decimal(12, 2)" in sql
    assert "anomaly_type LowCardinality(String)" in sql
    assert "anomaly_group_id UInt64" in sql


def test_insert_catalogs_and_orders(monkeypatch) -> None:
    repo, client, _ = _make_repository(monkeypatch)

    user = User(
        user_id=1,
        city="Moscow",
        registered_at=_AT,
    )

    product = Product(
        product_id=1,
        name="Шампунь",
        category="Красота и уход",
        price=Decimal("590.00"),
    )

    order = Order(
        order_id=1,
        timestamp=_AT,
        user_id=1,
        product_id=1,
        product="Шампунь",
        category="Красота и уход",
        price=Decimal("590.00"),
        quantity=15,
        city="Moscow",
        is_anomaly=True,
        anomaly_type="bulk_order",
    )

    repo.upsert_users([user])
    repo.upsert_products([product])
    repo.insert_orders([order])

    calls = client.insert.call_args_list

    assert len(calls) == 3

    assert calls[0].args == (
        "shop.users",
        [(1, "Moscow", _AT)],
    )

    assert calls[1].args == (
        "shop.products",
        [(1, "Шампунь", "Красота и уход", Decimal("590.00"))],
    )

    assert calls[2].args == (
        "shop.orders",
        [
            (
                1,
                _AT,
                1,
                1,
                "Шампунь",
                "Красота и уход",
                Decimal("590.00"),
                15,
                "Moscow",
                1,
                "bulk_order",
                0,
            )
        ],
    )

    assert calls[2].kwargs["column_names"] == [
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


def test_empty_repository_returns_none(monkeypatch) -> None:
    repo, client, _ = _make_repository(monkeypatch)

    client.query.return_value.result_rows = [(None,)]

    assert repo.max_timestamp() is None
    assert repo.max_order_id() is None

    queries = [
        call.args[0]
        for call in client.query.call_args_list
    ]

    assert "maxOrNull(timestamp)" in queries[0]
    assert "maxOrNull(order_id)" in queries[1]


def test_max_timestamp_is_normalized_to_utc(monkeypatch) -> None:
    repo, client, _ = _make_repository(monkeypatch)

    client.query.return_value.result_rows = [
        (_AT.replace(tzinfo=None),)
    ]

    assert repo.max_timestamp() == _AT

    offset = timezone(timedelta(hours=3))

    client.query.return_value.result_rows = [
        (_AT.astimezone(offset),)
    ]

    assert repo.max_timestamp() == _AT
    assert repo.max_timestamp().tzinfo == UTC


def test_max_order_id(monkeypatch) -> None:
    repo, client, _ = _make_repository(monkeypatch)

    client.query.return_value.result_rows = [(100,)]

    assert repo.max_order_id() == 100


def test_empty_batches_do_not_open_connection(monkeypatch) -> None:
    repo, client, factory = _make_repository(monkeypatch)

    repo.upsert_users([])
    repo.upsert_products([])
    repo.insert_orders([])

    factory.assert_not_called()
    client.insert.assert_not_called()


def test_close_connection(monkeypatch) -> None:
    repo, client, factory = _make_repository(monkeypatch)

    repo.ensure_schema()
    repo.close()

    client.close.assert_called_once()

    repo.ensure_schema()

    assert factory.call_count == 2


def test_rejects_unsafe_database_name() -> None:
    settings = ClickHouseSettings(
        _env_file=None,
        database="shop; DROP TABLE orders",
    )

    with pytest.raises(ValueError):
        ClickHouseRepository(settings)