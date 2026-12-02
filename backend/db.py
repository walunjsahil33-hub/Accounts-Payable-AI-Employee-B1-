
import os
import sqlite3
from pathlib import Path
from contextlib import contextmanager

BASE_DIR = Path(__file__).resolve().parent.parent

DATABASE_PATH = Path(
    os.getenv(
        "DATABASE_PATH",
        str(BASE_DIR / "data" / "ap_employee.db")
    )
)

SCHEMA = """
CREATE TABLE IF NOT EXISTS vendors (
    vendor_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    gstin TEXT NOT NULL,
    is_msme INTEGER NOT NULL CHECK (is_msme IN (0, 1)),
    payment_terms_days INTEGER NOT NULL,
    bank_last4 TEXT NOT NULL,
    email TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS purchase_orders (
    po_number TEXT PRIMARY KEY,
    vendor_id TEXT NOT NULL,
    FOREIGN KEY (vendor_id)
        REFERENCES vendors(vendor_id)
);

CREATE TABLE IF NOT EXISTS purchase_order_lines (
    po_line_id TEXT PRIMARY KEY,
    po_number TEXT NOT NULL,
    description TEXT NOT NULL,
    quantity TEXT NOT NULL,
    unit_price TEXT NOT NULL,
    total_amount TEXT NOT NULL,
    gst_rate TEXT NOT NULL,

    UNIQUE (po_line_id, po_number),

    FOREIGN KEY (po_number)
        REFERENCES purchase_orders(po_number)
);

CREATE TABLE IF NOT EXISTS receipts (
    receipt_id TEXT PRIMARY KEY,
    po_number TEXT NOT NULL,
    po_line_id TEXT NOT NULL,
    description TEXT NOT NULL,
    quantity_received TEXT NOT NULL,
    received_date TEXT NOT NULL,

    FOREIGN KEY (po_line_id, po_number)
        REFERENCES purchase_order_lines(po_line_id, po_number)
);

CREATE TABLE IF NOT EXISTS invoices (
    invoice_id TEXT PRIMARY KEY,
    file_name TEXT NOT NULL,
    stored_path TEXT,

    vendor_name TEXT,
    vendor_gstin TEXT,
    invoice_number TEXT,
    invoice_date TEXT,
    due_date TEXT,
    po_number TEXT,

    line_items_json TEXT NOT NULL DEFAULT '[]',
    subtotal TEXT,
    tax_amount TEXT,
    total TEXT,
    bank_account_last4 TEXT,
    currency TEXT,

    field_confidence_json TEXT NOT NULL DEFAULT '{}',
    grounding_json TEXT NOT NULL DEFAULT '{}',
    evidence_json TEXT NOT NULL DEFAULT '{}',
    extraction_warnings_json TEXT NOT NULL DEFAULT '[]',

    extraction_json TEXT,

    uploaded_at TEXT NOT NULL,

    status TEXT NOT NULL DEFAULT 'UPLOADED'
        CHECK (status IN (
            'UPLOADED',
            'PROCESSING',
            'PROCESSED',
            'NEEDS_REVIEW',
            'REJECTED',
            'PAID_SCHEDULED',
            'PROCESSING_FAILED'
        )),

    summary_text TEXT,
    email_draft TEXT
);

CREATE TABLE IF NOT EXISTS decisions (
    decision_id INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_id TEXT NOT NULL,

    decision TEXT NOT NULL
        CHECK (decision IN (
            'AUTO_APPROVE',
            'FLAG',
            'REJECT'
        )),

    reasons_json TEXT NOT NULL DEFAULT '[]',
    rule_results_json TEXT NOT NULL DEFAULT '[]',
    required_approver TEXT,
    payment_schedule_json TEXT,

    decided_at TEXT NOT NULL,

    FOREIGN KEY (invoice_id)
        REFERENCES invoices(invoice_id)
);

CREATE TABLE IF NOT EXISTS reviews (
    review_id INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_id TEXT NOT NULL UNIQUE,
    reviewer TEXT NOT NULL,

    outcome TEXT NOT NULL
        CHECK (outcome IN (
            'APPROVE',
            'REJECT',
            'REQUEST_CORRECTION'
        )),

    comment TEXT,
    reviewed_at TEXT NOT NULL,

    FOREIGN KEY (invoice_id)
        REFERENCES invoices(invoice_id)
);

CREATE TABLE IF NOT EXISTS audit_log (
    audit_id INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_id TEXT NOT NULL,
    event_type TEXT NOT NULL,
    actor TEXT NOT NULL,
    details_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,

    FOREIGN KEY (invoice_id)
        REFERENCES invoices(invoice_id)
);

CREATE INDEX IF NOT EXISTS idx_po_vendor
ON purchase_orders(vendor_id);

CREATE INDEX IF NOT EXISTS idx_po_lines_number
ON purchase_order_lines(po_number);

CREATE INDEX IF NOT EXISTS idx_receipts_line
ON receipts(po_line_id);

CREATE INDEX IF NOT EXISTS idx_invoice_number
ON invoices(invoice_number);

CREATE INDEX IF NOT EXISTS idx_invoice_vendor
ON invoices(vendor_gstin);

CREATE INDEX IF NOT EXISTS idx_invoice_status
ON invoices(status);

CREATE INDEX IF NOT EXISTS idx_decisions_invoice
ON decisions(invoice_id);

CREATE INDEX IF NOT EXISTS idx_reviews_invoice
ON reviews(invoice_id);

CREATE INDEX IF NOT EXISTS idx_audit_invoice
ON audit_log(invoice_id);
"""


def get_connection():
    DATABASE_PATH.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    conn = sqlite3.connect(DATABASE_PATH)
    conn.row_factory = sqlite3.Row

    # Enable foreign-key checking for this connection.
    conn.execute("PRAGMA foreign_keys = ON")

    return conn


@contextmanager
def get_db():
    conn = get_connection()

    try:
        yield conn
        conn.commit()

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


def init_db():
    conn = get_connection()

    try:
        conn.executescript(
            "BEGIN IMMEDIATE;\n"
            + SCHEMA
            + "\nCOMMIT;"
        )
        print(f"Database initialized: {DATABASE_PATH}")

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()


if __name__ == "__main__":
    init_db()
