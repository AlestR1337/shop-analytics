-- Бизнес-представления аналитического слоя интернет-магазина.
-- Расчёт производных показателей на основе материализованных представлений.
-- Денежные показатели рассчитываются с использованием Decimal.


-- Продажи по дням.
-- Дневная выручка, количество заказов и средний чек.

CREATE OR REPLACE VIEW shop.v_sales_daily AS
SELECT
    toDate(hour) AS day,
    sum(m.orders) AS orders,
    sum(m.units_sold) AS units_sold,
    sum(m.revenue) AS revenue,
    toDecimal64(
        round(divideDecimal(sum(m.revenue), nullIf(toDecimal128(sum(m.orders), 0), 0), 6), 2),
        2
    ) AS average_order_value
FROM shop.mv_sales_hourly AS m
GROUP BY day;


-- Продажи по месяцам.
-- Анализ долгосрочной динамики продаж.

CREATE OR REPLACE VIEW shop.v_sales_monthly AS
SELECT
    toStartOfMonth(hour) AS month,
    sum(m.orders) AS orders,
    sum(m.units_sold) AS units_sold,
    sum(m.revenue) AS revenue,
    toDecimal64(
        round(divideDecimal(sum(m.revenue), nullIf(toDecimal128(sum(m.orders), 0), 0), 6), 2),
        2
    ) AS average_order_value
FROM shop.mv_sales_hourly AS m
GROUP BY month;


-- Эффективность товаров.
-- Продажи, средний чек и доля товара в дневной выручке магазина.
-- Выручка обычных заказов рассчитывается отдельно от аномальной.

CREATE OR REPLACE VIEW shop.v_product_performance AS
SELECT
    day,
    product_id,
    product,
    category,
    orders,
    units_sold,
    revenue,
    anomaly_orders,
    anomaly_revenue,
    orders - anomaly_orders AS regular_orders,
    revenue - anomaly_revenue AS regular_revenue,
    toDecimal64(
        round(divideDecimal(revenue, nullIf(toDecimal128(orders, 0), 0), 6), 2),
        2
    ) AS average_order_value,
    round(
        100.0 * toFloat64(revenue)
        / nullIf(toFloat64(sum(revenue) OVER (PARTITION BY day)), 0),
        2
    ) AS daily_revenue_share
FROM shop.mv_product_performance_daily;


-- Эффективность городов.
-- Продажи, покупательская активность и средний чек по городам.

CREATE OR REPLACE VIEW shop.v_city_performance AS
SELECT
    day,
    city,
    orders,
    active_customers,
    units_sold,
    revenue,
    toDecimal64(
        round(divideDecimal(revenue, nullIf(toDecimal128(orders, 0), 0), 6), 2),
        2
    ) AS average_order_value,
    toDecimal64(
        round(divideDecimal(revenue, nullIf(toDecimal128(active_customers, 0), 0), 6), 2),
        2
    ) AS revenue_per_customer
FROM shop.mv_city_performance_daily;


-- Активность покупателей.
-- DAU, WAU и MAU рассчитываются из одного источника.
-- Каждый пользователь учитывается один раз за выбранный период,
-- независимо от количества категорий, в которых он совершал покупки.

CREATE OR REPLACE VIEW shop.v_customer_activity AS
SELECT
    day AS period,
    'DAU' AS metric,
    uniqExact(user_id) AS active_customers
FROM shop.mv_customer_activity_daily
GROUP BY period

UNION ALL

SELECT
    toMonday(day) AS period,
    'WAU' AS metric,
    uniqExact(user_id) AS active_customers
FROM shop.mv_customer_activity_daily
GROUP BY period

UNION ALL

SELECT
    toStartOfMonth(day) AS period,
    'MAU' AS metric,
    uniqExact(user_id) AS active_customers
FROM shop.mv_customer_activity_daily
GROUP BY period;


-- RFM-анализ покупателей.
-- Recency: количество дней с момента последней покупки.
-- Frequency: количество заказов.
-- Monetary: общая сумма покупок.

CREATE OR REPLACE VIEW shop.v_customer_rfm AS
SELECT
    user_id,
    city,
    dateDiff('day', toDate(max(last_purchase)), toDate(now('UTC'))) AS recency,
    sum(orders) AS frequency,
    sum(revenue) AS monetary,
    min(first_purchase) AS first_order,
    max(last_purchase) AS last_order
FROM shop.mv_customer_activity_daily
GROUP BY
    user_id,
    city;


-- Мониторинг аномальных продаж.
-- Доля аномальных заказов и их вклад в общую выручку.

CREATE OR REPLACE VIEW shop.v_sales_anomalies AS
SELECT
    hour,
    orders,
    anomaly_orders,
    revenue,
    anomaly_revenue,
    orders - anomaly_orders AS regular_orders,
    revenue - anomaly_revenue AS regular_revenue,
    round(100.0 * anomaly_orders / nullIf(orders, 0), 3) AS anomaly_percent,
    round(
        100.0 * toFloat64(anomaly_revenue)
        / nullIf(toFloat64(revenue), 0),
        3
    ) AS anomaly_revenue_percent
FROM shop.mv_sales_anomalies_hourly;


-- География заказов с координатами и разрезом по категориям.
-- Неизвестные города получают NULL, а не координаты (0, 0).

CREATE OR REPLACE VIEW shop.v_city_orders_map AS
SELECT
    day,
    city,
    category,
    orders,
    units_sold,
    revenue,
    multiIf(
        city = 'Moscow', 55.7558,
        city = 'Saint Petersburg', 59.9343,
        city = 'Novosibirsk', 55.0084,
        city = 'Yekaterinburg', 56.8389,
        city = 'Krasnodar', 45.0355,
        city = 'Kazan', 55.7963,
        city = 'Nizhny Novgorod', 56.2965,
        city = 'Ufa', 54.7388,
        city = 'Samara', 53.1959,
        city = 'Rostov-on-Don', 47.2357,
        city = 'Chelyabinsk', 55.1644,
        city = 'Omsk', 54.9885,
        city = 'Krasnoyarsk', 56.0153,
        city = 'Perm', 58.0105,
        city = 'Voronezh', 51.6608,
        city = 'Tyumen', 57.1530,
        city = 'Irkutsk', 52.2869,
        city = 'Khabarovsk', 48.4802,
        city = 'Vladivostok', 43.1155,
        city = 'Sochi', 43.5855,
        NULL
    ) AS latitude,
    multiIf(
        city = 'Moscow', 37.6173,
        city = 'Saint Petersburg', 30.3351,
        city = 'Novosibirsk', 82.9357,
        city = 'Yekaterinburg', 60.6057,
        city = 'Krasnodar', 38.9753,
        city = 'Kazan', 49.1088,
        city = 'Nizhny Novgorod', 43.9361,
        city = 'Ufa', 55.9721,
        city = 'Samara', 50.1000,
        city = 'Rostov-on-Don', 39.7015,
        city = 'Chelyabinsk', 61.4368,
        city = 'Omsk', 73.3242,
        city = 'Krasnoyarsk', 92.8932,
        city = 'Perm', 56.2502,
        city = 'Voronezh', 39.2003,
        city = 'Tyumen', 65.5343,
        city = 'Irkutsk', 104.3050,
        city = 'Khabarovsk', 135.0719,
        city = 'Vladivostok', 131.8855,
        city = 'Sochi', 39.7231,
        NULL
    ) AS longitude
FROM shop.mv_city_category_daily;


-- Полная сетка час × категория для тепловой карты (UTC).
-- Включает часы с нулевым числом заказов в выбранных категориях.
-- Текущий незавершённый час исключается.
-- Метрика: SUM(orders) / uniqExact(hour), а не AVG(orders):
-- при выборе нескольких категорий знаменатель не должен умножаться.

CREATE OR REPLACE VIEW shop.v_hourly_category_activity AS
WITH hours AS (
    SELECT addHours(first_hour, toInt64(arrayJoin(range(toUInt64(dateDiff('hour', first_hour, last_hour) + 1))))) AS hour
    FROM (
        SELECT min(hour) AS first_hour, max(hour) AS last_hour
        FROM shop.mv_sales_hourly
        HAVING count() > 0
    )
), categories AS (
    SELECT DISTINCT category
    FROM shop.products FINAL
), grid AS (
    SELECT h.hour AS hour, c.category AS category
    FROM hours AS h
    CROSS JOIN categories AS c
    WHERE h.hour < toStartOfHour(now('UTC'))
)
SELECT
    g.hour AS hour,
    g.category AS category,
    formatDateTime(g.hour, '%H:00', 'UTC') AS hour_of_day,
    concat(toString(toDayOfWeek(g.hour, 0, 'UTC')), ' ', arrayElement(['Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб', 'Вс'], toDayOfWeek(g.hour, 0, 'UTC'))) AS day_of_week,
    ifNull(m.orders, toUInt64(0)) AS orders
FROM grid AS g
LEFT JOIN shop.mv_sales_category_hourly AS m ON g.hour = m.hour AND g.category = m.category;


-- Полная сетка локальный час × категория для тепловой карты.
-- Суммируем заказы городов в одинаковые местные календарные часы.
-- Берём только общий интервал полных часов для всех часовых поясов.
-- Первый и последний наблюдаемые UTC-часы считаем неполными.
-- hour — условная метка местного времени, а не физический момент UTC.
-- day используется для фильтра по локальной календарной дате.
-- Метрика: toFloat64(SUM(orders)) / nullIf(uniqExact(hour), 0).

CREATE OR REPLACE VIEW shop.v_local_hourly_category_activity AS
WITH bounds AS (
    SELECT
        addHours(min(utc_hour), max(dateDiff('hour', utc_hour, local_hour)) + 1) AS first_hour,
        addHours(least(max(utc_hour), toStartOfHour(now('UTC'))), min(dateDiff('hour', utc_hour, local_hour))) AS end_hour
    FROM shop.mv_sales_local_category_hourly
    HAVING count() > 0
), hours AS (
    SELECT addHours(first_hour, toInt64(arrayJoin(range(toUInt64(greatest(dateDiff('hour', first_hour, end_hour), 0)))))) AS hour
    FROM bounds
), categories AS (
    SELECT DISTINCT category
    FROM shop.products FINAL
), grid AS (
    SELECT h.hour AS hour, c.category AS category
    FROM hours AS h
    CROSS JOIN categories AS c
), local_totals AS (
    SELECT local_hour, category, sum(orders) AS total_orders
    FROM shop.mv_sales_local_category_hourly
    GROUP BY local_hour, category
)
SELECT
    g.hour AS hour,
    toDate(g.hour, 'UTC') AS day,
    g.category AS category,
    formatDateTime(g.hour, '%H:00', 'UTC') AS hour_of_day,
    concat(toString(toDayOfWeek(g.hour, 0, 'UTC')), ' ', arrayElement(['Пн', 'Вт', 'Ср', 'Чт', 'Пт', 'Сб', 'Вс'], toDayOfWeek(g.hour, 0, 'UTC'))) AS day_of_week,
    ifNull(m.total_orders, toUInt64(0)) AS orders
FROM grid AS g
LEFT JOIN local_totals AS m ON g.hour = m.local_hour AND g.category = m.category;


-- Детализация аномалий до отдельных заказов.
-- Идентификатор серии равен 0 для одиночных аномалий.

CREATE OR REPLACE VIEW shop.v_anomaly_orders_detail AS
SELECT
    order_id,
    timestamp,
    toDate(timestamp) AS day,
    formatDateTime(timestamp, '%Y-%m', 'UTC') AS month,
    user_id,
    product_id,
    product,
    category,
    city,
    price,
    quantity,
    price * quantity AS order_amount,
    is_anomaly,
    anomaly_type,
    anomaly_group_id,
    multiIf(
        anomaly_type = 'bulk_order', 'Нетипично большое количество товара',
        anomaly_type = 'frequent_orders', 'Повторные заказы одного товара',
        'Неизвестный тип аномалии'
    ) AS anomaly_reason
FROM shop.orders FINAL
WHERE is_anomaly = 1;
