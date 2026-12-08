"""Проверки регионального спроса и постоянных предпочтений покупателей."""

import random
from collections import Counter, defaultdict
from datetime import UTC, datetime
from decimal import Decimal
from statistics import mean

from generator.generation.anomalies import AnomalyPolicy
from generator.generation.catalog import ProductCatalog
from generator.generation.orders import BatchGenerator
from generator.generation.profiles import build_customer_profile, regional_factor
from generator.models import User


_AT = datetime(2023, 1, 1, tzinfo=UTC)


def test_profile_is_reproducible_and_has_personal_preferences() -> None:
    categories = ["Электроника", "Одежда", "Спорт", "Обувь"]
    weights = dict.fromkeys(categories, 1.0)
    user = User(1, "Moscow", _AT)
    profile = build_customer_profile(user, categories, weights, 42)
    assert profile == build_customer_profile(user, categories, weights, 42)
    assert profile != build_customer_profile(User(2, "Moscow", _AT), categories, weights, 42)
    assert len(profile.favorite_categories) == 2
    assert all(weight > 0 for weight in profile.category_weights)
    assert regional_factor("Unknown city", "Одежда") == 1.0


def test_region_changes_category_weights_without_changing_customer_identity() -> None:
    categories = ["Электроника", "Спорт"]
    weights = dict.fromkeys(categories, 1.0)
    moscow = build_customer_profile(User(1, "Moscow", _AT), categories, weights, 42)
    sochi = build_customer_profile(User(1, "Sochi", _AT), categories, weights, 42)
    assert moscow.price_profile == sochi.price_profile
    assert moscow.activity_weight == sochi.activity_weight
    assert moscow.favorite_categories == sochi.favorite_categories
    assert moscow.category_weights[0] > sochi.category_weights[0]
    assert moscow.category_weights[1] < sochi.category_weights[1]


def test_generated_purchases_reflect_profiles_and_regions() -> None:
    # Одинаковое число пользователей в городах, чтобы проверить именно
    # предпочтения, а не различия в размере городских клиентских баз.
    users = [User(i, "Moscow" if i % 2 else "Sochi", _AT) for i in range(1, 501)]
    products = ProductCatalog().products()
    generator = BatchGenerator(users, products, 42, AnomalyPolicy(0, 1.5, random.Random(42)))
    profiles = generator.customer_profiles
    by_city = defaultdict(Counter)
    prices = defaultdict(list)
    favorites = Counter()
    profile_orders = Counter()
    for order in generator.generate_sequence(_AT, 30000, 120.0):
        profile = profiles[order.user_id]
        by_city[order.city][order.category] += 1
        prices[profile.price_profile].append(order.price)
        profile_orders[profile.price_profile] += 1
        if order.category in profile.favorite_categories:
            favorites[profile.price_profile] += 1

    def share(city: str, category: str) -> float:
        return by_city[city][category] / sum(by_city[city].values())

    assert share("Moscow", "Электроника") > 1.3 * share("Sochi", "Электроника")
    assert share("Sochi", "Спорт") > 1.3 * share("Moscow", "Спорт")
    assert mean(prices["premium"]) > Decimal("1.5") * mean(prices["budget"])
    for profile in profiles.values():
        assert profile.activity_weight > 0
    for tier, orders in profile_orders.items():
        assert favorites[tier] / orders > 0.22
