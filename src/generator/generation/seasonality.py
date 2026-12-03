from __future__ import annotations

import math
import random
from calendar import monthrange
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

    hour = at.hour + at.minute / 60.0 + at.second / 3600.0

    # Максимум в 16:00, минимум в 04:00
    return math.cos(2.0 * math.pi * (hour - 16.0) / 24.0)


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


def growth_factor(at: datetime, start: datetime, annual_rate: float) -> float:
    """Долгосрочный рост интенсивности покупок относительно начала истории."""

    if not 0.0 <= annual_rate <= 1.0:
        raise ValueError("Годовой темп роста должен находиться в диапазоне от 0 до 1")

    # Дробное количество лет обеспечивает плавный рост без скачков.
    elapsed_seconds = max(0.0, (at - start).total_seconds())
    elapsed_years = elapsed_seconds / (365.25 * 24.0 * 3600.0)

    return (1.0 + annual_rate) ** elapsed_years


@lru_cache(maxsize=4096)
def _daily_variation(day: int) -> float:
    """Воспроизводимые случайные колебания дневного спроса."""
    rng = random.Random(day)

    return rng.uniform(0.90, 1.10)


@lru_cache(maxsize=256)
def _monthly_variation(year: int, month: int) -> float:
    """Воспроизводимый коэффициент среднесрочных изменений спроса."""

    # Каждый месяц каждого года получает собственный коэффициент.
    rng = random.Random(f"shop-demand:{year}:{month}")

    return rng.uniform(0.75, 1.25)


@lru_cache(maxsize=4096)
def _market_variation(day: int) -> float:
    """Плавное изменение спроса между соседними месяцами."""

    at = datetime.fromordinal(day)

    year = at.year
    month = at.month

    if month == 12:
        next_year = year + 1
        next_month = 1
    else:
        next_year = year
        next_month = month + 1

    current_factor = _monthly_variation(year, month)
    next_factor = _monthly_variation(next_year, next_month)

    days_in_month = monthrange(year, month)[1]
    progress = (at.day - 1) / days_in_month

    # Линейная интерполяция исключает резкий скачок
    # дополнительного коэффициента на границе месяцев.
    return current_factor * (1.0 - progress) + next_factor * progress


def market_factor(at: datetime) -> float:
    """Среднесрочные колебания покупательского спроса."""

    return _market_variation(at.date().toordinal())


def demand_factor(at: datetime) -> float:
    """Общий коэффициент сезонной интенсивности заказов."""

    daily = 1.0 + 0.7 * diurnal_factor(at)
    weekly = weekly_factor(at)
    annual = annual_factor(at)
    variation = _daily_variation(at.date().toordinal())
    market = market_factor(at)

    return daily * weekly * annual * variation * market