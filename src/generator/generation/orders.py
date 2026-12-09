from __future__ import annotations

import math
import random
from datetime import datetime, timedelta
from itertools import accumulate
from decimal import Decimal

from generator.models import Order, Product, User
from .anomalies import (
    FREQUENT_BLOCK_SIZE,
    FREQUENT_STEP_SECONDS,
    AnomalyKind,
    AnomalyPolicy,
)
from .metrics import OrderContext, QuantitySampler, normal_quantity_limit
from .profiles import (
    PRICE_PROFILES,
    CustomerProfile,
    build_customer_profile,
    price_preference_factor,
)
from .seasonality import (
    category_factor,
    city_utc_offset,
    demand_factor,
    growth_factor,
    local_activity_factor,
    local_month,
)


_CATEGORY_WEIGHTS = {
    "Одежда": 15,
    "Красота и уход": 15,
    "Дом и сад": 12,
    "Обувь": 10,
    "Электроника": 8,
    "Детские товары": 8,
    "Зоотовары": 6,
    "Аксессуары": 6,
    "Бытовая техника": 6,
    "Книги и канцелярия": 5,
    "Спорт": 5,
    "Автотовары": 4,
}

_PRODUCT_DEMAND = {
    # Товары регулярного потребления
    "Шампунь": 10,
    "Гель для душа": 10,
    "Зубная паста": 10,
    "Подгузники": 10,
    "Влажные салфетки детские": 9,
    "Дезодорант": 8,
    "Мыло жидкое": 8,
    "Сухой корм для кошек 2 кг": 10,
    "Сухой корм для собак 3 кг": 10,
    "Влажный корм для кошек": 10,
    "Влажный корм для собак": 10,
    "Наполнитель для лотка": 9,
    # Популярные повседневные товары
    "Футболка": 8,
    "Носки": 10,
    "Джинсы": 6,
    "Худи": 6,
    "Кроссовки": 7,
    "Кеды": 6,
    "Наушники": 6,
    "Беспроводные наушники": 6,
    "Кабель USB-C": 8,
    "Зарядное устройство USB-C": 7,
    "Смартфон": 4,
    "Бюджетный смартфон": 5,
    "Крем для рук": 7,
    "Полотенце": 6,
    "Шариковая ручка": 7,
    "Бумага A4": 7,
    # Товары длительного использования
    "Ноутбук": 2,
    "Игровой ноутбук": 1,
    "Миксер": 1,
    "Холодильник": 1,
    "Стиральная машина": 1,
    "Посудомоечная машина": 1,
    "Кофемашина": 1,
    "Пылесос": 2,
    "Боксёрские перчатки": 1,
    "Беговая дорожка": 1,
    "Велотренажёр": 1,
    "Горный велосипед": 1,
    "Аквариум 40 л": 1,
    "Детская коляска": 1,
    "Письменный стол": 1,
    "Офисное кресло": 2,
}


def _build_product_weights(
    products: list[Product],
    rng: random.Random,
) -> list[float]:
    """Рассчитать веса товаров с учётом спроса и цены."""

    weights = []
    category_totals = {}

    for product in products:
        demand = _PRODUCT_DEMAND.get(product.name, 3)

        price_factor = (
            3 if product.price < Decimal("5000")
            else 2 if product.price < Decimal("20000")
            else 1
        )

        variation = rng.uniform(0.85, 1.15)
        weight = demand * price_factor * variation

        weights.append(weight)

        category_totals[product.category] = (
            category_totals.get(product.category, 0)
            + weight
        )

    return [
        weight
        / category_totals[product.category]
        * _CATEGORY_WEIGHTS.get(product.category, 1)
        for product, weight in zip(products, weights)
    ]


class _ProductPools:
    """Общие каталоги по ценовым профилям и категориям.

    Категория выбирается с индивидуальными весами покупателя, товар внутри
    категории — по общим весам его ценового профиля. Каталоги не дублируются
    для каждого пользователя.
    """

    def __init__(self, products: list[Product], base_weights: list[float]) -> None:
        by_category: dict[str, list[tuple[Product, float]]] = {}
        for product, weight in zip(products, base_weights):
            by_category.setdefault(product.category, []).append((product, weight))

        self.categories = tuple(sorted(by_category))
        self._pools: dict[tuple[str, str], tuple[list[Product], list[float]]] = {}
        for category, entries in by_category.items():
            category_products = [product for product, _ in entries]
            prices = sorted({product.price for product in category_products})
            for profile in PRICE_PROFILES:
                weights = [
                    weight * price_preference_factor(profile, product.price, prices)
                    for product, weight in entries
                ]
                self._pools[profile, category] = (category_products, list(accumulate(weights)))

    def choose(self, profile: CustomerProfile, rng: random.Random, month: int | None) -> Product:
        weights = [
            weight * (category_factor(category, month) if month is not None else 1.0)
            for category, weight in zip(self.categories, profile.category_weights)
        ]
        category = rng.choices(self.categories, weights=weights, k=1)[0]
        products, weights = self._pools[profile.price_profile, category]
        return rng.choices(products, cum_weights=weights, k=1)[0]


class OrderGenerator:
    """Генерация заказов одного пользователя."""

    def __init__(
        self,
        user: User,
        products: list[Product],
        anomaly_policy: AnomalyPolicy,
        rng: random.Random,
        product_weights: list[float] | None = None,
        *,
        profile: CustomerProfile | None = None,
        product_pools: _ProductPools | None = None,
    ) -> None:
        if not products:
            raise ValueError("Каталог товаров пуст")

        self._user = user
        self._products = products
        self._anomaly_policy = anomaly_policy
        self._rng = rng
        self._quantity = QuantitySampler()
        self._profile = profile
        self._product_pools = product_pools

        self._product_weights = (
            product_weights
            if product_weights is not None
            else _build_product_weights(products, rng)
        )

    @property
    def user(self) -> User:
        return self._user

    def generate(
        self,
        at: datetime,
        order_id: int,
        *,
        frequent_group_id: int = 0,
        in_sequence: bool = False,
        frequent_seed: int = 0,
    ) -> Order:
        """Создать один заказ."""

        anomaly = (
            AnomalyKind.FREQUENT_ORDERS
            if frequent_group_id
            else self._anomaly_policy.decide(self._rng, in_sequence=in_sequence)
        )

        if frequent_group_id:
            # Повторные заказы одного товара. Отдельный RNG не зависит от
            # момента заказа, границы месяца, номера записи и перезапуска.
            group_rng = random.Random(f"{frequent_seed}:frequent-product:{frequent_group_id}")
            if self._profile is not None and self._product_pools is not None:
                product = self._product_pools.choose(self._profile, group_rng, None)
            else:
                product = group_rng.choices(self._products, weights=self._product_weights, k=1)[0]
            quantity = 1
        else:
            product = self._choose_product(at)
            ctx = OrderContext(product=product)
            quantity = self._quantity.sample(ctx, self._rng)
            quantity = self._apply_quantity_anomaly(
                product, quantity, anomaly
            )

        return Order(
            order_id=order_id,
            timestamp=at,
            user_id=self._user.user_id,
            product_id=product.product_id,
            product=product.name,
            category=product.category,
            price=product.price,
            quantity=quantity,
            city=self._user.city,
            is_anomaly=anomaly is not None,
            anomaly_type=anomaly.value if anomaly is not None else "",
            anomaly_group_id=frequent_group_id,
        )

    def _choose_product(self, at: datetime) -> Product:
        """Выбор товара с учётом цены, популярности и профиля клиента."""
        rng = self._rng

        if self._profile is not None and self._product_pools is not None:
            return self._product_pools.choose(self._profile, rng, local_month(at, self._user.city))

        # Обычные покупки с учётом цены, популярности и сезона
        month = local_month(at, self._user.city)
        return rng.choices(
            self._products,
            weights=[
                weight * category_factor(product.category, month)
                for product, weight in zip(self._products, self._product_weights)
            ],
            k=1,
        )[0]

    def _apply_quantity_anomaly(
        self,
        product: Product,
        quantity: int,
        anomaly: AnomalyKind | None,
    ) -> int:
        """Изменить количество при аномалии."""

        strength = self._anomaly_policy.strength

        if anomaly == AnomalyKind.BULK_ORDER:
            limit = normal_quantity_limit(product)
            # Дорогие товары закупают меньшими партиями, но в любом случае
            # аномальное количество превышает максимум обычного заказа.
            lower, upper = {5: (15, 40), 4: (8, 20), 3: (5, 10)}[limit]
            upper = max(lower, math.ceil(upper * strength / 1.5))
            return self._rng.randint(lower, upper)

        return quantity


class BatchGenerator:
    """Производит пачку заказов покупателей за окно времени.
    Каждая запись последовательности получает свой момент времени.
    Шаг между заказами зависит от сезонности и долгосрочного роста спроса.
    Заказы распределяются между пользователями с учётом их активности.
    Случайные параметры заказа воспроизводимы по seed и order_id.
    """

    def __init__(
        self,
        users: list[User],
        products: list[Product],
        seed: int,
        anomaly_policy: AnomalyPolicy,
        growth_start: datetime | None = None,
        annual_growth_rate: float = 0.0,
    ) -> None:
        if not users:
            raise ValueError("Список пользователей пуст")
        if not products:
            raise ValueError("Каталог товаров пуст")

        self._products = products
        self._seed = seed
        self._anomaly_policy = anomaly_policy
        if not 0.0 <= annual_growth_rate <= 1.0:
            raise ValueError("Некорректный годовой темп роста")
        if annual_growth_rate > 0.0 and growth_start is None:
            raise ValueError("Не задана начальная дата роста")
        self._growth_start = growth_start
        self._annual_growth_rate = annual_growth_rate
        self._rng = random.Random(seed)
        profile_rng = random.Random(seed + 1)

        product_weights = _build_product_weights(
            products,
            profile_rng,
        )

        product_pools = _ProductPools(products, product_weights)
        self._customer_profiles = {
            user.user_id: build_customer_profile(
                user, product_pools.categories, _CATEGORY_WEIGHTS, seed,
            )
            for user in users
        }

        self._per_user = [
            OrderGenerator(
                user,
                products,
                anomaly_policy,
                self._rng,
                product_weights,
                profile=self._customer_profiles[user.user_id],
                product_pools=product_pools,
            )
            for user in users
        ]

        self._user_weights = [
            self._customer_profiles[user.user_id].activity_weight
            for user in users
        ]

        self._user_cum_weights = list(accumulate(self._user_weights))
        # Группируем клиентов по часовым поясам один раз; индивидуальные веса
        # остаются постоянными, изменяется только локальная активность пояса.
        by_offset: dict[int, list[tuple[OrderGenerator, float]]] = {}
        for generator, weight in zip(self._per_user, self._user_weights):
            offset = city_utc_offset(generator.user.city)
            by_offset.setdefault(offset, []).append((generator, weight))
        self._offsets = tuple(sorted(by_offset))
        self._offset_pools: list[tuple[list[OrderGenerator], list[float]]] = []
        for offset in self._offsets:
            entries = by_offset[offset]
            self._offset_pools.append((
                [generator for generator, _ in entries],
                list(accumulate(weight for _, weight in entries)),
            ))
        self._offset_weights = tuple(weights[-1] for _, weights in self._offset_pools)
        self._total_activity_weight = sum(self._offset_weights)
        self._next_order_id = 1

    def _local_weights(self, at: datetime) -> list[float]:
        """Вес каждого часового пояса с учётом локального дня и часа."""
        return [
            weight * local_activity_factor(at, offset)
            for offset, weight in zip(self._offsets, self._offset_weights)
        ]

    def _choose_user(self, local_weights: list[float]) -> OrderGenerator:
        index = self._rng.choices(range(len(self._offsets)), weights=local_weights, k=1)[0]
        users, weights = self._offset_pools[index]
        return self._rng.choices(users, cum_weights=weights, k=1)[0]

    def _frequent_block(self, order_id: int) -> tuple[int, OrderGenerator | None]:
        """Серия определяется только seed и номером блока, без скрытого состояния.

        В блоке из 16 заказов каждый второй заказ (8 записей) оформляет один
        клиент. Остальные заказы принадлежат обычному потоку.
        """
        first_id = ((order_id - 1) // FREQUENT_BLOCK_SIZE) * FREQUENT_BLOCK_SIZE + 1
        rng = random.Random(f"{self._seed}:frequent:{first_id}")
        if rng.random() >= self._anomaly_policy.frequent_block_probability:
            return first_id, None
        generator = rng.choices(
            self._per_user, cum_weights=self._user_cum_weights, k=1
        )[0]
        return first_id, generator

    @property
    def users(self) -> list[User]:
        return [g.user for g in self._per_user]

    @property
    def products(self) -> list[Product]:
        return list(self._products)

    @property
    def customer_profiles(self) -> dict[int, CustomerProfile]:
        """Копия соответствия ID клиента и неизменяемого профиля."""
        return dict(self._customer_profiles)

    def set_next_order_id(self, order_id: int) -> None:
        """Установить идентификатор следующего заказа."""

        if order_id < 1:
            raise ValueError("Идентификатор заказа должен быть положительным")

        self._next_order_id = order_id

    def generate_batch(
        self,
        at: datetime,
        size: int,
    ) -> list[Order]:
        """Создать пачку заказов."""

        if size < 0:
            raise ValueError("Размер батча не может быть отрицательным")

        orders: list[Order] = []
        local_weights = self._local_weights(at)

        for _ in range(size):
            # Случайные параметры заказа не зависят от перезапусков генератора.
            self._rng.seed(f"{self._seed}:{self._next_order_id}")

            first_id, frequent_user = self._frequent_block(self._next_order_id)
            frequent = frequent_user is not None and (self._next_order_id - first_id) % 2 == 0
            generator = self._choose_user(local_weights)
            if frequent and frequent_user is not None:
                generator = frequent_user

            order = generator.generate(
                at,
                self._next_order_id,
                frequent_group_id=first_id if frequent else 0,
                in_sequence=True,
                frequent_seed=self._seed,
            )

            orders.append(order)

            self._next_order_id += 1

        return orders

    def next_timestamp(
        self,
        at: datetime,
        step_seconds: float,
    ) -> datetime:
        """Следующий момент генерации с учётом сезонности."""

        if step_seconds <= 0:
            raise ValueError("Шаг генерации должен быть положительным")

        growth = (
            growth_factor(at, self._growth_start, self._annual_growth_rate)
            if self._growth_start is not None
            else 1.0
        )
        activity = sum(self._local_weights(at)) / self._total_activity_weight
        step = max(0.1, step_seconds / (demand_factor(at, local_activity=activity) * growth))

        # После генерации предыдущей записи _next_order_id указывает на
        # следующую. При рестарте сервис восстанавливает этот ID из БД.
        first_id, frequent_user = self._frequent_block(self._next_order_id)
        if frequent_user is not None and self._next_order_id > first_id:
            step = min(step, FREQUENT_STEP_SECONDS)

        return at + timedelta(seconds=step)

    def generate_sequence(
        self,
        start: datetime,
        count: int,
        step_seconds: float,
        end: datetime | None = None,
    ) -> list[Order]:
        """Прямая последовательность заказов, начиная с `start`.
        Используется бэкфиллом и realtime-фазой: каждая запись получает свой,
        возрастающий таймстемп с учётом сезонности.
        Если задан `end`, генерация не выходит за пределы этого времени.
        """

        if count < 0:
            raise ValueError("Количество заказов не может быть отрицательным")

        if step_seconds <= 0:
            raise ValueError("Шаг генерации должен быть положительным")

        orders: list[Order] = []
        ts = start

        for _ in range(count):
            if end is not None and ts > end:
                break

            orders.extend(self.generate_batch(ts, 1))
            ts = self.next_timestamp(ts, step_seconds)

        return orders
