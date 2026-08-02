"""TubeBrain local web application."""

from __future__ import annotations

import atexit
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import secrets
import threading
import webbrowser
from typing import Any

from flask import Flask, Response, jsonify, render_template, request, session
from waitress import serve

from tubebrain import __version__
from tubebrain.eel2 import (
    EEL2Config,
    build_observed_vector,
    compute_rate,
    compute_relational_state,
    freeze_scales,
)
from tubebrain.experience import build_operational_experience
from tubebrain.prompts import PRESETS, get_preset
from tubebrain.provider import (
    ProviderError,
    chat_completion,
    list_models,
    normalize_api_key,
    test_api_key,
)
from tubebrain.storage import Storage, utc_now

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "data"
DATABASE_PATH = DATA_DIR / "tubebrain.db"
HOST = "127.0.0.1"
PORT = int(os.environ.get("TUBEBRAIN_PORT", "8766"))
EEL2_CHANNEL_SCHEMA_VERSION = 2

app = Flask(__name__)
app.secret_key = secrets.token_hex(32)
app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Strict",
    SESSION_COOKIE_SECURE=False,
    MAX_CONTENT_LENGTH=2 * 1024 * 1024,
)

storage = Storage(DATABASE_PATH)
SESSION_KEYS: dict[str, str] = {}
SESSION_KEYS_LOCK = threading.Lock()
MODEL_CACHE: dict[str, dict[str, Any]] = {}
MODEL_CACHE_LOCK = threading.Lock()


def clear_session_keys() -> None:
    with SESSION_KEYS_LOCK:
        SESSION_KEYS.clear()


atexit.register(clear_session_keys)


def _session_id() -> str:
    sid = session.get("sid")
    if not sid:
        sid = secrets.token_urlsafe(24)
        session["sid"] = sid
    return str(sid)


def _api_key(required: bool = True) -> str | None:
    sid = _session_id()
    with SESSION_KEYS_LOCK:
        key = SESSION_KEYS.get(sid)
    if required and not key:
        raise ValueError("Enter an OpenRouter API key for this local session first.")
    return key


def _json_body() -> dict[str, Any]:
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        raise ValueError("A JSON request body is required.")
    return payload


def _valid_origin() -> bool:
    origin = request.headers.get("Origin")
    if not origin:
        return True
    allowed = {f"http://{HOST}:{PORT}", f"http://localhost:{PORT}"}
    return origin in allowed


@app.before_request
def protect_local_api() -> Response | None:
    if request.path.startswith("/api/") and request.method not in {"GET", "HEAD", "OPTIONS"}:
        if not _valid_origin() or request.headers.get("X-TubeBrain-Request") != "1":
            return jsonify({"ok": False, "error": "Request origin validation failed."}), 403
    return None


@app.after_request
def security_headers(response: Response) -> Response:
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Cache-Control"] = "no-store"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self'; script-src 'self'; "
        "connect-src 'self'; img-src 'self' data:; frame-ancestors 'none'"
    )
    return response


@app.errorhandler(ValueError)
def handle_value_error(exc: ValueError):
    return jsonify({"ok": False, "error": str(exc)}), 400


@app.errorhandler(ProviderError)
def handle_provider_error(exc: ProviderError):
    return jsonify(
        {
            "ok": False,
            "error": str(exc),
            "code": exc.code,
            "provider_status": exc.provider_status,
        }
    ), exc.http_status


@app.get("/")
def index():
    return render_template(
        "index.html",
        version=__version__,
        presets=PRESETS,
    )


@app.get("/api/status")
def status():
    return jsonify(
        {
            "ok": True,
            "version": __version__,
            "key_present": bool(_api_key(required=False)),
            "run_count": storage.totals()["turns"],
            "database": str(DATABASE_PATH.relative_to(ROOT)),
        }
    )


@app.post("/api/key")
def save_key():
    payload = _json_body()
    key = normalize_api_key(str(payload.get("api_key") or ""))

    # Validate before storing. An invalid/revoked key must never receive a
    # misleading "connected" badge or remain available for model calls.
    details = test_api_key(key)
    if details.get("is_management_key") or details.get("is_provisioning_key"):
        raise ValueError(
            "This is an OpenRouter management/provisioning key, not a model-call API key. "
            "Create a normal OpenRouter API key for model completions and paste that key instead."
        )

    sid = _session_id()
    with SESSION_KEYS_LOCK:
        SESSION_KEYS[sid] = key

    safe = {
        "label": details.get("label"),
        "usage": details.get("usage"),
        "limit": details.get("limit"),
        "limit_remaining": details.get("limit_remaining"),
        "is_free_tier": details.get("is_free_tier"),
        "rate_limit": details.get("rate_limit"),
    }
    return jsonify(
        {
            "ok": True,
            "message": "OpenRouter key verified and held in memory for this app session only.",
            "key": safe,
        }
    )


@app.delete("/api/key")
def remove_key():
    sid = _session_id()
    with SESSION_KEYS_LOCK:
        SESSION_KEYS.pop(sid, None)
    return jsonify({"ok": True})


@app.post("/api/key/test")
def test_key():
    sid = _session_id()
    try:
        data = test_api_key(_api_key(required=True) or "")
    except ProviderError as exc:
        if exc.provider_status == 401:
            with SESSION_KEYS_LOCK:
                SESSION_KEYS.pop(sid, None)
        raise
    safe = {
        "label": data.get("label"),
        "usage": data.get("usage"),
        "limit": data.get("limit"),
        "limit_remaining": data.get("limit_remaining"),
        "is_free_tier": data.get("is_free_tier"),
        "rate_limit": data.get("rate_limit"),
    }
    return jsonify({"ok": True, "key": safe})


@app.get("/api/models")
def models():
    api_key = _api_key(required=False)
    models_list = list_models(api_key)
    with MODEL_CACHE_LOCK:
        MODEL_CACHE.clear()
        MODEL_CACHE.update({model["id"]: model for model in models_list})
    return jsonify({"ok": True, "models": models_list})


@app.get("/api/brains")
def brain_profiles():
    return jsonify({"ok": True, "brains": storage.list_brain_profiles()})


@app.post("/api/brains")
def save_brain_profile():
    payload = _json_body()
    profile = storage.save_brain_profile(
        {
            "brain_profile_id": payload.get("brain_profile_id"),
            "brain_name": payload.get("brain_name"),
            "provider": "openrouter",
            "model_id": payload.get("model_id"),
            "purpose": payload.get("purpose"),
            "system_prompt": payload.get("system_prompt"),
            "temperature": payload.get("temperature", 0.3),
            "max_tokens": payload.get("max_tokens", 2500),
        }
    )
    return jsonify(
        {
            "ok": True,
            "brain": profile,
            "message": "Brain profile saved locally. The API key was not stored.",
        }
    )


@app.delete("/api/brains/<brain_profile_id>")
def delete_brain_profile(brain_profile_id: str):
    if not storage.delete_brain_profile(brain_profile_id):
        return jsonify({"ok": False, "error": "Brain profile not found."}), 404
    return jsonify({"ok": True})


def _model_pricing(model: str) -> dict[str, Any] | None:
    with MODEL_CACHE_LOCK:
        item = MODEL_CACHE.get(model)
    return item.get("pricing") if item else None


def _make_messages(system_prompt: str, user_prompt: str) -> list[dict[str, str]]:
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]


def _execute_run(
    *,
    model: str,
    project_type: str,
    project_name: str,
    brain_profile_id: str | None,
    brain_name: str,
    brain_notes: str,
    system_prompt: str,
    user_prompt: str,
    messages: list[dict[str, str]],
    temperature: float,
    max_tokens: int,
    parent_run_id: str | None = None,
) -> dict[str, Any]:
    try:
        result = chat_completion(
            api_key=_api_key(required=True) or "",
            model=model,
            messages=messages,
            temperature=temperature,
            max_tokens=max_tokens,
            pricing=_model_pricing(model),
        )
    except ProviderError as exc:
        # A rejected/revoked key is removed so repeated Run clicks cannot keep
        # producing the same paid-provider authentication failure.
        if exc.provider_status == 401:
            sid = _session_id()
            with SESSION_KEYS_LOCK:
                SESSION_KEYS.pop(sid, None)
        raise

    totals_before = storage.totals()
    current_metrics = {
        "prompt_tokens": result.prompt_tokens,
        "completion_tokens": result.completion_tokens,
        "total_tokens": result.total_tokens,
        "latency_seconds": result.latency_seconds,
        "cost_usd": result.cost_usd,
        "input_chars": len(user_prompt),
        "output_chars": len(result.content),
        "success": True,
        "truncated": result.finish_reason == "length",
        "task_output_complete": result.task_output_complete,
        "max_tokens": max_tokens,
    }
    totals_after = {
        "turns": totals_before["turns"] + 1,
        "prompt_tokens": totals_before["prompt_tokens"] + result.prompt_tokens,
        "completion_tokens": totals_before["completion_tokens"] + result.completion_tokens,
        "total_tokens": totals_before["total_tokens"] + result.total_tokens,
        "api_seconds": totals_before["api_seconds"] + result.latency_seconds,
        "known_cost_usd": totals_before["known_cost_usd"] + (result.cost_usd or 0.0),
        "input_chars": totals_before["input_chars"] + len(user_prompt),
        "output_chars": totals_before["output_chars"] + len(result.content),
        "successes": totals_before["successes"] + 1,
        "errors": totals_before["errors"],
        "truncations": totals_before["truncations"] + (1 if result.finish_reason == "length" else 0),
        "completed_outputs": totals_before.get("completed_outputs", 0) + (1 if result.task_output_complete else 0),
    }
    q_vector = build_observed_vector(current=current_metrics, totals=totals_after)
    t_axis = float(totals_after["api_seconds"])

    previous = storage.previous_run()
    if previous:
        delta_t = t_axis - float(previous["t_axis_seconds"])
        rate = compute_rate(previous["q"], q_vector, delta_t)
    else:
        rate = {name: None for name in q_vector}

    config = EEL2Config()
    channel_schema_version = storage.get_setting("eel2_channel_schema_version", None)
    calibration_started_at = storage.get_setting("eel2_calibration_started_at_utc", None)
    if channel_schema_version != EEL2_CHANNEL_SCHEMA_VERSION:
        calibration_started_at = utc_now()
        storage.set_setting("eel2_channel_schema_version", EEL2_CHANNEL_SCHEMA_VERSION)
        storage.set_setting("eel2_calibration_started_at_utc", calibration_started_at)
        storage.set_setting("eel2_scales", {})
        storage.set_setting("eel2_scale_sources", {})

    existing_scales = storage.get_setting("eel2_scales", {})
    scale_sources = storage.get_setting("eel2_scale_sources", {})
    rate_history = storage.rate_history_since(calibration_started_at)
    if previous:
        rate_history.append(rate)

    scales_ready = bool(existing_scales)
    if not scales_ready and len(rate_history) >= config.warmup_intervals:
        existing_scales, scale_sources = freeze_scales(rate_history[: config.warmup_intervals], config.warmup_intervals)
        storage.set_setting("eel2_scales", existing_scales)
        storage.set_setting("eel2_scale_sources", scale_sources)
        scales_ready = True

    sample_count = int(totals_after["turns"])
    if previous is None:
        eel2 = {
            "schema": "tubebrain.eel2.operational.v1",
            "parameters": {"alpha": 1.05, "beta": 0.97, "gamma": 0.00311},
            "status": "WAITING_FOR_SECOND_SAMPLE",
            "movement_band": "UNAVAILABLE",
            "short_window_trend": "INSUFFICIENT_HISTORY",
            "field_distance": None,
            "sample_count": sample_count,
            "valid_interval_count": 0,
            "scales_ready": False,
            "warmup_progress": f"0/{config.warmup_intervals}",
            "relation_count": 0,
            "top_channels": [],
            "forward_field": {},
            "inverse_field": {},
            "rates": rate,
            "rho": {},
            "scale_sources": {},
            "time_axis": "cumulative_active_api_seconds",
            "interpretation_notice": "EEL2 measures operational relationships, not answer correctness.",
        }
    elif not scales_ready:
        valid_intervals = len(rate_history)
        eel2 = {
            "schema": "tubebrain.eel2.operational.v1",
            "parameters": {"alpha": 1.05, "beta": 0.97, "gamma": 0.00311},
            "status": "CALIBRATING",
            "movement_band": "UNAVAILABLE",
            "short_window_trend": "INSUFFICIENT_HISTORY",
            "field_distance": None,
            "sample_count": sample_count,
            "valid_interval_count": valid_intervals,
            "scales_ready": False,
            "warmup_progress": f"{valid_intervals}/{config.warmup_intervals}",
            "relation_count": 0,
            "top_channels": [],
            "forward_field": {},
            "inverse_field": {},
            "rates": rate,
            "rho": {},
            "scale_sources": {},
            "time_axis": "cumulative_active_api_seconds",
            "interpretation_notice": "EEL2 measures operational relationships, not answer correctness.",
        }
    else:
        previous_h = previous["eel2"].get("inverse_field") if previous else None
        eel2 = compute_relational_state(
            current_q=q_vector,
            previous_q=previous["q"],
            rates=rate,
            scales=existing_scales,
            previous_h=previous_h,
            config=config,
            previous_distances=storage.field_distances(limit=10),
        )
        eel2.update(
            {
                "sample_count": sample_count,
                "valid_interval_count": len(rate_history),
                "scales_ready": True,
                "warmup_progress": f"{config.warmup_intervals}/{config.warmup_intervals}",
                "scales": existing_scales,
                "scale_sources": scale_sources,
                "time_axis": "cumulative_active_api_seconds",
                "interpretation_notice": "EEL2 measures operational relationships, not answer correctness.",
            }
        )

    experience_metrics = {
        **current_metrics,
        "user_rating": None,
        "finish_reason": result.finish_reason,
        "task_output_complete": result.task_output_complete,
    }
    experience = build_operational_experience(metrics=experience_metrics, eel2=eel2)

    run_record = {
        "parent_run_id": parent_run_id,
        "created_at_utc": utc_now(),
        "project_name": project_name,
        "project_type": project_type,
        "brain_profile_id": brain_profile_id,
        "brain_name": brain_name,
        "brain_notes": brain_notes,
        "requested_model": result.requested_model,
        "actual_model": result.actual_model,
        "system_prompt": system_prompt,
        "user_prompt": user_prompt,
        "response_text": result.content,
        "finish_reason": result.finish_reason,
        "api_success": 1,
        "task_output_complete": 1 if result.task_output_complete else 0,
        "prompt_tokens": result.prompt_tokens,
        "completion_tokens": result.completion_tokens,
        "total_tokens": result.total_tokens,
        "latency_seconds": result.latency_seconds,
        "cost_usd": result.cost_usd,
        "cost_source": result.cost_source,
        "input_chars": len(user_prompt),
        "output_chars": len(result.content),
        "temperature": temperature,
        "max_tokens": max_tokens,
        "response_id": result.response_id,
        "user_rating": None,
        "user_notes": "",
        "t_axis_seconds": t_axis,
        "q_json": json.dumps(q_vector, separators=(",", ":"), allow_nan=False),
        "rate_json": json.dumps(rate, separators=(",", ":"), allow_nan=False),
        "eel2_json": json.dumps(eel2, separators=(",", ":"), allow_nan=False),
        "experience_json": json.dumps(experience, separators=(",", ":"), allow_nan=False),
    }
    run_id = storage.insert_run(run_record)
    return {
        "run_id": run_id,
        "parent_run_id": parent_run_id,
        "created_at_utc": run_record["created_at_utc"],
        "brain_profile_id": brain_profile_id,
        "brain_name": brain_name,
        "brain_notes": brain_notes,
        "project_name": project_name,
        "project_type": project_type,
        "requested_model": result.requested_model,
        "actual_model": result.actual_model,
        "response_text": result.content,
        "finish_reason": result.finish_reason,
        "api_success": True,
        "task_output_complete": result.task_output_complete,
        "prompt_tokens": result.prompt_tokens,
        "completion_tokens": result.completion_tokens,
        "total_tokens": result.total_tokens,
        "latency_seconds": result.latency_seconds,
        "cost_usd": result.cost_usd,
        "cost_source": result.cost_source,
        "max_tokens": max_tokens,
        "eel2": eel2,
        "experience": experience,
    }


@app.post("/api/run")
def run_model():
    payload = _json_body()
    model = str(payload.get("model") or "").strip()
    user_prompt = str(payload.get("prompt") or "").strip()
    project_type = str(payload.get("project_type") or "general").strip().lower()
    project_name = str(payload.get("project_name") or "Untitled test").strip()[:120]
    brain_profile_id = str(payload.get("brain_profile_id") or "").strip() or None
    brain_name = str(payload.get("brain_name") or "").strip()[:120]
    brain_notes = str(payload.get("brain_notes") or "").strip()[:4000]
    if not brain_name:
        raise ValueError("Name the AI brain you are connecting before running the test.")
    if brain_profile_id and not storage.get_brain_profile(brain_profile_id):
        raise ValueError("The selected saved brain profile no longer exists. Reload the profile list or run it as an unsaved brain.")
    if not model:
        raise ValueError("Select or enter a model ID.")
    if not user_prompt:
        raise ValueError("Enter a prompt to test.")
    if len(user_prompt) > 100000:
        raise ValueError("The prompt is too large for this simple tester.")

    preset = get_preset(project_type)
    custom_system = str(payload.get("system_prompt") or "").strip()
    task_instructions = custom_system or preset["system"]
    system_prompt = (
        f"You are the connected AI brain named {brain_name}. You are being tested inside TubeBrain, "
        "a local EEL2 operational nervous-system laboratory. Complete the owner's project directly. "
        "TubeBrain measures the operation after the provider call finishes, so do not claim access to "
        "post-run EEL2 values, token totals, cost, or timing unless they are supplied in the prompt.\n\n"
        f"{task_instructions}"
    )
    temperature = float(payload.get("temperature", 0.3))
    max_tokens = int(payload.get("max_tokens", 2500))

    result = _execute_run(
        model=model,
        project_type=project_type,
        project_name=project_name,
        brain_profile_id=brain_profile_id,
        brain_name=brain_name,
        brain_notes=brain_notes,
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        messages=_make_messages(system_prompt, user_prompt),
        temperature=temperature,
        max_tokens=max_tokens,
    )
    return jsonify({"ok": True, "run": result})


@app.post("/api/run/<run_id>/continue")
def continue_run(run_id: str):
    original = storage.get_run(run_id)
    if not original:
        return jsonify({"ok": False, "error": "Run not found."}), 404
    if original["finish_reason"] != "length":
        raise ValueError("Only a response that ended because of length needs continuation.")
    payload = _json_body()
    max_tokens = int(payload.get("max_tokens", original["max_tokens"]))
    continuation_instruction = (
        "Continue exactly where the previous response stopped. Do not restart, repeat, or "
        "summarize material already supplied. Complete only the missing remainder."
    )
    messages = [
        {"role": "system", "content": original["system_prompt"]},
        {"role": "user", "content": original["user_prompt"]},
        {"role": "assistant", "content": original["response_text"]},
        {"role": "user", "content": continuation_instruction},
    ]
    result = _execute_run(
        model=original["requested_model"],
        project_type=original["project_type"],
        project_name=original["project_name"],
        brain_profile_id=original.get("brain_profile_id"),
        brain_name=original.get("brain_name") or "Unnamed brain",
        brain_notes=original.get("brain_notes") or "",
        system_prompt=original["system_prompt"],
        user_prompt=continuation_instruction,
        messages=messages,
        temperature=float(original["temperature"]),
        max_tokens=max_tokens,
        parent_run_id=run_id,
    )
    return jsonify({"ok": True, "run": result})


@app.post("/api/run/<run_id>/rating")
def rate_run(run_id: str):
    payload = _json_body()
    raw_rating = payload.get("rating")
    rating = None if raw_rating in (None, "") else int(raw_rating)
    if rating is not None and rating not in {1, 2, 3, 4, 5}:
        raise ValueError("Rating must be between 1 and 5.")
    notes = str(payload.get("notes") or "").strip()[:4000]
    run = storage.get_run(run_id)
    if not run:
        return jsonify({"ok": False, "error": "Run not found."}), 404
    metrics = {
        "prompt_tokens": run["prompt_tokens"],
        "completion_tokens": run["completion_tokens"],
        "total_tokens": run["total_tokens"],
        "latency_seconds": run["latency_seconds"],
        "cost_usd": run["cost_usd"],
        "finish_reason": run["finish_reason"],
        "task_output_complete": run["task_output_complete"],
        "max_tokens": run["max_tokens"],
        "user_rating": rating,
    }
    experience = build_operational_experience(metrics=metrics, eel2=run["eel2"])
    if not storage.update_rating(run_id, rating, notes, experience):
        return jsonify({"ok": False, "error": "Run not found."}), 404
    return jsonify({"ok": True, "experience": experience})


@app.get("/api/history")
def history():
    limit = int(request.args.get("limit", "100"))
    runs = storage.list_runs(limit=limit)
    concise = []
    for item in runs:
        concise.append(
            {
                "run_id": item["run_id"],
                "parent_run_id": item["parent_run_id"],
                "created_at_utc": item["created_at_utc"],
                "brain_name": item.get("brain_name") or "Unnamed brain",
                "project_name": item["project_name"],
                "project_type": item["project_type"],
                "actual_model": item["actual_model"],
                "finish_reason": item["finish_reason"],
                "task_output_complete": item["task_output_complete"],
                "prompt_tokens": item["prompt_tokens"],
                "completion_tokens": item["completion_tokens"],
                "total_tokens": item["total_tokens"],
                "latency_seconds": item["latency_seconds"],
                "cost_usd": item["cost_usd"],
                "user_rating": item["user_rating"],
                "movement_band": item["eel2"].get("movement_band"),
                "field_distance": item["eel2"].get("field_distance"),
                "experience_label": item.get("experience", {}).get("label"),
                "experience_headline": item.get("experience", {}).get("headline"),
            }
        )
    return jsonify({"ok": True, "runs": concise})


@app.get("/api/comparison")
def comparison():
    return jsonify({"ok": True, "comparison": storage.comparison()})


@app.get("/api/export/runs.csv")
def export_csv():
    csv_data = storage.export_csv()
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
    return Response(
        csv_data,
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename=TubeBrain_runs_{timestamp}.csv"},
    )


@app.get("/api/export/run/<run_id>.json")
def export_run(run_id: str):
    run = storage.get_run(run_id)
    if not run:
        return jsonify({"ok": False, "error": "Run not found."}), 404
    safe = {key: value for key, value in run.items() if key not in {"system_prompt"}}
    return Response(
        json.dumps(safe, indent=2, ensure_ascii=False),
        mimetype="application/json",
        headers={"Content-Disposition": f"attachment; filename={run_id}.json"},
    )


@app.post("/api/reset")
def reset_data():
    payload = _json_body()
    if payload.get("confirmation") != "RESET":
        raise ValueError('Type "RESET" to confirm deletion of local test history.')
    storage.reset_runs()
    return jsonify({"ok": True})


def open_browser() -> None:
    webbrowser.open(f"http://{HOST}:{PORT}")


if __name__ == "__main__":
    print("=" * 68)
    print(f"TubeBrain {__version__}")
    print(f"Local address: http://{HOST}:{PORT}")
    print("The API key is held in memory only and is lost when the app closes.")
    print("Press Ctrl+C to stop TubeBrain.")
    print("=" * 68)
    if os.environ.get("TUBEBRAIN_NO_BROWSER") != "1":
        threading.Timer(1.1, open_browser).start()
    serve(app, host=HOST, port=PORT, threads=8)
