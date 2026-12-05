# Power BI · Olist real-data model

This folder contains a Power BI import package built from the Olist Brazilian marketplace dataset. It includes model CSVs, Power Query loaders, DAX measures, and a report theme; it is not a native `.pbix` file.

## Load the model

1. Run `python src/run_analysis.py` from the repository root to refresh the model CSVs.
2. In Power BI Desktop, create a text parameter named `pDataFolder` with the full path to this `outputs/powerbi` folder.
3. For each `Load_*.pq` file, create a blank query, paste the M code into Advanced Editor, and rename the query to match its CSV/table name.
4. Set dates to Date, IDs to Text, flags to Whole Number, and sales, freight, payment, delivery days, and review scores to numeric types.
5. Create the single-direction relationships below. `FactOrders` is the order-level hub for the three order-detail facts.
6. Add each measure in `Measures.dax` to the model. Mark `DimDate` as the date table using its `date` column.
7. Apply `theme.json` and use the page suggestions below. Save the report as `Olist_Ecommerce_Analytics.pbix` in Power BI Desktop.

## Relationships

| One side | Many side | Key |
| --- | --- | --- |
| `DimDate[date]` | `FactOrders[purchase_date]` | Purchase date |
| `DimCustomers[customer_unique_id]` | `FactOrders[customer_unique_id]` | Stable anonymized customer |
| `FactOrders[order_id]` | `FactOrderItems[order_id]` | Order to item lines |
| `FactOrders[order_id]` | `FactPayments[order_id]` | Order to payment installments |
| `FactOrders[order_id]` | `FactReviews[order_id]` | Order to review |
| `DimProducts[product_id]` | `FactOrderItems[product_id]` | Product |
| `DimSellers[seller_id]` | `FactOrderItems[seller_id]` | Seller |

Keep filter direction single. Merchandise price, freight, and payment value stay separate to avoid confusing the different grains and amounts.

## Report pages

### Executive overview

- KPI cards: delivered merchandise sales, delivered orders, average order value, cancellation rate, late-delivery rate, average review score.
- Monthly line: delivered item sales by `DimDate[year_month]`; call out that September 2016 and October 2018 are partial months.
- Ranked bar: delivered sales by product category, with contribution share.
- Status mix: distinct order count by `FactOrders[order_status]`.

### Delivery and customer experience

- State comparison: late-delivery rate and measured-order count by `DimCustomers[state]`; filter to states with at least 100 measured deliveries and show the 8.1% overall reference.
- Review analysis: review score distribution and average score by late/on-time order group. Label the comparison as descriptive, not causal.
- Customer repeat purchase: purchasing customers, customers with two or more delivered orders, and repeat-customer rate.

### Payment and assortment

- Payment method: recorded payment value and distinct paid orders by `FactPayments[payment_type]`.
- Category detail: delivered sales, item lines, delivered orders, and review score by product category.
- Seller view: delivered merchandise sales and delivered orders by seller or seller state.

## Metric notes

Delivered merchandise sales sum `FactOrderItems[price]` for delivered orders and exclude freight. Late-delivery rate uses delivered orders with both actual and estimated dates. Cancellation rate uses all source orders as its denominator. Payment value is recorded separately from merchandise revenue. The source is anonymized Olist marketplace data from Brazil, 2016–2018; it is historical and does not establish causation or describe today's market.
