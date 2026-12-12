from __future__ import annotations

from types import SimpleNamespace
from typing import cast

import pytest

from app.core.exceptions import ProxyModelNotAllowed
from app.core.openai.model_registry import ModelRegistry
from app.core.openai.requests import ResponsesCompactRequest, ResponsesRequest
from app.modules.api_keys.service import ApiKeyData
from app.modules.proxy.request_policy import (
    apply_api_key_enforcement,
    client_reasoning_effort_for_log,
    retain_configuration_update_effort,
    validate_model_access,
)


@pytest.mark.parametrize(
    ("alias", "canonical", "expected_effort", "expected_service_tier"),
    [
        ("gpt-6.2-sol-extra-high-fast", "gpt-6.2-sol", "high", "priority"),
        ("gpt-6.3-astra-extra-high-fast", "gpt-6.3-astra", "high", "priority"),
        ("gpt-6.2-astra-medium", "gpt-6.2-astra", "medium", None),
        ("gpt-6.1-terra-extra-high-fast", "gpt-6.1-terra", "high", "priority"),
        ("gpt-6.1-terra-medium", "gpt-6.1-terra", "medium", None),
        ("gpt-6.1-terra-thinking-high-priority", "gpt-6.1-terra", "high", "priority"),
        ("gpt-6-astra-extra-high-fast", "gpt-6-astra", "high", "priority"),
        ("gpt-6-astra-medium", "gpt-6-astra", "medium", None),
        ("gpt-6-sol-extra-high-fast", "gpt-6-sol", "high", "priority"),
        ("gpt-6-luna-medium-fast", "gpt-6-luna", "medium", "priority"),
        ("gpt-5-extra", "gpt-5", "high", None),
        ("gpt-5.1-low", "gpt-5.1", "low", None),
        ("gpt-5.2-medium-fast", "gpt-5.2", "medium", "priority"),
        ("gpt-5.3-priority", "gpt-5.3", None, "priority"),
        ("gpt-5.4-xhigh", "gpt-5.4", "high", None),
        ("gpt-5.4-mini-high", "gpt-5.4-mini", "high", None),
        ("gpt-5.3-codex-fast", "gpt-5.3-codex", None, "priority"),
        ("gpt-5.1-codex-mini-extra-fast", "gpt-5.1-codex-mini", "high", "priority"),
        ("gpt-5.5-extra", "gpt-5.5", "high", None),
        ("gpt-5.5-extra-high-fast", "gpt-5.5", "high", "priority"),
    ],
)
def test_gpt5_cursor_aliases_target_canonical_models(
    alias: str,
    canonical: str,
    expected_effort: str | None,
    expected_service_tier: str | None,
) -> None:
    request = ResponsesRequest.model_validate(
        {
            "model": alias,
            "instructions": "",
            "input": [],
            "reasoning": {"effort": "low"},
        }
    )

    apply_api_key_enforcement(request, None)

    assert request.model == canonical
    if expected_effort is not None:
        assert request.reasoning is not None
        assert request.reasoning.effort == expected_effort
    assert request.service_tier == expected_service_tier


@pytest.mark.parametrize(
    ("model", "expected_effort"),
    [
        ("gpt-6.1-terra-fast", "medium"),
        ("gpt-6.1-terra-extra-high-fast", "high"),
    ],
)
def test_terra_alias_preserves_explicit_service_tier(model: str, expected_effort: str) -> None:
    request = ResponsesRequest.model_validate(
        {
            "model": model,
            "instructions": "",
            "input": [],
            "reasoning": {"effort": "medium"},
            "service_tier": "flex",
        }
    )

    apply_api_key_enforcement(request, None)

    assert request.model == "gpt-6.1-terra"
    assert request.service_tier == "flex"
    # Existing policy: effort suffixes override explicit effort; tier suffixes do not.
    assert request.reasoning is not None
    assert request.reasoning.effort == expected_effort


def test_minimal_reasoning_alias_uses_upstream_safe_fallback() -> None:
    request = ResponsesRequest.model_validate(
        {
            "model": "gpt-5.1-minimal",
            "instructions": "",
            "input": [],
        }
    )

    apply_api_key_enforcement(request, None)

    assert request.model == "gpt-5.1"
    assert request.reasoning is not None
    assert request.reasoning.effort == "low"


@pytest.mark.parametrize(
    "model",
    [
        "gpt-5.5-preview",
        "gpt-6.1-terra-preview",
        "gpt-6.1-terra-extra-high-preview",
        "gpt-6.1-terra-2026-10-27",
    ],
)
def test_unknown_gpt5_suffix_is_not_rewritten(model: str) -> None:
    request = ResponsesRequest.model_validate(
        {
            "model": model,
            "instructions": "",
            "input": [],
        }
    )

    apply_api_key_enforcement(request, None)

    assert request.model == model
    assert request.reasoning is None
    assert request.service_tier is None


@pytest.mark.parametrize("model", ["gpt-6.1-terra-ultra", "gpt-6-astra-ultra", "gpt-5.6-sol-ultra"])
def test_ultra_suffix_is_not_rewritten(model: str) -> None:
    # The Cursor-style suffix grammar has no ``ultra``/``max`` reasoning
    # tokens (they are not effort levels every known GPT-family base supports;
    # e.g. gpt-5.6-luna has no ``ultra``), so an ``ultra``-suffixed label is
    # an unknown alias and must pass through unchanged.
    request = ResponsesRequest.model_validate(
        {
            "model": model,
            "instructions": "",
            "input": [],
        }
    )

    apply_api_key_enforcement(request, None)

    assert request.model == model
    assert request.reasoning is None
    assert request.service_tier is None


def test_enforced_non_lite_model_rejects_responses_lite_payload() -> None:
    request = ResponsesRequest.model_validate(
        {
            "model": "gpt-5.6-sol",
            "instructions": "",
            "input": [
                {
                    "type": "additional_tools",
                    "role": "developer",
                    "tools": [{"type": "custom", "name": "exec"}],
                }
            ],
        }
    )
    api_key = cast(
        ApiKeyData,
        SimpleNamespace(
            id="key-enforced-non-lite",
            enforced_model="gpt-5.5",
            enforced_reasoning_effort=None,
            enforced_service_tier=None,
        ),
    )
    registry = cast(
        ModelRegistry,
        SimpleNamespace(
            get_models_with_fallback=lambda: {"gpt-5.5": SimpleNamespace(raw={"use_responses_lite": False})}
        ),
    )

    with pytest.raises(ProxyModelNotAllowed, match="does not support Responses Lite") as raised:
        apply_api_key_enforcement(request, api_key, registry=registry)

    assert raised.value.code == "responses_lite_model_mismatch"


def test_alias_equivalent_enforced_non_lite_model_rejects_responses_lite_payload() -> None:
    request = ResponsesRequest.model_validate(
        {
            "model": "gpt-5.5-extra-high-fast",
            "instructions": "",
            "input": [
                {
                    "type": "additional_tools",
                    "role": "developer",
                    "tools": [{"type": "custom", "name": "exec"}],
                }
            ],
        }
    )
    api_key = cast(
        ApiKeyData,
        SimpleNamespace(
            id="key-enforced-alias-equivalent-non-lite",
            enforced_model="gpt-5.5",
            enforced_reasoning_effort=None,
            enforced_service_tier=None,
        ),
    )
    registry = cast(
        ModelRegistry,
        SimpleNamespace(
            get_models_with_fallback=lambda: {"gpt-5.5": SimpleNamespace(raw={"use_responses_lite": False})}
        ),
    )

    with pytest.raises(ProxyModelNotAllowed, match="does not support Responses Lite") as raised:
        apply_api_key_enforcement(request, api_key, registry=registry)

    assert request.model == "gpt-5.5"
    assert raised.value.code == "responses_lite_model_mismatch"


def test_model_access_accepts_allowed_canonical_model_alias() -> None:
    api_key = cast(ApiKeyData, SimpleNamespace(allowed_models=frozenset({"gpt-5.5"})))

    validate_model_access(api_key, "gpt-5.5-extra-high-fast")


def test_model_access_accepts_allowed_qualified_canonical_model_alias() -> None:
    api_key = cast(ApiKeyData, SimpleNamespace(allowed_models=frozenset({"gpt-5.4-mini"})))

    validate_model_access(api_key, "gpt-5.4-mini-high")


def test_model_access_accepts_allowed_cursor_alias_for_canonical_model() -> None:
    api_key = cast(ApiKeyData, SimpleNamespace(allowed_models=frozenset({"gpt-5.4-mini-high"})))

    validate_model_access(api_key, "gpt-5.4-mini")


def test_model_access_rejects_alias_when_canonical_model_not_allowed() -> None:
    api_key = cast(ApiKeyData, SimpleNamespace(allowed_models=frozenset({"gpt-5.2"})))

    with pytest.raises(ProxyModelNotAllowed):
        validate_model_access(api_key, "gpt-5.5-extra")


@pytest.mark.parametrize("request_type", [ResponsesRequest, ResponsesCompactRequest])
@pytest.mark.parametrize(
    ("effort", "logged"), [(" High ", "high"), ("minimal", "low"), ("xhigh", "xhigh"), ("ultra", "max")]
)
def test_configuration_update_log_survives_forward_and_trim(request_type, effort: str, logged: str) -> None:
    items = [
        {"type": "configuration_update", "reasoning": {"effort": "medium"}},
        {"type": "configuration_update", "reasoning": {"effort": effort}},
        {"type": "configuration_update", "reasoning": {"effort": " "}},
        {"type": "configuration_update", "reasoning": None},
        {"type": "other", "reasoning": {"effort": "none"}},
    ]
    payload = request_type.model_validate({"model": "gpt-5-low", "instructions": "", "input": items})
    apply_api_key_enforcement(payload, None)
    assert client_reasoning_effort_for_log(payload) == logged
    wire = payload.to_payload()
    assert wire["input"] == items
    assert wire["reasoning"] == {"effort": "low"}
    assert "_codex_lb_configuration_update_effort" not in wire
    owner = request_type.model_validate(wire)
    retain_configuration_update_effort(owner)
    trimmed = owner.model_copy(update={"input": items[-1:]})
    assert client_reasoning_effort_for_log(trimmed) == logged


def test_matching_configuration_update_keeps_enforced_wire_effort() -> None:
    key = cast(
        ApiKeyData,
        SimpleNamespace(id="key", enforced_model=None, enforced_reasoning_effort="high", enforced_service_tier=None),
    )
    items = [{"type": "configuration_update", "reasoning": {"effort": "high"}}]
    payload = ResponsesRequest.model_validate(
        {"model": "gpt-5", "instructions": "", "input": items, "reasoning": {"effort": "low"}}
    )
    apply_api_key_enforcement(payload, key)
    assert payload.to_payload()["reasoning"] == {"effort": "high"}
    assert payload.to_payload()["input"] == items
    assert client_reasoning_effort_for_log(payload) == "high"
