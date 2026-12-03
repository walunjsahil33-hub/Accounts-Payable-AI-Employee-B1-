"""Payment schedule calculation. Prepares dates only; never moves money."""
from datetime import date, timedelta
from typing import Optional

DAYS_BEFORE_DUE = 2


def _parse(value: Optional[str]) -> Optional[date]:
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def build_payment_schedule(
    due_date: Optional[str],
    is_msme: bool = False,
    today: Optional[date] = None,
) -> dict:
    """Return the payment_schedule object defined in DATA_CONTRACTS.md section 6/8."""
    today = today or date.today()
    warnings: list[str] = []

    due = _parse(due_date)

    if is_msme:
        warnings.append(
            "Vendor is flagged MSME; statutory payment deadline not calculated "
            "because the applicable rule is not yet approved."
        )

    if due is None:
        warnings.append("Invoice due date is missing or invalid; no payment date recommended.")
        return {
            "invoice_due_date": None,
            "statutory_deadline": None,
            "recommended_pay_date": None,
            "warnings": warnings,
        }

    recommended = due - timedelta(days=DAYS_BEFORE_DUE)

    if recommended < today:
        recommended = today
        if due < today:
            warnings.append("Invoice due date has already passed; payment is overdue.")
        else:
            warnings.append("Due date is close; recommended payment date moved to today.")

    return {
        "invoice_due_date": due.isoformat(),
        "statutory_deadline": None,
        "recommended_pay_date": recommended.isoformat(),
        "warnings": warnings,
    }