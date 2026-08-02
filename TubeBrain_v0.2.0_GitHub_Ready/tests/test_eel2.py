import math

from tubebrain.eel2 import (
    EEL2Config,
    compute_rate,
    compute_relational_state,
    freeze_scales,
)


def test_rate_preserves_null_and_sign():
    previous = {"a": 1.0, "b": 5.0, "c": None}
    current = {"a": 3.0, "b": 1.0, "c": 4.0}
    rate = compute_rate(previous, current, 2.0)
    assert rate["a"] == 1.0
    assert rate["b"] == -2.0
    assert rate["c"] is None


def test_scales_are_positive_and_constant_channel_uses_unit_fallback():
    scales, sources = freeze_scales([
        {"moving": 1.0, "constant": 0.0},
        {"moving": 2.0, "constant": 0.0},
        {"moving": 4.0, "constant": 0.0},
    ])
    assert scales["moving"] > 0
    assert scales["constant"] == 1.0
    assert sources["constant"] == "unit_fallback_constant_channel"




def test_scale_hierarchy_can_fall_back_from_baseline_to_available_history():
    scales, sources = freeze_scales([
        {"x": 0.0},
        {"x": 0.0},
        {"x": 0.0},
        {"x": 2.0},
        {"x": 4.0},
    ], warmup_intervals=3)
    assert scales["x"] > 0
    assert sources["x"].startswith("1.4826_x_available") or sources["x"].startswith("available_")


def test_relational_state_has_complete_directed_relation_count():
    state = compute_relational_state(
        current_q={"a": 3.0, "b": 4.0, "c": 5.0},
        previous_q={"a": 2.0, "b": 6.0, "c": 4.0},
        rates={"a": 1.0, "b": -2.0, "c": 1.0},
        scales={"a": 1.0, "b": 1.0, "c": 1.0},
        previous_h=None,
        config=EEL2Config(),
        previous_distances=[],
    )
    assert state["nonzero_rho_count"] == 3
    assert state["relation_count"] == 6
    assert state["expected_relation_count"] == 6
    assert state["relation_count_valid"] is True
    assert math.isclose(sum(state["branch_fractions"].values()), 1.0)


def test_zero_rho_has_zero_forward_and_null_log():
    state = compute_relational_state(
        current_q={"a": 1.0, "b": 2.0},
        previous_q={"a": 1.0, "b": 1.0},
        rates={"a": 0.0, "b": 1.0},
        scales={"a": 1.0, "b": 1.0},
        previous_h=None,
        config=EEL2Config(),
        previous_distances=[],
    )
    assert state["forward_field"]["a"]["e_dyn_signed"] == 0.0
    assert state["forward_field"]["a"]["log_e_dyn_magnitude"] is None
    assert state["relation_count"] == 0


def test_field_distance_is_zero_for_identical_relational_field():
    first = compute_relational_state(
        current_q={"a": 2.0, "b": 3.0},
        previous_q={"a": 1.0, "b": 1.0},
        rates={"a": 1.0, "b": 2.0},
        scales={"a": 1.0, "b": 1.0},
        previous_h=None,
        config=EEL2Config(),
        previous_distances=[],
    )
    second = compute_relational_state(
        current_q={"a": 3.0, "b": 5.0},
        previous_q={"a": 2.0, "b": 3.0},
        rates={"a": 1.0, "b": 2.0},
        scales={"a": 1.0, "b": 1.0},
        previous_h=first["inverse_field"],
        config=EEL2Config(),
        previous_distances=[],
    )
    assert second["field_distance"] == 0.0
    assert second["movement_band"] == "STABLE"


def test_observed_vector_includes_nervous_system_support_channels():
    from tubebrain.eel2 import build_observed_vector

    vector = build_observed_vector(
        current={
            "prompt_tokens": 100,
            "completion_tokens": 50,
            "total_tokens": 150,
            "latency_seconds": 10.0,
            "cost_usd": 0.001,
            "input_chars": 200,
            "output_chars": 500,
            "success": True,
            "truncated": False,
            "task_output_complete": True,
            "max_tokens": 1000,
        },
        totals={
            "turns": 1,
            "prompt_tokens": 100,
            "completion_tokens": 50,
            "total_tokens": 150,
            "api_seconds": 10.0,
            "known_cost_usd": 0.001,
            "input_chars": 200,
            "output_chars": 500,
            "successes": 1,
            "errors": 0,
            "truncations": 0,
            "completed_outputs": 1,
        },
    )
    assert vector["latest_task_complete_flag"] == 1.0
    assert vector["latest_output_token_cap_fraction"] == 0.05
    assert vector["latest_prompt_token_fraction"] == 100 / 150
    assert vector["latest_completion_tokens_per_second"] == 5.0
