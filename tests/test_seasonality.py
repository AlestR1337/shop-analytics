"""Тесты суточной, недельной и годовой сезонности спроса."""

from datetime import UTC, datetime

from generator.generation.seasonality import (
    annual_factor,
    demand_factor,
    diurnal_factor,
    weekly_factor,
)


def test_diurnal_activity() -> None:
    night = datetime(2025, 1, 6, 4, tzinfo=UTC)
    afternoon = night.replace(hour=16)

    assert diurnal_factor(night) < diurnal_factor(afternoon)


def test_weekend_activity() -> None:
    weekday = datetime(2025, 1, 6, 12, tzinfo=UTC)
    weekend = datetime(2025, 1, 11, 12, tzinfo=UTC)

    assert weekly_factor(weekend) > weekly_factor(weekday)


def test_annual_seasonality() -> None:
    january = datetime(2025, 1, 15, 12, tzinfo=UTC)
    july = datetime(2025, 7, 15, 12, tzinfo=UTC)
    november = datetime(2025, 11, 15, 12, tzinfo=UTC)
    december = datetime(2025, 12, 15, 12, tzinfo=UTC)

    assert annual_factor(november) > annual_factor(january)
    assert annual_factor(december) > annual_factor(july)


def test_demand_is_reproducible() -> None:
    at = datetime(2025, 11, 15, 16, tzinfo=UTC)

    assert demand_factor(at) == demand_factor(at)


def test_demand_is_always_positive() -> None:
    for month in range(1, 13):
        for hour in range(24):
            at = datetime(2025, month, 15, hour, tzinfo=UTC)

            assert demand_factor(at) > 0