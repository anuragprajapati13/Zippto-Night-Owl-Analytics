-- Q1. How many delivered orders are there after cleaning (all 16 weeks)?
SELECT COUNT(*) AS delivered_orders
FROM orders;

-- Q2. What is net GMV by city since launch, ranked?
WITH totals AS (
    SELECT city, SUM(net_gmv) AS net_gmv
    FROM orders
    WHERE since_launch
    GROUP BY city
)
SELECT DENSE_RANK() OVER (ORDER BY net_gmv DESC) AS city_rank,
       city, ROUND(net_gmv, 2) AS net_gmv_inr
FROM totals
ORDER BY city_rank, city;

-- Q3. What share of orders since launch are night orders?
SELECT COUNT(*) FILTER (WHERE daypart = 'Night') AS night_orders,
       COUNT(*) AS total_orders,
       ROUND(100.0 * COUNT(*) FILTER (WHERE daypart = 'Night')
                   / NULLIF(COUNT(*), 0), 2) AS night_order_pct
FROM orders
WHERE since_launch;

-- Q4. What is the average order value (GMV) of night and day orders since launch?
SELECT daypart, ROUND(AVG(gmv), 2) AS aov_inr
FROM orders
WHERE since_launch
GROUP BY daypart
ORDER BY daypart;

-- Q5. What is the on-time percentage for night and day orders since launch?
SELECT daypart,
       COUNT(*) FILTER (WHERE delivered_minutes <= promised_minutes) AS on_time_orders,
       COUNT(*) AS total_orders,
       ROUND(100.0 * COUNT(*) FILTER (WHERE delivered_minutes <= promised_minutes)
                   / NULLIF(COUNT(*), 0), 2) AS on_time_pct
FROM orders
WHERE since_launch
GROUP BY daypart
ORDER BY daypart;

-- Q6. What is contribution margin per order for night and day since launch?
SELECT daypart, SUM(order_count) AS orders,
       ROUND(SUM(net_revenue), 2) AS net_revenue_inr,
       ROUND(SUM(rider_cost), 2) AS rider_cost_inr,
       ROUND(SUM(packaging_cost), 2) AS packaging_cost_inr,
       ROUND(SUM(night_store_cost), 2) AS night_store_cost_inr,
       ROUND((SUM(net_revenue) - SUM(rider_cost) - SUM(packaging_cost)
              - SUM(night_store_cost)) / NULLIF(SUM(order_count), 0), 2) AS margin_per_order_inr
FROM unit_economics_ledger
GROUP BY daypart
ORDER BY daypart;

-- Q7. Which city has the most negative contribution margin per night order?
WITH city_margins AS (
    SELECT city, SUM(order_count) AS orders,
           SUM(contribution_margin) / NULLIF(SUM(order_count), 0) AS margin_per_order
    FROM unit_economics_ledger
    WHERE daypart = 'Night'
    GROUP BY city
    HAVING SUM(order_count) > 0
)
SELECT city, orders, ROUND(margin_per_order, 2) AS margin_per_order_inr
FROM city_margins
ORDER BY margin_per_order, city
LIMIT 1;

-- Q8. Of customers with a night order since launch, what percentage placed at least two?
WITH frequency AS (
    SELECT customer_id, COUNT(*) AS night_orders
    FROM orders
    WHERE since_launch AND daypart = 'Night'
    GROUP BY customer_id
)
SELECT COUNT(*) AS night_customers,
       COUNT(*) FILTER (WHERE night_orders >= 2) AS repeat_customers,
       ROUND(100.0 * COUNT(*) FILTER (WHERE night_orders >= 2)
                   / NULLIF(COUNT(*), 0), 2) AS repeat_rate_pct
FROM frequency;

-- Q9. What is refunded GMV as a percentage of GMV for night and day orders since launch?
SELECT daypart, ROUND(SUM(refund_amount), 2) AS refunded_gmv_inr,
       ROUND(SUM(gmv), 2) AS gmv_inr,
       ROUND(100.0 * SUM(refund_amount) / NULLIF(SUM(gmv), 0), 2) AS refund_rate_pct
FROM orders
WHERE since_launch
GROUP BY daypart
ORDER BY daypart;

-- Q10. How many duplicate order rows were removed?
SELECT value AS duplicate_rows_removed
FROM data_quality_counts
WHERE metric = 'duplicate_rows_removed';

-- Q11. How many raw rows have timestamps in UTC?
SELECT value AS raw_utc_rows
FROM data_quality_counts
WHERE metric = 'raw_utc_rows';

-- Q12. How many night orders per assigned user did each experiment group place since launch, and what was the percentage lift?
WITH frequency AS (
    SELECT customer_id, COUNT(*) AS night_orders
    FROM orders
    WHERE since_launch AND daypart = 'Night'
    GROUP BY customer_id
), groups AS (
    SELECT e.experiment_group, COUNT(*) AS assigned_users,
           SUM(COALESCE(f.night_orders, 0)) AS night_orders,
           SUM(COALESCE(f.night_orders, 0)) * 1.0 / COUNT(*) AS orders_per_user
    FROM experiment_assignment e
    LEFT JOIN frequency f USING (customer_id)
    GROUP BY e.experiment_group
)
SELECT g.experiment_group, g.assigned_users, g.night_orders,
       ROUND(g.orders_per_user, 6) AS night_orders_per_user,
       CASE WHEN g.experiment_group = 'free_delivery'
            THEN ROUND(100.0 * (g.orders_per_user / NULLIF(c.orders_per_user, 0) - 1), 2)
            ELSE 0.0 END AS lift_vs_control_pct
FROM groups g
CROSS JOIN (SELECT orders_per_user FROM groups WHERE experiment_group = 'control') c
ORDER BY CASE WHEN g.experiment_group = 'control' THEN 0 ELSE 1 END;
