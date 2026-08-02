"""EEL2 operational relational-state implementation for TubeBrain.

This module implements the operational equations used by the standalone model
comparison application. EEL2 measures changes in software-operation channels. It
is not an answer-quality score, physical energy measurement, or consciousness
claim.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from statistics import median
from typing import Any, Iterable

ALPHA = 1.05
BETA = 0.97
GAMMA = 0.00311
MAD_NORMALIZATION = 1.4826
EPSILON = 1e-15


@dataclass(slots=True)
class EEL2Config:
    warmup_intervals: int = 3
    stable_threshold: float = 0.35
    reorganizing_threshold: float = 1.0


def _finite_number(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return float(value) if isinstance(value, bool) else None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _median_absolute_deviation(values: list[float]) -> float:
    if not values:
        return 0.0
    center = median(values)
    return float(median([abs(value - center) for value in values]))


def _rms(values: list[float]) -> float:
    if not values:
        return 0.0
    return math.sqrt(sum(value * value for value in values) / len(values))


def _choose_scale(
    baseline_values: list[float],
    available_values: list[float],
) -> tuple[float, str]:
    baseline = [value for value in baseline_values if math.isfinite(value)]
    available = [value for value in available_values if math.isfinite(value)]

    if baseline:
        baseline_mad = MAD_NORMALIZATION * _median_absolute_deviation(baseline)
        if baseline_mad > EPSILON:
            return baseline_mad, "1.4826_x_baseline_rate_mad"
        baseline_median_abs = float(median([abs(value) for value in baseline]))
        if baseline_median_abs > EPSILON:
            return baseline_median_abs, "baseline_median_absolute_rate"

    if available:
        available_mad = MAD_NORMALIZATION * _median_absolute_deviation(available)
        if available_mad > EPSILON:
            return available_mad, "1.4826_x_available_rate_mad"
        available_median_abs = float(median([abs(value) for value in available]))
        if available_median_abs > EPSILON:
            return available_median_abs, "available_median_absolute_rate"
        available_rms = _rms(available)
        if available_rms > EPSILON:
            return available_rms, "available_rate_rms"

    return 1.0, "unit_fallback_constant_channel"


def _signed_power(value: float, exponent: float) -> float:
    if value == 0:
        return 0.0
    return math.copysign(abs(value) ** exponent, value)


def _branch(source: float, target: float) -> str:
    return ("+" if source > 0 else "-") + ("+" if target > 0 else "-")


def _movement_band(distance: float | None, config: EEL2Config) -> str:
    if distance is None:
        return "UNAVAILABLE"
    if distance < config.stable_threshold:
        return "STABLE"
    if distance < config.reorganizing_threshold:
        return "MOVING"
    return "REORGANIZING"


def _trend(distances: list[float]) -> str:
    if len(distances) < 3:
        return "INSUFFICIENT_HISTORY"
    recent = distances[-3:]
    bands = []
    for value in recent:
        if value < 0.35:
            bands.append("STABLE")
        elif value < 1.0:
            bands.append("MOVING")
        else:
            bands.append("REORGANIZING")
    if len(set(bands)) == 1:
        return f"{bands[0]}_TREND"
    return "MIXED_MOVEMENT"


def build_observed_vector(
    *,
    current: dict[str, Any],
    totals: dict[str, Any],
) -> dict[str, float | None]:
    """Build the measured Q vector for one completed API operation."""
    input_chars = int(current.get("input_chars") or 0)
    output_chars = int(current.get("output_chars") or 0)
    latency = _finite_number(current.get("latency_seconds"))
    total_tokens = int(current.get("total_tokens") or 0)
    prompt_tokens = int(current.get("prompt_tokens") or 0)
    completion_tokens = int(current.get("completion_tokens") or 0)
    max_tokens = max(int(current.get("max_tokens") or 1), 1)
    throughput = (total_tokens / latency) if latency and latency > 0 else None
    completion_throughput = (completion_tokens / latency) if latency and latency > 0 else None
    output_cap_fraction = completion_tokens / max_tokens
    prompt_fraction = prompt_tokens / max(total_tokens, 1)
    output_input_ratio = (output_chars / max(input_chars, 1)) if input_chars >= 0 else None

    return {
        "total_turns": _finite_number(totals.get("turns")),
        "total_prompt_tokens": _finite_number(totals.get("prompt_tokens")),
        "total_completion_tokens": _finite_number(totals.get("completion_tokens")),
        "total_tokens": _finite_number(totals.get("total_tokens")),
        "total_api_seconds": _finite_number(totals.get("api_seconds")),
        "total_known_cost_usd": _finite_number(totals.get("known_cost_usd")),
        "total_input_chars": _finite_number(totals.get("input_chars")),
        "total_output_chars": _finite_number(totals.get("output_chars")),
        "total_successes": _finite_number(totals.get("successes")),
        "total_errors": _finite_number(totals.get("errors")),
        "total_truncations": _finite_number(totals.get("truncations")),
        "total_completed_outputs": _finite_number(totals.get("completed_outputs")),
        "latest_prompt_tokens": _finite_number(current.get("prompt_tokens")),
        "latest_completion_tokens": _finite_number(current.get("completion_tokens")),
        "latest_total_tokens": _finite_number(current.get("total_tokens")),
        "latest_latency_seconds": latency,
        "latest_cost_usd": _finite_number(current.get("cost_usd")),
        "latest_input_chars": _finite_number(input_chars),
        "latest_output_chars": _finite_number(output_chars),
        "latest_success_flag": 1.0 if current.get("success") else 0.0,
        "latest_truncated_flag": 1.0 if current.get("truncated") else 0.0,
        "latest_task_complete_flag": 1.0 if current.get("task_output_complete") else 0.0,
        "latest_tokens_per_second": throughput,
        "latest_completion_tokens_per_second": completion_throughput,
        "latest_output_token_cap_fraction": output_cap_fraction,
        "latest_prompt_token_fraction": prompt_fraction,
        "latest_output_input_char_ratio": output_input_ratio,
    }


def compute_rate(
    previous_q: dict[str, Any],
    current_q: dict[str, Any],
    delta_t: float,
) -> dict[str, float | None]:
    if not math.isfinite(delta_t) or delta_t <= 0:
        return {name: None for name in current_q}
    rates: dict[str, float | None] = {}
    for name in sorted(set(previous_q) | set(current_q)):
        previous = _finite_number(previous_q.get(name))
        current = _finite_number(current_q.get(name))
        rates[name] = None if previous is None or current is None else (current - previous) / delta_t
    return rates


def freeze_scales(
    rate_history: Iterable[dict[str, Any]],
    warmup_intervals: int = 3,
) -> tuple[dict[str, float], dict[str, str]]:
    vectors = list(rate_history)
    baseline_vectors = vectors[: max(1, warmup_intervals)]
    baseline_by_channel: dict[str, list[float]] = {}
    available_by_channel: dict[str, list[float]] = {}

    for rate_vector in baseline_vectors:
        for name, raw_value in rate_vector.items():
            value = _finite_number(raw_value)
            if value is not None:
                baseline_by_channel.setdefault(name, []).append(value)

    for rate_vector in vectors:
        for name, raw_value in rate_vector.items():
            value = _finite_number(raw_value)
            if value is not None:
                available_by_channel.setdefault(name, []).append(value)

    scales: dict[str, float] = {}
    sources: dict[str, str] = {}
    for name in sorted(set(baseline_by_channel) | set(available_by_channel)):
        scale, source = _choose_scale(
            baseline_by_channel.get(name, []),
            available_by_channel.get(name, []),
        )
        scales[name] = scale
        sources[name] = source
    return scales, sources


def compute_relational_state(
    *,
    current_q: dict[str, Any],
    previous_q: dict[str, Any],
    rates: dict[str, Any],
    scales: dict[str, Any],
    previous_h: dict[str, Any] | None,
    config: EEL2Config,
    previous_distances: list[float],
) -> dict[str, Any]:
    rho: dict[str, float | None] = {}
    relative_change: dict[str, float | None] = {}

    channel_names = sorted(set(current_q) | set(previous_q) | set(rates) | set(scales))
    for name in channel_names:
        rate = _finite_number(rates.get(name))
        scale = _finite_number(scales.get(name))
        rho[name] = None if rate is None or scale is None or scale <= 0 else rate / scale

        current = _finite_number(current_q.get(name))
        previous = _finite_number(previous_q.get(name))
        if current is None or previous is None:
            relative_change[name] = None
        else:
            denominator = max(abs(current), abs(previous), 1.0)
            relative_change[name] = (current - previous) / denominator

    valid_p = {name: value for name, value in relative_change.items() if value is not None}
    total_p = sum(valid_p.values())
    surrounding: dict[str, float | None] = {
        name: (total_p - valid_p[name]) if name in valid_p else None for name in channel_names
    }

    forward: dict[str, dict[str, Any]] = {}
    for name in channel_names:
        value = rho.get(name)
        p_field = surrounding.get(name)
        if value is None or p_field is None:
            forward[name] = {
                "rho": value,
                "relative_change": relative_change.get(name),
                "surrounding_field": p_field,
                "e_dyn_signed": None,
                "log_e_dyn_magnitude": None,
                "status": "unavailable",
            }
            continue
        exponent = max(-700.0, min(700.0, BETA * p_field))
        e_value = GAMMA * _signed_power(value, ALPHA) * math.exp(exponent)
        if value == 0:
            log_magnitude = None
            status = "zero_nondimensional_rate"
        else:
            log_magnitude = math.log(GAMMA) + ALPHA * math.log(abs(value)) + BETA * p_field
            status = "valid"
        forward[name] = {
            "rho": value,
            "relative_change": relative_change.get(name),
            "surrounding_field": p_field,
            "e_dyn_signed": e_value,
            "log_e_dyn_magnitude": log_magnitude,
            "status": status,
        }

    nonzero = {
        name: value for name, value in rho.items()
        if value is not None and abs(value) > EPSILON
    }
    inverse: dict[str, dict[str, Any]] = {}
    branch_counts = {"++": 0, "+-": 0, "-+": 0, "--": 0}
    for source_name, source_value in nonzero.items():
        for target_name, target_value in nonzero.items():
            if source_name == target_name:
                continue
            key = f"{source_name}->{target_name}"
            h_value = (
                math.log(abs(target_value) / GAMMA)
                - ALPHA * math.log(abs(source_value))
            ) / BETA
            branch = _branch(source_value, target_value)
            branch_counts[branch] += 1
            inverse[key] = {
                "source": source_name,
                "target": target_name,
                "h": h_value,
                "branch": branch,
            }

    relation_count = len(inverse)
    expected_relation_count = len(nonzero) * max(len(nonzero) - 1, 0)
    branch_fractions = {
        branch: (count / relation_count if relation_count else 0.0)
        for branch, count in branch_counts.items()
    }
    same_direction_fraction = branch_fractions["++"] + branch_fractions["--"]
    entropy = 0.0
    if relation_count:
        for fraction in branch_fractions.values():
            if fraction > 0:
                entropy -= fraction * math.log(fraction)
        entropy /= math.log(4.0)
    sign_branch_consistency = 1.0 - entropy if relation_count else None

    distance: float | None = None
    common_relation_count = 0
    if previous_h:
        common = sorted(set(previous_h) & set(inverse))
        values: list[float] = []
        for key in common:
            previous_entry = previous_h.get(key)
            previous_value = previous_entry.get("h") if isinstance(previous_entry, dict) else previous_entry
            previous_number = _finite_number(previous_value)
            current_number = _finite_number(inverse[key]["h"])
            if previous_number is not None and current_number is not None:
                values.append((current_number - previous_number) ** 2)
        common_relation_count = len(values)
        if values:
            distance = math.sqrt(sum(values) / len(values))

    all_distances = previous_distances + ([distance] if distance is not None else [])
    movement = _movement_band(distance, config)
    status = "RELATIONAL_STATE"
    if movement == "REORGANIZING":
        status = "RELATIONAL_FIELD_REORGANIZATION"
    elif not inverse:
        status = "FORWARD_ONLY_LIVE_STATE"
    elif distance is None:
        status = "RELATIONAL_STATE_NO_COMPARABLE_PREDECESSOR"

    sorted_channels = sorted(
        (
            {
                "channel": name,
                "rho": entry["rho"],
                "relative_change": entry["relative_change"],
                "surrounding_field": entry["surrounding_field"],
                "e_dyn_signed": entry["e_dyn_signed"],
                "status": entry["status"],
            }
            for name, entry in forward.items()
            if entry["rho"] is not None
        ),
        key=lambda item: abs(item["rho"] or 0.0),
        reverse=True,
    )

    return {
        "schema": "tubebrain.eel2.operational.v1",
        "parameters": {"alpha": ALPHA, "beta": BETA, "gamma": GAMMA},
        "status": status,
        "movement_band": movement,
        "short_window_trend": _trend(all_distances),
        "field_distance": distance,
        "common_relation_count": common_relation_count,
        "nonzero_rho_count": len(nonzero),
        "relation_count": relation_count,
        "expected_relation_count": expected_relation_count,
        "relation_count_valid": relation_count == expected_relation_count,
        "branch_counts": branch_counts,
        "branch_fractions": branch_fractions,
        "same_direction_fraction": same_direction_fraction,
        "branch_entropy": entropy if relation_count else None,
        "sign_branch_consistency": sign_branch_consistency,
        "rates": rates,
        "rho": rho,
        "relative_change": relative_change,
        "surrounding_field": surrounding,
        "forward_field": forward,
        "inverse_field": inverse,
        "top_channels": sorted_channels[:12],
    }
