
from backend.db import get_connection

conn = get_connection()

tables = [
    "vendors",
    "purchase_orders",
    "purchase_order_lines",
    "receipts",
    "invoices"
]

print("\nDATABASE ROW COUNTS:")

for table in tables:
    result = conn.execute(
        f"SELECT COUNT(*) AS total FROM {table}"
    ).fetchone()

    print(f"{table}: {result['total']}")

conn.close()
