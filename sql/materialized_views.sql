-- Материализованные представления аналитического слоя интернет-магазина.
-- Обновляются каждую минуту на основе единого источника данных.
-- FINAL учитывает дедупликацию записей ReplacingMergeTree.
-- Зерно исходной таблицы: один заказ одного вида товара.
-- Количество заказов рассчитывается по уникальному order_id.


-- Продажи по часам.
-- Анализ динамики продаж и периодов пиковой нагрузки.

CREATE MATERIALIZED VIEW IF NOT EXISTS shop.mv_sales_hourly
REFRESH EVERY 1 MINUTE
ENGINE = MergeTree
ORDER BY hour
AS
SELECT
    toStartOfHour(timestamp) AS hour,
    uniqExact(order_id) AS orders,
    sum(quantity) AS units_sold,
    sum(price * quantity) AS revenue
FROM shop.orders FINAL
GROUP BY hour;


-- Эффективность товаров за день.
-- Анализ спроса, управление ассортиментом и планирование закупок.
-- Отдельно учитывается влияние аномальных заказов на выручку.

CREATE MATERIALIZED VIEW IF NOT EXISTS shop.mv_product_performance_daily
REFRESH EVERY 1 MINUTE
ENGINE = MergeTree
ORDER BY (day, category, product_id)
AS
SELECT
    toDate(timestamp) AS day,
    product_id,
    product,
    category,
    uniqExact(order_id) AS orders,
    sum(quantity) AS units_sold,
    sum(price * quantity) AS revenue,
    uniqExactIf(order_id, is_anomaly = 1) AS anomaly_orders,
    sumIf(price * quantity, is_anomaly = 1) AS anomaly_revenue
FROM shop.orders FINAL
GROUP BY
    day,
    product_id,
    product,
    category;


-- Эффективность городов за день.
-- Анализ географии продаж и покупательской активности.

CREATE MATERIALIZED VIEW IF NOT EXISTS shop.mv_city_performance_daily
REFRESH EVERY 1 MINUTE
ENGINE = MergeTree
ORDER BY (day, city)
AS
SELECT
    toDate(timestamp) AS day,
    city,
    uniqExact(order_id) AS orders,
    uniqExact(user_id) AS active_customers,
    sum(quantity) AS units_sold,
    sum(price * quantity) AS revenue
FROM shop.orders FINAL
GROUP BY
    day,
    city;


-- Активность покупателей за день.
-- Источник для DAU, WAU, MAU, повторных покупок и RFM-анализа.
-- Категория позволяет пересчитывать клиентские показатели после фильтрации.

CREATE MATERIALIZED VIEW IF NOT EXISTS shop.mv_customer_activity_daily
REFRESH EVERY 1 MINUTE
ENGINE = MergeTree
ORDER BY (day, user_id, category)
AS
SELECT
    toDate(timestamp) AS day,
    user_id,
    city,
    category,
    uniqExact(order_id) AS orders,
    sum(quantity) AS units_sold,
    sum(price * quantity) AS revenue,
    min(timestamp) AS first_purchase,
    max(timestamp) AS last_purchase
FROM shop.orders FINAL
GROUP BY
    day,
    user_id,
    city,
    category;


-- Аномальные продажи по часам.
-- Мониторинг необычных заказов и их влияния на выручку.

CREATE MATERIALIZED VIEW IF NOT EXISTS shop.mv_sales_anomalies_hourly
REFRESH EVERY 1 MINUTE
ENGINE = MergeTree
ORDER BY hour
AS
SELECT
    toStartOfHour(timestamp) AS hour,
    uniqExact(order_id) AS orders,
    uniqExactIf(order_id, is_anomaly = 1) AS anomaly_orders,
    sum(price * quantity) AS revenue,
    sumIf(price * quantity, is_anomaly = 1) AS anomaly_revenue
FROM shop.orders FINAL
GROUP BY hour;


-- Продажи по городам и категориям за день.
-- Количество уникальных покупателей из разных категорий не суммируется.

CREATE MATERIALIZED VIEW IF NOT EXISTS shop.mv_city_category_daily
REFRESH EVERY 1 MINUTE
ENGINE = MergeTree
ORDER BY (day, category, city)
AS
SELECT
    toDate(timestamp) AS day,
    city,
    category,
    uniqExact(order_id) AS orders,
    sum(quantity) AS units_sold,
    sum(price * quantity) AS revenue
FROM shop.orders FINAL
GROUP BY day, city, category;


-- Почасовые продажи по категориям.
-- Нулевые часы достраиваются обычным представлением для тепловой карты.

CREATE MATERIALIZED VIEW IF NOT EXISTS shop.mv_sales_category_hourly
REFRESH EVERY 1 MINUTE
ENGINE = MergeTree
ORDER BY (hour, category)
AS
SELECT
    toStartOfHour(timestamp) AS hour,
    category,
    uniqExact(order_id) AS orders,
    sum(quantity) AS units_sold,
    sum(price * quantity) AS revenue
FROM shop.orders FINAL
GROUP BY hour, category;


-- Ожидание первоначального заполнения представлений.

SYSTEM WAIT VIEW shop.mv_sales_hourly;
SYSTEM WAIT VIEW shop.mv_product_performance_daily;
SYSTEM WAIT VIEW shop.mv_city_performance_daily;
SYSTEM WAIT VIEW shop.mv_customer_activity_daily;
SYSTEM WAIT VIEW shop.mv_sales_anomalies_hourly;
SYSTEM WAIT VIEW shop.mv_city_category_daily;
SYSTEM WAIT VIEW shop.mv_sales_category_hourly;
