-- Monthly delivered merchandise sales. Item price excludes freight.
SELECT strftime('%Y-%m', o.purchase_timestamp) AS month,
       ROUND(SUM(i.price), 2) AS merchandise_sales,
       COUNT(DISTINCT o.order_id) AS delivered_orders,
       ROUND(SUM(i.price) / COUNT(DISTINCT o.order_id), 2) AS average_order_value
FROM orders o
JOIN order_items i USING (order_id)
WHERE o.order_status = 'delivered'
GROUP BY month
ORDER BY month;

-- Category revenue and cumulative contribution for a Pareto view.
WITH category_sales AS (
    SELECT p.product_category AS category, ROUND(SUM(i.price), 2) AS merchandise_sales
    FROM order_items i
    JOIN orders o USING (order_id)
    JOIN products p USING (product_id)
    WHERE o.order_status = 'delivered'
    GROUP BY p.product_category
)
SELECT category, merchandise_sales,
       ROUND(100.0 * merchandise_sales / SUM(merchandise_sales) OVER (), 2) AS sales_share_pct,
       ROUND(100.0 * SUM(merchandise_sales) OVER (ORDER BY merchandise_sales DESC ROWS UNBOUNDED PRECEDING)
             / SUM(merchandise_sales) OVER (), 2) AS cumulative_share_pct
FROM category_sales
ORDER BY merchandise_sales DESC;

-- Status mix uses all source orders as the denominator.
SELECT order_status, COUNT(*) AS orders,
       ROUND(100.0 * COUNT(*) / (SELECT COUNT(*) FROM orders), 2) AS order_pct
FROM orders
GROUP BY order_status
ORDER BY orders DESC;

-- Overall delivery reliability among delivered orders with both timestamps.
SELECT COUNT(*) AS measured_orders,
       SUM(CASE WHEN delivered_timestamp > estimated_delivery_timestamp THEN 1 ELSE 0 END) AS late_orders,
       ROUND(100.0 * SUM(CASE WHEN delivered_timestamp > estimated_delivery_timestamp THEN 1 ELSE 0 END) / COUNT(*), 2) AS late_pct,
       ROUND(AVG(julianday(delivered_timestamp) - julianday(purchase_timestamp)), 1) AS average_delivery_days
FROM orders
WHERE order_status = 'delivered'
  AND delivered_timestamp IS NOT NULL
  AND estimated_delivery_timestamp IS NOT NULL;

-- Late delivery rates use only delivered orders with both actual and estimated dates.
-- Require at least 100 observations before comparing states.
SELECT c.customer_state AS state, COUNT(*) AS measured_orders,
       SUM(CASE WHEN o.delivered_timestamp > o.estimated_delivery_timestamp THEN 1 ELSE 0 END) AS late_orders,
       ROUND(100.0 * SUM(CASE WHEN o.delivered_timestamp > o.estimated_delivery_timestamp THEN 1 ELSE 0 END) / COUNT(*), 2) AS late_pct
FROM orders o
JOIN customers c USING (customer_id)
WHERE o.order_status = 'delivered'
  AND o.delivered_timestamp IS NOT NULL
  AND o.estimated_delivery_timestamp IS NOT NULL
GROUP BY c.customer_state
HAVING COUNT(*) >= 100
ORDER BY late_pct DESC;

-- Payment value is a separate accounting grain from merchandise price.
SELECT payment_type, COUNT(DISTINCT order_id) AS paid_orders,
       ROUND(SUM(payment_value), 2) AS payment_value
FROM payments
GROUP BY payment_type
ORDER BY payment_value DESC;

-- Customer repeat purchase rate uses the anonymized stable customer ID.
WITH customer_orders AS (
    SELECT c.customer_unique_id, COUNT(DISTINCT o.order_id) AS delivered_orders
    FROM customers c
    JOIN orders o USING (customer_id)
    WHERE o.order_status = 'delivered'
    GROUP BY c.customer_unique_id
)
SELECT COUNT(*) AS purchasing_customers,
       SUM(CASE WHEN delivered_orders >= 2 THEN 1 ELSE 0 END) AS repeat_customers,
       ROUND(100.0 * SUM(CASE WHEN delivered_orders >= 2 THEN 1 ELSE 0 END) / COUNT(*), 2) AS repeat_customer_pct
FROM customer_orders;

-- Review score comparison by delivery outcome. Observational, not causal.
WITH order_reviews AS (
    SELECT order_id, AVG(review_score) AS average_score
    FROM reviews
    WHERE review_score BETWEEN 1 AND 5
    GROUP BY order_id
)
SELECT CASE WHEN o.delivered_timestamp > o.estimated_delivery_timestamp THEN 'Late' ELSE 'On time' END AS delivery_group,
       COUNT(DISTINCT o.order_id) AS orders,
       ROUND(AVG(r.average_score), 2) AS average_review_score
FROM orders o
JOIN order_reviews r USING (order_id)
WHERE o.order_status = 'delivered'
  AND o.delivered_timestamp IS NOT NULL
  AND o.estimated_delivery_timestamp IS NOT NULL
GROUP BY delivery_group
ORDER BY delivery_group;
