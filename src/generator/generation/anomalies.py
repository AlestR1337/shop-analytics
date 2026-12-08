from __future__ import annotations

import enum
import random


class AnomalyKind(enum.StrEnum):
    """Типы аномалий интернет-магазина."""

    BULK_ORDER = "bulk_order"
    FREQUENT_ORDERS = "frequent_orders"


# Доля заказов с аномальной частотой среди всех аномальных заказов.
_FREQUENT_SHARE = 0.25
FREQUENT_BLOCK_SIZE = 16
FREQUENT_STEP_SECONDS = 30.0


class AnomalyPolicy:
    """Определяет, возникнет ли аномалия и какого она типа."""

    def __init__(
        self,
        probability: float,
        strength: float,
        rng: random.Random,
    ) -> None:
        self._probability = probability
        self._strength = strength
        self._rng = rng

    @property
    def strength(self) -> float:
        """Множитель силы аномалии."""
        return self._strength

    @property
    def frequent_block_probability(self) -> float:
        """Вероятность серии: половина записей блока принадлежит одному клиенту."""
        return 2.0 * self._probability * _FREQUENT_SHARE

    def decide(
        self,
        rng: random.Random | None = None,
        *,
        in_sequence: bool = False,
    ) -> AnomalyKind | None:
        """Выбирает объёмную аномалию; частотная определяется на уровне батча."""
        rng = rng if rng is not None else self._rng
        probability = self._probability
        if in_sequence:
            # Учитываем записи, уже помеченные как частотные, чтобы суммарная
            # ожидаемая доля аномалий по-прежнему равнялась probability.
            frequent = probability * _FREQUENT_SHARE
            probability = (probability - frequent) / (1.0 - frequent)

        return AnomalyKind.BULK_ORDER if rng.random() < probability else None