-- Бизнес-представления аналитического слоя интернет-магазина.
-- Расчёт производных показателей на основе материализованных представлений.


-- Продажи по дням.
-- Дневная выручка, количество заказов и средний чек.

CREATE OR REPLACE VIEW shop.v_sales_daily AS
SELECT
    toDate(hour) AS day,
    sum(m.orders) AS orders,
    sum(m.units_sold) AS units_sold,
    sum(m.revenue) AS revenue,
    round(toFloat64(sum(m.revenue)) / nullIf(sum(m.orders), 0), 2) AS average_order_value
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
    round(toFloat64(sum(m.revenue)) / nullIf(sum(m.orders), 0), 2) AS average_order_value
FROM shop.mv_sales_hourly AS m
GROUP BY month;


-- Эффективность товаров.
-- Продажи, средний чек и доля товара в дневной выручке магазина.

CREATE OR REPLACE VIEW shop.v_product_performance AS
SELECT
    day,
    product_id,
    product,
    category,
    orders,
    units_sold,
    revenue,
    round(toFloat64(revenue) / nullIf(orders, 0), 2) AS average_order_value,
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
    round(toFloat64(revenue) / nullIf(orders, 0), 2) AS average_order_value,
    round(toFloat64(revenue) / nullIf(active_customers, 0), 2) AS revenue_per_customer
FROM shop.mv_city_performance_daily;


-- Активность покупателей.
-- DAU, WAU и MAU рассчитываются из одного источника.
-- Каждый пользователь учитывается один раз за выбранный период.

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
    round(100.0 * anomaly_orders / nullIf(orders, 0), 3) AS anomaly_percent,
    round(
        100.0 * toFloat64(anomaly_revenue)
        / nullIf(toFloat64(revenue), 0),
        3
    ) AS anomaly_revenue_percent
FROM shop.mv_sales_anomalies_hourly;