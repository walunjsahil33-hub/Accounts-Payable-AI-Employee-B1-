
import re
from decimal import Decimal, InvalidOperation
from difflib import SequenceMatcher


CONFIDENCE_THRESHOLD = Decimal("0.80")
PRICE_TOLERANCE = Decimal("0.02")


def money(value):
    if value is None or str(value).strip() == "":
        return None
    try:
        return Decimal(str(value).replace(",", "").strip())
    except InvalidOperation:
        return None


def result(code, passed, severity, message):
    return {
        "code": code,
        "passed": passed,
        "severity": severity,
        "message": message
    }


def normalize(value):
    return re.sub(r"\s+", " ", str(value or "").strip().lower())


def find_vendor(conn, invoice):
    gstin = normalize(invoice.get("vendor_gstin"))

    if gstin:
        vendor = conn.execute(
            "SELECT * FROM vendors WHERE LOWER(gstin) = ?",
            (gstin,)
        ).fetchone()

        if vendor:
            return vendor

    name = normalize(invoice.get("vendor_name"))

    if name:
        vendors = conn.execute("SELECT * FROM vendors").fetchall()

        for vendor in vendors:
            if normalize(vendor["name"]) == name:
                return vendor

    return None


def match_po_line(conn, po_number, description):
    lines = conn.execute(
        """
        SELECT * FROM purchase_order_lines
        WHERE po_number = ?
        """,
        (po_number,)
    ).fetchall()

    if not lines:
        return None

    target = normalize(description)

    best_line = None
    best_score = 0

    for line in lines:
        score = SequenceMatcher(
            None,
            target,
            normalize(line["description"])
        ).ratio()

        if score > best_score:
            best_score = score
            best_line = line

    if best_score >= 0.72:
        return best_line

    return None


# RULE 1: VENDOR_UNKNOWN
def check_vendor_unknown(conn, invoice):
    vendor = find_vendor(conn, invoice)

    return (
        result(
            "VENDOR_UNKNOWN",
            True,
            "INFO",
            "Vendor is registered."
        ),
        vendor
    ) if vendor else (
        result(
            "VENDOR_UNKNOWN",
            False,
            "FLAG",
            "Vendor is not registered in the vendor master."
        ),
        None
    )


# RULE 2: DUPLICATE_EXACT
def check_duplicate_exact(conn, invoice):
    invoice_number = invoice.get("invoice_number")
    vendor = find_vendor(conn, invoice)

    if not invoice_number or not vendor:
        return result(
            "DUPLICATE_EXACT",
            True,
            "INFO",
            "Insufficient information for exact duplicate check."
        )

    existing = conn.execute(
        """
        SELECT invoice_id
        FROM invoices
        WHERE invoice_id != ?
          AND LOWER(invoice_number) = LOWER(?)
          AND vendor_gstin = ?
        LIMIT 1
        """,
        (
            invoice["invoice_id"],
            invoice_number,
            vendor["gstin"]
        )
    ).fetchone()

    if existing:
        return result(
            "DUPLICATE_EXACT",
            False,
            "REJECT",
            f"Exact duplicate invoice found: {existing['invoice_id']}."
        )

    return result(
        "DUPLICATE_EXACT",
        True,
        "INFO",
        "No exact duplicate found."
    )


# RULE 3: PO_MISSING
def check_po_missing(conn, invoice):
    vendor = find_vendor(conn, invoice)

    if not vendor:
        return result(
            "PO_MISSING",
            True,
            "INFO",
            "PO check skipped because vendor is unknown."
        )

    po_number = invoice.get("po_number")

    if not po_number:
        return result(
            "PO_MISSING",
            False,
            "FLAG",
            "Invoice does not contain a PO number."
        )

    po = conn.execute(
        "SELECT * FROM purchase_orders WHERE po_number = ?",
        (po_number,)
    ).fetchone()

    if not po:
        return result(
            "PO_MISSING",
            False,
            "FLAG",
            f"PO {po_number} does not exist."
        )

    vendor = find_vendor(conn, invoice)

    if vendor and po["vendor_id"] != vendor["vendor_id"]:
        return result(
            "PO_MISSING",
            False,
            "FLAG",
            "The PO belongs to a different vendor."
        )

    return result(
        "PO_MISSING",
        True,
        "INFO",
        "Purchase order exists and is linked to the vendor."
    )


# RULE 4: GSTIN_FORMAT
def check_gstin_format(invoice):
    gstin = (invoice.get("vendor_gstin") or "").strip().upper()

    pattern = r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$"

    valid = bool(re.fullmatch(pattern, gstin))

    return result(
        "GSTIN_FORMAT",
        valid,
        "INFO" if valid else "FLAG",
        "GSTIN format is valid." if valid
        else "GSTIN is missing or has an invalid format."
    )


# RULE 5: DUPLICATE_POSSIBLE
def check_duplicate_possible(conn, invoice):
    vendor = find_vendor(conn, invoice)

    if not vendor or not invoice.get("total") or not invoice.get("invoice_date"):
        return result(
            "DUPLICATE_POSSIBLE",
            True,
            "INFO",
            "Insufficient information for possible duplicate check."
        )

    total = money(invoice["total"])

    if total is None:
        return result(
            "DUPLICATE_POSSIBLE",
            True,
            "INFO",
            "Invoice total is unavailable."
        )

    existing_rows = conn.execute(
        """
        SELECT invoice_id, invoice_number, total, invoice_date
        FROM invoices
        WHERE invoice_id != ?
          AND vendor_gstin = ?
          AND invoice_date = ?
          AND total IS NOT NULL
        """,
        (
            invoice["invoice_id"],
            vendor["gstin"],
            invoice["invoice_date"]
        )
    ).fetchall()

    for existing in existing_rows:
        old_total = money(existing["total"])

        if (
            old_total == total
            and existing["invoice_number"] != invoice.get("invoice_number")
        ):
            return result(
                "DUPLICATE_POSSIBLE",
                False,
                "FLAG",
                f"Possible duplicate of invoice {existing['invoice_id']}."
            )

    return result(
        "DUPLICATE_POSSIBLE",
        True,
        "INFO",
        "No possible duplicate found."
    )


# RULE 6: PRICE_MISMATCH
def check_price_mismatch(conn, invoice):
    po_number = invoice.get("po_number")

    if not po_number:
        return result(
            "PRICE_MISMATCH",
            True,
            "INFO",
            "Price check skipped because PO is missing."
        )

    vendor = find_vendor(conn, invoice)

    if not vendor:
        return result(
            "PRICE_MISMATCH",
            True,
            "INFO",
            "Price check skipped because vendor is unknown."
        )

    po = conn.execute(
        "SELECT * FROM purchase_orders WHERE po_number = ?",
        (po_number,)
    ).fetchone()

    if not po or po["vendor_id"] != vendor["vendor_id"]:
        return result(
            "PRICE_MISMATCH",
            True,
            "INFO",
            "Price check skipped because PO does not exist or belongs to another vendor."
        )

    for item in invoice.get("line_items", []):
        po_line = match_po_line(
            conn,
            po_number,
            item.get("description")
        )

        if not po_line:
            return result(
                "PRICE_MISMATCH",
                False,
                "FLAG",
                f"No matching PO line found for {item.get('description')}."
            )

        invoice_price = money(item.get("unit_price"))
        po_price = money(po_line["unit_price"])

        if invoice_price is None or po_price is None or po_price == 0:
            return result(
                "PRICE_MISMATCH",
                False,
                "FLAG",
                "Unable to verify invoice unit price against PO."
            )

        variance = abs(invoice_price - po_price) / po_price

        if variance > PRICE_TOLERANCE:
            return result(
                "PRICE_MISMATCH",
                False,
                "FLAG",
                f"Price variance exceeds 2% for {item.get('description')}."
            )

    return result(
        "PRICE_MISMATCH",
        True,
        "INFO",
        "All matched invoice prices are within 2% of PO prices."
    )


# RULE 7: QTY_OVER_RECEIVED
def check_qty_over_received(conn, invoice):
    po_number = invoice.get("po_number")

    if not po_number:
        return result(
            "QTY_OVER_RECEIVED",
            True,
            "INFO",
            "Quantity check skipped because PO is missing."
        )

    for item in invoice.get("line_items", []):
        po_line = match_po_line(
            conn,
            po_number,
            item.get("description")
        )

        if not po_line:
            continue

        invoice_qty = money(item.get("quantity"))

        received_row = conn.execute(
            """
            SELECT COALESCE(SUM(CAST(quantity_received AS REAL)), 0)
            AS received
            FROM receipts
            WHERE po_line_id = ? AND po_number = ?
            """,
            (po_line["po_line_id"], po_number)
        ).fetchone()

        received_qty = Decimal(str(received_row["received"]))

        if invoice_qty is None:
            return result(
                "QTY_OVER_RECEIVED",
                False,
                "FLAG",
                "Unable to verify invoice quantity."
            )

        if invoice_qty > received_qty:
            return result(
                "QTY_OVER_RECEIVED",
                False,
                "FLAG",
                f"Invoiced quantity exceeds received quantity for {item.get('description')}."
            )

    return result(
        "QTY_OVER_RECEIVED",
        True,
        "INFO",
        "Invoice quantities do not exceed recorded received quantities."
    )


# RULE 8: MATHS_ERROR
def check_maths_error(invoice):
    subtotal = money(invoice.get("subtotal"))
    tax = money(invoice.get("tax_amount"))
    total = money(invoice.get("total"))

    if subtotal is None or tax is None or total is None:
        return result(
            "MATHS_ERROR",
            False,
            "FLAG",
            "Subtotal, tax or total is missing or invalid."
        )

    calculated_subtotal = Decimal("0.00")

    for item in invoice.get("line_items", []):
        line_total = money(item.get("line_total"))

        if line_total is None:
            quantity = money(item.get("quantity"))
            unit_price = money(item.get("unit_price"))

            if quantity is None or unit_price is None:
                return result(
                    "MATHS_ERROR",
                    False,
                    "FLAG",
                    "A line item has missing or invalid amount fields."
                )

            line_total = (quantity * unit_price).quantize(Decimal("0.01"))

        calculated_subtotal += line_total

    calculated_subtotal = calculated_subtotal.quantize(Decimal("0.01"))
    expected_total = (subtotal + tax).quantize(Decimal("0.01"))

    if calculated_subtotal != subtotal:
        return result(
            "MATHS_ERROR",
            False,
            "FLAG",
            f"Line items sum to {calculated_subtotal}, but subtotal is {subtotal}."
        )

    if expected_total != total:
        return result(
            "MATHS_ERROR",
            False,
            "FLAG",
            f"Subtotal plus tax is {expected_total}, but invoice total is {total}."
        )

    return result(
        "MATHS_ERROR",
        True,
        "INFO",
        "Invoice arithmetic is consistent."
    )


# RULE 9: BANK_CHANGED
def check_bank_changed(conn, invoice):
    vendor = find_vendor(conn, invoice)

    if not vendor:
        return result(
            "BANK_CHANGED",
            True,
            "INFO",
            "Bank check skipped because vendor is unknown."
        )

    invoice_bank = invoice.get("bank_account_last4")

    if not invoice_bank:
        return result(
            "BANK_CHANGED",
            False,
            "FLAG",
            "Invoice bank account details are missing."
        )

    if str(invoice_bank).strip() != str(vendor["bank_last4"]).strip():
        return result(
            "BANK_CHANGED",
            False,
            "FLAG",
            "Invoice bank account does not match registered vendor bank details."
        )

    return result(
        "BANK_CHANGED",
        True,
        "INFO",
        "Bank account matches vendor master."
    )


# RULE 10: LOW_CONFIDENCE
def check_low_confidence(invoice):
    confidence = invoice.get("field_confidence") or {}

    low_fields = []

    for field, score in confidence.items():
        value = invoice.get(field)
        if value is None or (isinstance(value, str) and not value.strip()):
            continue

        try:
            if Decimal(str(score)) < CONFIDENCE_THRESHOLD:
                low_fields.append(field)
        except InvalidOperation:
            low_fields.append(field)

    if low_fields:
        return result(
            "LOW_CONFIDENCE",
            False,
            "FLAG",
            "Low extraction confidence for: " + ", ".join(low_fields)
        )

    return result(
        "LOW_CONFIDENCE",
        True,
        "INFO",
        "No reported field confidence is below the threshold."
    )


def run_rules(conn, invoice):
    vendor_result, vendor = check_vendor_unknown(conn, invoice)

    results = [
        vendor_result,
        check_duplicate_exact(conn, invoice),
        check_po_missing(conn, invoice),
        check_gstin_format(invoice),
        check_duplicate_possible(conn, invoice),
        check_price_mismatch(conn, invoice),
        check_qty_over_received(conn, invoice),
        check_maths_error(invoice),
        check_bank_changed(conn, invoice),
        check_low_confidence(invoice)
    ]

    return results
