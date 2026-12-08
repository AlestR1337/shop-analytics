"""Воспроизводимые профили покупателей и региональные предпочтения.

Коэффициенты описывают синтетический магазин, а не реальную статистику городов.
Профиль пользователя постоянен при одинаковых seed и справочнике.
"""

from __future__ import annotations

import random
from bisect import bisect_left
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from itertools import accumulate

from generator.models import User


PRICE_PROFILES = ("budget", "standard", "premium")

# Частота покупок и ценовые предпочтения связаны, но не тождественны.
_ACTIVITY_WEIGHTS = {
    "budget": (72, 25, 3),
    "standard": (56, 34, 10),
    "premium": (40, 35, 25),
}

_PROFILE_CATEGORY_FACTORS = {
    "budget": {
        "Одежда": 1.25, "Красота и уход": 1.35, "Книги и канцелярия": 1.25,
        "Электроника": 0.65, "Бытовая техника": 0.65, "Аксессуары": 0.85,
    },
    "standard": {
        "Дом и сад": 1.2, "Детские товары": 1.2, "Зоотовары": 1.15,
    },
    "premium": {
        "Электроника": 1.75, "Бытовая техника": 1.55, "Аксессуары": 1.45,
        "Спорт": 1.2, "Красота и уход": 0.8, "Книги и канцелярия": 0.75,
    },
}

# Коэффициенты относительного спроса по категориям для каждого города.
_CITY_CATEGORY_FACTORS = {
    "Moscow": {"Электроника": 1.9, "Аксессуары": 1.7, "Автотовары": 0.75},
    "Saint Petersburg": {"Одежда": 1.6, "Книги и канцелярия": 1.9, "Автотовары": 0.7},
    "Novosibirsk": {"Одежда": 1.55, "Бытовая техника": 1.8, "Спорт": 0.8},
    "Yekaterinburg": {"Автотовары": 1.8, "Электроника": 1.45, "Детские товары": 0.8},
    "Kazan": {"Детские товары": 1.85, "Одежда": 1.5, "Электроника": 0.8},
    "Nizhny Novgorod": {"Дом и сад": 1.8, "Автотовары": 1.5, "Аксессуары": 0.8},
    "Krasnodar": {"Дом и сад": 1.85, "Спорт": 1.65, "Бытовая техника": 0.8},
    "Chelyabinsk": {"Автотовары": 1.85, "Бытовая техника": 1.45, "Аксессуары": 0.75},
    "Samara": {"Зоотовары": 1.75, "Автотовары": 1.55, "Электроника": 0.8},
    "Ufa": {"Детские товары": 1.75, "Красота и уход": 1.55, "Спорт": 0.8},
    "Rostov-on-Don": {"Обувь": 1.65, "Дом и сад": 1.7, "Электроника": 0.8},
    "Krasnoyarsk": {"Спорт": 1.8, "Одежда": 1.5, "Аксессуары": 0.8},
    "Omsk": {"Бытовая техника": 1.7, "Дом и сад": 1.55, "Аксессуары": 0.75},
    "Voronezh": {"Книги и канцелярия": 1.75, "Детские товары": 1.6, "Автотовары": 0.8},
    "Perm": {"Зоотовары": 1.75, "Дом и сад": 1.55, "Обувь": 0.8},
    "Tyumen": {"Бытовая техника": 1.7, "Красота и уход": 1.5, "Книги и канцелярия": 0.8},
    "Irkutsk": {"Спорт": 1.8, "Обувь": 1.5, "Аксессуары": 0.8},
    "Vladivostok": {"Автотовары": 2.1, "Электроника": 1.65, "Книги и канцелярия": 0.75},
    "Khabarovsk": {"Электроника": 1.65, "Зоотовары": 1.5, "Красота и уход": 0.8},
    "Sochi": {"Спорт": 2.1, "Обувь": 1.7, "Бытовая техника": 0.65},
}

_PRICE_FACTORS = {
    "budget": (2.0, 0.9, 0.32),
    "standard": (1.0, 1.0, 1.0),
    "premium": (0.45, 1.15, 3.2),
}


@dataclass(frozen=True, slots=True)
class CustomerProfile:
    """Постоянные характеристики спроса одного покупателя."""

    price_profile: str
    activity_weight: float
    favorite_categories: tuple[str, ...]
    category_weights: tuple[float, ...]
    category_cum_weights: tuple[float, ...]


def regional_factor(city: str, category: str) -> float:
    """Коэффициент регионального спроса; неизвестные города нейтральны."""
    return _CITY_CATEGORY_FACTORS.get(city, {}).get(category, 1.0)


def build_customer_profile(
    user: User,
    categories: Sequence[str],
    base_category_weights: Mapping[str, float],
    seed: int,
) -> CustomerProfile:
    """Профиль определяется по seed и ID, а не порядком вызовов генератора."""
    if not categories:
        raise ValueError("Список категорий пуст")

    rng = random.Random(f"{seed}:customer-profile:{user.user_id}")
    price_profile = rng.choices(PRICE_PROFILES, weights=(40, 45, 15), k=1)[0]
    activity = rng.choices((1, 3, 8), weights=_ACTIVITY_WEIGHTS[price_profile], k=1)[0]
    activity_weight = activity * rng.uniform(0.85, 1.15)

    # Предпочтения клиента постоянны, но не исключают покупки в других категориях.
    favorites = tuple(rng.sample(sorted(categories), k=min(2, len(categories))))
    individual_factors = {category: rng.uniform(0.8, 1.2) for category in sorted(categories)}
    weights = tuple(
        base_category_weights.get(category, 1.0)
        * regional_factor(user.city, category)
        * _PROFILE_CATEGORY_FACTORS[price_profile].get(category, 1.0)
        * individual_factors[category]
        * (2.2 if category in favorites else 1.0)
        for category in categories
    )

    return CustomerProfile(
        price_profile=price_profile,
        activity_weight=activity_weight,
        favorite_categories=favorites,
        category_weights=weights,
        category_cum_weights=tuple(accumulate(weights)),
    )


def price_preference_factor(
    profile: str, price: Decimal, sorted_prices: Sequence[Decimal],
) -> float:
    """Относительная цена внутри категории, одинаковая цена — одинаковый вес.

    Например, премиальный покупатель предпочитает дорогие товары не только
    в электронике, но и внутри категории обуви или книг.
    """
    if len(sorted_prices) <= 1:
        return 1.0
    rank = bisect_left(sorted_prices, price) / (len(sorted_prices) - 1)
    tier = min(2, int(rank * 3))
    return _PRICE_FACTORS[profile][tier]
