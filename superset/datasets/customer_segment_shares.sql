{% set tf = get_time_filter("day", target_type="Date", remove_filter=True) %}
{% set categories = filter_values("category", remove_filter=True) %}

-- Ограничиваем период фактическими границами истории магазина.
WITH data_bounds AS (
    SELECT
        min(day) AS data_start,
        addDays(max(day), 1) AS data_end
    FROM shop.mv_customer_activity_daily
), period_bounds AS (
    SELECT
        {% if tf.from_expr %}
            greatest(data_start, toDate({{ tf.from_expr }})) AS period_start,
        {% else %}
            data_start AS period_start,
        {% endif %}
        {% if tf.to_expr %}
            least(data_end, toDate({{ tf.to_expr }})) AS period_end
        {% else %}
            data_end AS period_end
        {% endif %}
    FROM data_bounds
), period AS (
    SELECT
        period_start,
        period_end,
        greatest(dateDiff('day', period_start, period_end), 1) AS period_days
    FROM period_bounds
), per_customer AS (
    SELECT
        user_id,
        min(day) AS first_day,
        sum(orders) AS total_orders,
        p.period_days AS observation_days,
        {% if categories %}
            sumIf(orders, category IN {{ categories | where_in }}) AS selected_orders,
            sumIf(revenue, category IN {{ categories | where_in }}) AS selected_revenue
        {% else %}
            sum(orders) AS selected_orders,
            sum(revenue) AS selected_revenue
        {% endif %}
    FROM shop.mv_customer_activity_daily
    CROSS JOIN period AS p
    WHERE day >= p.period_start AND day < p.period_end
    GROUP BY user_id, p.period_days
), per_segment AS (
    SELECT
        -- Сохраняем исходные пороги 30 и 100 заказов за 334 дня.
        -- Приводим частоту покупок к одинаковой продолжительности периода.
        multiIf(
            total_orders * 334 <= 30 * observation_days, '1. Низкая активность',
            total_orders * 334 <= 100 * observation_days, '2. Средняя активность',
            '3. Высокая активность'
        ) AS segment,
        min(first_day) AS day,
        count() AS customers,
        sum(selected_revenue) AS revenue
    FROM per_customer
    WHERE selected_orders > 0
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
    -- Категория влияет на состав покупателей и выручку, но не на их сегмент.
    CAST('' AS String) AS category,
    segment,
    item.1 AS indicator,
    item.2 AS share
FROM shares
ARRAY JOIN [
    ('Покупатели', customer_share),
    ('Выручка', revenue_share)
] AS item
