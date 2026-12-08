{% set tf = get_time_filter("day", target_type="Date", remove_filter=True) %}
{% set categories = filter_values("category", remove_filter=True) %}
WITH per_customer AS (
    SELECT
        user_id,
        min(day) AS first_day,
        sum(orders) AS total_orders,
        sum(revenue) AS total_revenue
    FROM shop.mv_customer_activity_daily
    WHERE 1 = 1
    {% if tf.from_expr %}
        AND day >= {{ tf.from_expr }}
    {% endif %}
    {% if tf.to_expr %}
        AND day < {{ tf.to_expr }}
    {% endif %}
    {% if categories %}
        AND category IN {{ categories | where_in }}
    {% endif %}
    GROUP BY user_id
), per_segment AS (
    SELECT
        multiIf(
            total_orders <= 30, '1. Низкая активность',
            total_orders <= 100, '2. Средняя активность',
            '3. Высокая активность'
        ) AS segment,
        min(first_day) AS day,
        count() AS customers,
        sum(total_revenue) AS revenue
    FROM per_customer
    GROUP BY segment
), shares AS (
    SELECT
        day,
        segment,
        toFloat64(customers) / nullIf(sum(customers) OVER (), 0) AS customer_share,
        toFloat64(revenue) / nullIf(sum(toFloat64(revenue)) OVER (), 0) AS revenue_share
    FROM per_segment
)
SELECT
    day,
    -- Служебная колонка для сопоставления native filter.
    -- Сам фильтр применяется внутри per_customer, до группировки.
    CAST('' AS String) AS category,
    segment,
    item.1 AS indicator,
    item.2 AS share
FROM shares
ARRAY JOIN [
    ('Покупатели', customer_share),
    ('Выручка', revenue_share)
] AS item
