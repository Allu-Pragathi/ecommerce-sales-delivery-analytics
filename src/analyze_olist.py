"""Clean, analyze, and visualize the real Olist Brazilian marketplace dataset."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.patches import FancyBboxPatch


ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "data" / "olist"
PROCESSED = ROOT / "data" / "processed" / "olist"
OUTPUT = ROOT / "outputs"
TABLES = OUTPUT / "tables"
CHARTS = OUTPUT / "charts"
POWERBI = OUTPUT / "powerbi"
DB = ROOT / "data" / "olist_analytics.db"

FILES = {
    "orders": "olist_orders_dataset.csv",
    "items": "olist_order_items_dataset.csv",
    "customers": "olist_customers_dataset.csv",
    "products": "olist_products_dataset.csv",
    "payments": "olist_order_payments_dataset.csv",
    "reviews": "olist_order_reviews_dataset.csv",
    "sellers": "olist_sellers_dataset.csv",
    "geolocation": "olist_geolocation_dataset.csv",
    "translation": "product_category_name_translation.csv",
}
REQUIRED = {
    "orders": {"order_id", "customer_id", "order_status", "order_purchase_timestamp",
               "order_delivered_customer_date", "order_estimated_delivery_date"},
    "items": {"order_id", "order_item_id", "product_id", "seller_id", "price", "freight_value"},
    "customers": {"customer_id", "customer_unique_id", "customer_city", "customer_state"},
    "products": {"product_id", "product_category_name"},
    "payments": {"order_id", "payment_sequential", "payment_type", "payment_installments", "payment_value"},
    "reviews": {"review_id", "order_id", "review_score", "review_answer_timestamp"},
    "sellers": {"seller_id", "seller_zip_code_prefix", "seller_city", "seller_state"},
    "geolocation": {"geolocation_zip_code_prefix", "geolocation_lat", "geolocation_lng", "geolocation_city", "geolocation_state"},
    "translation": {"product_category_name", "product_category_name_english"},
}
DATE_COLUMNS = ("order_purchase_timestamp", "order_approved_at", "order_delivered_carrier_date",
                "order_delivered_customer_date", "order_estimated_delivery_date")
PALETTE = {
    "navy": "#17324D", "blue": "#2F6B8A", "teal": "#14998A", "gold": "#E7A23B",
    "coral": "#D9675B", "ink": "#22313F", "muted": "#647585", "grid": "#E5EBF0",
    "paper": "#F4F7FA", "white": "#FFFFFF", "light_blue": "#B9D4E2",
}


def load_sources() -> dict[str, pd.DataFrame]:
    missing = [filename for filename in FILES.values() if not (SOURCE / filename).exists()]
    if missing:
        expected = "\n".join(f"  - {name}" for name in missing)
        raise FileNotFoundError(f"Olist source files are missing from {SOURCE}:\n{expected}")
    result = {}
    for name, filename in FILES.items():
        frame = pd.read_csv(SOURCE / filename, encoding="latin-1" if name == "reviews" else "utf-8-sig")
        absent = REQUIRED[name] - set(frame.columns)
        if absent:
            raise ValueError(f"{filename} is missing required columns: {', '.join(sorted(absent))}")
        result[name] = frame
    return result


def clean_sources(raw: dict[str, pd.DataFrame]) -> tuple[dict[str, pd.DataFrame], pd.DataFrame, list[str]]:
    frames = {name: frame.copy() for name, frame in raw.items()}
    audit: list[dict] = []
    notes: list[str] = []

    for frame in frames.values():
        for col in frame.select_dtypes(include="object").columns:
            frame[col] = frame[col].map(lambda value: value.strip() if isinstance(value, str) else value)
    for col in DATE_COLUMNS:
        if col in frames["orders"]:
            frames["orders"][col] = pd.to_datetime(frames["orders"][col], errors="coerce")
    for col in ("review_creation_date", "review_answer_timestamp"):
        if col in frames["reviews"]:
            frames["reviews"][col] = pd.to_datetime(frames["reviews"][col], errors="coerce")
    for frame, cols in ((frames["items"], ("price", "freight_value")),
                        (frames["payments"], ("payment_value", "payment_installments")),
                        (frames["reviews"], ("review_score",)),
                        (frames["geolocation"], ("geolocation_lat", "geolocation_lng"))):
        for col in cols:
            frame[col] = pd.to_numeric(frame[col], errors="coerce")

    keys = {
        "orders": ["order_id"], "items": ["order_id", "order_item_id"],
        "customers": ["customer_id"], "products": ["product_id"],
        "payments": ["order_id", "payment_sequential"], "sellers": ["seller_id"],
        "translation": ["product_category_name"],
    }
    for name, key in keys.items():
        before = len(frames[name])
        frames[name] = frames[name].drop_duplicates(subset=key, keep="first").copy()
        removed = before - len(frames[name])
        audit.append({"source_table": name, "raw_rows": len(raw[name]), "clean_rows": len(frames[name]),
                      "duplicate_rows_removed": removed, "invalid_or_orphan_rows_removed": 0})
        notes.append(f"Removed {removed:,} duplicate {name} row(s) using {', '.join(key)}.")

    # Keep the latest answer if the source contains repeated review IDs.
    review_before = len(frames["reviews"])
    frames["reviews"] = frames["reviews"].sort_values("review_answer_timestamp").drop_duplicates("review_id", keep="last")
    review_dupes = review_before - len(frames["reviews"])
    audit.append({"source_table": "reviews", "raw_rows": len(raw["reviews"]), "clean_rows": len(frames["reviews"]),
                  "duplicate_rows_removed": review_dupes, "invalid_or_orphan_rows_removed": 0})
    notes.append(f"Removed {review_dupes:,} repeated review IDs, keeping the latest answer timestamp.")

    # Validate required order and item fields without making guesses about missing revenue.
    orders = frames["orders"].copy()
    orders["order_status"] = orders["order_status"].str.lower().replace("", pd.NA).fillna("unknown")
    before = len(orders)
    orders = orders.dropna(subset=["order_id", "customer_id", "order_purchase_timestamp"])
    audit.append({"source_table": "orders", "raw_rows": len(raw["orders"]), "clean_rows": len(orders),
                  "duplicate_rows_removed": 0, "invalid_or_orphan_rows_removed": before - len(orders)})
    notes.append(f"Removed {before - len(orders):,} orders without IDs, customers, or purchase timestamps.")

    items = frames["items"].copy()
    before = len(items)
    items = items.dropna(subset=["order_id", "order_item_id", "product_id", "seller_id", "price", "freight_value"])
    items = items[(items["price"] >= 0) & (items["freight_value"] >= 0)].copy()
    audit.append({"source_table": "items", "raw_rows": len(raw["items"]), "clean_rows": len(items),
                  "duplicate_rows_removed": 0, "invalid_or_orphan_rows_removed": before - len(items)})
    notes.append(f"Removed {before - len(items):,} item rows missing keys/prices or containing negative values.")

    customers = frames["customers"].dropna(subset=["customer_id", "customer_unique_id"]).copy()
    customers["customer_city"] = customers["customer_city"].fillna("Unknown").replace("", "Unknown")
    customers["customer_state"] = customers["customer_state"].fillna("Unknown").replace("", "Unknown")
    products = frames["products"].dropna(subset=["product_id"]).copy()
    translation = frames["translation"]
    products = products.merge(translation, how="left", on="product_category_name", validate="many_to_one")
    products["product_category"] = products["product_category_name_english"].fillna(products["product_category_name"]).fillna("Unknown")
    products = products[["product_id", "product_category"]].drop_duplicates("product_id")
    sellers = frames["sellers"].dropna(subset=["seller_id"]).copy()
    sellers["seller_city"] = sellers["seller_city"].fillna("Unknown").replace("", "Unknown")
    sellers["seller_state"] = sellers["seller_state"].fillna("Unknown").replace("", "Unknown")

    # The geolocation source repeats postcode coordinates. Summarize to one stable
    # median point per prefix and retain its most frequent city and state labels.
    geo = frames["geolocation"].dropna(subset=["geolocation_zip_code_prefix", "geolocation_lat", "geolocation_lng"]).copy()
    geo = geo.drop_duplicates(subset=["geolocation_zip_code_prefix", "geolocation_lat", "geolocation_lng"])
    geo["geolocation_city"] = geo["geolocation_city"].fillna("Unknown").replace("", "Unknown")
    geo["geolocation_state"] = geo["geolocation_state"].fillna("Unknown").replace("", "Unknown")
    geo = geo.groupby("geolocation_zip_code_prefix", as_index=False).agg(
        latitude=("geolocation_lat", "median"), longitude=("geolocation_lng", "median"),
        city=("geolocation_city", lambda col: col.mode().iloc[0] if not col.mode().empty else "Unknown"),
        state=("geolocation_state", lambda col: col.mode().iloc[0] if not col.mode().empty else "Unknown"),
    )

    payments = frames["payments"].dropna(subset=["order_id", "payment_sequential", "payment_installments", "payment_value"]).copy()
    payments = payments[payments["payment_value"] >= 0].copy()
    payments["payment_type"] = payments["payment_type"].fillna("unknown").replace("", "unknown")
    reviews = frames["reviews"].dropna(subset=["review_id", "order_id"]).copy()
    reviews["review_score"] = reviews["review_score"].where(frames["reviews"]["review_score"].between(1, 5))

    order_ids, customer_ids = set(orders.order_id), set(customers.customer_id)
    product_ids, seller_ids = set(products.product_id), set(sellers.seller_id)
    orphan_orders = int((~orders.customer_id.isin(customer_ids)).sum())
    orders = orders[orders.customer_id.isin(customer_ids)].copy()
    valid_order_ids = set(orders.order_id)
    before_items = len(items)
    items = items[items.order_id.isin(valid_order_ids) & items.product_id.isin(product_ids) & items.seller_id.isin(seller_ids)].copy()
    orphan_items = before_items - len(items)
    payments = payments[payments.order_id.isin(valid_order_ids)].copy()
    reviews = reviews[reviews.order_id.isin(valid_order_ids)].copy()
    notes.append(f"Removed {orphan_orders:,} orders with unknown customers and {orphan_items:,} items with unknown order, product, or seller references.")
    notes.append("Translated product categories where a mapping exists; missing city, state, and category labels use Unknown.")
    notes.append(f"Reduced geolocation data from {len(raw['geolocation']):,} point rows to {len(geo):,} median postcode-prefix locations.")

    # Keep a compact relational model with clear grains; raw source files remain unchanged.
    clean = {
        "customers": customers[["customer_id", "customer_unique_id", "customer_city", "customer_state"]],
        "products": products[["product_id", "product_category"]],
        "sellers": sellers[["seller_id", "seller_zip_code_prefix", "seller_city", "seller_state"]],
        "geolocation": geo,
        "orders": orders[["order_id", "customer_id", "order_status", "order_purchase_timestamp",
                           "order_delivered_customer_date", "order_estimated_delivery_date"]].rename(columns={
                               "order_purchase_timestamp": "purchase_timestamp",
                               "order_delivered_customer_date": "delivered_timestamp",
                               "order_estimated_delivery_date": "estimated_delivery_timestamp"}),
        "order_items": items[["order_id", "order_item_id", "product_id", "seller_id", "price", "freight_value"]],
        "payments": payments[["order_id", "payment_sequential", "payment_type", "payment_installments", "payment_value"]],
        "reviews": reviews[["review_id", "order_id", "review_score"]],
        "translation": translation[["product_category_name", "product_category_name_english"]],
    }
    for name, frame in clean.items():
        source_name = "items" if name == "order_items" else name
        if not any(entry["source_table"] == source_name for entry in audit):
            audit.append({"source_table": source_name, "raw_rows": len(raw.get(source_name, [])), "clean_rows": len(frame),
                          "duplicate_rows_removed": 0, "invalid_or_orphan_rows_removed": 0})
        for entry in audit:
            if entry["source_table"] == source_name:
                entry["clean_rows"] = len(frame)
    # Roll the orphan removals into the source table audit.
    next(a for a in audit if a["source_table"] == "orders")["invalid_or_orphan_rows_removed"] += orphan_orders
    item_audit = [a for a in audit if a["source_table"] == "items"]
    item_audit[-1]["invalid_or_orphan_rows_removed"] += orphan_items
    audit_frame = pd.DataFrame(audit).groupby("source_table", sort=False).agg(
        raw_rows=("raw_rows", "max"), clean_rows=("clean_rows", "last"),
        duplicate_rows_removed=("duplicate_rows_removed", "sum"),
        invalid_or_orphan_rows_removed=("invalid_or_orphan_rows_removed", "sum"),
    ).reset_index()
    return clean, audit_frame, notes


def execute_queries(clean: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    if DB.exists():
        DB.unlink()
    DB.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB) as conn:
        conn.executescript((ROOT / "sql" / "olist_schema.sql").read_text(encoding="utf-8"))
        for name, frame in clean.items():
            export = frame.copy()
            for col in export.columns:
                if pd.api.types.is_datetime64_any_dtype(export[col]):
                    export[col] = export[col].dt.strftime("%Y-%m-%d %H:%M:%S")
            export.to_sql(name, conn, index=False, if_exists="append")
        queries = {
            "monthly_sales": """SELECT strftime('%Y-%m',o.purchase_timestamp) month, ROUND(SUM(i.price),2) merchandise_sales,
                COUNT(DISTINCT o.order_id) delivered_orders, ROUND(SUM(i.price)/COUNT(DISTINCT o.order_id),2) average_order_value
                FROM orders o JOIN order_items i USING(order_id) WHERE o.order_status='delivered' GROUP BY month ORDER BY month""",
            "category_sales": """SELECT p.product_category category, COUNT(*) item_lines, COUNT(DISTINCT o.order_id) delivered_orders,
                ROUND(SUM(i.price),2) merchandise_sales FROM order_items i JOIN orders o USING(order_id)
                JOIN products p USING(product_id) WHERE o.order_status='delivered' GROUP BY category ORDER BY merchandise_sales DESC""",
            "state_sales": """SELECT c.customer_state state, COUNT(DISTINCT o.order_id) delivered_orders, ROUND(SUM(i.price),2) merchandise_sales
                FROM orders o JOIN customers c USING(customer_id) JOIN order_items i USING(order_id)
                WHERE o.order_status='delivered' GROUP BY state ORDER BY merchandise_sales DESC""",
            "payment_mix": """SELECT payment_type, COUNT(DISTINCT order_id) paid_orders, ROUND(SUM(payment_value),2) payment_value
                FROM payments GROUP BY payment_type ORDER BY payment_value DESC""",
            "delivery": """SELECT COUNT(*) measured_orders,
                SUM(CASE WHEN delivered_timestamp > estimated_delivery_timestamp THEN 1 ELSE 0 END) late_orders,
                ROUND(100.0*SUM(CASE WHEN delivered_timestamp > estimated_delivery_timestamp THEN 1 ELSE 0 END)/COUNT(*),2) late_pct,
                ROUND(AVG(julianday(delivered_timestamp)-julianday(purchase_timestamp)),1) average_delivery_days
                FROM orders WHERE order_status='delivered' AND delivered_timestamp IS NOT NULL AND estimated_delivery_timestamp IS NOT NULL""",
            "delivery_by_state": """SELECT c.customer_state state, COUNT(*) measured_orders,
                SUM(CASE WHEN o.delivered_timestamp > o.estimated_delivery_timestamp THEN 1 ELSE 0 END) late_orders,
                ROUND(100.0*SUM(CASE WHEN o.delivered_timestamp > o.estimated_delivery_timestamp THEN 1 ELSE 0 END)/COUNT(*),2) late_pct
                FROM orders o JOIN customers c USING(customer_id) WHERE o.order_status='delivered'
                AND o.delivered_timestamp IS NOT NULL AND o.estimated_delivery_timestamp IS NOT NULL
                GROUP BY c.customer_state HAVING COUNT(*)>=100 ORDER BY late_pct DESC""",
            "reviews": """SELECT ROUND(AVG(review_score),2) average_score, COUNT(*) scored_reviews,
                ROUND(100.0*SUM(CASE WHEN review_score<=2 THEN 1 ELSE 0 END)/COUNT(*),2) low_score_pct
                FROM reviews WHERE review_score BETWEEN 1 AND 5""",
            "review_distribution": """SELECT review_score, COUNT(*) review_count FROM reviews WHERE review_score BETWEEN 1 AND 5
                GROUP BY review_score ORDER BY review_score""",
            "review_by_category": """WITH order_reviews AS (SELECT order_id, AVG(review_score) review_score FROM reviews
                WHERE review_score BETWEEN 1 AND 5 GROUP BY order_id), order_categories AS (
                SELECT DISTINCT i.order_id,p.product_category FROM order_items i JOIN products p USING(product_id))
                SELECT oc.product_category category, ROUND(AVG(r.review_score),2) average_review,
                COUNT(DISTINCT r.order_id) reviewed_orders FROM order_categories oc JOIN order_reviews r USING(order_id)
                JOIN orders o USING(order_id) WHERE o.order_status='delivered' GROUP BY oc.product_category
                ORDER BY reviewed_orders DESC""",
            "review_by_delivery": """WITH order_reviews AS (SELECT order_id,AVG(review_score) score FROM reviews
                WHERE review_score BETWEEN 1 AND 5 GROUP BY order_id)
                SELECT CASE WHEN o.delivered_timestamp>o.estimated_delivery_timestamp THEN 'Late' ELSE 'On time' END delivery_group,
                COUNT(DISTINCT o.order_id) orders, ROUND(AVG(r.score),2) average_review
                FROM orders o JOIN order_reviews r USING(order_id) WHERE o.order_status='delivered'
                AND o.delivered_timestamp IS NOT NULL AND o.estimated_delivery_timestamp IS NOT NULL
                GROUP BY delivery_group ORDER BY delivery_group""",
            "order_status": """SELECT order_status, COUNT(*) orders, ROUND(100.0*COUNT(*)/(SELECT COUNT(*) FROM orders),2) order_pct
                FROM orders GROUP BY order_status ORDER BY orders DESC""",
            "repeat_purchase": """WITH customer_orders AS (SELECT c.customer_unique_id,COUNT(DISTINCT o.order_id) n
                FROM customers c JOIN orders o USING(customer_id) WHERE o.order_status='delivered' GROUP BY c.customer_unique_id)
                SELECT COUNT(*) purchasing_customers,SUM(CASE WHEN n>=2 THEN 1 ELSE 0 END) repeat_customers,
                ROUND(100.0*SUM(CASE WHEN n>=2 THEN 1 ELSE 0 END)/COUNT(*),2) repeat_pct FROM customer_orders""",
            "seller_performance": """SELECT s.seller_state state,s.seller_id,COUNT(DISTINCT o.order_id) delivered_orders,
                ROUND(SUM(i.price),2) merchandise_sales FROM sellers s JOIN order_items i USING(seller_id)
                JOIN orders o USING(order_id) WHERE o.order_status='delivered' GROUP BY s.seller_state,s.seller_id
                ORDER BY merchandise_sales DESC LIMIT 20""",
        }
        return {name: pd.read_sql_query(query, conn) for name, query in queries.items()}


def calculate_kpis(clean: dict[str, pd.DataFrame], tables: dict[str, pd.DataFrame]) -> dict[str, float]:
    orders = clean["orders"]
    delivered = orders[orders.order_status.eq("delivered")]
    sales = float(tables["monthly_sales"].merchandise_sales.sum())
    delivery = tables["delivery"].iloc[0]
    reviews = tables["reviews"].iloc[0]
    repeat = tables["repeat_purchase"].iloc[0]
    cancelled = int(orders.order_status.eq("canceled").sum())
    return {
        "merchandise_sales_brl": sales,
        "delivered_orders": int(delivered.order_id.nunique()),
        "average_order_value_brl": sales / max(int(delivered.order_id.nunique()), 1),
        "all_orders": int(orders.order_id.nunique()),
        "cancelled_orders": cancelled,
        "cancellation_rate_pct": 100 * cancelled / max(int(orders.order_id.nunique()), 1),
        "measured_deliveries": int(delivery.measured_orders),
        "late_delivery_rate_pct": float(delivery.late_pct),
        "average_delivery_days": float(delivery.average_delivery_days),
        "average_review_score": float(reviews.average_score),
        "scored_reviews": int(reviews.scored_reviews),
        "repeat_customer_rate_pct": float(repeat.repeat_pct),
        "purchasing_customers": int(repeat.purchasing_customers),
        "repeat_customers": int(repeat.repeat_customers),
    }


def _style_axis(ax, *, xgrid: bool = False) -> None:
    ax.set_facecolor(PALETTE["white"])
    ax.spines[["top", "right"]].set_visible(False)
    ax.spines[["left", "bottom"]].set_color(PALETTE["grid"])
    ax.tick_params(colors=PALETTE["muted"], labelsize=9)
    ax.grid(axis="x" if xgrid else "y", color=PALETTE["grid"], linewidth=0.8)
    ax.set_axisbelow(True)


def make_charts(tables: dict[str, pd.DataFrame], kpis: dict[str, float]) -> None:
    CHARTS.mkdir(parents=True, exist_ok=True)
    monthly = tables["monthly_sales"]
    categories = tables["category_sales"].head(10).copy()
    states = tables["delivery_by_state"].copy()
    review_dist = tables["review_distribution"]
    statuses = tables["order_status"].head(6).copy()
    payment = tables["payment_mix"].head(5).copy()

    # Executive view: metrics, trends, mix, service performance, and customer voice.
    fig = plt.figure(figsize=(16, 11), facecolor=PALETTE["paper"])
    fig.text(0.055, 0.955, "OLIST  /  E-COMMERCE PERFORMANCE", fontsize=22, weight="bold", color=PALETTE["navy"])
    fig.text(0.056, 0.925, "Real, anonymized Brazilian marketplace orders  ·  Sep 2016 – Oct 2018  ·  Values in BRL",
             fontsize=10, color=PALETTE["muted"])
    card_metrics = [
        ("MERCHANDISE SALES", f"R$ {kpis['merchandise_sales_brl']/1e6:.2f}M", "Delivered items · freight excluded"),
        ("DELIVERED ORDERS", f"{kpis['delivered_orders']:,}", "Distinct order IDs"),
        ("AVERAGE ORDER VALUE", f"R$ {kpis['average_order_value_brl']:,.2f}", "Merchandise ÷ delivered orders"),
        ("LATE DELIVERY", f"{kpis['late_delivery_rate_pct']:.1f}%", f"{kpis['measured_deliveries']:,} measured deliveries"),
        ("REVIEW SCORE", f"{kpis['average_review_score']:.2f} / 5", f"{kpis['scored_reviews']:,} scored reviews"),
    ]
    for idx, (label, value, note) in enumerate(card_metrics):
        x = 0.055 + idx * 0.185
        fig.add_artist(FancyBboxPatch((x, 0.785), 0.17, 0.105, boxstyle="round,pad=0.008,rounding_size=0.012",
                                      facecolor=PALETTE["white"], edgecolor=PALETTE["grid"], linewidth=0.8,
                                      transform=fig.transFigure, zorder=0))
        fig.text(x + 0.008, 0.861, label, fontsize=7.6, weight="bold", color=PALETTE["muted"])
        fig.text(x + 0.008, 0.824, value, fontsize=17, weight="bold", color=PALETTE["navy"])
        fig.text(x + 0.008, 0.797, note, fontsize=7, color=PALETTE["muted"])

    ax1 = fig.add_axes([0.07, 0.49, 0.40, 0.24])
    _style_axis(ax1)
    ax1.plot(monthly.month, monthly.merchandise_sales, color=PALETTE["blue"], linewidth=2.4, marker="o", markersize=3.5)
    ax1.fill_between(monthly.month, monthly.merchandise_sales, color=PALETTE["light_blue"], alpha=0.28)
    ax1.set_title("Delivered merchandise sales", loc="left", fontsize=12, weight="bold", color=PALETTE["navy"], pad=10)
    ax1.set_ylabel("BRL", color=PALETTE["muted"], fontsize=8)
    ax1.set_xticks(range(0, len(monthly), 3), monthly.month.iloc[::3], rotation=0)
    ax1.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"R$ {v/1e3:.0f}k"))
    ax1.axvspan(0, 0.3, color=PALETTE["gold"], alpha=0.08)
    ax1.axvspan(len(monthly)-1.3, len(monthly)-1, color=PALETTE["gold"], alpha=0.08)
    ax1.text(0.01, -0.23, "First and last months are partial", transform=ax1.transAxes, fontsize=7.5, color=PALETTE["muted"])

    ax2 = fig.add_axes([0.56, 0.49, 0.37, 0.24])
    _style_axis(ax2, xgrid=True)
    cat_plot = categories.sort_values("merchandise_sales", ascending=True).copy()
    cat_plot["category_label"] = cat_plot.category.str.replace("_", " ").str.title()
    bars = ax2.barh(cat_plot.category_label, cat_plot.merchandise_sales, color=[PALETTE["light_blue"]]*(len(cat_plot)-1)+[PALETTE["teal"]], height=0.65)
    ax2.set_title("Top categories by delivered sales", loc="left", fontsize=12, weight="bold", color=PALETTE["navy"], pad=10)
    ax2.xaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"R$ {v/1e3:.0f}k"))
    ax2.tick_params(axis="y", labelsize=8)
    for bar, value in zip(bars, cat_plot.merchandise_sales):
        ax2.text(value, bar.get_y()+bar.get_height()/2, f"  R$ {value/1e3:.0f}k", va="center", fontsize=7.4, color=PALETTE["ink"])

    ax3 = fig.add_axes([0.07, 0.14, 0.40, 0.24])
    _style_axis(ax3, xgrid=True)
    state_plot = states.sort_values("late_pct").tail(9)
    colors = [PALETTE["coral"] if v > kpis["late_delivery_rate_pct"] else PALETTE["blue"] for v in state_plot.late_pct]
    bars = ax3.barh(state_plot.state, state_plot.late_pct, color=colors, height=0.66)
    ax3.axvline(kpis["late_delivery_rate_pct"], color=PALETTE["navy"], linestyle="--", linewidth=1.2, label="Overall rate")
    ax3.set_title("Late delivery by state · top 9", loc="left", fontsize=12, weight="bold", color=PALETTE["navy"], pad=10)
    ax3.set_xlabel("Late orders (%) · minimum 100 measured orders", fontsize=8, color=PALETTE["muted"])
    ax3.legend(frameon=False, fontsize=7.5, loc="lower right")
    for bar, rate, count in zip(bars, state_plot.late_pct, state_plot.measured_orders):
        ax3.text(rate, bar.get_y()+bar.get_height()/2, f"  {rate:.1f}%  ·  n={count:,}", va="center", fontsize=7.2, color=PALETTE["ink"])

    ax4 = fig.add_axes([0.56, 0.14, 0.37, 0.24])
    _style_axis(ax4)
    scores = review_dist.review_score.astype(str)
    bars = ax4.bar(scores, review_dist.review_count, color=[PALETTE["coral"], PALETTE["gold"], PALETTE["light_blue"], PALETTE["blue"], PALETTE["teal"]], width=0.62)
    ax4.set_title("Customer review distribution", loc="left", fontsize=12, weight="bold", color=PALETTE["navy"], pad=10)
    ax4.set_xlabel("Review score (1–5)", fontsize=8, color=PALETTE["muted"])
    ax4.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v/1e3:.0f}k"))
    for bar, count in zip(bars, review_dist.review_count):
        ax4.text(bar.get_x()+bar.get_width()/2, bar.get_height(), f"{count/1e3:.1f}k", ha="center", va="bottom", fontsize=8, color=PALETTE["ink"])

    fig.text(0.055, 0.055, "Source: Olist / Kaggle · Merchandise revenue excludes freight · Descriptive historical data, not causal or current-market evidence",
             fontsize=8, color=PALETTE["muted"])
    fig.savefig(CHARTS / "executive_dashboard.png", dpi=190, facecolor=fig.get_facecolor(), bbox_inches="tight")
    plt.close(fig)

    # Standalone figures for the README and recruiter walkthrough.
    fig, ax = plt.subplots(figsize=(12, 5.5), facecolor=PALETTE["white"])
    _style_axis(ax)
    ax.plot(monthly.month, monthly.merchandise_sales, color=PALETTE["blue"], linewidth=2.6, marker="o", markersize=4)
    ax.fill_between(monthly.month, monthly.merchandise_sales, color=PALETTE["light_blue"], alpha=0.28)
    ax.set_title("Delivered merchandise sales · monthly", loc="left", fontsize=16, weight="bold", color=PALETTE["navy"], pad=16)
    ax.set_ylabel("BRL · freight excluded")
    ax.set_xticks(range(0, len(monthly), 2), monthly.month.iloc[::2], rotation=35, ha="right")
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"R$ {v/1e3:.0f}k"))
    fig.text(0.13, 0.01, "Olist marketplace · Sep 2016–Oct 2018 · first and last months are partial", fontsize=8, color=PALETTE["muted"])
    fig.tight_layout(rect=[0, 0.05, 1, 1])
    fig.savefig(CHARTS / "monthly_sales.png", dpi=180, bbox_inches="tight")
    plt.close(fig)

    cat = tables["category_sales"].head(10).sort_values("merchandise_sales").copy()
    cat["category_label"] = cat.category.str.replace("_", " ").str.title()
    cat["share"] = 100 * cat.merchandise_sales / max(tables["category_sales"].merchandise_sales.sum(), 1)
    cat["cumulative"] = cat.share.iloc[::-1].cumsum().iloc[::-1]
    fig, ax = plt.subplots(figsize=(11, 6), facecolor=PALETTE["white"])
    _style_axis(ax, xgrid=True)
    bars = ax.barh(cat.category_label, cat.merchandise_sales, color=[PALETTE["light_blue"]]*(len(cat)-1)+[PALETTE["teal"]], height=0.66)
    ax.set_title("Category concentration · top 10", loc="left", fontsize=16, weight="bold", color=PALETTE["navy"], pad=16)
    ax.set_xlabel("Delivered merchandise sales (BRL)")
    ax.xaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"R$ {v/1e3:.0f}k"))
    for bar, value in zip(bars, cat.merchandise_sales):
        ax.text(value, bar.get_y()+bar.get_height()/2, f"  R$ {value/1e3:.0f}k", va="center", fontsize=8, color=PALETTE["ink"])
    fig.text(0.14, 0.015, "Sales use delivered orders only; item price excludes freight", fontsize=8, color=PALETTE["muted"])
    fig.tight_layout(rect=[0, 0.05, 1, 1])
    fig.savefig(CHARTS / "category_sales.png", dpi=180, bbox_inches="tight")
    plt.close(fig)

    state_plot = states.sort_values("late_pct", ascending=True)
    fig, ax = plt.subplots(figsize=(10, 8), facecolor=PALETTE["white"])
    _style_axis(ax, xgrid=True)
    colors = [PALETTE["coral"] if v > kpis["late_delivery_rate_pct"] else PALETTE["blue"] for v in state_plot.late_pct]
    bars = ax.barh(state_plot.state, state_plot.late_pct, color=colors, height=0.72)
    ax.axvline(kpis["late_delivery_rate_pct"], color=PALETTE["navy"], linestyle="--", linewidth=1.4, label=f"Overall {kpis['late_delivery_rate_pct']:.1f}%")
    ax.set_title("Late delivery rate by customer state", loc="left", fontsize=16, weight="bold", color=PALETTE["navy"], pad=16)
    ax.set_xlabel("Late orders (%) · states with at least 100 measured orders")
    ax.legend(frameon=False, loc="lower right")
    for bar, rate, count in zip(bars, state_plot.late_pct, state_plot.measured_orders):
        ax.text(rate, bar.get_y()+bar.get_height()/2, f"  {rate:.1f}%  ·  n={count:,}", va="center", fontsize=8, color=PALETTE["ink"])
    fig.tight_layout()
    fig.savefig(CHARTS / "late_delivery_by_state.png", dpi=180, bbox_inches="tight")
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(8.5, 5), facecolor=PALETTE["white"])
    _style_axis(ax)
    bars = ax.bar(review_dist.review_score.astype(str), review_dist.review_count,
                  color=[PALETTE["coral"], PALETTE["gold"], PALETTE["light_blue"], PALETTE["blue"], PALETTE["teal"]], width=0.65)
    ax.set_title(f"Order review scores · average {kpis['average_review_score']:.2f}/5", loc="left", fontsize=15, weight="bold", color=PALETTE["navy"], pad=15)
    ax.set_xlabel("Score")
    ax.set_ylabel("Reviews")
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v/1e3:.0f}k"))
    for bar, count in zip(bars, review_dist.review_count):
        ax.text(bar.get_x()+bar.get_width()/2, bar.get_height(), f"{count:,}", ha="center", va="bottom", fontsize=8)
    fig.tight_layout()
    fig.savefig(CHARTS / "review_distribution.png", dpi=180, bbox_inches="tight")
    plt.close(fig)

    pay = payment.sort_values("payment_value")
    fig, ax = plt.subplots(figsize=(9, 5), facecolor=PALETTE["white"])
    _style_axis(ax, xgrid=True)
    bars = ax.barh(pay.payment_type, pay.payment_value, color=PALETTE["blue"], height=0.65)
    ax.set_title("Payment value by method", loc="left", fontsize=15, weight="bold", color=PALETTE["navy"], pad=15)
    ax.set_xlabel("Recorded payment value (BRL) · separate from item revenue")
    ax.xaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"R$ {v/1e6:.1f}M"))
    for bar, value, count in zip(bars, pay.payment_value, pay.paid_orders):
        ax.text(value, bar.get_y()+bar.get_height()/2, f"  R$ {value/1e6:.2f}M · {count:,} orders", va="center", fontsize=8)
    fig.tight_layout()
    fig.savefig(CHARTS / "payment_mix.png", dpi=180, bbox_inches="tight")
    plt.close(fig)

    status = statuses.sort_values("orders")
    fig, ax = plt.subplots(figsize=(9, 5), facecolor=PALETTE["white"])
    _style_axis(ax, xgrid=True)
    bars = ax.barh(status.order_status, status.orders, color=PALETTE["teal"], height=0.66)
    ax.set_title("Order status mix · all source orders", loc="left", fontsize=15, weight="bold", color=PALETTE["navy"], pad=15)
    ax.set_xlabel("Orders")
    for bar, count, pct in zip(bars, status.orders, status.order_pct):
        ax.text(count, bar.get_y()+bar.get_height()/2, f"  {count:,} · {pct:.1f}%", va="center", fontsize=8)
    fig.tight_layout()
    fig.savefig(CHARTS / "order_status.png", dpi=180, bbox_inches="tight")
    plt.close(fig)


def write_powerbi(clean: dict[str, pd.DataFrame]) -> None:
    POWERBI.mkdir(parents=True, exist_ok=True)
    for pattern in ("*.csv", "*.pq", "*.dax", "theme.json"):
        for generated in POWERBI.glob(pattern):
            generated.unlink()
    orders = clean["orders"].merge(clean["customers"][ ["customer_id", "customer_unique_id"] ], on="customer_id", how="left", validate="many_to_one")
    orders["purchase_date"] = orders.purchase_timestamp.dt.strftime("%Y-%m-%d")
    orders["delivered_date"] = orders.delivered_timestamp.dt.strftime("%Y-%m-%d")
    orders["estimated_delivery_date"] = orders.estimated_delivery_timestamp.dt.strftime("%Y-%m-%d")
    orders["delivery_days"] = (orders.delivered_timestamp - orders.purchase_timestamp).dt.total_seconds() / 86400
    measured = orders.delivered_timestamp.notna() & orders.estimated_delivery_timestamp.notna() & orders.order_status.eq("delivered")
    orders["measured_delivery_flag"] = measured.astype(int)
    orders["late_flag"] = (measured & (orders.delivered_timestamp > orders.estimated_delivery_timestamp)).astype(int)
    orders["delivery_days"] = orders.delivery_days.round(2)
    min_date, max_date = orders.purchase_timestamp.min().normalize(), orders.purchase_timestamp.max().normalize()
    dates = pd.date_range(min_date, max_date, freq="D")
    dim_date = pd.DataFrame({"date": dates.strftime("%Y-%m-%d")})
    parsed = pd.to_datetime(dim_date.date)
    dim_date["year"] = parsed.dt.year
    dim_date["month_number"] = parsed.dt.month
    dim_date["month_name"] = parsed.dt.strftime("%B")
    dim_date["year_month"] = parsed.dt.strftime("%Y-%m")
    dim_date["quarter"] = "Q" + parsed.dt.quarter.astype(str)
    dim_customers = clean["customers"].sort_values("customer_id").drop_duplicates("customer_unique_id").rename(
        columns={"customer_unique_id": "customer_unique_id", "customer_city": "city", "customer_state": "state"})[["customer_unique_id", "city", "state"]]
    dim_products = clean["products"].rename(columns={"product_category": "category"})
    dim_sellers = clean["sellers"].rename(columns={"seller_city": "city", "seller_state": "state"})
    pbi_tables = {
        "DimDate": dim_date,
        "DimCustomers": dim_customers,
        "DimProducts": dim_products,
        "DimSellers": dim_sellers,
        "FactOrders": orders[["order_id", "customer_unique_id", "purchase_date", "order_status", "delivered_date",
                               "estimated_delivery_date", "delivery_days", "measured_delivery_flag", "late_flag"]],
        "FactOrderItems": clean["order_items"],
        "FactPayments": clean["payments"],
        "FactReviews": clean["reviews"],
    }
    for name, frame in pbi_tables.items():
        frame.to_csv(POWERBI / f"{name}.csv", index=False)
        (POWERBI / f"Load_{name}.pq").write_text(
            f'''let
    Source = Csv.Document(File.Contents(pDataFolder & "\\{name}.csv"), [Delimiter=",", Encoding=65001, QuoteStyle=QuoteStyle.Csv]),
    Headers = Table.PromoteHeaders(Source, [PromoteAllScalars=true])
in
    Headers
''', encoding="utf-8")
    dax = '''Delivered Merchandise Sales = CALCULATE(SUM(FactOrderItems[price]), FactOrders[order_status] = "delivered")
Delivered Orders = CALCULATE(DISTINCTCOUNT(FactOrders[order_id]), FactOrders[order_status] = "delivered")
Average Order Value = DIVIDE([Delivered Merchandise Sales], [Delivered Orders])
All Orders = DISTINCTCOUNT(FactOrders[order_id])
Cancelled Orders = CALCULATE([All Orders], FactOrders[order_status] = "canceled")
Cancellation Rate = DIVIDE([Cancelled Orders], [All Orders])
Measured Deliveries = CALCULATE(DISTINCTCOUNT(FactOrders[order_id]), FactOrders[measured_delivery_flag] = 1)
Late Deliveries = CALCULATE(DISTINCTCOUNT(FactOrders[order_id]), FactOrders[late_flag] = 1)
Late Delivery Rate = DIVIDE([Late Deliveries], [Measured Deliveries])
Average Delivery Days = CALCULATE(AVERAGE(FactOrders[delivery_days]), FactOrders[order_status] = "delivered")
Recorded Payment Value = SUM(FactPayments[payment_value])
Average Review Score = AVERAGE(FactReviews[review_score])
Purchasing Customers = DISTINCTCOUNT(FactOrders[customer_unique_id])
Repeat Customers = COUNTROWS(FILTER(VALUES(DimCustomers[customer_unique_id]), CALCULATE([Delivered Orders]) >= 2))
Repeat Customer Rate = DIVIDE([Repeat Customers], [Purchasing Customers])
'''
    (POWERBI / "Measures.dax").write_text(dax, encoding="utf-8")
    theme = {
        "name": "Olist Portfolio",
        "dataColors": [PALETTE["navy"], PALETTE["teal"], PALETTE["gold"], PALETTE["coral"], PALETTE["blue"], "#8C78B8"],
        "background": PALETTE["white"], "foreground": PALETTE["ink"], "tableAccent": PALETTE["teal"],
    }
    (POWERBI / "theme.json").write_text(json.dumps(theme, indent=2), encoding="utf-8")


def write_tables(tables: dict[str, pd.DataFrame], audit: pd.DataFrame, kpis: dict[str, float]) -> None:
    TABLES.mkdir(parents=True, exist_ok=True)
    for name, frame in tables.items():
        frame.to_csv(TABLES / f"{name}.csv", index=False)
    audit.to_csv(TABLES / "data_quality_audit.csv", index=False)
    definitions = [
        ("merchandise_sales_brl", "Sum of item price for delivered orders; freight excluded."),
        ("average_order_value_brl", "Delivered merchandise sales divided by distinct delivered orders."),
        ("cancellation_rate_pct", "Canceled orders divided by all source orders."),
        ("late_delivery_rate_pct", "Delivered orders later than estimated date divided by orders with actual and estimated delivery dates."),
        ("average_delivery_days", "Average calendar days from purchase to delivery for delivered orders."),
        ("average_review_score", "Average valid review score from one to five."),
        ("repeat_customer_rate_pct", "Unique customers with at least two delivered orders divided by unique customers with one or more delivered order."),
    ]
    pd.DataFrame(definitions, columns=["metric", "definition"]).to_csv(TABLES / "data_dictionary.csv", index=False)
    pd.DataFrame([{"metric": key, "value": value} for key, value in kpis.items()]).to_csv(TABLES / "summary_kpis.csv", index=False)


def write_summary(tables: dict[str, pd.DataFrame], audit: pd.DataFrame, notes: list[str], kpis: dict[str, float]) -> None:
    topcat = tables["category_sales"].iloc[0]
    topmonth = tables["monthly_sales"].loc[tables["monthly_sales"].merchandise_sales.idxmax()]
    topstate = tables["delivery_by_state"].iloc[0]
    review_compare = tables["review_by_delivery"]
    review_by = {row.delivery_group: row for row in review_compare.itertuples()}
    review_gap = (review_by.get("On time"), review_by.get("Late")) if "On time" in review_by and "Late" in review_by else None
    status_counts = tables["order_status"]
    lines = [
        "# Olist E-commerce Analytics", "",
        "> Dataset: Brazilian E-Commerce Public Dataset by Olist. This is real, anonymized marketplace transaction data from Brazil, covering 2016–2018. It is not current market data and is not affiliated with Flipkart.", "",
        "## Executive summary", "",
        f"- Delivered merchandise sales: **R$ {kpis['merchandise_sales_brl']:,.2f}** across **{kpis['delivered_orders']:,} delivered orders**; average order value **R$ {kpis['average_order_value_brl']:,.2f}**.",
        f"- The highest sales month was **{topmonth.month}** with **R$ {topmonth.merchandise_sales:,.2f}** in delivered item sales.",
        f"- The largest category was **{topcat.category}**, with **R$ {topcat.merchandise_sales:,.2f}** across {int(topcat.delivered_orders):,} delivered orders.",
        f"- **{kpis['late_delivery_rate_pct']:.1f}%** of {kpis['measured_deliveries']:,} delivered orders with both actual and estimated dates arrived late; average elapsed delivery time was **{kpis['average_delivery_days']:.1f} days**.",
        f"- Average review score was **{kpis['average_review_score']:.2f}/5** across {kpis['scored_reviews']:,} valid scored reviews; repeat purchase rate was **{kpis['repeat_customer_rate_pct']:.1f}%**.", "",
        "![Olist executive dashboard](charts/executive_dashboard.png)", "",
        "## Analyst readout", "",
        f"- **Delivery:** {topstate.state} recorded the highest late-delivery rate among states with at least 100 measured orders: {topstate.late_pct:.1f}% across {int(topstate.measured_orders):,} orders. Compare state mix, distance, and seller handoff before proposing an operational change.",
        f"- **Customer experience:** the dataset shows {kpis['cancellation_rate_pct']:.1f}% cancellations among all orders. Cancellations and late deliveries have different denominators and should be reported separately.",
        (f"- **Review context:** on-time orders averaged {review_gap[0].average_review:.2f}/5 across {int(review_gap[0].orders):,} scored orders versus {review_gap[1].average_review:.2f}/5 across {int(review_gap[1].orders):,} late orders. This is an association in historical data, not evidence that delivery timing alone caused the score difference." if review_gap else "- **Review context:** order-level review comparisons by delivery timing require sufficient scored reviews in both groups."),
        "- **Time coverage:** September 2016 and October 2018 are partial months. Compare complete periods for any month-over-month interpretation; November 2017 is the single-month peak, not proof of a repeatable seasonal pattern.", "",
        "## Visual analysis", "",
        "### Monthly sales", "", "![Monthly delivered merchandise sales](charts/monthly_sales.png)", "",
        "### Category concentration", "", "![Delivered sales by category](charts/category_sales.png)", "",
        "### Delivery reliability", "", "![Late delivery rate by state](charts/late_delivery_by_state.png)", "",
        "### Review distribution", "", "![Review score distribution](charts/review_distribution.png)", "",
        "### Payment mix", "", "![Recorded payment value by method](charts/payment_mix.png)", "",
        "### Order status", "", "![Order status mix](charts/order_status.png)", "",
        "## Order-status detail", "",
        "| Status | Orders | Share |", "| --- | ---: | ---: |",
        *[f"| {row.order_status} | {int(row.orders):,} | {row.order_pct:.2f}% |" for row in status_counts.itertuples()], "",
        "## Data preparation", "", *[f"- {note}" for note in notes], "",
        "## Metric definitions and limits", "",
        "Merchandise sales sum item-level price for delivered orders; freight and payment value are separate. Average order value divides that item revenue by distinct delivered orders. Late delivery is actual customer delivery after the estimated delivery timestamp and uses only delivered orders with both dates. State comparisons require at least 100 measured deliveries. Repeat purchase uses the anonymized customer_unique_id and at least two delivered orders. Review scores outside one to five are excluded. The source is historical and observational; it contains no cost, margin, promotion, or reliable causal design.", "",
        "## Source and license", "",
        "The original nine CSV files are included under data/olist. Source: [Brazilian E-Commerce Public Dataset by Olist on Kaggle](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce). Dataset license: [Creative Commons Attribution-NonCommercial-ShareAlike 4.0](https://creativecommons.org/licenses/by-nc-sa/4.0/). Keep this attribution and license when redistributing the data or adapted material.",
    ]
    (OUTPUT / "analysis_summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    TABLES.mkdir(parents=True, exist_ok=True)
    CHARTS.mkdir(parents=True, exist_ok=True)
    for generated in (*TABLES.glob("*.csv"), *CHARTS.glob("*.png")):
        generated.unlink()
    raw = load_sources()
    clean, audit, notes = clean_sources(raw)
    tables = execute_queries(clean)
    kpis = calculate_kpis(clean, tables)
    PROCESSED.mkdir(parents=True, exist_ok=True)
    for name, frame in clean.items():
        frame.to_csv(PROCESSED / f"{name}.csv", index=False)
    write_tables(tables, audit, kpis)
    make_charts(tables, kpis)
    write_powerbi(clean)
    write_summary(tables, audit, notes, kpis)
    print(f"Olist analysis complete: {OUTPUT / 'analysis_summary.md'}")


if __name__ == "__main__":
    main()
