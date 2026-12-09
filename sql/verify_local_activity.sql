-- Проверка локальных часовых смещений.
SELECT city, min(dateDiff('hour', utc_hour, local_hour)) AS min_offset, max(dateDiff('hour', utc_hour, local_hour)) AS max_offset
FROM shop.mv_sales_local_category_hourly
GROUP BY city
ORDER BY city;

-- Полнота сетки (cells = hours * categories, categories = 12).
SELECT min(hour) AS first_local_hour, max(hour) AS last_local_hour,
       uniqExact(hour) AS hours, uniqExact(category) AS categories,
       count() AS cells, countIf(orders = 0) AS zero_cells,
       sum(orders) AS total_orders
FROM shop.v_local_hourly_category_activity;

-- Сравнение за полный исторический период по локальному календарю.
-- Оба источника должны вернуть одинаковое количество заказов.
SELECT 'local_mv' AS source, sum(orders) AS total_orders
FROM shop.mv_sales_local_category_hourly
WHERE local_hour >= toDateTime('2026-01-01 00:00:00', 'UTC') AND local_hour < toDateTime('2026-12-01 00:00:00', 'UTC')
UNION ALL
SELECT 'local_grid', sum(orders)
FROM shop.v_local_hourly_category_activity
WHERE day >= toDate('2026-01-01') AND day < toDate('2026-12-01');

-- Среднее число заказов по локальным часам субботы.
SELECT hour_of_day, round(toFloat64(sum(orders)) / nullIf(uniqExact(hour), 0), 2) AS avg_hourly_orders
FROM shop.v_local_hourly_category_activity
WHERE day >= toDate('2026-01-01') AND day < toDate('2026-12-01') AND toDayOfWeek(day) = 6
GROUP BY hour_of_day
ORDER BY avg_hourly_orders DESC;
