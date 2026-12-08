from __future__ import annotations

import random
from calendar import monthrange
from datetime import UTC, datetime, timedelta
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


# Часовые смещения городов для моделируемого периода с 2023 года.
_CITY_UTC_OFFSETS = {
    "Moscow": 3, "Saint Petersburg": 3, "Kazan": 3, "Sochi": 3,
    "Nizhny Novgorod": 3, "Krasnodar": 3, "Rostov-on-Don": 3, "Voronezh": 3,
    "Samara": 4, "Yekaterinburg": 5, "Ufa": 5, "Perm": 5, "Chelyabinsk": 5,
    "Tyumen": 5, "Omsk": 6, "Novosibirsk": 7, "Krasnoyarsk": 7,
    "Irkutsk": 8, "Khabarovsk": 10, "Vladivostok": 10,
}

# Параметры синтетической модели, а не реальные рыночные данные.
_WEEKLY_FACTORS = (0.85, 0.90, 0.95, 1.00, 1.15, 1.25, 1.10)
_HOURLY_PROFILES = (
    (3, 2, 1, 1, 1, 2, 4, 6, 8, 10, 11, 12, 14, 14, 12, 12, 14, 17, 21, 24, 22, 18, 12, 7),
    (3, 2, 1, 1, 1, 2, 4, 6, 8, 10, 12, 14, 19, 20, 15, 13, 14, 17, 20, 22, 24, 19, 13, 7),
    (3, 2, 1, 1, 1, 2, 4, 7, 9, 11, 13, 14, 15, 15, 14, 13, 15, 19, 22, 25, 22, 17, 11, 6),
    (3, 2, 1, 1, 1, 2, 4, 7, 9, 11, 12, 14, 16, 16, 15, 15, 18, 21, 24, 25, 24, 21, 15, 8),
    (4, 2, 1, 1, 1, 2, 4, 6, 8, 10, 12, 14, 17, 18, 19, 20, 22, 25, 25, 24, 23, 21, 17, 10),
    (5, 3, 2, 1, 1, 2, 3, 5, 9, 14, 19, 23, 25, 26, 27, 26, 24, 22, 19, 17, 15, 12, 9, 7),
    (4, 2, 1, 1, 1, 2, 3, 5, 8, 12, 16, 18, 20, 21, 23, 25, 26, 27, 26, 24, 21, 16, 11, 6),
)


def _normalize_profile(values: tuple[int, ...]) -> tuple[float, ...]:
    """Центрировать почасовой профиль и ограничить отклонения диапазоном [-1, 1]."""
    average = sum(values) / len(values)
    deviations = tuple(value - average for value in values)
    scale = max(abs(value) for value in deviations)
    return tuple(value / scale for value in deviations)


_DIURNAL_PROFILES = tuple(_normalize_profile(values) for values in _HOURLY_PROFILES)

# Месячные коэффициенты предпочтений категорий (январь — декабрь).
# Они меняют состав заказов, а не независимо умножают общий объём потока.
_CATEGORY_FACTORS = {
    "Одежда": (0.8, 0.9, 1.4, 1.5, 1.1, 0.9, 0.8, 1.0, 1.5, 1.4, 1.0, 1.1),
    "Обувь": (0.7, 0.8, 1.2, 1.7, 1.5, 1.0, 0.9, 1.1, 1.6, 1.2, 0.9, 0.8),
    "Электроника": (0.8, 0.9, 1.0, 0.9, 0.9, 0.9, 0.9, 1.0, 1.0, 1.1, 1.7, 1.6),
    "Бытовая техника": (0.8, 0.9, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.0, 1.1, 1.6, 1.5),
    "Красота и уход": (0.9, 1.4, 1.5, 1.0, 1.0, 1.0, 0.9, 0.9, 1.0, 1.0, 1.1, 1.5),
    "Дом и сад": (0.7, 0.8, 1.2, 1.7, 1.8, 1.5, 1.1, 0.9, 0.9, 0.8, 0.8, 0.9),
    "Детские товары": (0.9, 0.9, 1.0, 1.0, 1.0, 1.0, 1.1, 1.6, 1.3, 1.0, 1.1, 1.7),
    "Зоотовары": (1.0, 1.0, 1.0, 1.05, 1.05, 1.0, 0.95, 0.95, 1.0, 1.0, 1.0, 1.05),
    "Аксессуары": (0.9, 1.1, 1.2, 1.0, 1.0, 1.0, 0.9, 1.0, 1.0, 1.1, 1.5, 1.6),
    "Книги и канцелярия": (0.8, 0.9, 1.0, 0.9, 0.8, 0.7, 0.9, 1.9, 1.6, 1.1, 1.0, 1.2),
    "Спорт": (1.5, 1.2, 1.0, 1.2, 1.5, 1.6, 1.6, 1.3, 1.0, 0.9, 0.8, 0.9),
    "Автотовары": (0.8, 0.8, 1.2, 1.7, 1.3, 1.0, 0.9, 0.9, 1.2, 1.7, 1.5, 0.9),
}


def city_utc_offset(city: str) -> int:
    """Смещение локального времени города; неизвестный город использует UTC."""
    return _CITY_UTC_OFFSETS.get(city, 0)


def _utc(at: datetime) -> datetime:
    return at.replace(tzinfo=UTC) if at.tzinfo is None else at.astimezone(UTC)


def local_month(at: datetime, city: str) -> int:
    """Месяц в локальном календаре покупателя."""
    return (_utc(at) + timedelta(hours=city_utc_offset(city))).month


def category_factor(category: str, month: int) -> float:
    """Множитель относительного спроса на категорию в данном месяце."""
    if not 1 <= month <= 12:
        raise ValueError("Месяц должен быть в диапазоне от 1 до 12")
    factors = _CATEGORY_FACTORS.get(category)
    return factors[month - 1] if factors is not None else 1.0


def diurnal_factor(at: datetime) -> float:
    """Суточная активность от -1 до 1 по локальному часу и дню недели."""
    profile = _DIURNAL_PROFILES[at.weekday()]
    hour = at.hour
    fraction = (at.minute * 60 + at.second + at.microsecond / 1e6) / 3600.0
    next_value = profile[hour + 1] if hour < 23 else _DIURNAL_PROFILES[(at.weekday() + 1) % 7][0]
    return profile[hour] * (1.0 - fraction) + next_value * fraction


def weekly_factor(at: datetime) -> float:
    """Индивидуальный коэффициент спроса для каждого дня недели."""
    return _WEEKLY_FACTORS[at.weekday()]


def local_activity_factor(at: datetime, offset_hours: int = 0) -> float:
    """Интенсивность заказов в часовом поясе относительно UTC."""
    local = _utc(at) + timedelta(hours=offset_hours)
    return (1.0 + 0.7 * diurnal_factor(local)) * weekly_factor(local)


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


def demand_factor(at: datetime, *, local_activity: float | None = None) -> float:
    """Общая сезонная интенсивность заказов с учётом активности регионов.

    Без переданного взвешенного коэффициента используется профиль UTC.
    Глобальные календарные колебания сохраняются в UTC.
    """
    at = _utc(at)
    daily = local_activity_factor(at) if local_activity is None else local_activity
    annual = annual_factor(at)
    variation = _daily_variation(at.date().toordinal())
    market = market_factor(at)
    return daily * annual * variation * market
