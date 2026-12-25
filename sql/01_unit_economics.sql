
CREATE OR REPLACE VIEW store_night_economics AS
WITH actual AS (
    SELECT store_id, order_date, COUNT(*) AS night_orders
    FROM orders
    WHERE since_launch AND daypart = 'Night'
    GROUP BY store_id, order_date
)
SELECT c.*,
       COALESCE(a.night_orders, 0) AS night_orders,
       CASE WHEN COALESCE(a.night_orders, 0) > 0
            THEN c.night_store_cost / a.night_orders
            ELSE 0 END AS store_cost_per_order,
       CASE WHEN COALESCE(a.night_orders, 0) = 0
            THEN c.night_store_cost ELSE 0 END AS unallocated_store_cost
FROM night_store_calendar c
LEFT JOIN actual a USING (store_id, order_date);



CREATE OR REPLACE VIEW order_economics AS
WITH costed AS (
    SELECT o.*,
           CASE WHEN o.hour < 4 THEN '00:00-04:00'
                WHEN o.hour < 6 THEN '04:00-06:00'
                WHEN o.hour < 22 THEN '06:00-22:00'
                ELSE '22:00-24:00' END AS hour_band,
           c.gross_margin_on_goods * (o.gmv - o.discount) AS goods_revenue,
           c.gross_margin_on_goods * (o.gmv - o.discount) + o.delivery_fee AS net_revenue,
           h.rider_cost_per_order AS rider_cost,
           c.packaging_cost_per_order AS packaging_cost,
           CASE WHEN o.since_launch AND o.daypart = 'Night'
                THEN n.store_cost_per_order ELSE 0 END AS allocated_store_cost
    FROM orders o
    JOIN rider_cost_by_hour h ON o.hour = h.hour
    CROSS JOIN cost_sheet c
    LEFT JOIN store_night_economics n
        ON o.store_id = n.store_id AND o.order_date = n.order_date
        AND o.since_launch AND o.daypart = 'Night'
)
SELECT *,
       net_revenue - rider_cost - packaging_cost AS margin_before_store_cost,
       net_revenue - rider_cost - packaging_cost - allocated_store_cost AS contribution_margin
FROM costed;



CREATE OR REPLACE VIEW unit_economics_ledger AS
SELECT city, order_date, week_start, study_week, daypart, hour_band,
       experiment_group,
       1 AS order_count, gmv, discount, refund_amount, net_gmv,
       delivery_fee, goods_revenue, net_revenue,
       rider_cost, packaging_cost, allocated_store_cost AS night_store_cost,
       0.0 AS unallocated_store_cost, contribution_margin
FROM order_economics
WHERE since_launch
UNION ALL
SELECT city, order_date, week_start, study_week,
       'Night', '00:00-04:00', 'Unallocated',
       0, 0.0, 0.0, 0.0, 0.0,
       0.0, 0.0, 0.0,
       0.0, 0.0, night_store_cost,
       night_store_cost, -night_store_cost
FROM store_night_economics
WHERE night_orders = 0;


CREATE OR REPLACE VIEW unit_economics_by_daypart AS SELECT daypart, 
    SUM(order_count) AS orders,
    SUM(gmv) AS gmv,
    SUM(discount) AS discounts,
    SUM(refund_amount) AS refunds,
    SUM(net_gmv) AS net_gmv,
    SUM(delivery_fee) AS delivery_fees,
    SUM(goods_revenue) AS goods_revenue,
    SUM(net_revenue) AS net_revenue,
    SUM(rider_cost) AS rider_cost,
    SUM(packaging_cost) AS packaging_cost,
    SUM(night_store_cost) AS night_store_cost,
    SUM(unallocated_store_cost) AS unallocated_store_cost,
    SUM(contribution_margin) AS contribution_margin,
    SUM(gmv) / NULLIF(SUM(order_count), 0) AS aov,
    SUM(net_revenue) / NULLIF(SUM(order_count), 0) AS revenue_per_order,
    SUM(rider_cost) / NULLIF(SUM(order_count), 0) AS rider_cost_per_order,
    SUM(packaging_cost) / NULLIF(SUM(order_count), 0) AS packaging_cost_per_order,
    SUM(night_store_cost) / NULLIF(SUM(order_count), 0) AS store_cost_per_order,
    SUM(contribution_margin) / NULLIF(SUM(order_count), 0) AS margin_per_order
 FROM unit_economics_ledger GROUP BY daypart;
CREATE OR REPLACE VIEW unit_economics_by_city_daypart AS SELECT city, daypart, 
    SUM(order_count) AS orders,
    SUM(gmv) AS gmv,
    SUM(discount) AS discounts,
    SUM(refund_amount) AS refunds,
    SUM(net_gmv) AS net_gmv,
    SUM(delivery_fee) AS delivery_fees,
    SUM(goods_revenue) AS goods_revenue,
    SUM(net_revenue) AS net_revenue,
    SUM(rider_cost) AS rider_cost,
    SUM(packaging_cost) AS packaging_cost,
    SUM(night_store_cost) AS night_store_cost,
    SUM(unallocated_store_cost) AS unallocated_store_cost,
    SUM(contribution_margin) AS contribution_margin,
    SUM(gmv) / NULLIF(SUM(order_count), 0) AS aov,
    SUM(net_revenue) / NULLIF(SUM(order_count), 0) AS revenue_per_order,
    SUM(rider_cost) / NULLIF(SUM(order_count), 0) AS rider_cost_per_order,
    SUM(packaging_cost) / NULLIF(SUM(order_count), 0) AS packaging_cost_per_order,
    SUM(night_store_cost) / NULLIF(SUM(order_count), 0) AS store_cost_per_order,
    SUM(contribution_margin) / NULLIF(SUM(order_count), 0) AS margin_per_order
 FROM unit_economics_ledger GROUP BY city, daypart;
CREATE OR REPLACE VIEW unit_economics_by_hour_band_city AS SELECT city, daypart, hour_band, 
    SUM(order_count) AS orders,
    SUM(gmv) AS gmv,
    SUM(discount) AS discounts,
    SUM(refund_amount) AS refunds,
    SUM(net_gmv) AS net_gmv,
    SUM(delivery_fee) AS delivery_fees,
    SUM(goods_revenue) AS goods_revenue,
    SUM(net_revenue) AS net_revenue,
    SUM(rider_cost) AS rider_cost,
    SUM(packaging_cost) AS packaging_cost,
    SUM(night_store_cost) AS night_store_cost,
    SUM(unallocated_store_cost) AS unallocated_store_cost,
    SUM(contribution_margin) AS contribution_margin,
    SUM(gmv) / NULLIF(SUM(order_count), 0) AS aov,
    SUM(net_revenue) / NULLIF(SUM(order_count), 0) AS revenue_per_order,
    SUM(rider_cost) / NULLIF(SUM(order_count), 0) AS rider_cost_per_order,
    SUM(packaging_cost) / NULLIF(SUM(order_count), 0) AS packaging_cost_per_order,
    SUM(night_store_cost) / NULLIF(SUM(order_count), 0) AS store_cost_per_order,
    SUM(contribution_margin) / NULLIF(SUM(order_count), 0) AS margin_per_order
 FROM unit_economics_ledger GROUP BY city, daypart, hour_band;
