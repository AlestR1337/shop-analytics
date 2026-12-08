-- Проверка после завершения бэкфилла и обновления всех MV.
-- Сравниваем только завершённые дни UTC, чтобы исключить текущие вставки.
SELECT 'orders_raw' AS source, count() AS total_orders, sum(quantity) AS total_units, sum(price * quantity) AS total_revenue
FROM shop.orders FINAL WHERE toDate(timestamp) < toDate(now('UTC'))
UNION ALL
SELECT 'product_daily', sum(orders), sum(units_sold), sum(revenue)
FROM shop.mv_product_performance_daily WHERE day < toDate(now('UTC'))
UNION ALL
SELECT 'city_daily', sum(orders), sum(units_sold), sum(revenue)
FROM shop.mv_city_performance_daily WHERE day < toDate(now('UTC'))
UNION ALL
SELECT 'city_category_daily', sum(orders), sum(units_sold), sum(revenue)
FROM shop.mv_city_category_daily WHERE day < toDate(now('UTC'))
UNION ALL
SELECT 'customer_activity_daily', sum(orders), sum(units_sold), sum(revenue)
FROM shop.mv_customer_activity_daily WHERE day < toDate(now('UTC'))
UNION ALL
SELECT 'sales_hourly', sum(orders), sum(units_sold), sum(revenue)
FROM shop.mv_sales_hourly WHERE toDate(hour) < toDate(now('UTC'))
UNION ALL
SELECT 'sales_category_hourly', sum(orders), sum(units_sold), sum(revenue)
FROM shop.mv_sales_category_hourly WHERE toDate(hour) < toDate(now('UTC'));

-- Сетка должна содержать все категории в каждом завершённом часе.
SELECT
    uniqExact(hour) AS hours,
    uniqExact(category) AS categories,
    count() AS cells,
    countIf(orders = 0) AS zero_cells,
    sum(orders) AS total_orders
FROM shop.v_hourly_category_activity;

-- Аномалии должны иметь осмысленный тип и согласованный идентификатор серии.
SELECT
    anomaly_type,
    count() AS total_orders,
    uniqExactIf(anomaly_group_id, anomaly_group_id != 0) AS total_groups,
    sum(order_amount) AS total_revenue
FROM shop.v_anomaly_orders_detail
GROUP BY anomaly_type
ORDER BY anomaly_type;

SELECT
    countIf(is_anomaly = 1 AND anomaly_type NOT IN ('bulk_order', 'frequent_orders')) AS invalid_type,
    countIf(is_anomaly = 0 AND (anomaly_type != '' OR anomaly_group_id != 0)) AS invalid_normal,
    countIf(anomaly_type = 'bulk_order' AND anomaly_group_id != 0) AS invalid_bulk_group,
    countIf(anomaly_type = 'frequent_orders' AND anomaly_group_id = 0) AS invalid_frequent_group
FROM shop.orders FINAL;

-- Незавершённая серия может быть только в конце текущего потока.
SELECT
    anomaly_group_id,
    count() AS total_orders,
    uniqExact(user_id) AS customers,
    dateDiff('second', min(timestamp), max(timestamp)) AS span_seconds
FROM shop.v_anomaly_orders_detail
WHERE anomaly_type = 'frequent_orders'
GROUP BY anomaly_group_id
HAVING total_orders != 8 OR customers != 1 OR span_seconds > 420
ORDER BY anomaly_group_id;