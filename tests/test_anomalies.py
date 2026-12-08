"""Тесты генерации аномальных заказов."""

import random
from collections import Counter, defaultdict
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from unittest.mock import Mock

import pytest

from generator.generation.anomalies import AnomalyKind, AnomalyPolicy
from generator.generation.metrics import normal_quantity_limit
from generator.generation.orders import BatchGenerator, OrderGenerator
from generator.models import Product, User


_AT = datetime(2023, 1, 1, tzinfo=UTC)
_PRODUCTS = [
    Product(1, "Шампунь", "Красота и уход", Decimal("590.00")),
    Product(2, "Кроссовки", "Обувь", Decimal("5990.00")),
    Product(3, "Кофемашина", "Бытовая техника", Decimal("24990.00")),
]
_USERS = [User(i, "Moscow", _AT - timedelta(days=365)) for i in range(1, 101)]


def _batch(probability: float = 0.02) -> BatchGenerator:
    policy = AnomalyPolicy(probability, 1.5, random.Random(42))
    return BatchGenerator(_USERS, _PRODUCTS, 42, policy)


@pytest.mark.parametrize("product", _PRODUCTS)
@pytest.mark.parametrize("strength", [0.0, 1.5, 3.0])
def test_bulk_quantity_exceeds_normal_limit(product: Product, strength: float) -> None:
    policy = Mock(spec=AnomalyPolicy)
    policy.strength = strength
    policy.decide.return_value = AnomalyKind.BULK_ORDER
    generator = OrderGenerator(_USERS[0], [product], policy, random.Random(42))

    for order_id in range(1, 101):
        order = generator.generate(_AT, order_id)
        assert order.is_anomaly
        assert order.anomaly_type == "bulk_order"
        assert order.anomaly_group_id == 0
        assert order.quantity > normal_quantity_limit(product)
        assert order.price == product.price


def test_normal_orders_do_not_exceed_quantity_limit() -> None:
    products = {p.product_id: p for p in _PRODUCTS}
    for order in _batch(0).generate_batch(_AT, 1000):
        assert not order.is_anomaly
        assert order.anomaly_type == ""
        assert order.anomaly_group_id == 0
        assert order.quantity <= normal_quantity_limit(products[order.product_id])


def test_frequency_anomalies_are_real_series() -> None:
    # Большой обычный шаг проверяет, что серия не зависит от интенсивности потока.
    orders = _batch(0.5).generate_sequence(_AT, 1600, 600.0)
    groups = defaultdict(list)
    products = {p.product_id: p for p in _PRODUCTS}
    for order in orders:
        assert order.price == products[order.product_id].price
        assert order.is_anomaly == bool(order.anomaly_type)
        if order.anomaly_type == "frequent_orders":
            groups[order.anomaly_group_id].append(order)
            assert order.quantity <= normal_quantity_limit(products[order.product_id])
    assert groups
    for group_id, series in groups.items():
        assert len(series) == 8
        assert len({o.user_id for o in series}) == 1
        assert [o.order_id for o in series] == list(range(group_id, group_id + 16, 2))
        assert series[-1].timestamp - series[0].timestamp <= timedelta(minutes=7)
    assert all(a.timestamp < b.timestamp for a, b in zip(orders, orders[1:]))


def test_restart_inside_frequency_series() -> None:
    expected = _batch(0.5).generate_sequence(_AT, 1600, 120.0)
    first_frequency = next(o for o in expected if o.anomaly_type == "frequent_orders")
    # Разрыв после трёх заказов серии, до её завершения.
    cut = first_frequency.order_id + 4
    first = _batch(0.5).generate_sequence(_AT, cut, 120.0)
    resumed = _batch(0.5)
    resumed.set_next_order_id(first[-1].order_id + 1)
    start = resumed.next_timestamp(first[-1].timestamp, 120.0)
    second = resumed.generate_sequence(start, len(expected) - cut, 120.0)
    assert first + second == expected


def test_anomaly_probability_and_type_distribution() -> None:
    orders = _batch().generate_sequence(_AT, 40000, 120.0)
    counts = Counter(order.anomaly_type for order in orders)
    assert (counts["bulk_order"] + counts["frequent_orders"]) / len(orders) == pytest.approx(0.02, abs=0.005)
    assert counts["bulk_order"] / len(orders) == pytest.approx(0.015, abs=0.004)
    assert counts["frequent_orders"] / len(orders) == pytest.approx(0.005, abs=0.003)
