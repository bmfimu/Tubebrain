import pytest

pytest.importorskip("flask")
pytest.importorskip("waitress")

import app as app_module


def setup_function():
    app_module.clear_session_keys()


def teardown_function():
    app_module.clear_session_keys()


def test_connect_validates_before_marking_key_present(monkeypatch):
    monkeypatch.setattr(
        app_module,
        "test_api_key",
        lambda key: {"label": "Verified test", "usage": 0, "is_free_tier": True},
    )
    client = app_module.app.test_client()

    response = client.post(
        "/api/key",
        json={"api_key": "Bearer sk-or-v1-abcdefghijklmnopqrstuvwxyz123456"},
        headers={"X-TubeBrain-Request": "1"},
    )
    assert response.status_code == 200
    assert response.get_json()["ok"] is True

    status = client.get("/api/status").get_json()
    assert status["key_present"] is True


def test_rejected_key_is_not_stored(monkeypatch):
    def reject(_key):
        raise app_module.ProviderError(
            "OpenRouter rejected this API key.",
            code="openrouter_authentication_failed",
            http_status=401,
            provider_status=401,
        )

    monkeypatch.setattr(app_module, "test_api_key", reject)
    client = app_module.app.test_client()

    response = client.post(
        "/api/key",
        json={"api_key": "sk-or-v1-abcdefghijklmnopqrstuvwxyz123456"},
        headers={"X-TubeBrain-Request": "1"},
    )
    assert response.status_code == 401
    payload = response.get_json()
    assert payload["code"] == "openrouter_authentication_failed"
    assert client.get("/api/status").get_json()["key_present"] is False


def test_management_key_is_rejected_before_storage(monkeypatch):
    monkeypatch.setattr(
        app_module,
        "test_api_key",
        lambda key: {"label": "Management", "is_management_key": True},
    )
    client = app_module.app.test_client()

    response = client.post(
        "/api/key",
        json={"api_key": "sk-or-v1-abcdefghijklmnopqrstuvwxyz123456"},
        headers={"X-TubeBrain-Request": "1"},
    )
    assert response.status_code == 400
    assert "management/provisioning" in response.get_json()["error"]
    assert client.get("/api/status").get_json()["key_present"] is False
