import sqlite3
import time
from pathlib import Path

DB_PATH = Path("warehouse_bulk_chunk.db")

INDEX_SQL = """
CREATE INDEX IF NOT EXISTS idx_trips_pu_pickup_fare
ON trips(pu_location_id, pickup_dt, fare_amount);

CREATE INDEX IF NOT EXISTS idx_trips_fare_payment_total
ON trips(fare_amount, payment_type, total_amount);

CREATE INDEX IF NOT EXISTS idx_trips_pu_fare_agg
ON trips(pu_location_id, fare_amount);

ANALYZE;
"""

PAIRS = [
    (
        "Cặp WHERE",
        """
        SELECT pu_location_id, COUNT(*) AS trip_count, SUM(fare_amount) AS total_fare
        FROM trips
        WHERE SUBSTR(pickup_dt, 1, 7) = '2024-03'
          AND CAST(pu_location_id AS TEXT) = '132'
        GROUP BY pu_location_id
        """,
        """
        SELECT pu_location_id, COUNT(*) AS trip_count, SUM(fare_amount) AS total_fare
        FROM trips
        WHERE pickup_dt >= '2024-03-01 00:00:00'
          AND pickup_dt < '2024-04-01 00:00:00'
          AND pu_location_id = 132
        GROUP BY pu_location_id
        """,
    ),
    (
        "Cặp GROUP BY",
        """
        SELECT t.payment_type, p.description, COUNT(*) AS trip_count, SUM(t.total_amount) AS gross_revenue
        FROM trips t
        JOIN payments p ON t.payment_type = p.payment_type
        WHERE t.fare_amount > 20
        GROUP BY CAST(t.payment_type AS TEXT), p.description
        ORDER BY t.payment_type
        """,
        """
        SELECT t.payment_type, p.description, COUNT(*) AS trip_count, SUM(t.total_amount) AS gross_revenue
        FROM trips t
        JOIN payments p ON t.payment_type = p.payment_type
        WHERE t.fare_amount > 20
        GROUP BY t.payment_type, p.description
        ORDER BY t.payment_type
        """,
    ),
    (
        "Cặp HAVING",
        """
        SELECT pu_location_id, COUNT(*) AS trip_count, ROUND(SUM(fare_amount), 2) AS total_fare
        FROM trips
        GROUP BY pu_location_id
        HAVING ROUND(SUM(fare_amount), 2) > 5000000.0 AND COUNT(*) >= 100000
        ORDER BY total_fare DESC
        """,
        """
        SELECT pu_location_id, COUNT(*) AS trip_count, ROUND(SUM(fare_amount), 2) AS total_fare
        FROM trips
        GROUP BY pu_location_id
        HAVING SUM(fare_amount) > 5000000.0 AND COUNT(*) >= 100000
        ORDER BY total_fare DESC
        """,
    ),
]


def get_plan(cur: sqlite3.Cursor, sql: str) -> list[str]:
    rows = cur.execute(f"EXPLAIN QUERY PLAN {sql}").fetchall()
    return [r[-1] for r in rows]


def bench_query(cur: sqlite3.Cursor, sql: str, runs: int = 3) -> float:
    best = float("inf")
    for _ in range(runs):
        t0 = time.perf_counter()
        cur.execute(sql).fetchall()
        best = min(best, time.perf_counter() - t0)
    return best


def evaluate_stage(cur: sqlite3.Cursor, stage_label: str) -> None:
    print(f"=== {stage_label} ===")
    for name, q_a, q_b in PAIRS:
        t_a = bench_query(cur, q_a)
        t_b = bench_query(cur, q_b)
        print(f"[{name}]")
        print(f"  Query A: {t_a:.4f}s | Plan: {get_plan(cur, q_a)}")
        print(f"  Query B: {t_b:.4f}s | Plan: {get_plan(cur, q_b)}")
    print()


def main() -> None:
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()

    evaluate_stage(cur, "TRƯỚC KHI TẠO INDEX")

    t_idx = time.perf_counter()
    cur.executescript(INDEX_SQL)
    conn.commit()
    print(f"Tạo xong index + ANALYZE sau {time.perf_counter() - t_idx:.2f}s\n")

    evaluate_stage(cur, "SAU KHI TẠO INDEX")
    conn.close()


if __name__ == "__main__":
    main()
