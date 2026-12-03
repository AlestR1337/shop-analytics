"""Тесты генерации аномальных заказов."""

import random
from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import Mock

from generator.generation.anomalies import AnomalyKind, AnomalyPolicy
from generator.generation.orders import OrderGenerator
from generator.models import Product, User


_AT = datetime(2023, 1, 1, tzinfo=UTC)


def _make_generator(kind: AnomalyKind) -> OrderGenerator:
    user = User(
        user_id=1,
        city="Moscow",
        registered_at=datetime(2022, 1, 1, tzinfo=UTC),
    )

    products = [
        Product(
            product_id=1,
            name="Шампунь",
            category="Красота и уход",
            price=Decimal("590.00"),
        ),
        Product(
            product_id=2,
            name="Ноутбук",
            category="Электроника",
            price=Decimal("79990.00"),
        ),
    ]

    policy = Mock(spec=AnomalyPolicy)
    policy.strength = 1.5
    policy.decide.return_value = kind

    return OrderGenerator(
        user=user,
        products=products,
        anomaly_policy=policy,
        rng=random.Random(42),
    )


def test_bulk_order_contains_multiple_cheap_products() -> None:
    generator = _make_generator(AnomalyKind.BULK_ORDER)

    order = generator.generate(_AT, 1)

    assert order.is_anomaly
    assert order.price < Decimal("5000")
    assert order.quantity >= 5


def test_high_value_order_contains_one_expensive_product() -> None:
    generator = _make_generator(AnomalyKind.HIGH_VALUE_ORDER)

    order = generator.generate(_AT, 1)

    assert order.is_anomaly
    assert order.price >= Decimal("20000")
    assert order.quantity == 1