import pytest

from tubebrain.provider import (
    ProviderError,
    estimate_cost,
    normalize_api_key,
    redact_secret,
    test_api_key as verify_api_key,
)


def test_cost_estimation_uses_per_token_rates():
    cost = estimate_cost(1000, 500, {"prompt": "0.000001", "completion": "0.000002"})
    assert cost == 0.002


def test_invalid_pricing_returns_none():
    assert estimate_cost(1, 1, {"prompt": "bad", "completion": "0.1"}) is None


def test_secret_redaction():
    text = redact_secret("Error with sk-or-v1-abcdefghijklmnopqrstuvwxyz")
    assert "abcdefghijklmnopqrstuvwxyz" not in text
    assert "[REDACTED_API_KEY]" in text


@pytest.mark.parametrize(
    "pasted",
    [
        "sk-or-v1-abcdefghijklmnopqrstuvwxyz123456",
        "  sk-or-v1-abcdefghijklmnopqrstuvwxyz123456  ",
        "Bearer sk-or-v1-abcdefghijklmnopqrstuvwxyz123456",
        'OPENROUTER_API_KEY="sk-or-v1-abcdefghijklmnopqrstuvwxyz123456"',
        "\ufeffsk-or-v1-abcdefghijklmnopqrstuvwxyz123456\u200b",
        "Copied key: sk-or-v1-abcdefghijklmnopqrstuvwxyz123456",
    ],
)
def test_key_normalization_accepts_common_copy_forms(pasted):
    assert normalize_api_key(pasted) == "sk-or-v1-abcdefghijklmnopqrstuvwxyz123456"


@pytest.mark.parametrize(
    "pasted",
    ["", "not-a-key", "sk-or-short", "Bearer wrong-value", "sk-or-v1-bad key with spaces"],
)
def test_key_normalization_rejects_malformed_values(pasted):
    with pytest.raises(ValueError):
        normalize_api_key(pasted)


class FakeResponse:
    def __init__(self, status_code, payload, reason="", headers=None):
        self.status_code = status_code
        self._payload = payload
        self.reason = reason
        self.headers = headers or {}
        self.ok = 200 <= status_code < 300

    def json(self):
        return self._payload


def test_401_is_explained_as_rejected_key(monkeypatch):
    monkeypatch.setattr(
        "tubebrain.provider.requests.get",
        lambda *args, **kwargs: FakeResponse(401, {"error": {"message": "User not found"}}),
    )

    with pytest.raises(ProviderError) as captured:
        verify_api_key("sk-or-v1-abcdefghijklmnopqrstuvwxyz123456")

    error = captured.value
    assert error.code == "openrouter_authentication_failed"
    assert error.http_status == 401
    assert error.provider_status == 401
    assert "rejected this API key" in str(error)
    assert "User not found" in str(error)
    assert "sk-or-v1-abcdefghijklmnopqrstuvwxyz123456" not in str(error)


def test_valid_key_response_is_returned(monkeypatch):
    monkeypatch.setattr(
        "tubebrain.provider.requests.get",
        lambda *args, **kwargs: FakeResponse(200, {"data": {"label": "Test key", "usage": 0}}),
    )
    assert verify_api_key("sk-or-v1-abcdefghijklmnopqrstuvwxyz123456")["label"] == "Test key"
