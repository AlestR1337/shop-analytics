"""Тесты долгосрочного роста интенсивности заказов."""

import random
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest

from generator.generation.anomalies import AnomalyPolicy
from generator.generation.orders import BatchGenerator
from generator.generation.seasonality import demand_factor, growth_factor, local_activity_factor
from generator.models import Product, User


_START = datetime(2023, 1, 1, tzinfo=UTC)


def test_growth_at_start() -> None:
    assert growth_factor(_START, _START, 0.12) == 1.0


def test_growth_after_one_year() -> None:
    at = _START + timedelta(days=365.25)

    assert growth_factor(at, _START, 0.12) == pytest.approx(1.12)


def test_growth_after_three_years() -> None:
    at = _START + timedelta(days=365.25 * 3)

    assert growth_factor(at, _START, 0.12) == pytest.approx(1.12 ** 3)


def test_growth_is_disabled_when_rate_is_zero() -> None:
    at = _START + timedelta(days=1000)

    assert growth_factor(at, _START, 0.0) == 1.0


def test_growth_before_start() -> None:
    at = _START - timedelta(days=30)

    assert growth_factor(at, _START, 0.12) == 1.0


def test_invalid_growth_rate() -> None:
    with pytest.raises(ValueError):
        growth_factor(_START, _START, -0.1)


def test_growth_reduces_order_interval() -> None:
    user = User(
        user_id=1,
        city="Moscow",
        registered_at=datetime(2022, 1, 1, tzinfo=UTC),
    )

    product = Product(
        product_id=1,
        name="Шампунь",
        category="Красота и уход",
        price=Decimal("590.00"),
    )

    policy = AnomalyPolicy(
        probability=0.02,
        strength=1.5,
        rng=random.Random(42),
    )

    generator = BatchGenerator(
        users=[user],
        products=[product],
        seed=42,
        anomaly_policy=policy,
        growth_start=_START,
        annual_growth_rate=0.12,
    )

    at = _START + timedelta(days=365.25)

    next_at = generator.next_timestamp(at, 120.0)
    actual_step = (next_at - at).total_seconds()

    expected_step = 120.0 / (demand_factor(at, local_activity=local_activity_factor(at, 3)) * 1.12)

    assert actual_step == pytest.approx(expected_step, abs=0.000001)