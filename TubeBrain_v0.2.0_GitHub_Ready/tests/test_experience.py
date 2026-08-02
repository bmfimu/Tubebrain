from tubebrain.experience import build_operational_experience


def base_metrics(**overrides):
    metrics = {
        "prompt_tokens": 1000,
        "completion_tokens": 500,
        "total_tokens": 1500,
        "latency_seconds": 12.0,
        "cost_usd": 0.002,
        "finish_reason": "stop",
        "task_output_complete": True,
        "max_tokens": 2500,
        "user_rating": None,
    }
    metrics.update(overrides)
    return metrics


def base_eel2(**overrides):
    eel2 = {
        "scales_ready": True,
        "warmup_progress": "3/3",
        "movement_band": "STABLE",
        "short_window_trend": "STABLE_TREND",
        "field_distance": 0.1,
        "rho": {
            "latest_prompt_tokens": 0.4,
            "latest_completion_tokens": 0.5,
            "latest_total_tokens": 0.45,
            "latest_latency_seconds": 0.2,
        },
    }
    eel2.update(overrides)
    return eel2


def dimension(experience, key):
    return next(item for item in experience["dimensions"] if item["key"] == key)


def test_interpretation_uses_no_provider_calls_and_requires_rating_for_fit():
    experience = build_operational_experience(metrics=base_metrics(), eel2=base_eel2())
    assert experience["provider_calls_used"] == 0
    assert experience["method"] == "deterministic_local_interpretation"
    assert dimension(experience, "project_fit")["state"] == "NEEDS_HUMAN_RATING"


def test_high_rated_stable_complete_run_is_well_matched():
    experience = build_operational_experience(
        metrics=base_metrics(user_rating=5),
        eel2=base_eel2(),
    )
    assert experience["label"] == "WELL_MATCHED_SETTLED"
    assert dimension(experience, "project_fit")["state"] == "PROMISING"


def test_truncated_reorganizing_run_is_strained_and_incomplete():
    experience = build_operational_experience(
        metrics=base_metrics(
            completion_tokens=2500,
            finish_reason="length",
            task_output_complete=False,
        ),
        eel2=base_eel2(movement_band="REORGANIZING", field_distance=2.4),
    )
    assert experience["label"] == "STRAINED_REORGANIZATION"
    assert dimension(experience, "completion_integrity")["state"] == "INCOMPLETE_TRUNCATED"
    assert dimension(experience, "adaptation")["state"] == "UNSTABLE_OUTPUT_STRAIN"


def test_caveat_does_not_claim_biological_feeling():
    experience = build_operational_experience(metrics=base_metrics(), eel2=base_eel2())
    caveat = experience["caveat"].lower()
    assert "not evidence of biological feeling" in caveat
    assert "consciousness" in caveat
