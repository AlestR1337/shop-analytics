-- Проверка повторных заказов. Последняя серия может быть ещё не завершена.
SELECT
    uniqExact(anomaly_group_id) AS series_count,
    count() AS total_orders,
    countIf(quantity != 1) AS invalid_quantity
FROM shop.orders FINAL
WHERE anomaly_type = 'frequent_orders';

SELECT
    anomaly_group_id,
    count() AS total_orders,
    uniqExact(user_id) AS customers,
    uniqExact(product_id) AS products,
    uniqExact(price) AS prices,
    countIf(quantity != 1) AS invalid_quantity,
    dateDiff('second', min(timestamp), max(timestamp)) AS span_seconds
FROM shop.orders FINAL
WHERE anomaly_type = 'frequent_orders'
GROUP BY anomaly_group_id
HAVING customers != 1 OR products != 1 OR prices != 1 OR invalid_quantity != 0
    OR span_seconds > 420 OR total_orders > 8
    OR (total_orders != 8 AND anomaly_group_id + 14 <= (SELECT max(order_id) FROM shop.orders))
ORDER BY anomaly_group_id;
