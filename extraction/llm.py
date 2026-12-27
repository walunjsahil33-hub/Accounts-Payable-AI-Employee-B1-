"""LLM client wrapper supporting Gemini and Groq with retries and safe errors."""

from __future__ import annotations

import logging
import os
import time
from typing import Any

from dotenv import load_dotenv

try:
    from google import genai
    from google.genai import errors as genai_errors
    from google.genai import types as genai_types
except ImportError:  # pragma: no cover - handled cleanly if not installed
    genai = None
    genai_errors = None
    genai_types = None

try:
    from groq import Groq
except ImportError:  # pragma: no cover - handled cleanly if not installed
    Groq = None

logger = logging.getLogger(__name__)

# Model settings (change these if your account uses different model IDs)
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
GEMINI_MODEL = (os.getenv("GEMINI_MODEL") or "").strip() or DEFAULT_GEMINI_MODEL
GROQ_MODEL = "llama-3.3-70b-versatile"

REQUEST_TIMEOUT_SECONDS = 30
TEMPERATURE = 0
MAX_RATE_LIMIT_RETRIES = 3
RETRY_BASE_DELAY_SECONDS = 1.0


class LLMError(RuntimeError):
    """Structured error raised when an LLM request cannot be completed."""

    def __init__(self, code: str, message: str, provider: str | None = None) -> None:
        self.code = code
        self.message = message
        self.provider = provider
        super().__init__(f"[{code}] {message}")


def _redact_secret(text: str, secret: str) -> str:
    """Remove any occurrence of the API key from error or log messages."""
    if secret:
        return text.replace(secret, "[REDACTED]")
    return text


def _is_rate_limit_error(exc: Exception) -> bool:
    """Return True if the exception represents an API rate-limit (HTTP 429)."""
    status_code = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    if status_code == 429:
        return True
    if "RateLimit" in type(exc).__name__:
        return True
    status = str(getattr(exc, "status", "")).upper()
    return status == "RESOURCE_EXHAUSTED"


def _is_timeout_error(exc: Exception) -> bool:
    """Return True if the exception represents a request timeout."""
    if isinstance(exc, TimeoutError):
        return True
    name = type(exc).__name__.lower()
    return "timeout" in name or "timed out" in str(exc).lower()


def _is_network_error(exc: Exception) -> bool:
    """Return True if the exception represents a network or connection failure."""
    if isinstance(exc, (ConnectionError, OSError)):
        return True
    name = type(exc).__name__.lower()
    return any(token in name for token in ("connection", "network", "requestexception", "httperror"))


def _is_auth_error(exc: Exception) -> bool:
    """Return True if the exception indicates an invalid or rejected API key."""
    status_code = getattr(exc, "status_code", None) or getattr(exc, "code", None)
    if status_code in (401, 403):
        return True
    return "Authentication" in type(exc).__name__


def _call_gemini(prompt: str, api_key: str) -> str:
    """Send a prompt to Gemini with temperature 0 and a 30-second timeout."""
    if genai is None or genai_types is None:
        raise LLMError(
            "PROVIDER_SDK_MISSING",
            "The google-genai package is not installed.",
            provider="gemini",
        )

    client = genai.Client(
        api_key=api_key,
        http_options=genai_types.HttpOptions(timeout=REQUEST_TIMEOUT_SECONDS * 1000),
    )
    model_name = (os.getenv("GEMINI_MODEL") or "").strip() or GEMINI_MODEL
    response: Any = client.models.generate_content(
        model=model_name,
        contents=prompt,
        config=genai_types.GenerateContentConfig(temperature=TEMPERATURE),
    )
    if response is None:
        raise LLMError("BAD_RESPONSE", "Gemini returned an empty response object.", provider="gemini")

    try:
        text = getattr(response, "text", None)
    except ValueError as exc:
        raise LLMError("BAD_RESPONSE", f"Gemini returned an unreadable response: {exc}", provider="gemini") from exc

    if not isinstance(text, str) or not text.strip():
        raise LLMError("BAD_RESPONSE", "Gemini returned empty text.", provider="gemini")

    return text.strip()


def _call_groq(prompt: str, api_key: str) -> str:
    """Send a prompt to Groq with temperature 0 and a 30-second timeout."""
    if Groq is None:
        raise LLMError(
            "PROVIDER_SDK_MISSING",
            "The groq package is not installed.",
            provider="groq",
        )

    client = Groq(api_key=api_key, timeout=float(REQUEST_TIMEOUT_SECONDS))
    response: Any = client.chat.completions.create(
        model=GROQ_MODEL,
        messages=[{"role": "user", "content": prompt}],
        temperature=TEMPERATURE,
        timeout=float(REQUEST_TIMEOUT_SECONDS),
    )
    choices = getattr(response, "choices", None)
    if not choices:
        raise LLMError("BAD_RESPONSE", "Groq returned no completion choices.", provider="groq")

    message = getattr(choices[0], "message", None)
    text = getattr(message, "content", None)
    if not isinstance(text, str) or not text.strip():
        raise LLMError("BAD_RESPONSE", "Groq returned empty text.", provider="groq")

    return text.strip()


def _run_with_retries(call_fn: Any, prompt: str, api_key: str, provider: str) -> str:
    """Execute a provider call with controlled retries on rate limits."""
    total_attempts = MAX_RATE_LIMIT_RETRIES + 1
    for attempt in range(total_attempts):
        try:
            return call_fn(prompt, api_key)
        except LLMError:
            raise
        except Exception as exc:
            safe_msg = _redact_secret(str(exc), api_key)

            if _is_rate_limit_error(exc):
                if attempt < MAX_RATE_LIMIT_RETRIES:
                    delay = RETRY_BASE_DELAY_SECONDS * (2**attempt)
                    logger.warning(
                        "Rate limit hit for %s (attempt %d/%d); retrying in %.1fs.",
                        provider,
                        attempt + 1,
                        total_attempts,
                        delay,
                    )
                    time.sleep(delay)
                    continue
                raise LLMError(
                    "RATE_LIMIT",
                    f"{provider} rate limit exceeded after {total_attempts} attempts.",
                    provider=provider,
                ) from exc

            if _is_auth_error(exc):
                raise LLMError(
                    "INVALID_API_KEY",
                    f"{provider} rejected the configured API key.",
                    provider=provider,
                ) from exc

            if _is_timeout_error(exc):
                raise LLMError(
                    "TIMEOUT",
                    f"{provider} request timed out after {REQUEST_TIMEOUT_SECONDS}s.",
                    provider=provider,
                ) from exc

            if _is_network_error(exc):
                raise LLMError(
                    "NETWORK_ERROR",
                    f"Network failure while contacting {provider}: {safe_msg}",
                    provider=provider,
                ) from exc

            if genai_errors is not None and isinstance(exc, genai_errors.APIError):
                raise LLMError(
                    "PROVIDER_ERROR",
                    f"{provider} API error: {safe_msg}",
                    provider=provider,
                ) from exc

            raise LLMError(
                "PROVIDER_ERROR",
                f"Unexpected {provider} error: {safe_msg}",
                provider=provider,
            ) from exc

    raise LLMError("RATE_LIMIT", f"{provider} rate limit exceeded.", provider=provider)


def ask_llm(prompt: str) -> str:
    """Send a prompt to the configured LLM provider and return its text response.

    Reads LLM_PROVIDER ('gemini' or 'groq') and the matching API key from .env
    or environment variables. Raises LLMError with a safe, structured code on
    missing keys, rate limits, timeouts, network errors, or bad responses.
    """
    if not isinstance(prompt, str) or not prompt.strip():
        raise LLMError("INVALID_INPUT", "Prompt must be a non-empty string.")

    load_dotenv()
    provider = (os.getenv("LLM_PROVIDER") or "gemini").strip().lower()

    if provider == "gemini":
        api_key = (os.getenv("GEMINI_API_KEY") or "").strip()
        if not api_key:
            raise LLMError(
                "MISSING_API_KEY",
                "GEMINI_API_KEY is missing. Add it to .env before using Gemini.",
                provider="gemini",
            )
        return _run_with_retries(_call_gemini, prompt, api_key, provider="gemini")

    if provider == "groq":
        api_key = (os.getenv("GROQ_API_KEY") or "").strip()
        if not api_key:
            raise LLMError(
                "MISSING_API_KEY",
                "GROQ_API_KEY is missing. Add it to .env before using Groq.",
                provider="groq",
            )
        return _run_with_retries(_call_groq, prompt, api_key, provider="groq")

    raise LLMError(
        "UNSUPPORTED_PROVIDER",
        f"Unsupported LLM_PROVIDER '{provider}'. Expected 'gemini' or 'groq'.",
        provider=provider,
    )
