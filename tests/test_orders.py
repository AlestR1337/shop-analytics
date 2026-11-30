"""Тесты воспроизводимости генерации заказов."""

import random
from datetime import UTC, datetime

from generator.generation.anomalies import AnomalyPolicy
from generator.generation.catalog import ProductCatalog, UserCatalog
from generator.generation.orders import BatchGenerator


_AT = datetime(2025, 1, 1, tzinfo=UTC)


def _make_generator() -> BatchGenerator:
    users = UserCatalog(
        cities=["Moscow", "Kazan"],
        count=100,
        seed=42,
        as_of=_AT,
    ).users()

    products = ProductCatalog().products()

    policy = AnomalyPolicy(
        probability=0.25,
        strength=3.0,
        rng=random.Random(42),
    )

    return BatchGenerator(users, products, 42, policy)


def test_generation_is_reproducible_after_restart() -> None:
    generator = _make_generator()

    # Непрерывная генерация.
    expected = generator.generate_sequence(_AT, 200, 600.0)

    # Первая часть последовательности.
    first_generator = _make_generator()
    first = first_generator.generate_sequence(_AT, 100, 600.0)

    # Новый экземпляр продолжает генерацию с последнего заказа.
    second_generator = _make_generator()
    second_generator.set_next_order_id(first[-1].order_id + 1)

    next_ts = second_generator.next_timestamp(
        first[-1].timestamp, 600.0
    )

    second = second_generator.generate_sequence(next_ts, 100, 600.0)

    assert first + second == expected


def test_restarted_generator_does_not_repeat_purchases() -> None:
    first_generator = _make_generator()
    first = first_generator.generate_batch(_AT, 100)

    second_generator = _make_generator()
    second_generator.set_next_order_id(101)
    second = second_generator.generate_batch(_AT, 100)

    first_purchases = [
        (o.user_id, o.product_id, o.quantity, o.is_anomaly)
        for o in first
    ]

    second_purchases = [
        (o.user_id, o.product_id, o.quantity, o.is_anomaly)
        for o in second
    ]

    assert first_purchases != second_purchases