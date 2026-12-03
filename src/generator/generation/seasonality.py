from __future__ import annotations

import math
import random
from datetime import datetime
from functools import lru_cache


_MONTHLY_FACTORS = {
    1: 0.80,
    2: 0.90,
    3: 1.00,
    4: 0.98,
    5: 0.95,
    6: 0.90,
    7: 0.85,
    8: 1.00,
    9: 1.05,
    10: 1.10,
    11: 1.40,
    12: 1.50,
}


def diurnal_factor(at: datetime) -> float:
    """Суточная активность покупателей от -1 до 1."""

    hour = (
        at.hour
        + at.minute / 60.0
        + at.second / 3600.0
    )

    # Максимум в 16:00, минимум в 04:00
    return math.cos(
        2.0 * math.pi * (hour - 16.0) / 24.0
    )


def weekly_factor(at: datetime) -> float:
    """Повышенная активность в выходные."""
    if at.weekday() >= 5:
        return 1.15

    return 1.0


def annual_factor(at: datetime) -> float:
    """Годовая сезонность спроса интернет-магазина."""

    # Снижение спроса после праздников и в летний период.
    # Рост спроса во время осенних распродаж и перед Новым годом.
    return _MONTHLY_FACTORS[at.month]


@lru_cache(maxsize=4096)
def _daily_variation(day: int) -> float:
    """Воспроизводимые случайные колебания дневного спроса."""
    rng = random.Random(day)

    return rng.uniform(0.90, 1.10)


def demand_factor(at: datetime) -> float:
    """Общий коэффициент интенсивности заказов."""

    daily = 1.0 + 0.7 * diurnal_factor(at)
    weekly = weekly_factor(at)
    annual = annual_factor(at)
    variation = _daily_variation(at.date().toordinal())

    return daily * weekly * annual * variation