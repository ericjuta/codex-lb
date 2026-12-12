from __future__ import annotations

import pytest

import app.modules.proxy.api as proxy_api
from app.core.openai.model_registry import ReasoningLevel, UpstreamModel, get_model_registry
from app.core.types import JsonValue

pytestmark = pytest.mark.integration

BOOTSTRAP_MODEL_SLUGS = {
    "gpt-6.2-sol",
    "gpt-6.3-astra",
    "gpt-6.2-astra",
    "gpt-6.1-terra",
    "gpt-6-astra",
    "gpt-6-sol",
    "gpt-6-luna",
    "gpt-5.6-sol",
    "gpt-5.6-terra",
    "gpt-5.6-luna",
    "gpt-5.5",
    "gpt-5.4",
    "gpt-5.4-mini",
    "gpt-5.3-codex",
    "gpt-5.3-codex-spark",
    "gpt-5.2",
    "codex-auto-review",
}

EXPECTED_CORE_MODEL_PLANS = {
    "plus",
    "pro",
    "prolite",
    "team",
    "business",
    "enterprise",
    "edu",
    "education",
    "go",
    "hc",
    "finserv",
    "quorum",
    "self_serve_business_prolite",
    "self_serve_business_usage_based",
    "enterprise_cbp_usage_based",
}

EXPECTED_BOOTSTRAP_MINIMAL_CLIENT_VERSIONS = {
    "gpt-6.2-sol": "0.166.0",
    "gpt-6.3-astra": "0.166.0",
    "gpt-6.2-astra": "0.166.0",
    "gpt-6.1-terra": "0.153.0",
    "gpt-6-astra": "0.153.0",
    "gpt-6-sol": "0.155.0",
    "gpt-6-luna": "0.155.0",
    "gpt-5.6-sol": "0.144.0",
    "gpt-5.6-terra": "0.144.0",
    "gpt-5.6-luna": "0.144.0",
    "gpt-5.5": "0.124.0",
    "gpt-5.4": "0.98.0",
    "gpt-5.4-mini": "0.98.0",
    "gpt-5.3-codex": "0.98.0",
    "gpt-5.3-codex-spark": "0.100.0",
    "gpt-5.2": "0.0.1",
    "codex-auto-review": "0.98.0",
}

EXPECTED_BOOTSTRAP_GPT_5_6_CAPABILITIES = {
    "gpt-5.6-sol": "v2",
    "gpt-5.6-terra": "v2",
    "gpt-5.6-luna": "v1",
}


def _make_upstream_model(
    slug: str,
    *,
    supported_in_api: bool = True,
    base_instructions: str = "",
    raw: dict[str, JsonValue] | None = None,
) -> UpstreamModel:
    default_raw: dict[str, JsonValue] = {
        "shell_type": "shell_command",
        "visibility": "list",
        "availability_nux": None,
    }
    return UpstreamModel(
        slug=slug,
        display_name=slug,
        description=f"Test model {slug}",
        context_window=272000,
        input_modalities=("text", "image"),
        supported_reasoning_levels=(ReasoningLevel(effort="medium", description="default"),),
        default_reasoning_level="medium",
        supports_reasoning_summaries=True,
        support_verbosity=False,
        default_verbosity=None,
        prefer_websockets=False,
        supports_parallel_tool_calls=True,
        supported_in_api=supported_in_api,
        minimal_client_version=None,
        priority=0,
        available_in_plans=frozenset({"plus", "pro"}),
        base_instructions=base_instructions,
        raw=raw or default_raw,
    )


async def _populate_test_registry() -> None:
    registry = get_model_registry()
    models = [
        _make_upstream_model("gpt-5.2"),
        _make_upstream_model("gpt-5.3-codex"),
    ]
    await registry.update({"plus": models, "pro": models})


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("path", "builder_name"),
    [
        ("/v1/models", "_build_models_response_body"),
        ("/backend-api/codex/models", "_build_codex_models_response_body"),
    ],
)
async def test_models_routes_release_reservation_when_builder_body_fails(
    async_client,
    monkeypatch: pytest.MonkeyPatch,
    path: str,
    builder_name: str,
) -> None:
    """Both public model routes settle their reservation when the local builder body fails."""
    released: list[str] = []

    async def enforce(*args, **kwargs):
        del args, kwargs
        return type("Reservation", (), {"reservation_id": "models-route-failure"})()

    async def release(reservation):
        released.append(reservation.reservation_id)

    async def boom(*args, **kwargs):
        del args, kwargs
        raise RuntimeError("model catalog body build failed")

    monkeypatch.setattr(proxy_api, "_enforce_request_limits", enforce)
    monkeypatch.setattr(proxy_api, "_release_reservation_deferring_cancellation", release)
    monkeypatch.setattr(proxy_api, builder_name, boom)

    with pytest.raises(RuntimeError, match="model catalog body build failed"):
        await async_client.get(path)

    assert released == ["models-route-failure"]


@pytest.mark.asyncio
async def test_v1_models_list(async_client):
    await _populate_test_registry()
    resp = await async_client.get("/v1/models")
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["object"] == "list"
    data = payload["data"]
    assert isinstance(data, list)
    ids = {item["id"] for item in data}
    assert "gpt-5.2" in ids
    assert "gpt-5.3-codex" in ids
    custom_items = [item for item in data if item["id"] in {"gpt-5.2", "gpt-5.3-codex"}]
    for item in custom_items:
        assert item["object"] == "model"
        assert item["owned_by"] == "codex-lb"
        assert "metadata" in item
        assert item["api_types"] == ["chat_completions"]
        assert item["capabilities"]["context_length"] == item["metadata"]["input_context_window"]
        assert item["capabilities"]["supports_tool_use"] is True
        assert item["capabilities"]["supports_streaming"] is True
        assert item["capabilities"]["output_modalities"] == ["text"]
        assert item["contextLength"] == item["metadata"]["input_context_window"]
        assert item["context_length"] == item["metadata"]["input_context_window"]
        assert item["supportsReasoning"] is True
        assert item["supports_reasoning"] is True
        assert item["supportsImages"] is True
        assert item["supports_images"] is True
        assert item["supportsVision"] is True
        assert item["supports_vision"] is True


@pytest.mark.asyncio
async def test_v1_models_uses_bootstrap_models_when_registry_not_populated(async_client):
    registry = get_model_registry()
    registry._snapshot = None
    resp = await async_client.get("/v1/models")
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["object"] == "list"
    ids = {item["id"] for item in payload["data"]}
    assert ids == BOOTSTRAP_MODEL_SLUGS
    assert "gpt-5.5-pro" not in ids

    entries = {item["id"]: item for item in payload["data"]}
    terra = entries["gpt-6.1-terra"]
    assert terra["metadata"]["context_window"] == 500_000
    assert terra["metadata"]["input_context_window"] == 500_000
    assert terra["metadata"]["max_output_tokens"] == 128_000
    assert terra["capabilities"]["context_length"] == 500_000
    assert terra["capabilities"]["max_output_tokens"] == 128_000
    assert terra["context_length"] == 500_000
    assert terra["contextLength"] == 500_000
    assert terra["max_output_tokens"] == 128_000
    assert terra["maxOutputTokens"] == 128_000
    sol62 = entries["gpt-6.2-sol"]
    assert sol62["metadata"]["input_context_window"] == 500_000
    assert sol62["context_length"] == 500_000
    assert sol62["max_output_tokens"] == 128_000
    astra63 = entries["gpt-6.3-astra"]
    assert astra63["metadata"]["input_context_window"] == 272_000
    assert astra63["context_length"] == 272_000
    assert astra63["max_output_tokens"] == 128_000
    astra62 = entries["gpt-6.2-astra"]
    assert astra62["metadata"]["input_context_window"] == 272_000
    assert astra62["context_length"] == 272_000
    assert astra62["max_output_tokens"] == 128_000
    for slug in ("gpt-6-astra", "gpt-6-sol", "gpt-6-luna"):
        entry = entries[slug]
        assert entry["metadata"]["context_window"] == 272_000
        assert entry["metadata"]["input_context_window"] == 272_000
        assert entry["metadata"]["max_output_tokens"] == 128_000
        assert entry["capabilities"]["context_length"] == 272_000
        assert entry["capabilities"]["max_output_tokens"] == 128_000
        assert entry["context_length"] == 272_000
        assert entry["contextLength"] == 272_000
        assert entry["max_output_tokens"] == 128_000
        assert entry["maxOutputTokens"] == 128_000


@pytest.mark.asyncio
async def test_backend_codex_models_uses_bootstrap_upstream_metadata(async_client):
    registry = get_model_registry()
    registry._snapshot = None

    resp = await async_client.get("/backend-api/codex/models")
    assert resp.status_code == 200
    entries = {entry["slug"]: entry for entry in resp.json()["models"]}

    assert set(entries) == set(EXPECTED_BOOTSTRAP_MINIMAL_CLIENT_VERSIONS)
    for slug, expected_version in EXPECTED_BOOTSTRAP_MINIMAL_CLIENT_VERSIONS.items():
        assert entries[slug]["minimal_client_version"] == expected_version
        assert entries[slug]["shell_type"] == "shell_command"
        assert isinstance(entries[slug]["experimental_supported_tools"], list)
        assert entries[slug]["truncation_policy"]["mode"] in {"bytes", "tokens"}
        assert isinstance(entries[slug]["truncation_policy"]["limit"], int)

    terra = entries["gpt-6.1-terra"]
    assert terra["display_name"] == "GPT-6.1 Terra"
    assert terra["description"] == "GPT-6.1 Terra Codex model."
    assert terra["priority"] == 3
    assert terra["context_window"] == 500_000
    assert terra["max_context_window"] == 872_000
    assert terra["default_reasoning_level"] == "low"
    assert [level["effort"] for level in terra["supported_reasoning_levels"]] == [
        "low",
        "medium",
        "high",
        "xhigh",
        "max",
        "ultra",
    ]
    assert terra["prefer_websockets"] is True
    assert terra["tool_mode"] == "code_mode_only"
    assert terra["multi_agent_version"] == "v2"
    assert terra["multi_agent_reasoning_effort"] == "xhigh"
    assert terra["use_responses_lite"] is True
    assert terra["supports_reasoning_effort_updates"] is True
    assert terra["experimental_supported_tools"] == ["send_user_message_async", "clock"]
    assert terra["node_repl_auto_review_required"] is True
    assert terra["guardian"] is None
    assert terra["allow_only_codex_cloud_agent_orchestrator"] is False
    assert terra["allow_only_chatgpt_workspace_executor"] is False
    assert terra["supports_experimental_context"] is False
    assert terra["available_access_programs"] == {"cyber": ["standard"]}
    assert terra["default_service_tier"] is None
    assert terra["service_tiers"] == [{"id": "priority", "name": "Fast", "description": "1.5x speed"}]
    assert terra["additional_speed_tiers"] == ["fast"]
    terra_only_plans = {"hc_consumption", "law", "rosalind_academic"}
    for slug in ("gpt-6-astra", "gpt-6-sol", "gpt-6-luna"):
        existing_plans = set(entries[slug]["available_in_plans"])
        assert existing_plans.isdisjoint(terra_only_plans)
        assert set(terra["available_in_plans"]) == existing_plans | terra_only_plans

    astra = entries["gpt-6-astra"]
    assert astra["display_name"] == "GPT-6-Astra"
    assert astra["context_window"] == 272_000
    assert astra["max_context_window"] == 872_000
    assert astra["default_reasoning_level"] == "medium"
    assert {level["effort"] for level in astra["supported_reasoning_levels"]} == {
        "low",
        "medium",
        "high",
        "xhigh",
        "max",
        "ultra",
    }
    assert astra["prefer_websockets"] is True
    assert astra["tool_mode"] == "code_mode_only"
    assert astra["multi_agent_version"] == "v2"
    assert astra["use_responses_lite"] is True
    assert astra["default_service_tier"] == "priority"
    assert astra["service_tiers"] == [{"id": "priority", "name": "Fast", "description": "2x speed, increased usage"}]
    assert astra["additional_speed_tiers"] == ["fast"]

    expected_gpt6_display = {"gpt-6-sol": "GPT-6-Sol", "gpt-6-luna": "GPT-6-Luna"}
    for slug, display_name in expected_gpt6_display.items():
        entry = entries[slug]
        assert entry["display_name"] == display_name
        assert entry["context_window"] == 272_000
        assert entry["max_context_window"] == 872_000
        assert entry["default_reasoning_level"] == "medium"
        assert entry["prefer_websockets"] is True
        assert entry["tool_mode"] == "code_mode_only"
        assert entry["default_service_tier"] is None
        assert entry["service_tiers"] == [{"id": "priority", "name": "Fast", "description": "1.5x speed"}]
        assert entry["additional_speed_tiers"] == ["fast"]
    assert {level["effort"] for level in entries["gpt-6-sol"]["supported_reasoning_levels"]} == {
        "low",
        "medium",
        "high",
        "xhigh",
        "max",
        "ultra",
    }
    assert {level["effort"] for level in entries["gpt-6-luna"]["supported_reasoning_levels"]} == {
        "low",
        "medium",
        "high",
        "xhigh",
        "max",
    }

    for slug, multi_agent_version in EXPECTED_BOOTSTRAP_GPT_5_6_CAPABILITIES.items():
        entry = entries[slug]
        assert entry["use_responses_lite"] is True
        assert entry["tool_mode"] == "code_mode_only"
        assert entry["experimental_supported_tools"] == ["exec", "wait"]
        assert entry["multi_agent_version"] == multi_agent_version

    assert entries["gpt-5.2"]["truncation_policy"] == {"mode": "bytes", "limit": 10_000}

    gpt54 = entries["gpt-5.4"]
    assert gpt54["minimal_client_version"] == "0.98.0"
    assert gpt54["max_context_window"] == 1_000_000
    assert set(gpt54["available_in_plans"]) == EXPECTED_CORE_MODEL_PLANS

    mini = entries["gpt-5.4-mini"]
    assert mini["prefer_websockets"] is True
    assert mini["default_verbosity"] == "medium"
    assert mini["minimal_client_version"] == "0.98.0"
    assert {level["effort"] for level in mini["supported_reasoning_levels"]} == {"low", "medium", "high", "xhigh"}

    spark = entries["gpt-5.3-codex-spark"]
    assert spark["context_window"] == 128_000
    assert spark["minimal_client_version"] == "0.100.0"
    assert spark["supported_in_api"] is True

    auto_review = entries["codex-auto-review"]
    assert auto_review["visibility"] == "hide"
    assert auto_review["shell_type"] == "shell_command"
    assert auto_review["max_context_window"] == 1_000_000
    assert auto_review["minimal_client_version"] == "0.98.0"
    assert set(auto_review["available_in_plans"]) == EXPECTED_CORE_MODEL_PLANS
    assert set(entries["gpt-5.3-codex"]["available_in_plans"]) == EXPECTED_CORE_MODEL_PLANS


@pytest.mark.asyncio
async def test_v1_models_with_client_version_returns_codex_catalog(async_client):
    await _populate_test_registry()
    response = await async_client.get("/v1/models", params={"client_version": "0.144.3"})
    codex_response = await async_client.get("/backend-api/codex/models")

    assert response.status_code == 200
    assert codex_response.status_code == 200
    assert response.json() == codex_response.json()


@pytest.mark.asyncio
async def test_v1_models_with_empty_client_version_keeps_openai_shape(async_client):
    await _populate_test_registry()
    response = await async_client.get("/v1/models?client_version=")

    assert response.status_code == 200
    assert response.json()["object"] == "list"
    assert "models" not in response.json()


@pytest.mark.parametrize(
    ("raw_tools", "expected_tools"),
    [
        (["custom", 42, {"type": "bad"}], ["custom"]),
        ("custom", []),
    ],
)
@pytest.mark.asyncio
async def test_codex_catalog_sanitizes_invalid_tool_metadata(
    async_client,
    raw_tools: JsonValue,
    expected_tools: list[str],
):
    model = _make_upstream_model(
        "external-tool-metadata",
        raw={
            "shell_type": "shell_command",
            "visibility": "list",
            "experimental_supported_tools": raw_tools,
        },
    )
    await get_model_registry().update({"pro": [model]})

    response = await async_client.get("/backend-api/codex/models")

    assert response.status_code == 200
    entry = next(item for item in response.json()["models"] if item["slug"] == model.slug)
    assert entry["experimental_supported_tools"] == expected_tools


@pytest.mark.parametrize(
    "raw_policy",
    [
        None,
        "tokens",
        {"mode": "tokens"},
        {"mode": "characters", "limit": 1_234},
        {"mode": "tokens", "limit": "4096"},
        {"mode": "tokens", "limit": 2**63},
    ],
)
@pytest.mark.asyncio
async def test_codex_catalog_defaults_invalid_truncation_policy(
    async_client,
    raw_policy: JsonValue,
):
    model = _make_upstream_model(
        "external-truncation-policy",
        raw={
            "shell_type": "shell_command",
            "visibility": "list",
            "truncation_policy": raw_policy,
        },
    )
    await get_model_registry().update({"pro": [model]})

    response = await async_client.get("/backend-api/codex/models")

    assert response.status_code == 200
    entry = next(item for item in response.json()["models"] if item["slug"] == model.slug)
    assert entry["truncation_policy"] == {"mode": "tokens", "limit": 10_000}


@pytest.mark.asyncio
async def test_codex_catalog_preserves_valid_required_fields(async_client):
    model = _make_upstream_model(
        "external-valid-metadata",
        raw={
            "shell_type": "shell_command",
            "visibility": "list",
            "truncation_policy": {
                "mode": "tokens",
                "limit": 4_096,
                "future_setting": "preserved",
            },
            "experimental_supported_tools": ["live-tool"],
        },
    )
    await get_model_registry().update({"pro": [model]})

    response = await async_client.get("/backend-api/codex/models")

    assert response.status_code == 200
    entry = next(item for item in response.json()["models"] if item["slug"] == model.slug)
    assert entry["truncation_policy"] == {
        "mode": "tokens",
        "limit": 4_096,
        "future_setting": "preserved",
    }
    assert entry["experimental_supported_tools"] == ["live-tool"]


@pytest.mark.asyncio
async def test_v1_models_excludes_supported_in_api_false_models(async_client):
    registry = get_model_registry()
    models = [
        _make_upstream_model("gpt-5.2"),
        _make_upstream_model("gpt-5.3-codex"),
        _make_upstream_model("gpt-hidden", supported_in_api=False),
    ]
    await registry.update({"plus": models, "pro": models})

    resp = await async_client.get("/v1/models")
    assert resp.status_code == 200
    ids = {item["id"] for item in resp.json()["data"]}
    assert "gpt-5.2" in ids
    assert "gpt-5.3-codex" in ids
    assert "gpt-hidden" not in ids


@pytest.mark.asyncio
async def test_v1_models_includes_supported_model_and_excludes_unsupported_spark_alias(async_client):
    registry = get_model_registry()
    models = [
        _make_upstream_model("gpt-5.3-codex", supported_in_api=False),
        _make_upstream_model("gpt-5.3-codex-spark", supported_in_api=True),
    ]
    await registry.update({"plus": models, "pro": models})

    resp = await async_client.get("/v1/models")
    assert resp.status_code == 200
    ids = {item["id"] for item in resp.json()["data"]}
    assert "gpt-5.3-codex" not in ids
    assert "gpt-5.3-codex-spark" in ids


@pytest.mark.asyncio
async def test_backend_codex_models_returns_format1(async_client):
    registry = get_model_registry()
    models = [
        _make_upstream_model(
            "gpt-5.3-codex",
            raw={
                "shell_type": "shell_command",
                "visibility": "list",
                "availability_nux": None,
                "upgrade": {"model": "gpt-5.4", "migration_markdown": "Upgrade!"},
            },
        ),
        _make_upstream_model(
            "gpt-5.2",
            raw={
                "shell_type": "shell_command",
                "visibility": "list",
            },
        ),
    ]
    await registry.update({"plus": models, "pro": models})

    resp = await async_client.get("/backend-api/codex/models")
    assert resp.status_code == 200
    payload = resp.json()
    assert "models" in payload
    assert isinstance(payload["models"], list)
    slugs = {m["slug"] for m in payload["models"]}
    assert {"gpt-5.2", "gpt-5.3-codex"}.issubset(slugs)
    assert payload["object"] == "list"
    data_ids = {m["id"] for m in payload["data"]}
    assert {"gpt-5.2", "gpt-5.3-codex"}.issubset(data_ids)


@pytest.mark.asyncio
async def test_backend_codex_models_unions_service_tiers_across_accounts(async_client):
    # Issue #1100: one account/plan without Fast entitlement must not strip Fast
    # from the shared /backend-api/codex/models catalog.
    registry = get_model_registry()
    fast = _make_upstream_model(
        "gpt-5.5",
        raw={
            "shell_type": "shell_command",
            "visibility": "list",
            "service_tiers": [{"slug": "default"}, {"slug": "fast"}],
            "additional_speed_tiers": ["fast"],
        },
    )
    no_fast = _make_upstream_model(
        "gpt-5.5",
        raw={
            "shell_type": "shell_command",
            "visibility": "list",
            "service_tiers": [{"slug": "default"}],
            "additional_speed_tiers": [],
        },
    )
    # no-Fast plan iterated last; last-writer-wins would drop Fast from the catalog.
    await registry.update({"pro": [fast], "plus": [no_fast]})

    resp = await async_client.get("/backend-api/codex/models")
    assert resp.status_code == 200
    model = next(m for m in resp.json()["models"] if m["slug"] == "gpt-5.5")
    tier_slugs = {t.get("slug") for t in (model.get("service_tiers") or [])}
    assert "fast" in tier_slugs
    assert "fast" in (model.get("additional_speed_tiers") or [])


@pytest.mark.asyncio
async def test_backend_codex_models_does_not_reunion_stale_global_service_tiers(async_client):
    registry = get_model_registry()
    fast = _make_upstream_model(
        "gpt-5.5",
        raw={
            "shell_type": "shell_command",
            "visibility": "list",
            "service_tiers": [{"slug": "default"}, {"slug": "fast"}],
            "additional_speed_tiers": ["fast"],
        },
    )
    no_fast = _make_upstream_model(
        "gpt-5.5",
        raw={
            "shell_type": "shell_command",
            "visibility": "list",
            "service_tiers": [{"slug": "default"}],
            "additional_speed_tiers": [],
        },
    )

    await registry.update({"pro": [fast], "plus": [no_fast]})
    await registry.update({"plus": [no_fast]})

    resp = await async_client.get("/backend-api/codex/models")
    assert resp.status_code == 200
    model = next(m for m in resp.json()["models"] if m["slug"] == "gpt-5.5")
    tier_slugs = {t.get("slug") for t in (model.get("service_tiers") or [])}
    assert "fast" not in tier_slugs
    assert "fast" not in (model.get("additional_speed_tiers") or [])


@pytest.mark.asyncio
async def test_backend_codex_models_data_keeps_only_list_visible_models(async_client):
    registry = get_model_registry()
    models = [
        _make_upstream_model(
            "gpt-visible",
            raw={
                "shell_type": "shell_command",
                "visibility": "list",
            },
        ),
        _make_upstream_model(
            "gpt-hidden",
            raw={
                "shell_type": "shell_command",
                "visibility": "hide",
            },
        ),
    ]
    await registry.update({"plus": models, "pro": models})

    resp = await async_client.get("/backend-api/codex/models")
    assert resp.status_code == 200
    payload = resp.json()
    assert {"gpt-visible", "gpt-hidden"}.issubset({m["slug"] for m in payload["models"]})
    data = {m["id"]: m for m in payload["data"]}
    assert "gpt-visible" in data
    assert "gpt-hidden" not in data
    assert data["gpt-visible"]["object"] == "model"
    assert data["gpt-visible"]["owned_by"] == "codex-lb"


@pytest.mark.asyncio
async def test_backend_codex_models_lists_codex_shell_models_not_supported_in_v1(async_client):
    registry = get_model_registry()
    models = [
        _make_upstream_model(
            "gpt-5.3-codex-spark",
            supported_in_api=False,
            raw={
                "shell_type": "shell_command",
                "visibility": "list",
            },
        ),
    ]
    await registry.update({"pro": models})

    resp = await async_client.get("/backend-api/codex/models")
    assert resp.status_code == 200
    payload = resp.json()
    entries = {m["slug"]: m for m in payload["models"]}

    assert entries["gpt-5.3-codex-spark"]["supported_in_api"] is False
    assert entries["gpt-5.3-codex-spark"]["visibility"] == "list"
    assert "gpt-5.3-codex-spark" not in {m["id"] for m in payload["data"]}


@pytest.mark.asyncio
async def test_backend_codex_models_excludes_unsupported_non_shell_models(async_client):
    registry = get_model_registry()
    models = [
        _make_upstream_model(
            "gpt-internal",
            supported_in_api=False,
            raw={
                "shell_type": "internal",
                "visibility": "list",
            },
        ),
    ]
    await registry.update({"pro": models})

    resp = await async_client.get("/backend-api/codex/models")
    assert resp.status_code == 200
    payload = resp.json()
    assert "gpt-internal" not in {m["slug"] for m in payload["models"]}
    assert "gpt-internal" not in {m["id"] for m in payload["data"]}


@pytest.mark.asyncio
async def test_backend_codex_models_entry_has_upstream_fields(async_client):
    registry = get_model_registry()
    models = [
        _make_upstream_model(
            "gpt-5.3-codex",
            raw={
                "shell_type": "shell_command",
                "visibility": "list",
                "availability_nux": None,
                "upgrade": {"model": "gpt-5.4", "migration_markdown": "Upgrade!"},
            },
            base_instructions="You are a helpful coding assistant.",
        ),
    ]
    await registry.update({"plus": models, "pro": models})

    resp = await async_client.get("/backend-api/codex/models")
    assert resp.status_code == 200
    entries = resp.json()["models"]
    entry = next(m for m in entries if m["slug"] == "gpt-5.3-codex")

    assert entry["display_name"] == "gpt-5.3-codex"
    assert entry["description"] == "Test model gpt-5.3-codex"
    assert entry["base_instructions"] == "You are a helpful coding assistant."
    assert entry["context_window"] == 272000
    assert entry["supported_in_api"] is True
    assert entry["shell_type"] == "shell_command"
    assert entry["visibility"] == "list"
    assert entry["availability_nux"] is None
    assert entry["upgrade"] == {"model": "gpt-5.4", "migration_markdown": "Upgrade!"}


@pytest.mark.asyncio
async def test_backend_codex_models_preserves_upstream_visibility(async_client):
    registry = get_model_registry()
    models = [
        _make_upstream_model(
            "gpt-5.3-codex",
            raw={
                "shell_type": "shell_command",
                "visibility": "hide",
            },
        ),
    ]
    await registry.update({"plus": models, "pro": models})

    resp = await async_client.get("/backend-api/codex/models")
    assert resp.status_code == 200
    entries = resp.json()["models"]
    entry = next(m for m in entries if m["slug"] == "gpt-5.3-codex")
    assert entry["visibility"] == "hide"


@pytest.mark.asyncio
async def test_backend_codex_models_filters_disallowed_models(async_client):
    registry = get_model_registry()
    models = [
        _make_upstream_model("gpt-5.2", base_instructions="allowed"),
        _make_upstream_model("gpt-5.3-codex", base_instructions="blocked"),
    ]
    await registry.update({"plus": models, "pro": models})

    enable = await async_client.put(
        "/api/settings",
        json={
            "stickyThreadsEnabled": False,
            "preferEarlierResetAccounts": False,
            "totpRequiredOnLogin": False,
            "apiKeyAuthEnabled": True,
        },
    )
    assert enable.status_code == 200

    created = await async_client.post(
        "/api/api-keys/",
        json={
            "name": "codex-restricted",
            "allowedModels": ["gpt-5.2"],
        },
    )
    assert created.status_code == 200
    key = created.json()["key"]

    resp = await async_client.get("/backend-api/codex/models", headers={"Authorization": f"Bearer {key}"})
    assert resp.status_code == 200
    entries = resp.json()["models"]
    assert [entry["slug"] for entry in entries] == ["gpt-5.2"]
    assert entries[0]["base_instructions"] == "allowed"


@pytest.mark.asyncio
async def test_backend_codex_models_rewrites_visibility_when_opted_in(async_client):
    registry = get_model_registry()
    models = [
        _make_upstream_model(
            "gpt-5.2",
            raw={
                "shell_type": "shell_command",
                "visibility": "hide",
            },
        ),
        _make_upstream_model(
            "gpt-5.3-codex",
            raw={
                "shell_type": "shell_command",
                "visibility": "list",
            },
        ),
        _make_upstream_model(
            "gpt-hidden",
            supported_in_api=False,
            raw={
                "shell_type": "internal",
                "visibility": "list",
            },
        ),
    ]
    await registry.update({"plus": models, "pro": models})

    enable = await async_client.put(
        "/api/settings",
        json={
            "stickyThreadsEnabled": False,
            "preferEarlierResetAccounts": False,
            "totpRequiredOnLogin": False,
            "apiKeyAuthEnabled": True,
        },
    )
    assert enable.status_code == 200

    created = await async_client.post(
        "/api/api-keys/",
        json={
            "name": "codex-visibility",
            "allowedModels": ["gpt-5.2", "gpt-hidden"],
            "applyToCodexModel": True,
        },
    )
    assert created.status_code == 200
    key = created.json()["key"]

    resp = await async_client.get("/backend-api/codex/models", headers={"Authorization": f"Bearer {key}"})
    assert resp.status_code == 200

    entries = {entry["slug"]: entry for entry in resp.json()["models"]}
    assert {"gpt-5.2", "gpt-5.3-codex"}.issubset(entries)
    assert "gpt-hidden" not in entries
    assert entries["gpt-5.2"]["visibility"] == "list"
    assert entries["gpt-5.3-codex"]["visibility"] == "hide"


@pytest.mark.asyncio
async def test_backend_codex_models_visibility_allowlist_respects_enforced_model(async_client):
    registry = get_model_registry()
    models = [
        _make_upstream_model(
            "gpt-5.2",
            raw={
                "shell_type": "shell_command",
                "visibility": "list",
            },
        ),
        _make_upstream_model(
            "gpt-5.3-codex",
            raw={
                "shell_type": "shell_command",
                "visibility": "hide",
            },
        ),
    ]
    await registry.update({"plus": models, "pro": models})

    enable = await async_client.put(
        "/api/settings",
        json={
            "stickyThreadsEnabled": False,
            "preferEarlierResetAccounts": False,
            "totpRequiredOnLogin": False,
            "apiKeyAuthEnabled": True,
        },
    )
    assert enable.status_code == 200

    created = await async_client.post(
        "/api/api-keys/",
        json={
            "name": "codex-visibility-enforced",
            "allowedModels": ["gpt-5.2", "gpt-5.3-codex"],
            "applyToCodexModel": True,
            "enforcedModel": "gpt-5.3-codex",
        },
    )
    assert created.status_code == 200
    key = created.json()["key"]

    resp = await async_client.get("/backend-api/codex/models", headers={"Authorization": f"Bearer {key}"})
    assert resp.status_code == 200

    entries = {entry["slug"]: entry for entry in resp.json()["models"]}
    assert {"gpt-5.2", "gpt-5.3-codex"}.issubset(entries)
    assert entries["gpt-5.2"]["visibility"] == "hide"
    assert entries["gpt-5.3-codex"]["visibility"] == "list"


@pytest.mark.asyncio
async def test_model_catalogs_canonicalize_enforced_model_alias(async_client):
    registry = get_model_registry()
    models = [
        _make_upstream_model(
            "gpt-5.2",
            raw={
                "shell_type": "shell_command",
                "visibility": "list",
            },
        ),
        _make_upstream_model(
            "gpt-5.4-mini",
            raw={
                "shell_type": "shell_command",
                "visibility": "hide",
            },
        ),
    ]
    await registry.update({"plus": models, "pro": models})

    enable = await async_client.put(
        "/api/settings",
        json={
            "stickyThreadsEnabled": False,
            "preferEarlierResetAccounts": False,
            "totpRequiredOnLogin": False,
            "apiKeyAuthEnabled": True,
        },
    )
    assert enable.status_code == 200

    created = await async_client.post(
        "/api/api-keys/",
        json={
            "name": "catalog-enforced-alias",
            "allowedModels": ["gpt-5.4-mini-high"],
            "applyToCodexModel": True,
            "enforcedModel": "gpt-5.4-mini-high",
        },
    )
    assert created.status_code == 200
    key = created.json()["key"]

    v1_resp = await async_client.get("/v1/models", headers={"Authorization": f"Bearer {key}"})
    assert v1_resp.status_code == 200
    assert [entry["id"] for entry in v1_resp.json()["data"]] == ["gpt-5.4-mini"]

    codex_resp = await async_client.get("/backend-api/codex/models", headers={"Authorization": f"Bearer {key}"})
    assert codex_resp.status_code == 200
    entries = {entry["slug"]: entry for entry in codex_resp.json()["models"]}
    assert {"gpt-5.2", "gpt-5.4-mini"}.issubset(entries)
    assert entries["gpt-5.2"]["visibility"] == "hide"
    assert entries["gpt-5.4-mini"]["visibility"] == "list"


@pytest.mark.asyncio
async def test_backend_codex_models_preserves_original_flow_without_allowlist(async_client):
    registry = get_model_registry()
    models = [
        _make_upstream_model(
            "gpt-5.2",
            raw={
                "shell_type": "shell_command",
                "visibility": "hide",
            },
        ),
        _make_upstream_model(
            "gpt-5.3-codex",
            raw={
                "shell_type": "shell_command",
                "visibility": "list",
            },
        ),
    ]
    await registry.update({"plus": models, "pro": models})

    enable = await async_client.put(
        "/api/settings",
        json={
            "stickyThreadsEnabled": False,
            "preferEarlierResetAccounts": False,
            "totpRequiredOnLogin": False,
            "apiKeyAuthEnabled": True,
        },
    )
    assert enable.status_code == 200

    created = await async_client.post(
        "/api/api-keys/",
        json={
            "name": "codex-visibility-no-allowlist",
            "applyToCodexModel": True,
        },
    )
    assert created.status_code == 200
    key = created.json()["key"]

    resp = await async_client.get("/backend-api/codex/models", headers={"Authorization": f"Bearer {key}"})
    assert resp.status_code == 200

    entries = {entry["slug"]: entry for entry in resp.json()["models"]}
    assert {"gpt-5.2", "gpt-5.3-codex"}.issubset(entries)
    assert entries["gpt-5.2"]["visibility"] == "hide"
    assert entries["gpt-5.3-codex"]["visibility"] == "list"


@pytest.mark.asyncio
async def test_backend_codex_models_keeps_supported_in_api_false_entries_out_of_data(async_client):
    registry = get_model_registry()
    models = [
        _make_upstream_model("gpt-5.2"),
        _make_upstream_model("gpt-5.3-codex"),
        _make_upstream_model(
            "gpt-5.3-codex-spark",
            supported_in_api=False,
            raw={
                "shell_type": "shell_command",
                "visibility": "list",
            },
        ),
    ]
    await registry.update({"plus": models, "pro": models})

    resp = await async_client.get("/backend-api/codex/models")
    assert resp.status_code == 200
    slugs = {m["slug"] for m in resp.json()["models"]}
    assert "gpt-5.2" in slugs
    assert "gpt-5.3-codex" in slugs
    assert "gpt-5.3-codex-spark" in slugs
    assert "gpt-5.3-codex-spark" not in {m["id"] for m in resp.json()["data"]}


@pytest.mark.asyncio
async def test_backend_codex_models_uses_bootstrap_models_when_registry_not_populated(async_client):
    registry = get_model_registry()
    registry._snapshot = None
    resp = await async_client.get("/backend-api/codex/models")
    assert resp.status_code == 200
    payload = resp.json()
    slugs = {item["slug"] for item in payload["models"]}
    assert slugs == BOOTSTRAP_MODEL_SLUGS
    data_ids = {item["id"] for item in payload["data"]}
    assert data_ids.issubset(BOOTSTRAP_MODEL_SLUGS)
    assert data_ids
    assert "gpt-5.5-pro" not in slugs
    assert all(not slug.startswith("gpt-image-") for slug in slugs)


@pytest.mark.asyncio
async def test_model_sets_are_consistent_across_api_endpoints(async_client):
    registry = get_model_registry()
    models = [
        _make_upstream_model("gpt-5.2"),
        _make_upstream_model("gpt-5.3-codex"),
        _make_upstream_model(
            "gpt-hidden",
            supported_in_api=False,
            raw={
                "shell_type": "internal",
                "visibility": "list",
            },
        ),
    ]
    await registry.update({"plus": models, "pro": models})

    dashboard = await async_client.get("/api/models")
    v1 = await async_client.get("/v1/models")
    codex = await async_client.get("/backend-api/codex/models")

    assert dashboard.status_code == 200
    assert v1.status_code == 200
    assert codex.status_code == 200

    dashboard_ids = {item["id"] for item in dashboard.json()["models"]}
    v1_ids = {item["id"] for item in v1.json()["data"]}
    codex_slugs = {item["slug"] for item in codex.json()["models"]}
    assert "gpt-hidden" not in dashboard_ids
    assert "gpt-hidden" not in v1_ids
    assert "gpt-hidden" not in codex_slugs
    assert dashboard_ids == v1_ids
    assert dashboard_ids.issubset(codex_slugs)


@pytest.mark.asyncio
async def test_model_context_window_override(async_client, monkeypatch):
    registry = get_model_registry()
    models = [
        _make_upstream_model(
            "gpt-5.4",
            raw={
                "shell_type": "shell_command",
                "visibility": "list",
                "availability_nux": None,
                "max_context_window": 272000,
                "auto_compact_token_limit": 244800,
            },
        )
    ]
    await registry.update({"pro": models})

    from app.core.config.settings import get_settings
    from app.modules.proxy import api as proxy_api_module

    original_settings = get_settings()
    patched = original_settings.model_copy(update={"model_context_window_overrides": {"gpt-5.4": 515000}})
    monkeypatch.setattr(proxy_api_module, "get_settings", lambda: patched)

    # /backend-api/codex/models
    resp = await async_client.get("/backend-api/codex/models")
    assert resp.status_code == 200
    entry = next(m for m in resp.json()["models"] if m["slug"] == "gpt-5.4")
    assert entry["context_window"] == 515000
    assert entry["max_context_window"] == 515000
    assert entry["auto_compact_token_limit"] == 463500

    # /v1/models
    resp_v1 = await async_client.get("/v1/models")
    assert resp_v1.status_code == 200
    v1_entry = next(m for m in resp_v1.json()["data"] if m["id"] == "gpt-5.4")
    metadata = v1_entry["metadata"]
    assert metadata["context_window"] == 515000
    assert metadata["input_context_window"] == 272000
    assert v1_entry["capabilities"]["context_length"] == 272000
    assert v1_entry["contextLength"] == 272000
    assert v1_entry["context_length"] == 272000


@pytest.mark.asyncio
async def test_model_context_window_no_override(async_client, monkeypatch):
    registry = get_model_registry()
    models = [_make_upstream_model("gpt-5.4")]
    await registry.update({"pro": models})

    from app.core.config.settings import get_settings
    from app.modules.proxy import api as proxy_api_module

    original_settings = get_settings()
    patched = original_settings.model_copy(update={"model_context_window_overrides": {}})
    monkeypatch.setattr(proxy_api_module, "get_settings", lambda: patched)

    resp = await async_client.get("/backend-api/codex/models")
    assert resp.status_code == 200
    entry = next(m for m in resp.json()["models"] if m["slug"] == "gpt-5.4")
    assert entry["context_window"] == 272000


def _raw_with_max_context_window(max_context_window: int) -> dict[str, JsonValue]:
    return {
        "shell_type": "shell_command",
        "visibility": "list",
        "max_context_window": max_context_window,
        "auto_compact_token_limit": None,
    }


@pytest.mark.asyncio
async def test_v1_models_reports_backend_context_window(async_client, monkeypatch):
    registry = get_model_registry()
    models = [
        _make_upstream_model("gpt-5.4", raw=_raw_with_max_context_window(1_000_000)),
        _make_upstream_model("gpt-5.5", raw=_raw_with_max_context_window(272_000)),
        _make_upstream_model("gpt-5.4-mini", raw=_raw_with_max_context_window(272_000)),
        _make_upstream_model("gpt-5.3-codex", raw=_raw_with_max_context_window(272_000)),
    ]
    await registry.update({"pro": models})

    from app.core.config.settings import get_settings
    from app.modules.proxy import api as proxy_api_module

    original_settings = get_settings()
    patched = original_settings.model_copy(update={"model_context_window_overrides": {}})
    monkeypatch.setattr(proxy_api_module, "get_settings", lambda: patched)

    resp_v1 = await async_client.get("/v1/models")
    assert resp_v1.status_code == 200
    metadata_by_id = {item["id"]: item["metadata"] for item in resp_v1.json()["data"]}

    for slug in ("gpt-5.4", "gpt-5.5", "gpt-5.4-mini", "gpt-5.3-codex"):
        metadata = metadata_by_id[slug]
        assert metadata["context_window"] == 272_000
        assert metadata["input_context_window"] == 272_000
        assert metadata["max_output_tokens"] == 128_000
        entry = next(item for item in resp_v1.json()["data"] if item["id"] == slug)
        assert entry["api_types"] == ["chat_completions"]
        assert entry["capabilities"]["context_length"] == 272_000
        assert entry["capabilities"]["max_output_tokens"] == 128_000
        assert entry["capabilities"]["supports_reasoning"] is True
        assert entry["capabilities"]["supportsImages"] is True
        assert entry["capabilities"]["supports_images"] is True
        assert entry["capabilities"]["supports_vision"] is True
        assert entry["capabilities"]["supports_tool_use"] is True
        assert entry["capabilities"]["supports_streaming"] is True
        assert entry["capabilities"]["output_modalities"] == ["text"]
        assert entry["contextLength"] == 272_000
        assert entry["context_length"] == 272_000
        assert entry["maxOutputTokens"] == 128_000
        assert entry["max_output_tokens"] == 128_000

    resp_codex = await async_client.get("/backend-api/codex/models")
    assert resp_codex.status_code == 200
    codex_by_slug = {item["slug"]: item for item in resp_codex.json()["models"]}
    assert codex_by_slug["gpt-5.4"]["context_window"] == 272_000
    assert codex_by_slug["gpt-5.4"]["max_context_window"] == 1_000_000
    assert codex_by_slug["gpt-5.5"]["context_window"] == 272_000
    assert codex_by_slug["gpt-5.5"]["max_context_window"] == 272_000


@pytest.mark.asyncio
@pytest.mark.parametrize("model_slug", ["gpt-6-sol", "gpt-6.1-terra"])
async def test_v1_models_prefers_raw_max_output_tokens_over_slug_fallback(async_client, model_slug):
    registry = get_model_registry()
    raw = _raw_with_max_context_window(872_000)
    raw["max_output_tokens"] = 96_000
    await registry.update({"pro": [_make_upstream_model(model_slug, raw=raw)]})

    resp = await async_client.get("/v1/models")

    assert resp.status_code == 200
    entry = next(item for item in resp.json()["data"] if item["id"] == model_slug)
    assert entry["metadata"]["max_output_tokens"] == 96_000
    assert entry["capabilities"]["max_output_tokens"] == 96_000
    assert entry["maxOutputTokens"] == 96_000
    assert entry["max_output_tokens"] == 96_000


@pytest.mark.asyncio
@pytest.mark.parametrize("invalid", [0, -1, True, "96000", None])
async def test_v1_models_ignores_invalid_raw_max_output_tokens(async_client, invalid):
    registry = get_model_registry()
    raw = _raw_with_max_context_window(872_000)
    raw["max_output_tokens"] = invalid
    await registry.update({"pro": [_make_upstream_model("gpt-6-sol", raw=raw)]})

    resp = await async_client.get("/v1/models")

    assert resp.status_code == 200
    entry = next(item for item in resp.json()["data"] if item["id"] == "gpt-6-sol")
    assert entry["metadata"]["max_output_tokens"] == 128_000
    assert entry["max_output_tokens"] == 128_000


@pytest.mark.asyncio
async def test_v1_models_exposes_speed_tier_metadata(async_client):
    registry = get_model_registry()
    models = [
        _make_upstream_model(
            "gpt-5.5",
            raw={
                "additional_speed_tiers": ["fast"],
                "default_service_tier": "priority",
                "service_tiers": [
                    {
                        "id": "priority",
                        "name": "Fast",
                        "description": "1.5x speed, increased usage",
                    }
                ],
            },
        )
    ]
    await registry.update({"pro": models})

    resp = await async_client.get("/v1/models")
    assert resp.status_code == 200
    entry = next(item for item in resp.json()["data"] if item["id"] == "gpt-5.5")
    metadata = entry["metadata"]

    assert metadata["additional_speed_tiers"] == ["fast"]
    assert metadata["default_service_tier"] == "priority"
    assert metadata["service_tiers"] == [
        {
            "id": "priority",
            "name": "Fast",
            "description": "1.5x speed, increased usage",
        }
    ]


@pytest.mark.asyncio
async def test_v1_models_omits_speed_tier_metadata_when_upstream_omits_it(async_client):
    registry = get_model_registry()
    models = [_make_upstream_model("gpt-5.5")]
    await registry.update({"pro": models})

    resp = await async_client.get("/v1/models")
    assert resp.status_code == 200
    entry = next(item for item in resp.json()["data"] if item["id"] == "gpt-5.5")
    metadata = entry["metadata"]

    assert "additional_speed_tiers" not in metadata
    assert "default_service_tier" not in metadata
    assert "service_tiers" not in metadata


@pytest.mark.asyncio
async def test_v1_models_does_not_promote_raw_max_context_window(async_client):
    registry = get_model_registry()
    models = [_make_upstream_model("gpt-custom", raw=_raw_with_max_context_window(900_000))]
    await registry.update({"pro": models})

    resp = await async_client.get("/v1/models")
    assert resp.status_code == 200
    entry = next(item for item in resp.json()["data"] if item["id"] == "gpt-custom")

    assert entry["metadata"]["context_window"] == 272_000
    assert entry["metadata"]["input_context_window"] == 272_000
    assert entry["metadata"].get("max_output_tokens") is None
