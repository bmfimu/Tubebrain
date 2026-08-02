"""OpenRouter provider adapter used by TubeBrain.

The API key is supplied at runtime and is never written to disk by this module.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
import os
import re
import time
from typing import Any

import requests

OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
_KEY_REDACTION_PATTERN = re.compile(r"sk-[A-Za-z0-9_-]{8,}")
_OPENROUTER_KEY_CAPTURE = re.compile(r"sk-or-[A-Za-z0-9_-]{16,}", re.IGNORECASE)
_INVISIBLE_CHARS = str.maketrans("", "", "\u200b\u200c\u200d\ufeff")


class ProviderError(RuntimeError):
    """Safe provider error with secrets redacted and a useful local status."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "provider_error",
        http_status: int = 502,
        provider_status: int | None = None,
    ) -> None:
        super().__init__(redact_secret(message))
        self.code = code
        self.http_status = http_status
        self.provider_status = provider_status


@dataclass(slots=True)
class ProviderResult:
    content: str
    requested_model: str
    actual_model: str
    finish_reason: str | None
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    latency_seconds: float
    cost_usd: float | None
    cost_source: str
    raw_usage: dict[str, Any]
    response_id: str | None

    @property
    def api_success(self) -> bool:
        return bool(self.content or self.finish_reason)

    @property
    def task_output_complete(self) -> bool:
        return bool(self.content.strip()) and self.finish_reason != "length"


def redact_secret(value: str) -> str:
    """Redact key-like strings before surfacing an error."""
    return _KEY_REDACTION_PATTERN.sub("[REDACTED_API_KEY]", value)


def normalize_api_key(value: str) -> str:
    """Normalize common copy/paste forms without persisting or logging the key.

    Accepted examples include a bare key, ``Bearer <key>``, quoted keys, and
    ``OPENROUTER_API_KEY=<key>``. Invisible Unicode copy/paste characters are
    removed. A malformed value is rejected before any network request.
    """
    if not isinstance(value, str):
        raise ValueError("Paste an OpenRouter API key.")

    cleaned = value.translate(_INVISIBLE_CHARS).strip()
    if not cleaned:
        raise ValueError("Paste an OpenRouter API key.")

    # Prefer extracting an explicit OpenRouter key from common copied forms.
    match = _OPENROUTER_KEY_CAPTURE.search(cleaned)
    if match:
        key = match.group(0)
    else:
        if cleaned.lower().startswith("bearer "):
            cleaned = cleaned[7:].strip()
        if "=" in cleaned and cleaned.split("=", 1)[0].strip().upper() in {
            "OPENROUTER_API_KEY",
            "OPENROUTER_KEY",
        }:
            cleaned = cleaned.split("=", 1)[1].strip()
        key = cleaned.strip().strip('"\'').strip()

    # Keys are single tokens. Internal whitespace indicates an accidental paste.
    if any(char.isspace() for char in key):
        raise ValueError("The API key contains spaces or line breaks. Paste only the key value.")
    if not key.lower().startswith("sk-or-") or len(key) < 24:
        raise ValueError(
            "This does not look like an OpenRouter API key. Paste only the key value beginning with 'sk-or-'."
        )
    return key


def _safe_json(response: requests.Response) -> dict[str, Any]:
    try:
        payload = response.json()
    except ValueError as exc:
        raise ProviderError(
            f"OpenRouter returned non-JSON data (HTTP {response.status_code}).",
            code="provider_non_json",
            provider_status=response.status_code,
        ) from exc
    if not isinstance(payload, dict):
        raise ProviderError("OpenRouter returned an unexpected response structure.", code="provider_structure")
    return payload


def _provider_detail(payload: dict[str, Any]) -> str:
    error = payload.get("error")
    if isinstance(error, dict):
        return str(error.get("message") or error.get("code") or "").strip()
    if error:
        return str(error).strip()
    return ""


def _error_from_response(response: requests.Response, payload: dict[str, Any]) -> ProviderError:
    status = int(response.status_code)
    detail = redact_secret(_provider_detail(payload) or response.reason or "Unknown provider error")

    if status == 401:
        return ProviderError(
            "OpenRouter rejected this API key. It may be invalid, revoked, copied incorrectly, "
            "or no longer attached to an active OpenRouter account. Create a new OpenRouter API key, "
            "paste only the key beginning with 'sk-or-', and connect again."
            + (f" Provider detail: {detail}." if detail else ""),
            code="openrouter_authentication_failed",
            http_status=401,
            provider_status=status,
        )
    if status == 402:
        return ProviderError(
            "The OpenRouter account or key does not have enough credits for this request. "
            "Add credits or choose an available free model."
            + (f" Provider detail: {detail}." if detail else ""),
            code="openrouter_payment_required",
            http_status=402,
            provider_status=status,
        )
    if status == 403:
        return ProviderError(
            "The OpenRouter key is valid but this request is not permitted by the key, account, "
            "guardrail, or provider settings."
            + (f" Provider detail: {detail}." if detail else ""),
            code="openrouter_permission_denied",
            http_status=403,
            provider_status=status,
        )
    if status == 404:
        return ProviderError(
            "OpenRouter could not find the requested model or resource. Reload the model list and select a current model ID."
            + (f" Provider detail: {detail}." if detail else ""),
            code="openrouter_not_found",
            http_status=404,
            provider_status=status,
        )
    if status == 408:
        return ProviderError(
            "OpenRouter timed out while processing the request.",
            code="openrouter_timeout",
            http_status=504,
            provider_status=status,
        )
    if status == 429:
        retry_after = response.headers.get("Retry-After")
        suffix = f" Wait about {retry_after} seconds before trying again." if retry_after else " Try again later."
        return ProviderError(
            "OpenRouter rate-limited this request." + suffix,
            code="openrouter_rate_limited",
            http_status=429,
            provider_status=status,
        )
    if status in {502, 503}:
        return ProviderError(
            "The selected model/provider is temporarily unavailable through OpenRouter. "
            "Reload the model list or try another model."
            + (f" Provider detail: {detail}." if detail else ""),
            code="openrouter_provider_unavailable",
            http_status=503,
            provider_status=status,
        )

    return ProviderError(
        f"OpenRouter request failed (HTTP {status}): {detail}",
        code="openrouter_request_failed",
        http_status=502,
        provider_status=status,
    )


def _local_referer() -> str:
    port = os.environ.get("TUBEBRAIN_PORT", "8766")
    return f"http://127.0.0.1:{port}"


def _headers(api_key: str) -> dict[str, str]:
    key = normalize_api_key(api_key)
    return {
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "HTTP-Referer": _local_referer(),
        "X-OpenRouter-Title": "TubeBrain",
        "User-Agent": "TubeBrain/0.1.1",
    }


def _public_headers() -> dict[str, str]:
    return {
        "Content-Type": "application/json",
        "HTTP-Referer": _local_referer(),
        "X-OpenRouter-Title": "TubeBrain",
        "User-Agent": "TubeBrain/0.1.1",
    }


def test_api_key(api_key: str, timeout: float = 20.0) -> dict[str, Any]:
    try:
        response = requests.get(
            f"{OPENROUTER_BASE_URL}/key",
            headers=_headers(api_key),
            timeout=timeout,
        )
    except requests.Timeout as exc:
        raise ProviderError(
            "The OpenRouter key test timed out. Check the internet connection and try again.",
            code="network_timeout",
            http_status=504,
        ) from exc
    except requests.RequestException as exc:
        raise ProviderError(
            f"Network error while testing the OpenRouter key: {exc}",
            code="network_error",
            http_status=502,
        ) from exc

    payload = _safe_json(response)
    if not response.ok:
        raise _error_from_response(response, payload)
    return payload.get("data", payload)


def list_models(api_key: str | None = None, timeout: float = 30.0) -> list[dict[str, Any]]:
    headers = _headers(api_key) if api_key else _public_headers()
    try:
        response = requests.get(
            f"{OPENROUTER_BASE_URL}/models",
            headers=headers,
            timeout=timeout,
        )
    except requests.Timeout as exc:
        raise ProviderError(
            "Loading the OpenRouter model list timed out.",
            code="network_timeout",
            http_status=504,
        ) from exc
    except requests.RequestException as exc:
        raise ProviderError(
            f"Network error while loading OpenRouter models: {exc}",
            code="network_error",
            http_status=502,
        ) from exc

    payload = _safe_json(response)
    if not response.ok:
        raise _error_from_response(response, payload)
    models = payload.get("data", [])
    if not isinstance(models, list):
        raise ProviderError("OpenRouter model list had an unexpected structure.", code="provider_structure")

    cleaned: list[dict[str, Any]] = []
    for item in models:
        if not isinstance(item, dict) or not item.get("id"):
            continue
        pricing = item.get("pricing") if isinstance(item.get("pricing"), dict) else {}
        architecture = item.get("architecture") if isinstance(item.get("architecture"), dict) else {}
        cleaned.append(
            {
                "id": str(item["id"]),
                "name": str(item.get("name") or item["id"]),
                "description": str(item.get("description") or ""),
                "context_length": item.get("context_length"),
                "pricing": {
                    "prompt": pricing.get("prompt"),
                    "completion": pricing.get("completion"),
                },
                "input_modalities": architecture.get("input_modalities") or [],
                "output_modalities": architecture.get("output_modalities") or [],
                "supported_parameters": item.get("supported_parameters") or [],
            }
        )
    cleaned.sort(key=lambda model: (model["name"].lower(), model["id"].lower()))
    return cleaned


def estimate_cost(
    prompt_tokens: int,
    completion_tokens: int,
    pricing: dict[str, Any] | None,
) -> float | None:
    """Estimate USD cost from OpenRouter per-token pricing metadata."""
    if not pricing:
        return None
    try:
        prompt_rate = float(pricing.get("prompt"))
        completion_rate = float(pricing.get("completion"))
    except (TypeError, ValueError):
        return None
    cost = prompt_tokens * prompt_rate + completion_tokens * completion_rate
    if not math.isfinite(cost) or cost < 0:
        return None
    return cost


def chat_completion(
    *,
    api_key: str,
    model: str,
    messages: list[dict[str, str]],
    temperature: float,
    max_tokens: int,
    pricing: dict[str, Any] | None = None,
    timeout: float = 180.0,
) -> ProviderResult:
    body = {
        "model": model,
        "messages": messages,
        "temperature": max(0.0, min(float(temperature), 2.0)),
        "max_tokens": max(1, min(int(max_tokens), 32768)),
        "stream": False,
    }

    started = time.perf_counter()
    try:
        response = requests.post(
            f"{OPENROUTER_BASE_URL}/chat/completions",
            headers=_headers(api_key),
            json=body,
            timeout=timeout,
        )
    except requests.Timeout as exc:
        raise ProviderError(
            "The model request timed out before OpenRouter returned a result.",
            code="network_timeout",
            http_status=504,
        ) from exc
    except requests.RequestException as exc:
        raise ProviderError(
            f"Network error while calling OpenRouter: {exc}",
            code="network_error",
            http_status=502,
        ) from exc
    latency = time.perf_counter() - started

    payload = _safe_json(response)
    if not response.ok:
        raise _error_from_response(response, payload)

    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices:
        raise ProviderError("OpenRouter returned no completion choices.", code="provider_empty_choices")
    choice = choices[0] if isinstance(choices[0], dict) else {}
    message = choice.get("message") if isinstance(choice.get("message"), dict) else {}
    content = message.get("content", "")
    if isinstance(content, list):
        text_parts: list[str] = []
        for part in content:
            if isinstance(part, dict) and part.get("type") == "text":
                text_parts.append(str(part.get("text") or ""))
        content = "\n".join(text_parts)
    content = str(content or "")

    usage = payload.get("usage") if isinstance(payload.get("usage"), dict) else {}
    prompt_tokens = int(usage.get("prompt_tokens") or 0)
    completion_tokens = int(usage.get("completion_tokens") or 0)
    total_tokens = int(usage.get("total_tokens") or (prompt_tokens + completion_tokens))

    reported_cost = usage.get("cost")
    cost_usd: float | None = None
    cost_source = "unavailable"
    try:
        if reported_cost is not None:
            cost_usd = float(reported_cost)
            if not math.isfinite(cost_usd) or cost_usd < 0:
                cost_usd = None
            else:
                cost_source = "provider_reported_credits"
    except (TypeError, ValueError):
        cost_usd = None

    if cost_usd is None:
        cost_usd = estimate_cost(prompt_tokens, completion_tokens, pricing)
        if cost_usd is not None:
            cost_source = "model_metadata_usd_estimate"

    return ProviderResult(
        content=content,
        requested_model=model,
        actual_model=str(payload.get("model") or model),
        finish_reason=str(choice.get("finish_reason")) if choice.get("finish_reason") is not None else None,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_tokens=total_tokens,
        latency_seconds=latency,
        cost_usd=cost_usd,
        cost_source=cost_source,
        raw_usage=usage,
        response_id=str(payload.get("id")) if payload.get("id") else None,
    )
