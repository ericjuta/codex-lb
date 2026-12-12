from __future__ import annotations

import time
from dataclasses import replace

import pytest

from app.core.openai.model_registry import ModelRegistry, ReasoningLevel, UpstreamModel

pytestmark = pytest.mark.unit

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

EXPECTED_GPT6_MODEL_PLANS = {
    "business",
    "edu",
    "edu_plus",
    "edu_pro",
    "education",
    "ent26",
    "enterprise",
    "enterprise_cbp_automation",
    "enterprise_cbp_trial",
    "enterprise_cbp_usage_based",
    "finserv",
    "free",
    "free_workspace",
    "go",
    "hc",
    "k12",
    "plus",
    "pro",
    "prolite",
    "promax",
    "quorum",
    "sci",
    "self_serve_business_prolite",
    "self_serve_business_usage_based",
    "team",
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


def _model(slug: str) -> UpstreamModel:
    return UpstreamModel(
        slug=slug,
        display_name=slug,
        description=f"Model {slug}",
        context_window=128000,
        input_modalities=("text",),
        supported_reasoning_levels=(ReasoningLevel(effort="medium", description="balanced"),),
        default_reasoning_level="medium",
        supports_reasoning_summaries=False,
        support_verbosity=False,
        default_verbosity=None,
        prefer_websockets=False,
        supports_parallel_tool_calls=True,
        supported_in_api=True,
        minimal_client_version=None,
        priority=0,
        available_in_plans=frozenset(),
        raw={},
    )


def _model_with_support(slug: str, *, supported_in_api: bool) -> UpstreamModel:
    return replace(_model(slug), supported_in_api=supported_in_api)


@pytest.mark.asyncio
async def test_initial_snapshot_is_none():
    registry = ModelRegistry(ttl_seconds=60.0)
    assert registry.get_snapshot() is None


@pytest.mark.asyncio
async def test_plan_types_for_model_returns_none_when_uninitialized():
    registry = ModelRegistry(ttl_seconds=60.0)
    result = registry.plan_types_for_model("some-model")
    assert result is None


def test_plan_types_for_model_uses_bootstrap_when_uninitialized():
    registry = ModelRegistry(ttl_seconds=60.0)

    assert registry.plan_types_for_model("gpt-5.4") == EXPECTED_CORE_MODEL_PLANS
    assert registry.plan_types_for_model("GPT-5.4") == EXPECTED_CORE_MODEL_PLANS


@pytest.mark.asyncio
async def test_plan_types_for_model_returns_empty_for_unknown_model():
    registry = ModelRegistry(ttl_seconds=60.0)
    await registry.update({"plus": [_model("model-a")]})
    result = registry.plan_types_for_model("unknown-model")
    assert result == frozenset()


@pytest.mark.asyncio
async def test_plan_types_for_model_returns_plans():
    registry = ModelRegistry(ttl_seconds=60.0)
    await registry.update(
        {
            "plus": [_model("model-a"), _model("model-b")],
            "pro": [_model("model-a"), _model("model-c")],
        }
    )

    assert registry.plan_types_for_model("model-a") == frozenset({"plus", "pro"})
    assert registry.plan_types_for_model("model-b") == frozenset({"plus"})
    assert registry.plan_types_for_model("model-c") == frozenset({"pro"})


@pytest.mark.parametrize("model_slug", ["gpt-5.5", "gpt-5.3-codex-spark", "gpt-6.1-terra"])
@pytest.mark.asyncio
async def test_plan_types_for_bootstrap_model_uses_live_snapshot_after_refresh(model_slug: str):
    registry = ModelRegistry(ttl_seconds=60.0)
    await registry.update({"team": [_model(model_slug)]})

    plans = registry.plan_types_for_model(model_slug)

    assert plans == frozenset({"team"})


@pytest.mark.asyncio
async def test_prefers_websockets_uses_snapshot_value():
    registry = ModelRegistry(ttl_seconds=60.0)
    preferred = replace(_model("model-ws"), prefer_websockets=True)
    await registry.update({"plus": [preferred]})

    assert registry.prefers_websockets("model-ws") is True
    assert registry.prefers_websockets("unknown-model") is False


@pytest.mark.asyncio
async def test_prefers_websockets_does_not_use_bootstrap_after_snapshot():
    registry = ModelRegistry(ttl_seconds=60.0)
    await registry.update({"plus": [_model("model-http")]})

    assert registry.prefers_websockets("gpt-5.3-codex-spark") is False


def test_prefers_websockets_uses_bootstrap_fallback_when_uninitialized():
    registry = ModelRegistry(ttl_seconds=60.0)

    assert registry.prefers_websockets("gpt-5.6-sol") is True
    assert registry.prefers_websockets("gpt-5.6-terra") is True
    assert registry.prefers_websockets("gpt-5.6-luna") is True
    assert registry.prefers_websockets("gpt-6.1-terra") is True
    assert registry.prefers_websockets("gpt-6-astra") is True
    assert registry.prefers_websockets("gpt-6-sol") is True
    assert registry.prefers_websockets("gpt-6-luna") is True
    assert registry.prefers_websockets("gpt-6-future") is True
    assert registry.prefers_websockets("gpt-5.4") is True
    assert registry.prefers_websockets("gpt-5.4-2026") is True
    assert registry.prefers_websockets("gpt-5.3-codex") is True
    assert registry.prefers_websockets("gpt-5.3-codex-spark") is True
    assert registry.prefers_websockets("gpt-5.4-mini") is True
    assert registry.prefers_websockets("gpt-5.2") is True
    assert registry.prefers_websockets("gpt-5.1") is False


def _service_tier_ids(model: UpstreamModel) -> list[str]:
    tiers = model.raw["service_tiers"]
    assert isinstance(tiers, list)
    ids: list[str] = []
    for tier in tiers:
        assert isinstance(tier, dict)
        tier_id = tier["id"]
        assert isinstance(tier_id, str)
        ids.append(tier_id)
    return ids


def test_bootstrap_gpt_6_2_models_match_live_catalog_capture():
    registry = ModelRegistry(ttl_seconds=60.0)
    models = registry.get_models_with_fallback()
    expected_plans = (EXPECTED_GPT6_MODEL_PLANS - {"free", "free_workspace", "k12"}) | {
        "hc_consumption",
        "law",
        "rosalind_academic",
    }

    sol = models["gpt-6.2-sol"]
    assert sol.display_name == "GPT-6.2-Sol"
    assert sol.context_window == 500_000
    assert sol.priority == 1
    assert sol.input_modalities == ("text", "image", "audio")
    assert _service_tier_ids(sol) == ["priority", "ultrafast"]
    assert sol.raw["additional_speed_tiers"] == ["fast", "ultrafast"]

    astra = models["gpt-6.2-astra"]
    assert astra.display_name == "GPT-6.2-Astra"
    assert astra.context_window == 272_000
    assert astra.priority == 2
    assert astra.input_modalities == ("text", "image")
    assert _service_tier_ids(astra) == ["priority"]

    for model in (sol, astra):
        assert model.default_reasoning_level == "low"
        assert model.supported_reasoning_levels[-1].effort == "ultra"
        assert model.raw["max_context_window"] == 872_000
        assert model.raw["default_service_tier"] is None
        assert model.raw["multi_agent_reasoning_effort"] == "xhigh"
        assert model.available_in_plans == expected_plans
        assert registry.prefers_websockets(model.slug) is True


def test_bootstrap_astra_63_matches_codex_catalog():
    models = ModelRegistry(ttl_seconds=60.0).get_models_with_fallback()
    astra = models["gpt-6.3-astra"]
    assert astra.context_window == 272_000
    assert astra.raw["max_context_window"] == 872_000
    assert astra.default_reasoning_level == "medium"
    assert astra.priority == 1
    assert astra.input_modalities == ("text", "image", "audio")
    assert astra.available_in_plans == models["gpt-6.2-astra"].available_in_plans
    assert astra.prefer_websockets is True
    assert _service_tier_ids(astra) == ["priority"]


def test_bootstrap_models_include_representative_upstream_metadata():
    registry = ModelRegistry(ttl_seconds=60.0)
    models = registry.get_models_with_fallback()

    assert set(models) == set(EXPECTED_BOOTSTRAP_MINIMAL_CLIENT_VERSIONS)
    for slug, expected_version in EXPECTED_BOOTSTRAP_MINIMAL_CLIENT_VERSIONS.items():
        assert models[slug].minimal_client_version == expected_version

    terra = models["gpt-6.1-terra"]
    assert terra.display_name == "GPT-6.1 Terra"
    assert terra.description == "GPT-6.1 Terra Codex model."
    assert terra.context_window == 500_000
    assert terra.raw["max_context_window"] == 872_000
    assert terra.priority == 3
    assert terra.prefer_websockets is True
    assert terra.supported_in_api is True
    assert terra.input_modalities == ("text", "image")
    assert terra.default_reasoning_level == "low"
    assert [level.effort for level in terra.supported_reasoning_levels] == [
        "low",
        "medium",
        "high",
        "xhigh",
        "max",
        "ultra",
    ]
    assert terra.raw["tool_mode"] == "code_mode_only"
    assert terra.raw["multi_agent_version"] == "v2"
    assert terra.raw["multi_agent_reasoning_effort"] == "xhigh"
    assert terra.raw["use_responses_lite"] is True
    assert terra.raw["supports_reasoning_effort_updates"] is True
    assert terra.raw["experimental_supported_tools"] == ["send_user_message_async", "clock"]
    assert terra.raw["node_repl_auto_review_required"] is True
    assert terra.raw["guardian"] is None
    assert terra.raw["allow_only_codex_cloud_agent_orchestrator"] is False
    assert terra.raw["allow_only_chatgpt_workspace_executor"] is False
    assert terra.raw["supports_experimental_context"] is False
    assert terra.raw["available_access_programs"] == {"cyber": ["standard"]}
    assert terra.raw["default_service_tier"] is None
    assert terra.raw["service_tiers"] == [{"id": "priority", "name": "Fast", "description": "1.5x speed"}]
    assert terra.raw["additional_speed_tiers"] == ["fast"]
    assert terra.available_in_plans == EXPECTED_GPT6_MODEL_PLANS | {
        "hc_consumption",
        "law",
        "rosalind_academic",
    }
    assert registry.plan_types_for_model("gpt-6.1-terra") == terra.available_in_plans

    astra = models["gpt-6-astra"]
    assert astra.display_name == "GPT-6-Astra"
    assert astra.description == "Our most capable model for complex, demanding work."
    assert astra.context_window == 272_000
    assert astra.raw["max_context_window"] == 872_000
    assert astra.priority == 1
    assert astra.prefer_websockets is True
    assert astra.default_reasoning_level == "medium"
    assert [level.effort for level in astra.supported_reasoning_levels] == [
        "low",
        "medium",
        "high",
        "xhigh",
        "max",
        "ultra",
    ]
    assert astra.raw["tool_mode"] == "code_mode_only"
    assert astra.raw["multi_agent_version"] == "v2"
    assert astra.raw["multi_agent_reasoning_effort"] == "xhigh"
    assert astra.raw["use_responses_lite"] is True
    assert astra.raw["apply_patch_tool_type"] == "freeform"
    assert astra.raw["web_search_tool_type"] == "text_and_image"
    assert astra.raw["supports_image_detail_original"] is True
    assert astra.raw["truncation_policy"] == {"mode": "tokens", "limit": 10_000}
    assert astra.raw["experimental_supported_tools"] == ["send_user_message_async", "clock"]
    assert astra.raw["include_skills_usage_instructions"] is False
    assert astra.raw["include_apps_usage_instructions"] is False
    assert astra.raw["include_plugin_usage_instructions"] is False
    assert astra.raw["node_repl_auto_review_required"] is True
    assert astra.raw["node_repl_disabled"] is False
    assert astra.raw["requires_sandboxed_review"] is False
    assert astra.raw["auto_review_model_override"] is None
    assert astra.raw["model_specialty"] is None
    assert astra.raw["auto_compact_token_limit"] is None
    assert astra.raw["comp_hash"] == "3000"
    assert astra.raw["default_reasoning_summary"] == "none"
    assert astra.raw["shell_type"] == "shell_command"
    assert astra.raw["availability_nux"] is None
    assert astra.raw["upgrade"] is None
    assert astra.raw["supports_search_tool"] is True
    assert astra.raw["default_service_tier"] == "priority"
    assert astra.raw["service_tiers"] == [
        {"id": "priority", "name": "Fast", "description": "2x speed, increased usage"}
    ]
    assert astra.raw["additional_speed_tiers"] == ["fast"]
    assert astra.raw["supports_reasoning_summary_parameter"] is True
    assert astra.available_in_plans == EXPECTED_GPT6_MODEL_PLANS

    sol = models["gpt-6-sol"]
    luna = models["gpt-6-luna"]
    assert sol.display_name == "GPT-6-Sol"
    assert sol.description == "Workhorse model for coding and everyday work."
    assert sol.priority == 2
    assert luna.display_name == "GPT-6-Luna"
    assert luna.description == "Fast and affordable model for easier tasks."
    assert luna.priority == 3
    assert [level.effort for level in sol.supported_reasoning_levels] == [
        "low",
        "medium",
        "high",
        "xhigh",
        "max",
        "ultra",
    ]
    assert [level.effort for level in luna.supported_reasoning_levels] == ["low", "medium", "high", "xhigh", "max"]
    assert sol.raw["node_repl_auto_review_required"] is True
    assert luna.raw["node_repl_auto_review_required"] is False
    for model in (sol, luna):
        assert model.context_window == 272_000
        assert model.raw["max_context_window"] == 872_000
        assert model.prefer_websockets is True
        assert model.default_reasoning_level == "medium"
        assert model.raw["tool_mode"] == "code_mode_only"
        assert model.raw["multi_agent_version"] == "v2"
        assert model.raw["multi_agent_reasoning_effort"] is None
        assert model.raw["use_responses_lite"] is True
        assert model.raw["experimental_supported_tools"] == ["send_user_message_async", "clock"]
        assert model.raw["default_service_tier"] is None
        assert model.raw["service_tiers"] == [{"id": "priority", "name": "Fast", "description": "1.5x speed"}]
        assert model.raw["additional_speed_tiers"] == ["fast"]
        assert model.available_in_plans == EXPECTED_GPT6_MODEL_PLANS

    for slug in ("gpt-5.6-sol", "gpt-5.6-terra", "gpt-5.6-luna"):
        model = models[slug]
        assert model.context_window == 372_000
        assert model.raw["max_context_window"] == 372_000
        assert model.available_in_plans == (EXPECTED_CORE_MODEL_PLANS - {"self_serve_business_prolite"}) | {
            "free",
            "free_workspace",
            "k12",
        }

    gpt54 = models["gpt-5.4"]
    assert gpt54.minimal_client_version == "0.98.0"
    assert gpt54.raw["max_context_window"] == 1_000_000
    assert gpt54.available_in_plans == EXPECTED_CORE_MODEL_PLANS

    mini = models["gpt-5.4-mini"]
    assert mini.prefer_websockets is True
    assert mini.default_verbosity == "medium"
    assert mini.minimal_client_version == "0.98.0"
    assert {level.effort for level in mini.supported_reasoning_levels} == {"low", "medium", "high", "xhigh"}

    spark = models["gpt-5.3-codex-spark"]
    assert spark.context_window == 128_000
    assert spark.input_modalities == ("text",)
    assert spark.default_reasoning_level == "high"
    assert spark.supported_in_api is True
    assert spark.minimal_client_version == "0.100.0"

    auto_review = models["codex-auto-review"]
    assert auto_review.raw["visibility"] == "hide"
    assert auto_review.raw["shell_type"] == "shell_command"
    assert auto_review.raw["max_context_window"] == 1_000_000
    assert auto_review.minimal_client_version == "0.98.0"
    assert auto_review.available_in_plans == EXPECTED_CORE_MODEL_PLANS
    assert models["gpt-5.3-codex"].available_in_plans == EXPECTED_CORE_MODEL_PLANS


@pytest.mark.asyncio
async def test_update_merges_models_across_plans():
    registry = ModelRegistry(ttl_seconds=60.0)
    await registry.update(
        {
            "plus": [_model("shared"), _model("plus-only")],
            "pro": [_model("shared"), _model("pro-only")],
        }
    )

    snapshot = registry.get_snapshot()
    assert snapshot is not None
    assert set(snapshot.models.keys()) == {"shared", "plus-only", "pro-only"}
    assert snapshot.plan_models["plus"] == frozenset({"shared", "plus-only"})
    assert snapshot.plan_models["pro"] == frozenset({"shared", "pro-only"})


@pytest.mark.asyncio
async def test_update_unions_service_tiers_across_plans():
    # Issue #1100: an account/plan without Fast entitlement returns empty
    # service-tier metadata for a shared slug. Last-writer-wins would let that
    # empty list erase Fast from the shared catalog; the merge must union it so
    # Fast stays visible while any account supports it.
    fast = replace(
        _model("gpt-5.5"),
        raw={
            "service_tiers": [{"slug": "fast"}, {"slug": "default"}],
            "additional_speed_tiers": ["fast"],
            "default_service_tier": "fast",
        },
    )
    no_fast = replace(
        _model("gpt-5.5"),
        raw={"service_tiers": [], "additional_speed_tiers": []},
    )

    registry = ModelRegistry(ttl_seconds=60.0)
    # "pro" (Fast) first, "plus" (no Fast) last so last-writer-wins would drop Fast.
    await registry.update({"pro": [fast], "plus": [no_fast]})

    snapshot = registry.get_snapshot()
    assert snapshot is not None
    merged = snapshot.models["gpt-5.5"]
    service_tiers = merged.raw["service_tiers"]
    speed_tiers = merged.raw["additional_speed_tiers"]
    assert isinstance(service_tiers, list)
    assert isinstance(speed_tiers, list)
    tier_slugs = {entry["slug"] for entry in service_tiers if isinstance(entry, dict)}
    assert "fast" in tier_slugs
    assert "fast" in speed_tiers
    assert merged.raw["default_service_tier"] == "fast"


@pytest.mark.asyncio
async def test_update_preserves_non_default_service_tier_default():
    fast = replace(
        _model("gpt-5.5"),
        raw={
            "service_tiers": [{"slug": "fast"}, {"slug": "default"}],
            "additional_speed_tiers": ["fast"],
            "default_service_tier": "fast",
        },
    )
    default_only = replace(
        _model("gpt-5.5"),
        raw={
            "service_tiers": [{"slug": "default"}],
            "additional_speed_tiers": [],
            "default_service_tier": "default",
        },
    )

    registry = ModelRegistry(ttl_seconds=60.0)
    await registry.update({"pro": [fast], "plus": [default_only]})

    snapshot = registry.get_snapshot()
    assert snapshot is not None
    merged = snapshot.models["gpt-5.5"]
    assert merged.raw["default_service_tier"] == "fast"


@pytest.mark.asyncio
async def test_plan_types_for_model_service_tier_tracks_tier_plans():
    fast = replace(
        _model("gpt-5.5"),
        raw={
            "service_tiers": [{"id": "priority", "name": "Fast"}],
            "additional_speed_tiers": ["fast"],
            "default_service_tier": "priority",
        },
    )
    no_fast = replace(
        _model("gpt-5.5"),
        raw={
            "service_tiers": [{"slug": "default"}],
            "additional_speed_tiers": [],
            "default_service_tier": "default",
        },
    )

    registry = ModelRegistry(ttl_seconds=60.0)
    await registry.update({"pro": [fast], "plus": [no_fast]})

    model_plans = registry.plan_types_for_model("gpt-5.5")
    assert model_plans is not None
    assert {"pro", "plus"}.issubset(model_plans)
    assert registry.plan_types_for_model_service_tier("gpt-5.5", "priority") == frozenset({"pro"})
    assert registry.plan_types_for_model_service_tier("gpt-5.5", "fast") == frozenset({"pro"})
    assert registry.plan_types_for_model_service_tier("gpt-5.5", "default") == frozenset({"plus"})


@pytest.mark.asyncio
async def test_account_ids_for_model_service_tier_tracks_account_catalogs():
    fast = replace(
        _model("gpt-5.5"),
        raw={"service_tiers": [{"slug": "fast"}], "additional_speed_tiers": ["fast"]},
    )
    no_fast = replace(_model("gpt-5.5"), raw={"service_tiers": [{"slug": "default"}]})

    registry = ModelRegistry(ttl_seconds=60.0)
    await registry.update(
        {"pro": [fast]},
        per_account_results={
            "account-fast": ("pro", [fast]),
            "account-default": ("pro", [no_fast]),
        },
    )

    assert registry.account_ids_for_model_service_tier("gpt-5.5", "priority") == frozenset({"account-fast"})
    assert registry.account_ids_for_model_service_tier("gpt-5.5", "fast") == frozenset({"account-fast"})
    assert registry.account_ids_for_model_service_tier("gpt-5.5", "default") == frozenset({"account-default"})


@pytest.mark.asyncio
async def test_account_ids_for_model_service_tier_preserves_missing_active_accounts():
    fast = replace(_model("gpt-5.5"), raw={"service_tiers": [{"slug": "fast"}], "additional_speed_tiers": ["fast"]})
    no_fast = replace(_model("gpt-5.5"), raw={"service_tiers": [{"slug": "default"}]})

    registry = ModelRegistry(ttl_seconds=60.0)
    await registry.update(
        {"pro": [fast]},
        per_account_results={
            "account-fast": ("pro", [fast]),
            "account-default": ("pro", [no_fast]),
        },
        active_account_plans={"account-fast": "pro", "account-default": "pro"},
    )

    await registry.update(
        {"pro": [no_fast]},
        per_account_results={"account-default": ("pro", [no_fast])},
        active_account_plans={"account-fast": "pro", "account-default": "pro"},
    )

    assert registry.account_ids_for_model_service_tier("gpt-5.5", "priority") == frozenset({"account-fast"})
    assert registry.account_ids_for_model_service_tier("gpt-5.5", "default") == frozenset({"account-default"})


@pytest.mark.asyncio
async def test_update_does_not_duplicate_shared_service_tiers():
    # Two accounts that both support Fast must not produce duplicate tier entries.
    fast = replace(
        _model("gpt-5.5"),
        raw={"service_tiers": [{"slug": "fast"}], "additional_speed_tiers": ["fast"]},
    )
    priority = replace(
        _model("gpt-5.5"),
        raw={"service_tiers": [{"id": "priority", "name": "Fast"}], "additional_speed_tiers": ["priority"]},
    )
    registry = ModelRegistry(ttl_seconds=60.0)
    await registry.update({"pro": [fast], "plus": [priority]})

    snapshot = registry.get_snapshot()
    assert snapshot is not None
    merged = snapshot.models["gpt-5.5"]
    assert merged.raw["service_tiers"] == [{"id": "priority", "name": "Fast"}]
    assert merged.raw["additional_speed_tiers"] == ["priority"]


@pytest.mark.asyncio
async def test_partial_update_preserves_stale_plans():
    registry = ModelRegistry(ttl_seconds=60.0)

    # First full update with both plans
    await registry.update(
        {
            "plus": [_model("shared"), _model("plus-only")],
            "pro": [_model("shared"), _model("pro-only")],
        }
    )

    # Partial update: only plus succeeds, pro fails (not in per_plan_results)
    await registry.update(
        {
            "plus": [_model("shared"), _model("plus-new")],
        }
    )

    snapshot = registry.get_snapshot()
    assert snapshot is not None

    # pro-only should be preserved from previous snapshot
    assert "pro-only" in snapshot.models
    assert "pro" in snapshot.model_plans.get("pro-only", frozenset())

    # plus-only should be gone (not in new plus results)
    assert "plus-only" not in snapshot.models

    # plus-new should be present
    assert "plus-new" in snapshot.models
    assert "plus" in snapshot.model_plans["plus-new"]


def test_needs_refresh_true_initially():
    registry = ModelRegistry(ttl_seconds=60.0)
    assert registry.needs_refresh() is True


@pytest.mark.asyncio
async def test_needs_refresh_false_after_update():
    registry = ModelRegistry(ttl_seconds=60.0)
    await registry.update({"plus": [_model("a")]})
    assert registry.needs_refresh() is False


@pytest.mark.asyncio
async def test_needs_refresh_true_after_ttl(monkeypatch):
    registry = ModelRegistry(ttl_seconds=1.0)
    await registry.update({"plus": [_model("a")]})
    assert registry.needs_refresh() is False

    # Simulate time passage by adjusting fetched_at
    snapshot = registry.get_snapshot()
    assert snapshot is not None
    snapshot.fetched_at = time.monotonic() - 2.0
    assert registry.needs_refresh() is True


@pytest.mark.asyncio
async def test_empty_update_is_noop():
    registry = ModelRegistry(ttl_seconds=60.0)
    await registry.update({})
    assert registry.get_snapshot() is None


def test_ttl_must_be_positive():
    with pytest.raises(ValueError, match="positive"):
        ModelRegistry(ttl_seconds=0)
    with pytest.raises(ValueError, match="positive"):
        ModelRegistry(ttl_seconds=-1.0)


def test_is_public_model_requires_supported_in_api_true():
    from app.core.openai.model_registry import is_public_model

    public = _model_with_support("model-public", supported_in_api=True)
    hidden = _model_with_support("model-hidden", supported_in_api=False)

    assert is_public_model(public, None)
    assert not is_public_model(hidden, None)
    assert not is_public_model(hidden, {"model-hidden", "model-public"})


@pytest.mark.asyncio
async def test_plan_models_reverse_index():
    registry = ModelRegistry(ttl_seconds=60.0)
    await registry.update(
        {
            "plus": [_model("a"), _model("b")],
            "pro": [_model("b"), _model("c")],
        }
    )

    snapshot = registry.get_snapshot()
    assert snapshot is not None
    assert snapshot.plan_models["plus"] == frozenset({"a", "b"})
    assert snapshot.plan_models["pro"] == frozenset({"b", "c"})
