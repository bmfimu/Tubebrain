import json
from pathlib import Path
import sqlite3

from tubebrain.storage import Storage


def sample_record():
    return {
        "parent_run_id": None,
        "created_at_utc": "2026-01-01T00:00:00+00:00",
        "project_name": "Test",
        "project_type": "research",
        "brain_profile_id": None,
        "brain_name": "Research Brain",
        "brain_notes": "Research profile",
        "requested_model": "provider/model",
        "actual_model": "provider/model",
        "system_prompt": "system",
        "user_prompt": "question",
        "response_text": "answer",
        "finish_reason": "stop",
        "api_success": 1,
        "task_output_complete": 1,
        "prompt_tokens": 10,
        "completion_tokens": 5,
        "total_tokens": 15,
        "latency_seconds": 1.5,
        "cost_usd": 0.001,
        "cost_source": "provider_reported",
        "input_chars": 8,
        "output_chars": 6,
        "temperature": 0.3,
        "max_tokens": 100,
        "response_id": "response-1",
        "user_rating": None,
        "user_notes": "",
        "t_axis_seconds": 1.5,
        "q_json": json.dumps({"x": 1.0}),
        "rate_json": json.dumps({"x": None}),
        "eel2_json": json.dumps({"status": "WAITING_FOR_SECOND_SAMPLE"}),
        "experience_json": json.dumps({"label": "BASELINE_LEARNING", "dimensions": []}),
    }


def test_storage_round_trip(tmp_path: Path):
    storage = Storage(tmp_path / "test.db")
    run_id = storage.insert_run(sample_record())
    run = storage.get_run(run_id)
    assert run is not None
    assert run["actual_model"] == "provider/model"
    assert run["brain_name"] == "Research Brain"
    assert run["experience"]["label"] == "BASELINE_LEARNING"
    assert run["q"]["x"] == 1.0
    assert storage.totals()["total_tokens"] == 15
    assert storage.totals()["completed_outputs"] == 1


def test_brain_profiles_never_contain_api_key(tmp_path: Path):
    storage = Storage(tmp_path / "test.db")
    brain = storage.save_brain_profile(
        {
            "brain_name": "Student Brain",
            "provider": "openrouter",
            "model_id": "provider/model",
            "purpose": "Tutoring",
            "system_prompt": "Explain step by step.",
            "temperature": 0.2,
            "max_tokens": 2000,
            "api_key": "must-not-be-stored",
        }
    )
    assert brain["brain_name"] == "Student Brain"
    serialized = json.dumps(storage.list_brain_profiles())
    assert "must-not-be-stored" not in serialized
    assert "api_key" not in serialized


def test_rating_updates_experience_and_comparison(tmp_path: Path):
    storage = Storage(tmp_path / "test.db")
    run_id = storage.insert_run(sample_record())
    experience = {
        "label": "WELL_MATCHED_SETTLED",
        "headline": "Settled fit",
        "dimensions": [{"key": "project_fit", "state": "PROMISING"}],
    }
    assert storage.update_rating(run_id, 5, "Strong", experience)
    run = storage.get_run(run_id)
    assert run["experience"]["label"] == "WELL_MATCHED_SETTLED"
    comparison = storage.comparison()
    assert comparison[0]["avg_user_rating"] == 5.0
    assert comparison[0]["dominant_project_fit"] == "PROMISING"


def test_v1_database_migrates_without_losing_runs(tmp_path: Path):
    path = tmp_path / "legacy.db"
    connection = sqlite3.connect(path)
    connection.executescript(
        """
        CREATE TABLE app_settings (key TEXT PRIMARY KEY, value_json TEXT NOT NULL, updated_at_utc TEXT NOT NULL);
        CREATE TABLE runs (
          run_id TEXT PRIMARY KEY, parent_run_id TEXT, created_at_utc TEXT NOT NULL,
          project_name TEXT NOT NULL, project_type TEXT NOT NULL,
          requested_model TEXT NOT NULL, actual_model TEXT NOT NULL,
          system_prompt TEXT NOT NULL, user_prompt TEXT NOT NULL, response_text TEXT NOT NULL,
          finish_reason TEXT, api_success INTEGER NOT NULL, task_output_complete INTEGER NOT NULL,
          prompt_tokens INTEGER NOT NULL, completion_tokens INTEGER NOT NULL, total_tokens INTEGER NOT NULL,
          latency_seconds REAL NOT NULL, cost_usd REAL, cost_source TEXT NOT NULL,
          input_chars INTEGER NOT NULL, output_chars INTEGER NOT NULL, temperature REAL NOT NULL,
          max_tokens INTEGER NOT NULL, response_id TEXT, user_rating INTEGER,
          user_notes TEXT NOT NULL DEFAULT '', t_axis_seconds REAL NOT NULL,
          q_json TEXT NOT NULL, rate_json TEXT NOT NULL, eel2_json TEXT NOT NULL
        );
        """
    )
    record = sample_record()
    legacy_fields = [
        "run_id", "parent_run_id", "created_at_utc", "project_name", "project_type",
        "requested_model", "actual_model", "system_prompt", "user_prompt", "response_text",
        "finish_reason", "api_success", "task_output_complete", "prompt_tokens",
        "completion_tokens", "total_tokens", "latency_seconds", "cost_usd", "cost_source",
        "input_chars", "output_chars", "temperature", "max_tokens", "response_id",
        "user_rating", "user_notes", "t_axis_seconds", "q_json", "rate_json", "eel2_json",
    ]
    values = {field: record.get(field) for field in legacy_fields}
    values["run_id"] = "legacy-run"
    connection.execute(
        f"INSERT INTO runs ({','.join(legacy_fields)}) VALUES ({','.join(':'+f for f in legacy_fields)})",
        values,
    )
    connection.commit()
    connection.close()

    storage = Storage(path)
    migrated = storage.get_run("legacy-run")
    assert migrated is not None
    assert migrated["brain_name"] == "Unnamed brain"
    assert migrated["experience"] == {}


def test_reset_removes_history_but_preserves_brain_profiles(tmp_path: Path):
    storage = Storage(tmp_path / "test.db")
    storage.insert_run(sample_record())
    brain = storage.save_brain_profile({"brain_name": "Keep", "model_id": "provider/model"})
    storage.set_setting("eel2_scales", {"x": 1.0})
    storage.reset_runs()
    assert storage.totals()["turns"] == 0
    assert storage.get_setting("eel2_scales", None) is None
    assert storage.get_brain_profile(brain["brain_profile_id"]) is not None
