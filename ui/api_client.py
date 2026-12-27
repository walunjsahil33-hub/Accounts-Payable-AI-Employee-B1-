"""Unified backend API client for Streamlit pages (mock or FastAPI)."""

from __future__ import annotations

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import os
from pathlib import Path
from typing import Any, Optional, Union
from urllib.parse import quote

import requests

try:
    import streamlit as st
except ImportError:  # pragma: no cover - allows importing outside Streamlit
    st = None

import mock_api
from mock_api import ApiError

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover - python-dotenv is optional per contract
    load_dotenv = None

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if load_dotenv is not None:
    load_dotenv(PROJECT_ROOT / ".env")

REQUEST_TIMEOUT = 90
MONEY_QUANT = Decimal("0.01")
DEFAULT_API_URL = "http://localhost:8000"
WAKEUP_MESSAGE = "The service is waking up, this can take up to a minute."


def _get_setting(key: str) -> Any:
    """Read a setting from st.secrets first (guarded), falling back to os.getenv."""
    if st is not None:
        try:
            if key in st.secrets:
                val = st.secrets[key]
                if val is not None and str(val).strip() != "":
                    return val
        except Exception:
            pass

    env_val = os.getenv(key)
    if env_val is not None and env_val.strip() != "":
        return env_val.strip()
    return None


def is_mock_mode() -> bool:
    """Return True when mock mode is enabled or no API_URL is configured."""
    raw_mock = _get_setting("USE_MOCK")
    if raw_mock is not None:
        if isinstance(raw_mock, bool):
            return raw_mock
        return str(raw_mock).strip().lower() in {"1", "true", "yes", "on"}

    # If USE_MOCK is unset, use real backend whenever API_URL is configured.
    return _get_setting("API_URL") is None


def get_api_url() -> str:
    """Return the configured backend base URL without a trailing slash."""
    raw = _get_setting("API_URL")
    if raw is None:
        return DEFAULT_API_URL
    return str(raw).strip().rstrip("/") or DEFAULT_API_URL


def wait_text(default_text: str) -> str:
    """Show a friendly Render wake-up note in spinners when calling a live backend."""
    if is_mock_mode():
        return default_text
    return f"{default_text} {WAKEUP_MESSAGE}"


def money(value: Union[str, int, Decimal, None]) -> str:
    """Format a monetary value as 'Rs 2,950.00' using Decimal, or '-' when None."""
    if value is None:
        return "-"
    if isinstance(value, float):
        raise TypeError("float is not allowed for money values; pass str, int, or Decimal.")

    if isinstance(value, Decimal):
        amount = value
    else:
        cleaned = str(value).strip().replace(",", "")
        if not cleaned:
            return "-"
        try:
            amount = Decimal(cleaned)
        except InvalidOperation as exc:
            raise ValueError(f"Invalid monetary value: {value!r}") from exc

    quantized = amount.quantize(MONEY_QUANT, rounding=ROUND_HALF_UP)
    if quantized < 0:
        return f"-Rs {abs(quantized):,.2f}"
    return f"Rs {quantized:,.2f}"


def friendly_error(exc: ApiError) -> str:
    """Return a beginner-friendly error message for common HTTP/API failures."""
    if exc.status_code in (502, 503, 504) or exc.code in (
        "CONNECTION_ERROR",
        "TIMEOUT",
        "DATABASE_UNAVAILABLE",
    ):
        return f"{WAKEUP_MESSAGE} Please try again in a moment."
    if exc.status_code == 415 or exc.code in ("UNSUPPORTED_MEDIA_TYPE", "INVALID_PDF"):
        return f"Not a valid PDF (415): Please upload a valid .pdf file. [{exc.detail}]"
    if exc.status_code == 404 or exc.code == "NOT_FOUND":
        return f"Not found (404): {exc.detail}"
    if exc.status_code == 409 or exc.code == "INVALID_STATE":
        return f"Action not allowed in the current state (409 / {exc.code}): {exc.detail}"
    return f"{exc.code}: {exc.detail}"


def _parse_error(response: requests.Response) -> ApiError:
    try:
        payload = response.json()
    except ValueError:
        payload = None

    if isinstance(payload, dict):
        detail = str(payload.get("detail") or f"Request failed with status {response.status_code}.")
        code = str(payload.get("code") or f"HTTP_{response.status_code}")
        return ApiError(detail=detail, code=code, status_code=response.status_code)

    return ApiError(
        detail=f"Backend returned HTTP {response.status_code}.",
        code=f"HTTP_{response.status_code}",
        status_code=response.status_code,
    )


def _request(method: str, path: str, **kwargs: Any) -> dict[str, Any]:
    url = f"{get_api_url()}{path}"
    wait_notice = None
    if st is not None:
        try:
            wait_notice = st.empty()
            wait_notice.info(WAKEUP_MESSAGE)
        except Exception:
            wait_notice = None

    try:
        try:
            response = requests.request(method, url, timeout=REQUEST_TIMEOUT, **kwargs)
        except requests.Timeout as exc:
            raise ApiError(
                f"{WAKEUP_MESSAGE} (Timed out after {REQUEST_TIMEOUT}s.)",
                "TIMEOUT",
                status_code=504,
            ) from exc
        except requests.RequestException as exc:
            raise ApiError(
                f"{WAKEUP_MESSAGE} ({exc})",
                "CONNECTION_ERROR",
                status_code=503,
            ) from exc
    finally:
        if wait_notice is not None:
            try:
                wait_notice.empty()
            except Exception:
                pass

    if response.status_code >= 400:
        raise _parse_error(response)

    try:
        data = response.json()
    except ValueError as exc:
        raise ApiError(
            "Backend returned a non-JSON response.",
            "INVALID_RESPONSE",
            status_code=502,
        ) from exc

    if not isinstance(data, dict):
        raise ApiError(
            "Backend returned an unexpected JSON structure.",
            "INVALID_RESPONSE",
            status_code=502,
        )
    return data


def health() -> dict[str, Any]:
    """Check backend health (GET /health)."""
    if is_mock_mode():
        return mock_api.health()
    return _request("GET", "/health")


def upload(file_name: str, file_bytes: bytes) -> dict[str, Any]:
    """Upload an invoice PDF (POST /invoices/upload)."""
    if is_mock_mode():
        return mock_api.upload(file_name, file_bytes)
    files = {"file": (file_name, file_bytes, "application/pdf")}
    return _request("POST", "/invoices/upload", files=files)


def process(invoice_id: str) -> dict[str, Any]:
    """Process an uploaded invoice (POST /invoices/{invoice_id}/process)."""
    if is_mock_mode():
        return mock_api.process(invoice_id)
    safe_id = quote(invoice_id, safe="")
    return _request("POST", f"/invoices/{safe_id}/process")


def list_invoices(
    status: Optional[str] = None,
    decision: Optional[str] = None,
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    """Fetch paginated invoices (GET /invoices)."""
    if is_mock_mode():
        return mock_api.list_invoices(
            status=status,
            decision=decision,
            page=page,
            page_size=page_size,
        )
    params: dict[str, Any] = {"page": page, "page_size": page_size}
    if status is not None:
        params["status"] = status
    if decision is not None:
        params["decision"] = decision
    return _request("GET", "/invoices", params=params)


def get_invoice(invoice_id: str) -> dict[str, Any]:
    """Fetch full details for one invoice (GET /invoices/{invoice_id})."""
    if is_mock_mode():
        return mock_api.get_invoice(invoice_id)
    safe_id = quote(invoice_id, safe="")
    return _request("GET", f"/invoices/{safe_id}")


def review(
    invoice_id: str,
    reviewer: str,
    outcome: str,
    comment: Optional[str] = None,
) -> dict[str, Any]:
    """Submit a human review (POST /invoices/{invoice_id}/review)."""
    if is_mock_mode():
        return mock_api.review(invoice_id, reviewer=reviewer, outcome=outcome, comment=comment)
    safe_id = quote(invoice_id, safe="")
    body = {
        "reviewer": reviewer,
        "outcome": outcome,
        "comment": comment,
    }
    return _request("POST", f"/invoices/{safe_id}/review", json=body)


def stats() -> dict[str, Any]:
    """Fetch dashboard statistics (GET /stats)."""
    if is_mock_mode():
        return mock_api.stats()
    return _request("GET", "/stats")


def audit(invoice_id: str) -> dict[str, Any]:
    """Fetch chronological audit events for an invoice (GET /audit/{invoice_id})."""
    if is_mock_mode():
        return mock_api.audit(invoice_id)
    safe_id = quote(invoice_id, safe="")
    return _request("GET", f"/audit/{safe_id}")


def send_email(invoice_id: str, email_type: str) -> dict[str, Any]:
    """Trigger a simulated vendor email (POST /invoices/{invoice_id}/send-email)."""
    if is_mock_mode():
        return mock_api.send_email(invoice_id, email_type=email_type)
    safe_id = quote(invoice_id, safe="")
    return _request("POST", f"/invoices/{safe_id}/send-email", json={"email_type": email_type})


# Aliases matching short endpoint names without breaking builtin list inside functions above
list = list_invoices
get = get_invoice

__all__ = [
    "ApiError",
    "REQUEST_TIMEOUT",
    "audit",
    "friendly_error",
    "get",
    "get_invoice",
    "get_api_url",
    "health",
    "is_mock_mode",
    "list",
    "list_invoices",
    "money",
    "process",
    "review",
    "send_email",
    "stats",
    "upload",
    "wait_text",
]

