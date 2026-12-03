"""Approval routing. Thresholds live here and nowhere else."""
import os
from decimal import Decimal, InvalidOperation
from typing import Optional

# Upper limits (inclusive) in INR. Override via environment if needed.
AP_EXECUTIVE_MAX = Decimal(os.getenv("AP_EXECUTIVE_MAX", "50000.00"))
FINANCE_MANAGER_MAX = Decimal(os.getenv("FINANCE_MANAGER_MAX", "200000.00"))

AP_EXECUTIVE = "AP_EXECUTIVE"
FINANCE_MANAGER = "FINANCE_MANAGER"
FINANCE_HEAD = "FINANCE_HEAD"


def route_approver(total: Optional[str], decision: str) -> Optional[str]:
    """Return the required approver role, or None if no routing applies."""
    if decision == "REJECT":
        return None

    if total is None:
        return None

    try:
        amount = Decimal(str(total))
    except InvalidOperation:
        return None

    if amount <= AP_EXECUTIVE_MAX:
        return AP_EXECUTIVE
    if amount <= FINANCE_MANAGER_MAX:
        return FINANCE_MANAGER
    return FINANCE_HEAD