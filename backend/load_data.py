
import csv
from pathlib import Path
from collections import defaultdict

from backend.db import get_connection


BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"


def read_csv(filename):
    path = DATA_DIR / filename

    if not path.exists():
        raise FileNotFoundError(f"Missing CSV file: {path}")

    with path.open("r", newline="", encoding="utf-8-sig") as file:
        return list(csv.DictReader(file))


def load_vendors(conn):
    rows = read_csv("vendors.csv")

    for row in rows:
        is_msme = row["is_msme"].strip().lower()

        if is_msme not in ("true", "false"):
            raise ValueError(
                f"Invalid is_msme value for vendor {row['vendor_id']}: {is_msme}"
            )

        conn.execute(
            """
            INSERT INTO vendors (
                vendor_id, name, gstin, is_msme,
                payment_terms_days, bank_last4, email
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                row["vendor_id"].strip(),
                row["name"].strip(),
                row["gstin"].strip(),
                1 if is_msme == "true" else 0,
                int(row["payment_terms_days"]),
                row["bank_last4"].strip(),
                row["email"].strip(),
            ),
        )

    return len(rows)


def load_purchase_orders(conn):
    rows = read_csv("purchase_orders.csv")

    # The CSV is flattened: one row per PO line.
    # Create one purchase_orders record per unique PO number.
    po_vendors = {}

    for row in rows:
        po_number = row["po_number"].strip()
        vendor_id = row["vendor_id"].strip()

        if po_number in po_vendors and po_vendors[po_number] != vendor_id:
            raise ValueError(
                f"PO {po_number} is linked to multiple vendors"
            )

        po_vendors[po_number] = vendor_id

    for po_number, vendor_id in po_vendors.items():
        conn.execute(
            """
            INSERT INTO purchase_orders (po_number, vendor_id)
            VALUES (?, ?)
            """,
            (po_number, vendor_id),
        )

    for row in rows:
        conn.execute(
            """
            INSERT INTO purchase_order_lines (
                po_line_id, po_number, description,
                quantity, unit_price, total_amount, gst_rate
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                row["po_line_id"].strip(),
                row["po_number"].strip(),
                row["description"].strip(),
                row["quantity"].strip(),
                row["unit_price"].strip(),
                row["total_amount"].strip(),
                row["gst_rate"].strip(),
            ),
        )

    return len(po_vendors), len(rows)


def load_receipts(conn):
    rows = read_csv("receipts.csv")

    for row in rows:
        conn.execute(
            """
            INSERT INTO receipts (
                receipt_id, po_number, po_line_id,
                description, quantity_received, received_date
            )
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                row["receipt_id"].strip(),
                row["po_number"].strip(),
                row["po_line_id"].strip(),
                row["description"].strip(),
                row["quantity_received"].strip(),
                row["received_date"].strip(),
            ),
        )

    return len(rows)


def load_all_data():
    # Read and validate files before writing anything to the database.
    vendor_rows = read_csv("vendors.csv")
    po_rows = read_csv("purchase_orders.csv")
    receipt_rows = read_csv("receipts.csv")

    # Avoid accidental duplicate loading or overwriting existing data.
    conn = get_connection()

    try:
        existing = conn.execute(
            """
            SELECT
                (SELECT COUNT(*) FROM vendors) +
                (SELECT COUNT(*) FROM purchase_orders) +
                (SELECT COUNT(*) FROM purchase_order_lines) +
                (SELECT COUNT(*) FROM receipts) AS total
            """
        ).fetchone()["total"]

        if existing > 0:
            raise RuntimeError(
                "Reference tables already contain data. "
                "Loader stopped to avoid duplicate inserts."
            )

        with conn:
            vendors_count = load_vendors(conn)
            po_count, po_lines_count = load_purchase_orders(conn)
            receipts_count = load_receipts(conn)

            foreign_key_errors = conn.execute(
                "PRAGMA foreign_key_check"
            ).fetchall()

            if foreign_key_errors:
                raise RuntimeError(
                    f"Foreign key validation failed: {foreign_key_errors}"
                )

        print("\nDATA LOADED SUCCESSFULLY")
        print(f"Vendors: {vendors_count}")
        print(f"Purchase orders: {po_count}")
        print(f"Purchase order lines: {po_lines_count}")
        print(f"Receipts: {receipts_count}")

    finally:
        conn.close()


if __name__ == "__main__":
    load_all_data()
