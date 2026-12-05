# Brazilian E-Commerce Analytics · Olist (2016–2018)

An end-to-end portfolio analysis built on **real, anonymized marketplace transactions** from Olist in Brazil. The project cleans the nine source tables, models them in SQLite, answers sales and delivery questions with SQL, and communicates the findings through Python charts, an Excel workbook, and Power BI import assets.

> **Real data, historical period:** this project uses Olist marketplace records from 2016–2018. It is not synthetic data, current market data, or a Flipkart dataset. Source and license details are listed below.

## Executive dashboard

[![Olist executive dashboard with sales, order, delivery, category, and review KPIs](outputs/charts/executive_dashboard.png)](outputs/charts/executive_dashboard.png)

## Key results

| Metric | Olist result | Definition |
| --- | ---: | --- |
| Delivered merchandise sales | R$ 13.22M | Item price for delivered orders; freight excluded |
| Delivered orders | 96,478 | Distinct delivered order IDs |
| Average order value | R$ 137.04 | Delivered merchandise sales ÷ delivered orders |
| Cancellation rate | 0.63% | Canceled orders ÷ all 99,441 orders |
| Late delivery rate | 8.11% | Late deliveries ÷ 96,470 delivered orders with both dates |
| Average review score | 4.09 / 5 | 98,410 valid review scores |
| Repeat customer rate | 3.00% | 2,801 repeat buyers ÷ 93,358 purchasing customers |

All values are calculated from the included source files. Definitions and detailed findings are in [`outputs/analysis_summary.md`](outputs/analysis_summary.md).

## Analyst readout

- **Delivery reliability:** Alagoas (AL) has the highest late-delivery rate among states with at least 100 measured orders: 23.9% across 397 orders, compared with 8.1% overall. This flags a follow-up area; the descriptive comparison does not identify the cause.
- **Category mix:** Health and beauty is the largest delivered category at R$ 1.23M, or about 9.3% of merchandise sales. The mix is broad rather than dependent on one category.
- **Customer experience:** on-time orders average 4.30/5 across 87,719 scored orders versus 2.57/5 across 7,619 late scored orders. This is an observed association, not proof that delivery timing alone caused lower scores.
- **Time trend:** November 2017 is the strongest month in delivered item sales. September 2016 and October 2018 are partial months, and the historical period is too short to claim a recurring seasonal pattern.

## Visual analysis

### Delivered sales over time

![Monthly delivered merchandise sales in BRL](outputs/charts/monthly_sales.png)

### Category performance

![Top product categories by delivered merchandise sales](outputs/charts/category_sales.png)

### Delivery reliability

![Late delivery rates by state with counts and overall benchmark](outputs/charts/late_delivery_by_state.png)

### Customer reviews

![Distribution of valid order review scores](outputs/charts/review_distribution.png)

### Payment mix

![Recorded payment value by method](outputs/charts/payment_mix.png)

### Order status

![Order status mix across all source orders](outputs/charts/order_status.png)

## What this project demonstrates

- **Python and data quality:** load and validate nine related CSVs, deduplicate source keys, normalize timestamps and categories, check foreign keys, document dropped rows, and reduce repeated geolocation points to median postcode-prefix locations.
- **SQL and relational modeling:** create a normalized SQLite database and query monthly sales, category concentration, status mix, delivery performance, payment methods, review scores, and repeat purchase behavior.
- **Metric discipline:** keep delivered item revenue separate from freight and recorded payment value; show the denominator and sample size for operational rates.
- **Visualization:** create an executive dashboard plus focused charts with clear units, sample thresholds, and partial-period caveats.
- **Portfolio communication:** explain findings, definitions, data quality treatments, and limits without presenting correlation as causation.
- **Analytics tools:** include an editable Excel workbook, Power BI star-schema CSVs, Power Query loaders, DAX measures, and a report theme.

## Data workflow

```mermaid
flowchart LR
    A[9 original Olist CSVs] --> B[Python cleaning and validation]
    B --> C[9 cleaned relational CSVs]
    B --> D[SQLite database]
    D --> E[SQL analysis tables]
    E --> F[Charts and findings]
    C --> G[Power BI model tables]
    E --> H[Excel analysis workbook]
```

## Run the project

Requirements: Python 3.10 or newer.

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python src/run_analysis.py
```

The raw dataset is included in `data/olist/`, so the pipeline does not need a download step. Running it regenerates the cleaned CSVs in `data/processed/olist/`, the SQLite database, analysis tables, Python charts, Power BI model files, and written findings. The Excel workbook in `outputs/` is a formatted snapshot of the same real-data analysis; the raw and cleaned CSVs remain available separately for inspection.

## Files for review

- [`src/analyze_olist.py`](src/analyze_olist.py) — complete Python cleaning, SQL, visualization, workbook-input, and Power BI export workflow.
- [`sql/olist_schema.sql`](sql/olist_schema.sql) — relational SQLite schema for the cleaned tables.
- [`sql/olist_queries.sql`](sql/olist_queries.sql) — readable SQL analysis queries.
- [`data/olist/`](data/olist/) — all nine original, uncleaned Olist CSV tables.
- [`data/processed/olist/`](data/processed/olist/) — normalized, cleaned CSV tables for review and reuse.
- [`outputs/tables/`](outputs/tables/) — SQL result tables, metric definitions, data-quality audit, and KPI values.
- [`outputs/portfolio_analysis.xlsx`](outputs/portfolio_analysis.xlsx) — formatted overview, analysis tables, and editable charts.
- [`outputs/powerbi/`](outputs/powerbi/) — real-data model tables, Power Query loaders, DAX measures, theme, and report instructions.

## Power BI

Power BI Desktop was not available in the build environment, so this repository contains a ready-to-import model package rather than a native `.pbix` file. The model separates orders, order items, payments, and reviews, with customer, product, seller, and date dimensions. See [`outputs/powerbi/README.md`](outputs/powerbi/README.md) for relationships and suggested report pages.

## Source, license, and limitations

Source: [Brazilian E-Commerce Public Dataset by Olist](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce). Kaggle describes it as real, anonymized marketplace data with about 100,000 Brazilian orders from 2016–2018. The data is distributed under [CC BY-NC-SA 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/); retain attribution and check the noncommercial/share-alike terms before redistribution or commercial use. This portfolio project is not affiliated with Olist or Kaggle.

The data ends in 2018 and does not include item costs, margins, discounts, or a complete returns/refunds history. The analysis is descriptive and cannot establish cause and effect or support claims about today's Brazilian e-commerce market.
