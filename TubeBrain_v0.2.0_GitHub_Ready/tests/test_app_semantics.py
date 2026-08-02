from tubebrain.provider import ProviderResult


def test_length_finish_reason_is_not_output_complete():
    result = ProviderResult(
        content="partial",
        requested_model="x",
        actual_model="x",
        finish_reason="length",
        prompt_tokens=1,
        completion_tokens=2,
        total_tokens=3,
        latency_seconds=1.0,
        cost_usd=0.0,
        cost_source="provider_reported",
        raw_usage={},
        response_id="id",
    )
    assert result.api_success is True
    assert result.task_output_complete is False


def test_stop_with_content_is_output_complete_for_simple_single_response_test():
    result = ProviderResult(
        content="complete response",
        requested_model="x",
        actual_model="x",
        finish_reason="stop",
        prompt_tokens=1,
        completion_tokens=2,
        total_tokens=3,
        latency_seconds=1.0,
        cost_usd=0.0,
        cost_source="provider_reported",
        raw_usage={},
        response_id="id",
    )
    assert result.task_output_complete is True
