"""
phases/stage2_sql/database.py
-----------------------------
Stage 2 — DocuMind+ (SQL + Tool Calling)  ·  Step 1: the data foundation.

Stage 1 (RAG) can READ documents but cannot COUNT or AGGREGATE. Stage 2 needs a
structured database to compute over. This module builds a single-file DuckDB
database ("NorthMarket" marketplace) seeded with reproducible synthetic data.

Build it:   python -m phases.stage2_sql.database
"""
from __future__ import annotations
import random
from datetime import date, timedelta
from pathlib import Path

import duckdb

# Single-file DuckDB database — zero server, just a file on disk.
DB_PATH = Path("data/marketplace.duckdb")

# ── NorthMarket reference data ────────────────────────────────────────────────
REGIONS = ["North", "South", "East", "West", "Central", "Northeast"]
_ADJ = ["Quick", "Prime", "Metro", "Urban", "Coastal", "Summit", "Apex", "Nova"]
_NOUN = ["Traders", "Goods", "Supply", "Mart", "Depot", "Bazaar", "Outlet", "Retail"]
_REFUND_REASONS = ["damaged", "late delivery", "wrong item", "changed mind", "defective"]

# The delivery SLA the policy PDF talks about — also stored here so SQL can check it.
DELIVERY_SLA_DAYS = 5
REFUND_WINDOW_DAYS = 30


def get_connection() -> duckdb.DuckDBPyConnection:
    """Open (and create if missing) the marketplace DuckDB file."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(str(DB_PATH))


def build_database(n_sellers: int = 30, n_orders: int = 20_000, seed: int = 42) -> dict:
    """Create all tables and seed them with reproducible synthetic data."""
    random.seed(seed)  # fixed seed -> same data every run (reproducible for the demo)
    con = get_connection()

    # Fresh build every time — safe to re-run.
    for t in ("refunds", "orders", "sellers", "regions", "sla_policy"):
        con.execute(f"DROP TABLE IF EXISTS {t}")

    # ── schema ────────────────────────────────────────────────────────────────
    con.execute("CREATE TABLE regions (region_id INTEGER, region_name TEXT)")
    con.execute("CREATE TABLE sellers (seller_id INTEGER, seller_name TEXT, region_id INTEGER)")
    con.execute(
        "CREATE TABLE orders (order_id INTEGER, seller_id INTEGER, order_date DATE, "
        "amount DOUBLE, delivery_days INTEGER, status TEXT)"
    )
    con.execute(
        "CREATE TABLE refunds (refund_id INTEGER, order_id INTEGER, refund_date DATE, "
        "amount DOUBLE, reason TEXT)"
    )
    con.execute("CREATE TABLE sla_policy (metric TEXT, threshold_days INTEGER, description TEXT)")

    # ── regions ───────────────────────────────────────────────────────────────
    regions = [(i + 1, name) for i, name in enumerate(REGIONS)]
    con.executemany("INSERT INTO regions VALUES (?, ?)", regions)

    # ── sellers ───────────────────────────────────────────────────────────────
    sellers = [
        (sid, f"{random.choice(_ADJ)} {random.choice(_NOUN)}", random.randint(1, len(REGIONS)))
        for sid in range(1, n_sellers + 1)
    ]
    con.executemany("INSERT INTO sellers VALUES (?, ?, ?)", sellers)

    # ── orders (+ refunds for ~9% of them) ────────────────────────────────────
    today = date.today()
    orders, refunds = [], []
    refund_id = 1
    for oid in range(1, n_orders + 1):
        seller_id = random.randint(1, n_sellers)
        order_date = today - timedelta(days=random.randint(0, 180))
        amount = round(random.uniform(10, 500), 2)
        # ~80% meet the 5-day SLA, ~20% breach it (delivery_days > 5)
        delivery_days = random.randint(1, 5) if random.random() < 0.8 else random.randint(6, 14)
        orders.append((oid, seller_id, order_date, amount, delivery_days, "delivered"))

        if random.random() < 0.09:
            refund_date = order_date + timedelta(days=random.randint(1, 20))
            refund_amount = round(amount * random.choice([0.5, 1.0]), 2)
            refunds.append((refund_id, oid, refund_date, refund_amount, random.choice(_REFUND_REASONS)))
            refund_id += 1

    con.executemany("INSERT INTO orders VALUES (?, ?, ?, ?, ?, ?)", orders)
    con.executemany("INSERT INTO refunds VALUES (?, ?, ?, ?, ?)", refunds)
    con.execute("UPDATE orders SET status='refunded' WHERE order_id IN (SELECT order_id FROM refunds)")

    # ── sla_policy (mirrors the policy PDF, but queryable) ─────────────────────
    con.executemany("INSERT INTO sla_policy VALUES (?, ?, ?)", [
        ("delivery_sla", DELIVERY_SLA_DAYS,
         f"Sellers must deliver orders within {DELIVERY_SLA_DAYS} days of purchase."),
        ("refund_window", REFUND_WINDOW_DAYS,
         f"Customers may request a refund within {REFUND_WINDOW_DAYS} days."),
    ])

    counts = {
        t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
        for t in ("regions", "sellers", "orders", "refunds", "sla_policy")
    }
    con.close()
    return counts


if __name__ == "__main__":
    counts = build_database()
    print("Built data/marketplace.duckdb:")
    for table, n in counts.items():
        print(f"  {table:12s} {n:>7,} rows")
