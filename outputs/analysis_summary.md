# Olist E-commerce Analytics

> Dataset: Brazilian E-Commerce Public Dataset by Olist. This is real, anonymized marketplace transaction data from Brazil, covering 2016–2018. It is not current market data and is not affiliated with Flipkart.

## Executive summary

- Delivered merchandise sales: **R$ 13,221,498.11** across **96,478 delivered orders**; average order value **R$ 137.04**.
- The highest sales month was **2017-11** with **R$ 987,765.37** in delivered item sales.
- The largest category was **health_beauty**, with **R$ 1,233,131.72** across 8,647 delivered orders.
- **8.1%** of 96,470 delivered orders with both actual and estimated dates arrived late; average elapsed delivery time was **12.6 days**.
- Average review score was **4.09/5** across 98,410 valid scored reviews; repeat purchase rate was **3.0%**.

![Olist executive dashboard](charts/executive_dashboard.png)

## Analyst readout

- **Delivery:** AL recorded the highest late-delivery rate among states with at least 100 measured orders: 23.9% across 397 orders. Compare state mix, distance, and seller handoff before proposing an operational change.
- **Customer experience:** the dataset shows 0.6% cancellations among all orders. Cancellations and late deliveries have different denominators and should be reported separately.
- **Review context:** on-time orders averaged 4.30/5 across 87,719 scored orders versus 2.57/5 across 7,619 late orders. This is an association in historical data, not evidence that delivery timing alone caused the score difference.
- **Time coverage:** September 2016 and October 2018 are partial months. Compare complete periods for any month-over-month interpretation; November 2017 is the single-month peak, not proof of a repeatable seasonal pattern.

## Visual analysis

### Monthly sales

![Monthly delivered merchandise sales](charts/monthly_sales.png)

### Category concentration

![Delivered sales by category](charts/category_sales.png)

### Delivery reliability

![Late delivery rate by state](charts/late_delivery_by_state.png)

### Review distribution

![Review score distribution](charts/review_distribution.png)

### Payment mix

![Recorded payment value by method](charts/payment_mix.png)

### Order status

![Order status mix](charts/order_status.png)

## Order-status detail

| Status | Orders | Share |
| --- | ---: | ---: |
| delivered | 96,478 | 97.02% |
| shipped | 1,107 | 1.11% |
| canceled | 625 | 0.63% |
| unavailable | 609 | 0.61% |
| invoiced | 314 | 0.32% |
| processing | 301 | 0.30% |
| created | 5 | 0.01% |
| approved | 2 | 0.00% |

## Data preparation

- Removed 0 duplicate orders row(s) using order_id.
- Removed 0 duplicate items row(s) using order_id, order_item_id.
- Removed 0 duplicate customers row(s) using customer_id.
- Removed 0 duplicate products row(s) using product_id.
- Removed 0 duplicate payments row(s) using order_id, payment_sequential.
- Removed 0 duplicate sellers row(s) using seller_id.
- Removed 0 duplicate translation row(s) using product_category_name.
- Removed 814 repeated review IDs, keeping the latest answer timestamp.
- Removed 0 orders without IDs, customers, or purchase timestamps.
- Removed 0 item rows missing keys/prices or containing negative values.
- Removed 0 orders with unknown customers and 0 items with unknown order, product, or seller references.
- Translated product categories where a mapping exists; missing city, state, and category labels use Unknown.
- Reduced geolocation data from 1,000,163 point rows to 19,015 median postcode-prefix locations.

## Metric definitions and limits

Merchandise sales sum item-level price for delivered orders; freight and payment value are separate. Average order value divides that item revenue by distinct delivered orders. Late delivery is actual customer delivery after the estimated delivery timestamp and uses only delivered orders with both dates. State comparisons require at least 100 measured deliveries. Repeat purchase uses the anonymized customer_unique_id and at least two delivered orders. Review scores outside one to five are excluded. The source is historical and observational; it contains no cost, margin, promotion, or reliable causal design.

## Source and license

The original nine CSV files are included under data/olist. Source: [Brazilian E-Commerce Public Dataset by Olist on Kaggle](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce). Dataset license: [Creative Commons Attribution-NonCommercial-ShareAlike 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). Keep this attribution and license when redistributing the data or adapted material.
