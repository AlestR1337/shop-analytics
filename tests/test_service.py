"""Тесты сервиса генерации: бэкфилл, realtime, остановка, обработка отказов БД."""

import random
import threading
from datetime import UTC, datetime, timedelta

from generator.config import ClickHouseSettings, GeneratorSettings, Settings
from generator.generation.anomalies import AnomalyPolicy
from generator.generation.catalog import ProductCatalog, UserCatalog
from generator.generation.orders import BatchGenerator
from generator.generation.seasonality import demand_factor
from generator.models import Order
from generator.repository.in_memory import InMemoryRepository
from generator.retry import RetryPolicy
from generator.service.generator import GeneratorService


_AT = datetime(2025, 1, 1, 12, 0, 0, tzinfo=UTC)


class AdvancingClock:
    """Управляемые часы для тестирования realtime-фазы."""

    def __init__(self, start: datetime) -> None:
        self._t = start

    def __call__(self) -> datetime:
        return self._t

    def sleep(self, seconds: float) -> None:
        self._t += timedelta(seconds=seconds)


def _make_settings(batch_size: int = 10) -> Settings:
    generator = GeneratorSettings(
        _env_file=None,
        batch_size=batch_size,
        backfill_start=_AT.isoformat(),
        backfill_step_seconds=60.0,
        realtime_step_seconds=60.0,
        cities="Moscow,Sochi",
        user_count=20,
        seed=42,
        anomaly_probability=0.0,
    )

    return Settings(
        generator=generator,
        clickhouse=ClickHouseSettings(_env_file=None),
    )


def _make_service(
    settings: Settings,
    repo: InMemoryRepository,
    stop_event: threading.Event,
    clock=None,
    sleep=None,
) -> GeneratorService:
    g = settings.generator

    users = UserCatalog(
        cities=g.city_list,
        count=g.user_count,
        seed=g.seed,
        as_of=g.backfill_start_dt,
    ).users()

    products = ProductCatalog().products()

    policy = AnomalyPolicy(
        probability=g.anomaly_probability,
        strength=g.anomaly_strength,
        rng=random.Random(g.seed),
    )

    batch_generator = BatchGenerator(users, products, g.seed, policy)

    retry = RetryPolicy(
        max_attempts=3, base_delay=0.0, max_delay=0.0
    )

    return GeneratorService(
        settings=settings,
        batch_generator=batch_generator,
        repository=repo,
        retry=retry,
        stop_event=stop_event,
        clock=clock or (lambda: _AT + timedelta(hours=1)),
        sleep=sleep or (lambda _: None),
    )


def test_run_once_writes_catalogs_and_one_batch() -> None:
    settings = _make_settings()
    repo = InMemoryRepository()

    _make_service(settings, repo, threading.Event()).run_once()

    assert len(repo.users) == 20
    assert len(repo.products) == 300
    assert len(repo.orders) == 10
    assert repo.orders[0].timestamp == _AT
    assert repo.max_order_id() == 10


def test_run_with_already_set_stop_writes_no_orders() -> None:
    settings = _make_settings()
    repo = InMemoryRepository()

    stop = threading.Event()
    stop.set()

    _make_service(settings, repo, stop).run()

    assert len(repo.users) == 20
    assert len(repo.products) == 300
    assert len(repo.orders) == 0


def test_backfill_resumes_without_duplicates() -> None:
    settings = _make_settings()
    repo = InMemoryRepository()

    _make_service(settings, repo, threading.Event()).run_once()

    first = list(repo.orders)

    # Новый экземпляр генератора продолжает работу с сохранёнными данными.
    _make_service(settings, repo, threading.Event()).run_once()

    assert len(repo.orders) == 20
    assert repo.orders[:10] == first
    assert repo.orders[10].timestamp > first[-1].timestamp

    ids = [order.order_id for order in repo.orders]
    timestamps = [order.timestamp for order in repo.orders]

    assert ids == list(range(1, 21))
    assert len(set(timestamps)) == 20
    assert timestamps == sorted(timestamps)


def test_backfill_does_not_generate_future_orders() -> None:
    settings = _make_settings(batch_size=100)
    repo = InMemoryRepository()

    now = _AT + timedelta(minutes=2)

    service = _make_service(
        settings, repo, threading.Event(), clock=lambda: now
    )

    service.run_once()

    assert 0 < len(repo.orders) < 100
    assert repo.max_timestamp() <= now


def test_orders_match_catalogs() -> None:
    settings = _make_settings()
    repo = InMemoryRepository()

    _make_service(settings, repo, threading.Event()).run_once()

    users = {u.user_id: u for u in repo.users}
    products = {p.product_id: p for p in repo.products}

    for order in repo.orders:
        user = users[order.user_id]
        product = products[order.product_id]

        assert order.timestamp >= user.registered_at
        assert order.city == user.city
        assert order.product == product.name
        assert order.category == product.category
        assert order.price == product.price
        assert order.quantity > 0
        assert not order.is_anomaly


def test_seasonality() -> None:
    morning = datetime(2025, 1, 6, 4, tzinfo=UTC)
    afternoon = morning.replace(hour=16)
    weekend = afternoon + timedelta(days=5)

    assert demand_factor(morning) < demand_factor(afternoon)
    assert demand_factor(weekend) > demand_factor(afternoon)


def test_run_keeps_generating_until_signal() -> None:
    settings = _make_settings()
    repo = InMemoryRepository()
    stop = threading.Event()

    now = _AT + timedelta(seconds=30)
    clock = AdvancingClock(now)
    deadline = now + timedelta(minutes=3)

    def sleep(seconds: float) -> None:
        clock.sleep(seconds)

        if clock() >= deadline:
            stop.set()

    service = _make_service(settings, repo, stop, clock=clock, sleep=sleep)

    service.run()

    assert stop.is_set()
    assert len(repo.orders) > 1

    # Есть как исторические, так и realtime-заказы.
    assert repo.orders[0].timestamp <= now
    assert repo.orders[-1].timestamp > now
    assert repo.max_timestamp() <= clock()

    ids = [order.order_id for order in repo.orders]
    assert ids == list(range(1, len(ids) + 1))


def test_service_retries_failed_insert() -> None:
    class FlakyRepository(InMemoryRepository):
        """Хранилище, временно недоступное при записи заказов."""

        def __init__(self) -> None:
            super().__init__()
            self.attempts = 0

        def insert_orders(self, orders: list[Order]) -> None:
            self.attempts += 1

            if self.attempts < 3:
                raise ConnectionError("db down")

            super().insert_orders(orders)

    settings = _make_settings()
    repo = FlakyRepository()

    _make_service(settings, repo, threading.Event()).run_once()

    assert repo.attempts == 3
    assert len(repo.orders) == 10
    assert repo.max_order_id() == 10