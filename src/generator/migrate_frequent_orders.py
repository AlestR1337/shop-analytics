"""Одноразовое обновление исторических частотных аномалий.

Запускать при остановленном генераторе. Без --apply только проверяет план.
Сохраняет исходные строки в отдельной таблице перед записью изменений.
"""

from __future__ import annotations

import argparse
import random
import re
from datetime import UTC

from generator.config import get_settings
from generator.generation.anomalies import AnomalyPolicy
from generator.generation.catalog import ProductCatalog, UserCatalog
from generator.generation.orders import BatchGenerator
from generator.models import Order


_COLUMNS = (
    "order_id", "timestamp", "user_id", "product_id", "product", "category",
    "price", "quantity", "city", "is_anomaly", "anomaly_type", "anomaly_group_id",
)


def plan_updates(generator: BatchGenerator, orders: list[Order]) -> list[Order]:
    """Воспроизвести только частотные записи, не меняя ключи и время."""
    updates = []
    for old in orders:
        generator.set_next_order_id(old.order_id)
        new = generator.generate_batch(old.timestamp, 1)[0]
        if (
            not old.is_anomaly or old.anomaly_type != "frequent_orders"
            or not old.anomaly_group_id or new.anomaly_type != old.anomaly_type
            or new.anomaly_group_id != old.anomaly_group_id
            or new.user_id != old.user_id or new.city != old.city
            or new.timestamp != old.timestamp or new.order_id != old.order_id
        ):
            raise ValueError(f"Настройки генерации не совпадают для заказа {old.order_id}")
        if new != old:
            updates.append(new)
    return updates


def main() -> int:
    import clickhouse_connect

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Записать изменения")
    args = parser.parse_args()
    settings = get_settings()
    g, ch = settings.generator, settings.clickhouse
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", ch.database):
        raise ValueError("Недопустимое имя базы")
    table = f"`{ch.database}`.orders"
    backup = f"`{ch.database}`.frequent_orders_backup"
    columns = ", ".join(_COLUMNS)
    predicate = "anomaly_type = 'frequent_orders'"
    generator = BatchGenerator(
        UserCatalog(cities=g.city_list, count=g.user_count, seed=g.seed, as_of=g.backfill_start_dt).users(),
        ProductCatalog().products(), g.seed,
        AnomalyPolicy(g.anomaly_probability, g.anomaly_strength, random.Random(g.seed)),
        growth_start=g.backfill_start_dt, annual_growth_rate=g.annual_growth_rate,
    )
    client = clickhouse_connect.get_client(host=ch.host, port=ch.port, username=ch.user, password=ch.password)
    try:
        def read_orders() -> list[Order]:
            rows = client.query(f"SELECT {columns} FROM {table} FINAL WHERE {predicate} ORDER BY order_id").result_rows
            return [Order(row[0], row[1].replace(tzinfo=UTC) if row[1].tzinfo is None else row[1].astimezone(UTC), *row[2:9], bool(row[9]), *row[10:]) for row in rows]

        def totals() -> tuple:
            return tuple(client.query(f"SELECT count(), uniqExact(order_id), max(order_id) FROM {table} FINAL").result_rows[0])

        old = read_orders()
        updates = plan_updates(generator, old)
        print(f"Частотных заказов: {len(old)}; серий: {len({o.anomaly_group_id for o in old})}; к обновлению: {len(updates)}")
        if not old:
            raise RuntimeError("Частотные заказы не найдены; проверьте базу")
        if not updates or not args.apply:
            return 0
        before = totals()
        # Копия только частотных заказов. При повторном запуске не перезаписывается.
        client.command(f"CREATE TABLE IF NOT EXISTS {backup} AS {table}")
        if not client.query(f"SELECT count() FROM {backup} FINAL").result_rows[0][0]:
            client.command(f"INSERT INTO {backup} ({columns}) SELECT {columns} FROM {table} FINAL WHERE {predicate}")
        saved = {row[0] for row in client.query(f"SELECT order_id FROM {backup} FINAL").result_rows}
        if not {o.order_id for o in updates} <= saved:
            raise RuntimeError("Резервная копия не покрывает все изменяемые заказы")
        # ReplacingMergeTree без версии: последняя запись с тем же ключом
        # и в той же партиции заменяет старую при чтении с FINAL.
        for start in range(0, len(updates), 1000):
            batch = updates[start:start + 1000]
            client.insert(f"{ch.database}.orders", [tuple(getattr(o, c) for c in _COLUMNS) for o in batch], column_names=list(_COLUMNS))
        if totals() != before or plan_updates(generator, read_orders()):
            raise RuntimeError("Итоговая проверка не пройдена; генератор не запускать")
        print(f"Обновлено: {len(updates)}. Число и идентификаторы заказов сохранены. Резервная копия: {backup}")
        return 0
    finally:
        client.close()


if __name__ == "__main__":
    raise SystemExit(main())
