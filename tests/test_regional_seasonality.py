"""Проверки сезонного спроса категорий и локальной активности покупателей."""

import random
from collections import Counter
from datetime import UTC, datetime, timedelta
from math import isclose

from generator.generation.anomalies import AnomalyPolicy
from generator.generation.catalog import ProductCatalog
from generator.generation.orders import BatchGenerator
from generator.generation.seasonality import (
    category_factor,
    city_utc_offset,
    diurnal_factor,
    local_activity_factor,
    local_month,
    weekly_factor,
)
from generator.models import User


_MONDAY = datetime(2026, 1, 5, tzinfo=UTC)


def _generator() -> BatchGenerator:
    users = [
        User(i, "Moscow" if i % 2 else "Vladivostok", _MONDAY - timedelta(days=1000))
        for i in range(1, 501)
    ]
    return BatchGenerator(users, ProductCatalog().products(), 42, AnomalyPolicy(0, 1.5, random.Random(42)))


def test_weekdays_have_distinct_hourly_profiles() -> None:
    days = [_MONDAY + timedelta(days=i) for i in range(7)]
    assert len({weekly_factor(day) for day in days}) == 7
    profiles = [tuple(diurnal_factor(day.replace(hour=h)) for h in range(24)) for day in days]
    assert len(set(profiles)) == 7
    assert max(range(24), key=lambda h: profiles[0][h]) == 19
    assert max(range(24), key=lambda h: profiles[5][h]) == 14
    assert all(isclose(sum(profile), 0.0, abs_tol=1e-10) for profile in profiles)
    assert all(local_activity_factor(day.replace(hour=h), offset) > 0
               for day in days for h in range(24) for offset in (3, 10))


def test_city_local_calendar_and_peak_time() -> None:
    assert city_utc_offset("Moscow") == 3
    assert city_utc_offset("Vladivostok") == 10
    assert city_utc_offset("Unknown") == 0
    assert local_month(datetime(2026, 1, 31, 16, tzinfo=UTC), "Moscow") == 1
    assert local_month(datetime(2026, 1, 31, 16, tzinfo=UTC), "Vladivostok") == 2
    for city, peak_utc in (("Moscow", 16), ("Vladivostok", 9)):
        offset = city_utc_offset(city)
        peak = max(range(24), key=lambda h: local_activity_factor(_MONDAY.replace(hour=h), offset))
        assert peak == peak_utc


def test_all_catalog_categories_have_positive_seasonal_weights() -> None:
    categories = {product.category for product in ProductCatalog().products()}
    assert len(categories) == 12
    for category in categories:
        factors = [category_factor(category, month) for month in range(1, 13)]
        assert min(factors) > 0
        assert max(factors) > min(factors)
    assert category_factor("Электроника", 11) > category_factor("Электроника", 7)
    assert category_factor("Дом и сад", 5) > category_factor("Дом и сад", 11)
    assert category_factor("Книги и канцелярия", 8) > category_factor("Книги и канцелярия", 6)


def test_city_selection_changes_with_local_time() -> None:
    generator = _generator()
    morning = Counter(o.city for o in generator.generate_batch(_MONDAY.replace(hour=9), 8000))
    evening = Counter(o.city for o in generator.generate_batch(_MONDAY.replace(hour=16), 8000))
    assert morning["Vladivostok"] / morning["Moscow"] > 2 * evening["Vladivostok"] / evening["Moscow"]


def test_category_seasonality_changes_actual_purchases() -> None:
    generator = _generator()
    may = Counter(o.category for o in generator.generate_batch(datetime(2026, 5, 15, 12, tzinfo=UTC), 12000))
    november = Counter(o.category for o in generator.generate_batch(datetime(2026, 11, 15, 12, tzinfo=UTC), 12000))
    assert may["Дом и сад"] > 1.5 * november["Дом и сад"]
    assert november["Электроника"] > 1.4 * may["Электроника"]


def test_restart_with_multiple_timezones_across_month_boundary() -> None:
    start = datetime(2026, 1, 31, 16, tzinfo=UTC)
    expected = _generator().generate_sequence(start, 1000, 120.0)
    first = _generator().generate_sequence(start, 137, 120.0)
    resumed = _generator()
    resumed.set_next_order_id(first[-1].order_id + 1)
    next_at = resumed.next_timestamp(first[-1].timestamp, 120.0)
    assert first + resumed.generate_sequence(next_at, 863, 120.0) == expected
