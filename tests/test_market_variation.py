"""Тесты среднесрочных колебаний покупательского спроса."""

from datetime import UTC, datetime, timedelta

from generator.generation.seasonality import market_factor


def test_market_factor_is_reproducible() -> None:
    at = datetime(2023, 5, 15, tzinfo=UTC)

    first = market_factor(at)
    second = market_factor(at)

    assert first == second


def test_market_factor_bounds() -> None:
    start = datetime(2023, 1, 1, tzinfo=UTC)

    for offset in range(365 * 4):
        at = start + timedelta(days=offset)

        assert 0.75 <= market_factor(at) <= 1.25


def test_market_factor_differs_between_years() -> None:
    first = datetime(2023, 5, 15, tzinfo=UTC)
    second = datetime(2024, 5, 15, tzinfo=UTC)

    assert market_factor(first) != market_factor(second)


def test_market_factor_changes_smoothly() -> None:
    start = datetime(2023, 1, 1, tzinfo=UTC)

    for offset in range(365 * 4):
        at = start + timedelta(days=offset)
        next_at = at + timedelta(days=1)

        difference = abs(market_factor(next_at) - market_factor(at))

        assert difference <= 0.02