"""Тесты in-memory реализации репозитория."""

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from generator.models import User, Product, Order
from generator.repository import InMemoryRepository


_AT = datetime(2025, 1, 1, tzinfo=UTC)


def test_empty_repository() -> None:
    repo = InMemoryRepository()
    repo.ensure_schema()

    assert repo.max_timestamp() is None
    assert repo.max_order_id() is None


def test_upsert_users() -> None:
    repo = InMemoryRepository()

    user = User(
        user_id=1,
        city="Moscow",
        registered_at=_AT - timedelta(days=30),
    )

    repo.upsert_users([user])
    repo.upsert_users([replace(user, city="Kazan")])

    assert len(repo.users) == 1
    assert repo.users[0].city == "Kazan"


def test_upsert_products() -> None:
    repo = InMemoryRepository()

    product = Product(
        product_id=1,
        name="Шампунь",
        category="Красота и уход",
        price=Decimal("350.00"),
    )

    repo.upsert_products([product])
    repo.upsert_products([replace(product, price=Decimal("400.00"))])

    assert len(repo.products) == 1
    assert repo.products[0].price == Decimal("400.00")


def test_insert_orders() -> None:
    repo = InMemoryRepository()

    order = Order(
        order_id=1,
        timestamp=_AT,
        user_id=1,
        product_id=1,
        product="Шампунь",
        category="Красота и уход",
        price=Decimal("400.00"),
        quantity=2,
        city="Moscow",
    )

    second = replace(
        order,
        order_id=2,
        timestamp=_AT + timedelta(minutes=10),
    )

    repo.insert_orders([order])
    repo.insert_orders([second])

    assert len(repo.orders) == 2
    assert repo.max_timestamp() == second.timestamp
    assert repo.max_order_id() == 2