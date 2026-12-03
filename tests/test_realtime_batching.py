"""Тесты накопления и отправки realtime-батчей."""

import random
import threading
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from collections.abc import Callable

from generator.config import ClickHouseSettings, GeneratorSettings, Settings
from generator.generation.anomalies import AnomalyPolicy
from generator.generation.orders import BatchGenerator
from generator.models import Order, Product, User
from generator.repository.in_memory import InMemoryRepository
from generator.retry import RetryPolicy
from generator.service.generator import GeneratorService


_AT = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)


class FixedStepGenerator(BatchGenerator):
    """Генератор с фиксированным шагом для проверки механизма буферизации."""

    def next_timestamp(self, at: datetime, step_seconds: float) -> datetime:
        return at + timedelta(seconds=step_seconds)


class RecordingRepository(InMemoryRepository):
    """Хранилище, запоминающее размеры и время вставки батчей."""

    def __init__(self, clock: Callable[[], datetime]) -> None:
        super().__init__()
        self._clock = clock
        self.batches: list[list[Order]] = []
        self.insert_times: list[datetime] = []

    def insert_orders(self, orders: list[Order]) -> None:
        super().insert_orders(orders)

        self.batches.append(list(orders))
        self.insert_times.append(self._clock())


def _run_until(
    *,
    stop_after: float,
    batch_size: int,
    flush_seconds: float,
    step_seconds: float,
) -> RecordingRepository:
    """Запустить сервис с управляемыми часами."""

    now = _AT
    deadline = _AT + timedelta(seconds=stop_after)
    stop = threading.Event()

    def clock() -> datetime:
        return now

    def sleep(seconds: float) -> None:
        nonlocal now

        now += timedelta(seconds=seconds)

        if now >= deadline:
            stop.set()

    settings = Settings(
        generator=GeneratorSettings(
            _env_file=None,
            batch_size=100,
            backfill_start=_AT.isoformat(),
            backfill_step_seconds=step_seconds,
            realtime_step_seconds=step_seconds,
            realtime_batch_size=batch_size,
            realtime_flush_seconds=flush_seconds,
            annual_growth_rate=0.0,
            anomaly_probability=0.0,
        ),
        clickhouse=ClickHouseSettings(_env_file=None),
    )

    user = User(
        user_id=1,
        city="Moscow",
        registered_at=_AT - timedelta(days=30),
    )

    product = Product(
        product_id=1,
        name="Шампунь",
        category="Красота и уход",
        price=Decimal("590.00"),
    )

    policy = AnomalyPolicy(
        probability=0.0,
        strength=1.5,
        rng=random.Random(42),
    )

    generator = FixedStepGenerator(
        users=[user],
        products=[product],
        seed=42,
        anomaly_policy=policy,
    )

    repository = RecordingRepository(clock)

    service = GeneratorService(
        settings=settings,
        batch_generator=generator,
        repository=repository,
        retry=RetryPolicy(
            max_attempts=3,
            base_delay=0.0,
            max_delay=0.0,
        ),
        stop_event=stop,
        clock=clock,
        sleep=sleep,
    )

    service.run()

    return repository


def test_realtime_flushes_full_batch() -> None:
    repo = _run_until(
        stop_after=4.0,
        batch_size=3,
        flush_seconds=90.0,
        step_seconds=1.0,
    )

    # Один исторический заказ и полный realtime-батч.
    assert [len(batch) for batch in repo.batches] == [1, 3]
    assert repo.insert_times[1] == _AT + timedelta(seconds=3)


def test_realtime_flushes_partial_batch_after_timeout() -> None:
    repo = _run_until(
        stop_after=8.0,
        batch_size=10,
        flush_seconds=5.0,
        step_seconds=2.0,
    )

    # Первый realtime-заказ появляется на второй секунде,
    # батч отправляется через пять секунд после его накопления.
    assert [len(batch) for batch in repo.batches] == [1, 3]
    assert repo.insert_times[1] == _AT + timedelta(seconds=7)


def test_realtime_flushes_pending_orders_on_shutdown() -> None:
    repo = _run_until(
        stop_after=3.0,
        batch_size=10,
        flush_seconds=90.0,
        step_seconds=1.0,
    )

    assert [len(batch) for batch in repo.batches] == [1, 2]
    assert repo.insert_times[1] == _AT + timedelta(seconds=3)


def test_realtime_preserves_order_ids_and_timestamps() -> None:
    repo = _run_until(
        stop_after=8.0,
        batch_size=3,
        flush_seconds=90.0,
        step_seconds=1.0,
    )

    ids = [order.order_id for order in repo.orders]
    timestamps = [order.timestamp for order in repo.orders]

    assert ids == list(range(1, len(ids) + 1))
    assert len(set(timestamps)) == len(timestamps)
    assert timestamps == sorted(timestamps)

    for batch, inserted_at in zip(repo.batches, repo.insert_times):
        assert all(order.timestamp <= inserted_at for order in batch)