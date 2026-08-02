"""SQLite persistence for local TubeBrain brain profiles, runs, and EEL2 state."""

from __future__ import annotations

import csv
from collections import Counter
from datetime import datetime, timezone
import io
import json
from pathlib import Path
import sqlite3
from typing import Any
import uuid


SCHEMA_VERSION = 2


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Storage:
    def __init__(self, database_path: Path):
        self.database_path = database_path
        self.database_path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    def connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.database_path, timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA journal_mode = WAL")
        return connection

    @staticmethod
    def _columns(connection: sqlite3.Connection, table: str) -> set[str]:
        return {str(row["name"]) for row in connection.execute(f"PRAGMA table_info({table})").fetchall()}

    def initialize(self) -> None:
        with self.connect() as connection:
            connection.executescript(
                """
                CREATE TABLE IF NOT EXISTS app_settings (
                    key TEXT PRIMARY KEY,
                    value_json TEXT NOT NULL,
                    updated_at_utc TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS brain_profiles (
                    brain_profile_id TEXT PRIMARY KEY,
                    brain_name TEXT NOT NULL,
                    provider TEXT NOT NULL DEFAULT 'openrouter',
                    model_id TEXT NOT NULL,
                    purpose TEXT NOT NULL DEFAULT '',
                    system_prompt TEXT NOT NULL DEFAULT '',
                    temperature REAL NOT NULL DEFAULT 0.3,
                    max_tokens INTEGER NOT NULL DEFAULT 2500,
                    created_at_utc TEXT NOT NULL,
                    updated_at_utc TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS runs (
                    run_id TEXT PRIMARY KEY,
                    parent_run_id TEXT,
                    created_at_utc TEXT NOT NULL,
                    project_name TEXT NOT NULL,
                    project_type TEXT NOT NULL,
                    requested_model TEXT NOT NULL,
                    actual_model TEXT NOT NULL,
                    system_prompt TEXT NOT NULL,
                    user_prompt TEXT NOT NULL,
                    response_text TEXT NOT NULL,
                    finish_reason TEXT,
                    api_success INTEGER NOT NULL,
                    task_output_complete INTEGER NOT NULL,
                    prompt_tokens INTEGER NOT NULL,
                    completion_tokens INTEGER NOT NULL,
                    total_tokens INTEGER NOT NULL,
                    latency_seconds REAL NOT NULL,
                    cost_usd REAL,
                    cost_source TEXT NOT NULL,
                    input_chars INTEGER NOT NULL,
                    output_chars INTEGER NOT NULL,
                    temperature REAL NOT NULL,
                    max_tokens INTEGER NOT NULL,
                    response_id TEXT,
                    user_rating INTEGER,
                    user_notes TEXT NOT NULL DEFAULT '',
                    t_axis_seconds REAL NOT NULL,
                    q_json TEXT NOT NULL,
                    rate_json TEXT NOT NULL,
                    eel2_json TEXT NOT NULL,
                    brain_profile_id TEXT,
                    brain_name TEXT NOT NULL DEFAULT 'Unnamed brain',
                    brain_notes TEXT NOT NULL DEFAULT '',
                    experience_json TEXT NOT NULL DEFAULT '{}',
                    FOREIGN KEY(parent_run_id) REFERENCES runs(run_id),
                    FOREIGN KEY(brain_profile_id) REFERENCES brain_profiles(brain_profile_id)
                );

                CREATE INDEX IF NOT EXISTS idx_runs_created ON runs(created_at_utc);
                CREATE INDEX IF NOT EXISTS idx_runs_model ON runs(actual_model);
                CREATE INDEX IF NOT EXISTS idx_runs_project_type ON runs(project_type);
                CREATE INDEX IF NOT EXISTS idx_brain_profiles_model ON brain_profiles(model_id);
                """
            )

            # Safe v1 -> v2 migration for existing local databases.
            columns = self._columns(connection, "runs")
            additions = {
                "brain_profile_id": "TEXT",
                "brain_name": "TEXT NOT NULL DEFAULT 'Unnamed brain'",
                "brain_notes": "TEXT NOT NULL DEFAULT ''",
                "experience_json": "TEXT NOT NULL DEFAULT '{}'",
            }
            for column, declaration in additions.items():
                if column not in columns:
                    connection.execute(f"ALTER TABLE runs ADD COLUMN {column} {declaration}")

            connection.execute("CREATE INDEX IF NOT EXISTS idx_runs_brain_name ON runs(brain_name)")
            self.set_setting("schema_version", SCHEMA_VERSION, connection=connection)

    def set_setting(self, key: str, value: Any, *, connection: sqlite3.Connection | None = None) -> None:
        owns = connection is None
        conn = connection or self.connect()
        try:
            conn.execute(
                """
                INSERT INTO app_settings(key, value_json, updated_at_utc)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET
                    value_json = excluded.value_json,
                    updated_at_utc = excluded.updated_at_utc
                """,
                (key, json.dumps(value, separators=(",", ":")), utc_now()),
            )
            if owns:
                conn.commit()
        finally:
            if owns:
                conn.close()

    def get_setting(self, key: str, default: Any = None) -> Any:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT value_json FROM app_settings WHERE key = ?", (key,)
            ).fetchone()
        return default if row is None else json.loads(row["value_json"])

    # ------------------------------------------------------------------
    # Manual brain profiles. API keys are deliberately never stored here.
    # ------------------------------------------------------------------
    def save_brain_profile(self, profile: dict[str, Any]) -> dict[str, Any]:
        profile_id = str(profile.get("brain_profile_id") or f"brain-{uuid.uuid4().hex}")
        now = utc_now()
        values = {
            "brain_profile_id": profile_id,
            "brain_name": str(profile.get("brain_name") or "").strip()[:120],
            "provider": str(profile.get("provider") or "openrouter").strip().lower()[:40],
            "model_id": str(profile.get("model_id") or "").strip()[:300],
            "purpose": str(profile.get("purpose") or "").strip()[:4000],
            "system_prompt": str(profile.get("system_prompt") or "").strip()[:50000],
            "temperature": float(profile.get("temperature", 0.3)),
            "max_tokens": int(profile.get("max_tokens", 2500)),
            "created_at_utc": now,
            "updated_at_utc": now,
        }
        if not values["brain_name"]:
            raise ValueError("Enter a name for this connected AI brain.")
        if not values["model_id"]:
            raise ValueError("Select or enter a model ID before saving the brain profile.")
        if values["provider"] != "openrouter":
            raise ValueError("TubeBrain v0.2.0 currently supports OpenRouter brain profiles.")
        with self.connect() as connection:
            existing = connection.execute(
                "SELECT created_at_utc FROM brain_profiles WHERE brain_profile_id = ?", (profile_id,)
            ).fetchone()
            if existing:
                values["created_at_utc"] = existing["created_at_utc"]
            connection.execute(
                """
                INSERT INTO brain_profiles(
                    brain_profile_id, brain_name, provider, model_id, purpose,
                    system_prompt, temperature, max_tokens, created_at_utc, updated_at_utc
                ) VALUES (
                    :brain_profile_id, :brain_name, :provider, :model_id, :purpose,
                    :system_prompt, :temperature, :max_tokens, :created_at_utc, :updated_at_utc
                )
                ON CONFLICT(brain_profile_id) DO UPDATE SET
                    brain_name = excluded.brain_name,
                    provider = excluded.provider,
                    model_id = excluded.model_id,
                    purpose = excluded.purpose,
                    system_prompt = excluded.system_prompt,
                    temperature = excluded.temperature,
                    max_tokens = excluded.max_tokens,
                    updated_at_utc = excluded.updated_at_utc
                """,
                values,
            )
        return self.get_brain_profile(profile_id) or values

    def list_brain_profiles(self) -> list[dict[str, Any]]:
        with self.connect() as connection:
            rows = connection.execute(
                "SELECT * FROM brain_profiles ORDER BY updated_at_utc DESC, brain_name ASC"
            ).fetchall()
        return [dict(row) for row in rows]

    def get_brain_profile(self, profile_id: str) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT * FROM brain_profiles WHERE brain_profile_id = ?", (profile_id,)
            ).fetchone()
        return dict(row) if row else None

    def delete_brain_profile(self, profile_id: str) -> bool:
        with self.connect() as connection:
            connection.execute(
                "UPDATE runs SET brain_profile_id = NULL WHERE brain_profile_id = ?", (profile_id,)
            )
            cursor = connection.execute(
                "DELETE FROM brain_profiles WHERE brain_profile_id = ?", (profile_id,)
            )
        return cursor.rowcount == 1

    # ------------------------------------------------------------------
    # Runs and EEL2 history.
    # ------------------------------------------------------------------
    def totals(self) -> dict[str, Any]:
        with self.connect() as connection:
            row = connection.execute(
                """
                SELECT
                    COUNT(*) AS turns,
                    COALESCE(SUM(prompt_tokens), 0) AS prompt_tokens,
                    COALESCE(SUM(completion_tokens), 0) AS completion_tokens,
                    COALESCE(SUM(total_tokens), 0) AS total_tokens,
                    COALESCE(SUM(latency_seconds), 0.0) AS api_seconds,
                    COALESCE(SUM(cost_usd), 0.0) AS known_cost_usd,
                    COALESCE(SUM(input_chars), 0) AS input_chars,
                    COALESCE(SUM(output_chars), 0) AS output_chars,
                    COALESCE(SUM(api_success), 0) AS successes,
                    COALESCE(SUM(CASE WHEN api_success = 0 THEN 1 ELSE 0 END), 0) AS errors,
                    COALESCE(SUM(CASE WHEN finish_reason = 'length' THEN 1 ELSE 0 END), 0) AS truncations,
                    COALESCE(SUM(task_output_complete), 0) AS completed_outputs
                FROM runs
                """
            ).fetchone()
        return dict(row)

    def insert_run(self, record: dict[str, Any]) -> str:
        run_id = str(record.get("run_id") or f"run-{uuid.uuid4().hex}")
        values = {
            **record,
            "run_id": run_id,
            "created_at_utc": record.get("created_at_utc") or utc_now(),
            "brain_profile_id": record.get("brain_profile_id"),
            "brain_name": str(record.get("brain_name") or "Unnamed brain")[:120],
            "brain_notes": str(record.get("brain_notes") or "")[:4000],
            "experience_json": record.get("experience_json") or "{}",
        }
        with self.connect() as connection:
            connection.execute(
                """
                INSERT INTO runs(
                    run_id, parent_run_id, created_at_utc, project_name, project_type,
                    requested_model, actual_model, system_prompt, user_prompt,
                    response_text, finish_reason, api_success, task_output_complete,
                    prompt_tokens, completion_tokens, total_tokens, latency_seconds,
                    cost_usd, cost_source, input_chars, output_chars, temperature,
                    max_tokens, response_id, user_rating, user_notes, t_axis_seconds,
                    q_json, rate_json, eel2_json, brain_profile_id, brain_name,
                    brain_notes, experience_json
                ) VALUES (
                    :run_id, :parent_run_id, :created_at_utc, :project_name, :project_type,
                    :requested_model, :actual_model, :system_prompt, :user_prompt,
                    :response_text, :finish_reason, :api_success, :task_output_complete,
                    :prompt_tokens, :completion_tokens, :total_tokens, :latency_seconds,
                    :cost_usd, :cost_source, :input_chars, :output_chars, :temperature,
                    :max_tokens, :response_id, :user_rating, :user_notes, :t_axis_seconds,
                    :q_json, :rate_json, :eel2_json, :brain_profile_id, :brain_name,
                    :brain_notes, :experience_json
                )
                """,
                values,
            )
        return run_id

    def previous_run(self) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute(
                "SELECT * FROM runs ORDER BY created_at_utc DESC, rowid DESC LIMIT 1"
            ).fetchone()
        return self._decode_run(row) if row else None

    def rate_history(self, limit: int | None = None) -> list[dict[str, Any]]:
        sql = "SELECT rate_json FROM runs ORDER BY created_at_utc ASC, rowid ASC"
        params: tuple[Any, ...] = ()
        if limit is not None:
            sql += " LIMIT ?"
            params = (limit,)
        with self.connect() as connection:
            rows = connection.execute(sql, params).fetchall()
        history: list[dict[str, Any]] = []
        for row in rows:
            if not row["rate_json"]:
                continue
            vector = json.loads(row["rate_json"])
            if any(isinstance(value, (int, float)) and value is not None for value in vector.values()):
                history.append(vector)
        return history

    def rate_history_since(self, started_at_utc: str | None) -> list[dict[str, Any]]:
        if not started_at_utc:
            return self.rate_history()
        with self.connect() as connection:
            rows = connection.execute(
                "SELECT rate_json FROM runs WHERE created_at_utc >= ? ORDER BY created_at_utc ASC, rowid ASC",
                (started_at_utc,),
            ).fetchall()
        history: list[dict[str, Any]] = []
        for row in rows:
            vector = json.loads(row["rate_json"] or "{}")
            if any(isinstance(value, (int, float)) and value is not None for value in vector.values()):
                history.append(vector)
        return history

    def field_distances(self, limit: int = 10) -> list[float]:
        with self.connect() as connection:
            rows = connection.execute(
                "SELECT eel2_json FROM runs ORDER BY created_at_utc DESC, rowid DESC LIMIT ?",
                (limit,),
            ).fetchall()
        values: list[float] = []
        for row in reversed(rows):
            eel2 = json.loads(row["eel2_json"])
            distance = eel2.get("field_distance")
            if isinstance(distance, (int, float)):
                values.append(float(distance))
        return values

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        with self.connect() as connection:
            row = connection.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
        return self._decode_run(row) if row else None

    def update_rating(self, run_id: str, rating: int | None, notes: str, experience: dict[str, Any]) -> bool:
        with self.connect() as connection:
            cursor = connection.execute(
                "UPDATE runs SET user_rating = ?, user_notes = ?, experience_json = ? WHERE run_id = ?",
                (rating, notes, json.dumps(experience, separators=(",", ":"), allow_nan=False), run_id),
            )
            return cursor.rowcount == 1

    def list_runs(self, limit: int = 100) -> list[dict[str, Any]]:
        with self.connect() as connection:
            rows = connection.execute(
                "SELECT * FROM runs ORDER BY created_at_utc DESC, rowid DESC LIMIT ?",
                (max(1, min(limit, 1000)),),
            ).fetchall()
        return [self._decode_run(row) for row in rows]

    def comparison(self) -> list[dict[str, Any]]:
        with self.connect() as connection:
            rows = connection.execute(
                """
                SELECT
                    brain_name,
                    actual_model,
                    project_type,
                    COUNT(*) AS runs,
                    AVG(prompt_tokens) AS avg_prompt_tokens,
                    AVG(completion_tokens) AS avg_completion_tokens,
                    AVG(total_tokens) AS avg_total_tokens,
                    AVG(latency_seconds) AS avg_latency_seconds,
                    SUM(COALESCE(cost_usd, 0.0)) AS total_known_cost_usd,
                    SUM(CASE WHEN cost_usd IS NULL THEN 1 ELSE 0 END) AS unknown_cost_runs,
                    AVG(CASE WHEN finish_reason = 'length' THEN 1.0 ELSE 0.0 END) AS truncation_rate,
                    AVG(CASE WHEN api_success = 1 THEN 1.0 ELSE 0.0 END) AS api_success_rate,
                    AVG(CASE WHEN task_output_complete = 1 THEN 1.0 ELSE 0.0 END) AS output_completion_rate,
                    AVG(user_rating) AS avg_user_rating
                FROM runs
                GROUP BY brain_name, actual_model, project_type
                ORDER BY avg_user_rating DESC, output_completion_rate DESC, avg_latency_seconds ASC
                """
            ).fetchall()

            all_runs = connection.execute(
                "SELECT brain_name, actual_model, project_type, eel2_json, experience_json FROM runs"
            ).fetchall()

        grouped: dict[tuple[str, str, str], list[sqlite3.Row]] = {}
        for row in all_runs:
            grouped.setdefault((row["brain_name"], row["actual_model"], row["project_type"]), []).append(row)

        result: list[dict[str, Any]] = []
        for row in rows:
            item = dict(row)
            group_rows = grouped.get((row["brain_name"], row["actual_model"], row["project_type"]), [])
            distances: list[float] = []
            labels: list[str] = []
            fits: list[str] = []
            for group_row in group_rows:
                eel2 = json.loads(group_row["eel2_json"] or "{}")
                distance = eel2.get("field_distance")
                if isinstance(distance, (int, float)):
                    distances.append(float(distance))
                experience = json.loads(group_row["experience_json"] or "{}")
                if experience.get("label"):
                    labels.append(str(experience["label"]))
                for dimension in experience.get("dimensions", []):
                    if dimension.get("key") == "project_fit" and dimension.get("state"):
                        fits.append(str(dimension["state"]))
            item["avg_field_distance"] = sum(distances) / len(distances) if distances else None
            item["dominant_experience"] = Counter(labels).most_common(1)[0][0] if labels else None
            item["dominant_project_fit"] = Counter(fits).most_common(1)[0][0] if fits else None
            result.append(item)
        return result

    def export_csv(self) -> str:
        runs = self.list_runs(limit=100000)
        output = io.StringIO()
        fields = [
            "run_id", "created_at_utc", "brain_name", "project_name", "project_type",
            "requested_model", "actual_model", "finish_reason", "api_success",
            "task_output_complete", "prompt_tokens", "completion_tokens", "total_tokens",
            "latency_seconds", "cost_usd", "cost_source", "user_rating", "user_notes",
            "experience_label", "experience_headline", "project_fit", "eel2_status",
            "movement_band", "field_distance", "sign_branch_consistency",
            "same_direction_fraction", "relation_count",
        ]
        writer = csv.DictWriter(output, fieldnames=fields)
        writer.writeheader()
        for run in runs:
            eel2 = run["eel2"]
            experience = run["experience"]
            project_fit = None
            for dimension in experience.get("dimensions", []):
                if dimension.get("key") == "project_fit":
                    project_fit = dimension.get("state")
                    break
            writer.writerow(
                {
                    **{field: run.get(field) for field in fields},
                    "experience_label": experience.get("label"),
                    "experience_headline": experience.get("headline"),
                    "project_fit": project_fit,
                    "eel2_status": eel2.get("status"),
                    "movement_band": eel2.get("movement_band"),
                    "field_distance": eel2.get("field_distance"),
                    "sign_branch_consistency": eel2.get("sign_branch_consistency"),
                    "same_direction_fraction": eel2.get("same_direction_fraction"),
                    "relation_count": eel2.get("relation_count"),
                }
            )
        return output.getvalue()

    def reset_runs(self) -> None:
        with self.connect() as connection:
            connection.execute("DELETE FROM runs")
            connection.execute("DELETE FROM app_settings WHERE key IN ('eel2_scales', 'eel2_scale_sources')")

    @staticmethod
    def _decode_run(row: sqlite3.Row) -> dict[str, Any]:
        item = dict(row)
        item["api_success"] = bool(item["api_success"])
        item["task_output_complete"] = bool(item["task_output_complete"])
        item["q"] = json.loads(item.pop("q_json"))
        item["rate"] = json.loads(item.pop("rate_json"))
        item["eel2"] = json.loads(item.pop("eel2_json"))
        item["experience"] = json.loads(item.pop("experience_json") or "{}")
        return item
