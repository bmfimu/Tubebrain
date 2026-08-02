"""Deterministic EEL2 operational-experience interpretation for TubeBrain.

The descriptions in this module summarize measured software behavior. They are
functional/operational descriptions, not claims of biological feeling,
consciousness, emotion, or sentience. No provider call is made to generate them.
"""

from __future__ import annotations

from collections import Counter
from statistics import median
from typing import Any, Iterable


EXPERIENCE_SCHEMA = "tubebrain.eel2.functional_experience.v1"


def _number(value: Any) -> float | None:
    try:
        if value is None or isinstance(value, bool):
            return None
        return float(value)
    except (TypeError, ValueError):
        return None


def _dimension(key: str, label: str, state: str, explanation: str, evidence: list[str]) -> dict[str, Any]:
    return {
        "key": key,
        "label": label,
        "state": state,
        "explanation": explanation,
        "evidence": evidence,
    }


def _activation(eel2: dict[str, Any]) -> dict[str, Any]:
    rho = eel2.get("rho") if isinstance(eel2.get("rho"), dict) else {}
    selected = []
    for name in (
        "latest_prompt_tokens",
        "latest_completion_tokens",
        "latest_total_tokens",
        "latest_latency_seconds",
        "latest_output_chars",
        "latest_completion_tokens_per_second",
        "latest_output_token_cap_fraction",
    ):
        value = _number(rho.get(name))
        if value is not None:
            selected.append(abs(value))
    if not selected:
        return _dimension(
            "activation",
            "Normalized activation",
            "CALIBRATING",
            "EEL2 has not frozen enough channel reference scales to characterize normalized activation yet.",
            [f"Warmup: {eel2.get('warmup_progress', 'unknown')}"]
        )
    center = median(selected)
    peak = max(selected)
    if peak >= 3.0 or center >= 2.0:
        state = "HIGH"
        explanation = "Several operational channels moved far beyond their established reference behavior."
    elif peak >= 1.5 or center >= 1.0:
        state = "ELEVATED"
        explanation = "The brain showed stronger-than-reference operational activation during this task."
    elif center >= 0.25:
        state = "MODERATE"
        explanation = "The brain operated within a moderate range relative to its recorded reference behavior."
    else:
        state = "LOW"
        explanation = "Measured channels changed only slightly relative to their recorded reference behavior."
    return _dimension(
        "activation", "Normalized activation", state, explanation,
        [f"Median |rho|: {center:.3f}", f"Peak |rho|: {peak:.3f}"]
    )


def _load(metrics: dict[str, Any]) -> dict[str, Any]:
    latency = _number(metrics.get("latency_seconds")) or 0.0
    completion = _number(metrics.get("completion_tokens")) or 0.0
    maximum = max(_number(metrics.get("max_tokens")) or 1.0, 1.0)
    cap_fraction = completion / maximum
    truncated = str(metrics.get("finish_reason") or "").lower() == "length"
    if truncated:
        state = "OVERLOADED_OUTPUT_LIMIT"
        explanation = "The requested generation reached the configured output ceiling and did not finish in one call."
    elif cap_fraction >= 0.80 or latency >= 60:
        state = "HEAVY"
        explanation = "The task placed a heavy operational demand on the connected brain."
    elif cap_fraction >= 0.40 or latency >= 25:
        state = "MODERATE"
        explanation = "The task created a moderate operational workload."
    else:
        state = "LIGHT"
        explanation = "The task was handled with a relatively light measured workload."
    return _dimension(
        "workload", "Operational workload", state, explanation,
        [f"Output-cap use: {cap_fraction:.1%}", f"End-to-end response: {latency:.2f} s"]
    )


def _responsiveness(metrics: dict[str, Any]) -> dict[str, Any]:
    latency = _number(metrics.get("latency_seconds"))
    if latency is None:
        return _dimension("responsiveness", "Responsiveness", "UNAVAILABLE", "Response time was unavailable.", [])
    if latency <= 10:
        state, text = "FAST", "The complete response returned quickly for this local test."
    elif latency <= 30:
        state, text = "RESPONSIVE", "The complete response returned within a generally responsive range."
    elif latency <= 60:
        state, text = "SLOW", "The complete response took noticeably longer to return."
    else:
        state, text = "VERY_SLOW", "The complete response required a long end-to-end wait."
    return _dimension(
        "responsiveness", "Responsiveness", state, text,
        [f"End-to-end response time: {latency:.2f} s", "This is not OpenRouter time-to-first-token latency."]
    )


def _context_pressure(metrics: dict[str, Any], eel2: dict[str, Any]) -> dict[str, Any]:
    prompt = _number(metrics.get("prompt_tokens")) or 0.0
    total = max(_number(metrics.get("total_tokens")) or prompt or 1.0, 1.0)
    share = prompt / total
    rho = eel2.get("rho") if isinstance(eel2.get("rho"), dict) else {}
    prompt_rho = _number(rho.get("latest_prompt_tokens"))
    if prompt >= 16000 or share >= 0.97:
        state = "HIGH"
        text = "The operation was strongly dominated by input/context load."
    elif prompt >= 6000 or share >= 0.90:
        state = "ELEVATED"
        text = "Input/context occupied most of the operation and may influence speed or focus."
    elif prompt >= 2000 or share >= 0.75:
        state = "MODERATE"
        text = "The brain processed a meaningful but not extreme context load."
    else:
        state = "LOW"
        text = "The brain processed a relatively small context load in this run."
    if prompt_rho is not None and prompt_rho > 2 and state in {"LOW", "MODERATE"}:
        state = "ELEVATED"
        text = "Prompt load rose sharply relative to the established EEL2 reference."
    evidence = [f"Prompt tokens: {int(prompt):,}", f"Prompt share of total tokens: {share:.1%}"]
    if prompt_rho is not None:
        evidence.append(f"Prompt-token rho: {prompt_rho:.3f}")
    return _dimension("context_pressure", "Context pressure", state, text, evidence)


def _output_pressure(metrics: dict[str, Any]) -> dict[str, Any]:
    completion = _number(metrics.get("completion_tokens")) or 0.0
    maximum = max(_number(metrics.get("max_tokens")) or 1.0, 1.0)
    fraction = completion / maximum
    truncated = str(metrics.get("finish_reason") or "").lower() == "length"
    if truncated:
        state, text = "LIMIT_REACHED", "The brain used the entire output allowance and the response was cut off."
    elif fraction >= 0.80:
        state, text = "HIGH", "The response approached the configured output ceiling."
    elif fraction >= 0.50:
        state, text = "MODERATE", "The response used a substantial share of the available output."
    else:
        state, text = "LOW", "The response completed without approaching the configured output ceiling."
    return _dimension(
        "output_pressure", "Output pressure", state, text,
        [f"Completion tokens: {int(completion):,}", f"Configured maximum: {int(maximum):,}", f"Output-cap use: {fraction:.1%}"]
    )


def _completion_integrity(metrics: dict[str, Any]) -> dict[str, Any]:
    complete = bool(metrics.get("task_output_complete"))
    truncated = str(metrics.get("finish_reason") or "").lower() == "length"
    if complete and not truncated:
        return _dimension(
            "completion_integrity", "Completion integrity", "COMPLETE",
            "The provider call ended without the configured output limit cutting off the response.",
            [f"Finish reason: {metrics.get('finish_reason') or 'unknown'}"]
        )
    if truncated:
        return _dimension(
            "completion_integrity", "Completion integrity", "INCOMPLETE_TRUNCATED",
            "The API call succeeded, but the task output was incomplete because the output limit was reached.",
            ["An explicit continuation is required and would be another provider call."]
        )
    return _dimension(
        "completion_integrity", "Completion integrity", "INCOMPLETE",
        "The returned output did not satisfy TubeBrain's simple completion condition.",
        [f"Finish reason: {metrics.get('finish_reason') or 'unknown'}"]
    )


def _stability(eel2: dict[str, Any]) -> dict[str, Any]:
    band = str(eel2.get("movement_band") or "UNAVAILABLE").upper()
    distance = _number(eel2.get("field_distance"))
    trend = str(eel2.get("short_window_trend") or "INSUFFICIENT_HISTORY")
    if band == "STABLE":
        state, text = "SETTLED", "The directed relational field remained similar to the previous compatible EEL2 state."
    elif band == "MOVING":
        state, text = "SHIFTING", "The operational relationship pattern changed noticeably from the prior compatible state."
    elif band == "REORGANIZING":
        state, text = "REORGANIZING", "The directed operational relationship pattern changed substantially."
    else:
        state, text = "CALIBRATING", "EEL2 does not yet have a comparable relational field for this run."
    evidence = [f"Movement band: {band}", f"Short-window trend: {trend}"]
    if distance is not None:
        evidence.append(f"Field distance D_H: {distance:.6f}")
    return _dimension("stability", "Relational stability", state, text, evidence)


def _adaptation(metrics: dict[str, Any], eel2: dict[str, Any]) -> dict[str, Any]:
    band = str(eel2.get("movement_band") or "UNAVAILABLE").upper()
    complete = bool(metrics.get("task_output_complete"))
    truncated = str(metrics.get("finish_reason") or "").lower() == "length"
    if not eel2.get("scales_ready"):
        state, text = "LEARNING_BASELINE", "TubeBrain is still learning this installation's operational reference scales."
    elif truncated and band == "REORGANIZING":
        state, text = "UNSTABLE_OUTPUT_STRAIN", "The brain reorganized strongly while also reaching the output limit."
    elif truncated:
        state, text = "OUTPUT_STRAIN", "The brain reached its output boundary and needs an explicit continuation."
    elif band == "REORGANIZING" and complete:
        state, text = "MAJOR_ADAPTATION", "The brain completed the response while operating in a substantially changed relational pattern."
    elif band == "MOVING" and complete:
        state, text = "ADJUSTING_PRODUCTIVELY", "The brain changed its operating pattern while still returning a complete response."
    elif band == "STABLE" and complete:
        state, text = "SETTLED_EXECUTION", "The brain completed the task within a comparatively settled relational pattern."
    else:
        state, text = "OBSERVING", "More comparable runs are required to characterize adaptation."
    return _dimension("adaptation", "Adaptation pattern", state, text, [f"Complete output: {'yes' if complete else 'no'}"])


def _efficiency(metrics: dict[str, Any]) -> dict[str, Any]:
    complete = bool(metrics.get("task_output_complete"))
    rating = _number(metrics.get("user_rating"))
    latency = _number(metrics.get("latency_seconds")) or 0.0
    cost = _number(metrics.get("cost_usd"))
    if not complete:
        state, text = "LOW_RETURN", "The call consumed resources without returning a complete output."
    elif rating is None:
        state, text = "UNRATED", "Operational efficiency was measured, but usefulness cannot be judged until the user rates the result."
    elif rating >= 4 and latency <= 30:
        state, text = "STRONG_RETURN", "The run combined a strong human rating with complete output and responsive end-to-end timing."
    elif rating >= 4:
        state, text = "PRODUCTIVE", "The run produced a highly rated complete result, although it may have used more time or resources."
    elif rating == 3:
        state, text = "MIXED_RETURN", "The run completed, but the human usefulness rating was mixed."
    else:
        state, text = "POOR_RETURN", "The completed output received a low usefulness rating."
    evidence = [f"Human rating: {int(rating) if rating is not None else 'not rated'}", f"Complete output: {'yes' if complete else 'no'}"]
    if cost is not None:
        evidence.append(f"Provider-reported/estimated cost: {cost:.8f}")
    return _dimension("efficiency", "Productive efficiency", state, text, evidence)


def _project_fit(metrics: dict[str, Any], eel2: dict[str, Any]) -> dict[str, Any]:
    rating = _number(metrics.get("user_rating"))
    complete = bool(metrics.get("task_output_complete"))
    truncated = str(metrics.get("finish_reason") or "").lower() == "length"
    band = str(eel2.get("movement_band") or "UNAVAILABLE").upper()
    if rating is None:
        state, text = "NEEDS_HUMAN_RATING", "TubeBrain needs the user's quality rating before it can describe project fit."
    elif rating >= 4 and complete and not truncated:
        state, text = "PROMISING", "This brain appears well matched to the project in this observed run. Repeated controlled tests are still required."
    elif rating >= 4 and truncated:
        state, text = "CAPABLE_BUT_OUTPUT_LIMITED", "The result was useful, but the current output configuration constrained completion."
    elif rating == 3 and complete:
        state, text = "MIXED", "The brain completed the task with only moderate usefulness for this project."
    elif rating <= 2:
        state, text = "POOR_MATCH", "The human rating indicates that this brain/configuration was a poor fit for this project run."
    else:
        state, text = "INCONCLUSIVE", "The current evidence is not enough to describe a strong project match."
    return _dimension(
        "project_fit", "Project fit", state, text,
        [f"Human rating: {int(rating) if rating is not None else 'not rated'}", f"EEL2 movement: {band}"]
    )


def build_operational_experience(*, metrics: dict[str, Any], eel2: dict[str, Any]) -> dict[str, Any]:
    """Build a transparent deterministic functional-experience summary."""
    dimensions = [
        _activation(eel2),
        _load(metrics),
        _responsiveness(metrics),
        _context_pressure(metrics, eel2),
        _output_pressure(metrics),
        _completion_integrity(metrics),
        _stability(eel2),
        _adaptation(metrics, eel2),
        _efficiency(metrics),
        _project_fit(metrics, eel2),
    ]
    by_key = {item["key"]: item for item in dimensions}
    complete = bool(metrics.get("task_output_complete"))
    truncated = str(metrics.get("finish_reason") or "").lower() == "length"
    movement = str(eel2.get("movement_band") or "UNAVAILABLE").upper()
    rating = _number(metrics.get("user_rating"))

    if truncated and movement == "REORGANIZING":
        label = "STRAINED_REORGANIZATION"
        headline = "Strong operational reorganization with output strain"
        summary = "Operationally, this brain appears heavily engaged and strained by the current output boundary."
    elif truncated:
        label = "OUTPUT_LIMIT_STRAIN"
        headline = "Output pressure interrupted completion"
        summary = "Operationally, this brain reached its configured response boundary before finishing."
    elif complete and rating is not None and rating >= 4 and movement == "STABLE":
        label = "WELL_MATCHED_SETTLED"
        headline = "Settled, productive project fit"
        summary = "Operationally, this brain appears comfortable, complete, and useful for this observed project run."
    elif complete and rating is not None and rating >= 4 and movement == "REORGANIZING":
        label = "HEAVY_BUT_PRODUCTIVE"
        headline = "Major adaptation with a useful completed result"
        summary = "Operationally, this brain reorganized strongly but still produced a highly rated complete response."
    elif complete and movement == "MOVING":
        label = "PRODUCTIVE_ADJUSTMENT"
        headline = "Adjusting while completing the task"
        summary = "Operationally, this brain changed its relational pattern while maintaining output completion."
    elif complete and movement == "STABLE":
        label = "SETTLED_EXECUTION"
        headline = "Stable completed execution"
        summary = "Operationally, this brain completed the task in a comparatively settled pattern."
    elif not eel2.get("scales_ready"):
        label = "BASELINE_LEARNING"
        headline = "EEL2 is learning this brain's operating baseline"
        summary = "The run is real, but TubeBrain needs more completed tests before relational experience can be fully characterized."
    else:
        label = "MIXED_OPERATIONAL_STATE"
        headline = "Mixed operational experience"
        summary = "The measured signals do not yet form one clear project-fit pattern."

    evidence: list[str] = []
    for key in ("completion_integrity", "stability", "workload", "project_fit"):
        item = by_key[key]
        evidence.append(f"{item['label']}: {item['state']}")

    return {
        "schema": EXPERIENCE_SCHEMA,
        "label": label,
        "headline": headline,
        "summary": summary,
        "dimensions": dimensions,
        "evidence_summary": evidence,
        "method": "deterministic_local_interpretation",
        "provider_calls_used": 0,
        "caveat": (
            "This is a functional operational-experience description derived from measured software behavior. "
            "It is not evidence of biological feeling, emotion, consciousness, or sentience."
        ),
    }


def dominant_label(experiences: Iterable[dict[str, Any]]) -> str | None:
    labels = [str(item.get("label")) for item in experiences if item and item.get("label")]
    return Counter(labels).most_common(1)[0][0] if labels else None
