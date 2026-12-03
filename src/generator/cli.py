"""CLI-точка входа и композиционный корень приложения.

Собирает все компоненты (настройки, справочники пользователей и товаров,
генератор, репозиторий, retry), настраивает логирование и обработку сигналов,
запускает цикл.
"""

from __future__ import annotations

import argparse
import logging
import random
import signal
import threading
from collections.abc import Sequence

from generator.config import ClickHouseSettings, get_settings
from generator.generation.anomalies import AnomalyPolicy
from generator.generation.catalog import ProductCatalog, UserCatalog
from generator.generation.orders import BatchGenerator
from generator.repository.base import Repository
from generator.repository.clickhouse import ClickHouseRepository
from generator.repository.in_memory import InMemoryRepository
from generator.service.generator import build_service


logger = logging.getLogger(__name__)


def setup_logging(level: str) -> None:
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
    )


def install_signal_handlers(stop_event: threading.Event) -> None:
    """Обработка сигналов для корректной остановки генератора."""

    def handler(signum: int, frame: object) -> None:
        del signum, frame
        stop_event.set()

    signal.signal(signal.SIGINT, handler)
    signal.signal(signal.SIGTERM, handler)


def _parse_args(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="shop-generator",
        description="Генератор потока данных интернет-магазина",
    )

    parser.add_argument(
        "--repository",
        choices=("in-memory", "clickhouse"),
        default="in-memory",
        help="Куда писать данные (по умолчанию in-memory)",
    )

    parser.add_argument(
        "--once",
        action="store_true",
        help="Записать один батч и выйти",
    )

    return parser.parse_args(argv)


def _make_repository(
    kind: str,
    settings: ClickHouseSettings,
) -> Repository:
    if kind == "clickhouse":
        return ClickHouseRepository(settings)

    return InMemoryRepository()


def main(argv: Sequence[str] | None = None) -> int:
    args = _parse_args(argv)
    settings = get_settings()
    setup_logging(settings.generator.log_level)

    g = settings.generator

    users = UserCatalog(
        cities=g.city_list,
        count=g.user_count,
        seed=g.seed,
        as_of=g.backfill_start_dt,
    ).users()

    products = ProductCatalog().products()

    anomaly_policy = AnomalyPolicy(
        probability=g.anomaly_probability,
        strength=g.anomaly_strength,
        rng=random.Random(g.seed),
    )

    batch_generator = BatchGenerator(
        users=users,
        products=products,
        seed=g.seed,
        anomaly_policy=anomaly_policy,
        growth_start=g.backfill_start_dt,
        annual_growth_rate=g.annual_growth_rate,
    )

    repository = _make_repository(args.repository, settings.clickhouse)

    stop_event = threading.Event()
    install_signal_handlers(stop_event)

    service = build_service(
        settings=settings,
        batch_generator=batch_generator,
        repository=repository,
        stop_event=stop_event,
    )

    try:
        if args.once:
            service.run_once()
        else:
            service.run()
    finally:
        close = getattr(repository, "close", None)

        if close is not None:
            close()

    return 0


if __name__ == "__main__":
    raise SystemExit(main())