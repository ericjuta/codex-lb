from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core.openai.models import ResponseUsage, ResponseUsageDetails
from app.core.usage.pricing import (
    DEFAULT_MODEL_ALIASES,
    DEFAULT_PRICING_MODELS,
    CostItem,
    ModelPrice,
    UsageTokens,
    calculate_cost_breakdown_from_usage,
    calculate_cost_from_usage,
    calculate_cost_microdollars_from_usage,
    calculate_costs,
    get_pricing_for_model,
    resolve_model_alias,
)

pytestmark = pytest.mark.unit


def test_resolve_model_alias_longest_match():
    aliases = {
        "gpt-5*": "gpt-5",
        "gpt-5.1-codex*": "gpt-5.1-codex",
        "gpt-5.1-codex-max*": "gpt-5.1-codex-max",
    }
    assert resolve_model_alias("gpt-5.1-codex-max-2025", aliases) == "gpt-5.1-codex-max"


def test_get_pricing_for_model_alias():
    result = get_pricing_for_model("gpt-5.1-codex-mini-2025", DEFAULT_PRICING_MODELS, DEFAULT_MODEL_ALIASES)
    assert result is not None
    model, price = result
    assert model == "gpt-5.1-codex-mini"
    assert price.output_per_1m == 2.0


def test_get_pricing_for_model_gpt_5_3_alias():
    result = get_pricing_for_model("gpt-5.3-codex-2026", DEFAULT_PRICING_MODELS, DEFAULT_MODEL_ALIASES)
    assert result is not None
    model, _ = result
    assert model == "gpt-5.3-codex"


def test_get_pricing_for_model_gpt_5_3_chat_alias():
    result = get_pricing_for_model("gpt-5.3-chat-latest", DEFAULT_PRICING_MODELS, DEFAULT_MODEL_ALIASES)
    assert result is not None
    model, _ = result
    assert model == "gpt-5.3-chat-latest"


def test_get_pricing_for_model_gpt_5_3_plain_alias():
    result = get_pricing_for_model("gpt-5.3-2026-01-01", DEFAULT_PRICING_MODELS, DEFAULT_MODEL_ALIASES)
    assert result is not None
    model, _ = result
    assert model == "gpt-5.3"


def test_get_pricing_for_model_gpt_5_4_alias():
    result = get_pricing_for_model("gpt-5.4-2026", DEFAULT_PRICING_MODELS, DEFAULT_MODEL_ALIASES)
    assert result is not None
    model, _ = result
    assert model == "gpt-5.4"


@pytest.mark.parametrize(
    ("requested_model", "canonical_model"),
    [
        ("gpt-6.3-astra-2026-12-10", "gpt-6.3-astra"),
        ("gpt-6.2-astra-2026-11-10", "gpt-6.2-astra"),
        ("gpt-6.2-sol-2026-11-10", "gpt-6.2-sol"),
        ("gpt-6.1-sol", "gpt-6.1-sol"),
        ("gpt-6-astra-law", "gpt-6-astra-law"),
        ("gpt-6-cyber", "gpt-6-cyber"),
        ("gpt-6-rosalind", "gpt-6-rosalind"),
        ("gpt-5.6-cyber", "gpt-5.6-cyber"),
        ("gpt-5.5-cyber-preview", "gpt-5.5-cyber"),
        ("gpt-rosalind-research", "gpt-rosalind-research"),
        ("gpt-6.1-terra", "gpt-6.1-terra"),
        ("gpt-6.1-terra-2026-10-27", "gpt-6.1-terra"),
        ("gpt-6", "gpt-6-astra"),
        ("gpt-6-astra", "gpt-6-astra"),
        ("gpt-6-astra-2026-09-05", "gpt-6-astra"),
        ("gpt-6-sol", "gpt-6-sol"),
        ("gpt-6-sol-2026-09-20", "gpt-6-sol"),
        ("gpt-6-luna", "gpt-6-luna"),
        ("gpt-6-luna-2026-09-20", "gpt-6-luna"),
        ("gpt-5.6", "gpt-5.6-sol"),
        ("gpt-5.6-sol", "gpt-5.6-sol"),
        ("gpt-5.6-sol-2026-07-13", "gpt-5.6-sol"),
        ("gpt-5.6-terra", "gpt-5.6-terra"),
        ("gpt-5.6-terra-2026-07-13", "gpt-5.6-terra"),
        ("gpt-5.6-luna", "gpt-5.6-luna"),
        ("gpt-5.6-luna-2026-07-13", "gpt-5.6-luna"),
    ],
)
def test_get_pricing_for_model_gpt_family_aliases(requested_model: str, canonical_model: str) -> None:
    result = get_pricing_for_model(requested_model, DEFAULT_PRICING_MODELS, DEFAULT_MODEL_ALIASES)

    assert result == (canonical_model, DEFAULT_PRICING_MODELS[canonical_model])


def test_get_pricing_for_model_gpt_5_4_mini_alias():
    result = get_pricing_for_model("gpt-5.4-mini-2026-03-17", DEFAULT_PRICING_MODELS, DEFAULT_MODEL_ALIASES)
    assert result is not None
    model, price = result
    assert model == "gpt-5.4-mini"
    assert price.input_per_1m == 0.75
    assert price.cached_input_per_1m == 0.075
    assert price.output_per_1m == 4.5


def test_get_pricing_for_model_gpt_5_4_nano_alias():
    result = get_pricing_for_model("gpt-5.4-nano-2026-03-17", DEFAULT_PRICING_MODELS, DEFAULT_MODEL_ALIASES)
    assert result is not None
    model, price = result
    assert model == "gpt-5.4-nano"
    assert price.input_per_1m == 0.20
    assert price.cached_input_per_1m == 0.02
    assert price.output_per_1m == 1.25


def test_get_pricing_for_model_gpt_5_2_codex_alias():
    result = get_pricing_for_model("gpt-5.2-codex-2026-03-17", DEFAULT_PRICING_MODELS, DEFAULT_MODEL_ALIASES)
    assert result is not None
    model, _ = result
    assert model == "gpt-5.2-codex"


def test_get_pricing_for_model_gpt_5_2_chat_latest_alias():
    result = get_pricing_for_model("gpt-5.2-chat-latest", DEFAULT_PRICING_MODELS, DEFAULT_MODEL_ALIASES)
    assert result is not None
    model, _ = result
    assert model == "gpt-5.2-chat-latest"


def test_calculate_cost_from_usage_cached_tokens():
    usage = ResponseUsage(
        input_tokens=1000,
        output_tokens=500,
        input_tokens_details=ResponseUsageDetails(cached_tokens=200),
    )
    price = ModelPrice(input_per_1m=2.0, cached_input_per_1m=0.5, output_per_1m=4.0)
    cost = calculate_cost_from_usage(usage, price)
    expected = (800 / 1_000_000) * 2.0 + (200 / 1_000_000) * 0.5 + (500 / 1_000_000) * 4.0
    assert cost == pytest.approx(expected)


def test_cache_writes_replace_uncached_input_in_cost_breakdown():
    usage = ResponseUsage(
        input_tokens=100_000,
        output_tokens=1000,
        input_tokens_details=ResponseUsageDetails(cached_tokens=20_000, cache_write_tokens=50_000),
    )
    price = ModelPrice(10, 50, 1, cache_write_input_per_1m=12.5)
    breakdown = calculate_cost_breakdown_from_usage(usage, price)
    assert breakdown is not None
    assert breakdown.input_usd == pytest.approx(0.925)
    assert breakdown.cached_input_usd == pytest.approx(0.02)
    assert breakdown.output_usd == pytest.approx(0.05)
    assert breakdown.total_usd == pytest.approx(0.995)


@pytest.mark.parametrize(("writes", "expected"), [(None, 0.87), (0, 0.87), (-5, 0.87), (200_000, 1.07)])
def test_cache_write_count_is_limited_to_remaining_input(writes, expected):
    usage = ResponseUsage(
        input_tokens=100_000,
        output_tokens=1000,
        input_tokens_details=ResponseUsageDetails(cached_tokens=20_000, cache_write_tokens=writes),
    )
    price = ModelPrice(10, 50, 1, cache_write_input_per_1m=12.5)
    assert calculate_cost_from_usage(usage, price) == pytest.approx(expected)


@pytest.mark.parametrize(
    ("tokens", "tier", "expected"),
    [
        (272_000, None, 3.45),
        (272_001, None, 6.875025),
        (272_000, "priority", 6.90),
        (272_001, "priority", 13.75005),
        (272_000, "fast", 6.90),
        (272_001, "fast", 13.75005),
        (272_000, "flex", 1.725),
        (272_001, "flex", 3.4375125),
    ],
)
def test_astra_cache_writes_follow_service_tier_and_context(tokens, tier, expected):
    resolved = get_pricing_for_model("gpt-6-astra")
    assert resolved is not None
    usage = UsageTokens(tokens, 1000, cache_write_input_tokens=tokens)
    assert calculate_cost_from_usage(usage, resolved[1], service_tier=tier) == pytest.approx(expected)


def test_missing_write_price_preserves_input_charge():
    usage = UsageTokens(100_000, 1000, 20_000, 50_000)
    assert calculate_cost_from_usage(usage, ModelPrice(10, 50, 1)) == pytest.approx(0.87)


@pytest.mark.parametrize("field", ["cached_tokens", "cache_write_tokens"])
@pytest.mark.parametrize("value", [True, "100", "invalid"])
def test_cache_write_count_uses_existing_strict_usage_contract(field, value):
    with pytest.raises(ValidationError):
        ResponseUsage.model_validate(
            {
                "input_tokens": 100,
                "output_tokens": 1,
                "input_tokens_details": {field: value},
            }
        )


def test_calculate_cost_breakdown_from_usage_cached_tokens():
    usage = UsageTokens(
        input_tokens=1_000.0,
        output_tokens=500.0,
        cached_input_tokens=200.0,
    )
    price = ModelPrice(input_per_1m=2.0, cached_input_per_1m=0.5, output_per_1m=4.0)

    breakdown = calculate_cost_breakdown_from_usage(usage, price)

    assert breakdown is not None
    assert breakdown.input_usd == pytest.approx((800 / 1_000_000) * 2.0)
    assert breakdown.cached_input_usd == pytest.approx((200 / 1_000_000) * 0.5)
    assert breakdown.output_usd == pytest.approx((500 / 1_000_000) * 4.0)
    assert breakdown.total_usd == pytest.approx(
        ((800 / 1_000_000) * 2.0) + ((200 / 1_000_000) * 0.5) + ((500 / 1_000_000) * 4.0)
    )


def test_calculate_cost_breakdown_from_usage_clamps_cached_tokens():
    usage = UsageTokens(
        input_tokens=100.0,
        output_tokens=500.0,
        cached_input_tokens=200.0,
    )
    price = ModelPrice(input_per_1m=2.0, cached_input_per_1m=0.5, output_per_1m=4.0)

    breakdown = calculate_cost_breakdown_from_usage(usage, price)

    assert breakdown is not None
    assert breakdown.input_usd == pytest.approx(0.0)
    assert breakdown.cached_input_usd == pytest.approx((100 / 1_000_000) * 0.5)
    assert breakdown.output_usd == pytest.approx((500 / 1_000_000) * 4.0)
    assert breakdown.total_usd == pytest.approx(((100 / 1_000_000) * 0.5) + ((500 / 1_000_000) * 4.0))


def test_calculate_cost_breakdown_from_usage_priority_service_tier():
    usage = UsageTokens(
        input_tokens=1_000_000.0,
        output_tokens=1_000_000.0,
        cached_input_tokens=100_000.0,
    )
    price = ModelPrice(
        input_per_1m=2.5,
        cached_input_per_1m=0.25,
        output_per_1m=15.0,
        priority_input_per_1m=5.0,
        priority_cached_input_per_1m=0.5,
        priority_output_per_1m=30.0,
    )

    breakdown = calculate_cost_breakdown_from_usage(
        usage,
        price,
        service_tier="priority",
    )

    assert breakdown is not None
    assert breakdown.input_usd == pytest.approx(4.5)
    assert breakdown.cached_input_usd == pytest.approx(0.05)
    assert breakdown.output_usd == pytest.approx(30.0)
    assert breakdown.total_usd == pytest.approx(34.55)


def test_calculate_cost_breakdown_from_usage_precision_rounds_components_first():
    usage = UsageTokens(
        input_tokens=200_000.0,
        output_tokens=100_000.0,
        cached_input_tokens=100_000.0,
    )
    price = ModelPrice(input_per_1m=0.144, cached_input_per_1m=0.144, output_per_1m=0.144)

    breakdown = calculate_cost_breakdown_from_usage(usage, price, precision=2)

    assert breakdown is not None
    assert breakdown.input_usd == pytest.approx(0.01)
    assert breakdown.cached_input_usd == pytest.approx(0.01)
    assert breakdown.output_usd == pytest.approx(0.01)
    assert breakdown.total_usd == pytest.approx(0.03)


def test_calculate_cost_from_usage_priority_service_tier():
    usage = UsageTokens(input_tokens=1_000_000.0, output_tokens=1_000_000.0)
    price = DEFAULT_PRICING_MODELS["gpt-5.4"]

    cost = calculate_cost_from_usage(usage, price, service_tier="priority")

    assert cost == pytest.approx(35.0)


def test_calculate_cost_from_usage_ultrafast_service_tier_uses_priority_pricing():
    usage = UsageTokens(input_tokens=1_000_000.0, output_tokens=1_000_000.0)
    price = DEFAULT_PRICING_MODELS["gpt-5.4"]

    cost = calculate_cost_from_usage(usage, price, service_tier="ultrafast")

    assert cost == pytest.approx(35.0)


def test_calculate_cost_from_usage_flex_service_tier():
    usage = UsageTokens(input_tokens=1_000_000.0, output_tokens=1_000_000.0)
    price = DEFAULT_PRICING_MODELS["gpt-5.4-mini"]

    cost = calculate_cost_from_usage(usage, price, service_tier="flex")

    assert cost == pytest.approx(2.625)


@pytest.mark.parametrize(
    ("model", "service_tier", "expected_cost"),
    [
        ("gpt-6.1-terra", None, 5.105),
        ("gpt-6.1-terra", "flex", 2.5525),
        ("gpt-6.1-terra", "batch", 2.5525),
        ("gpt-6.1-terra", "priority", 10.21),
        ("gpt-6.1-terra", "fast", 10.21),
        ("gpt-6-astra", None, 51.1),
        ("gpt-6-astra", "flex", 25.55),
        ("gpt-6-astra", "batch", 25.55),
        ("gpt-6-astra", "priority", 102.2),
        ("gpt-6-astra", "fast", 102.2),
        ("gpt-6-sol", None, 10.22),
        ("gpt-6-sol", "flex", 5.11),
        ("gpt-6-sol", "batch", 5.11),
        ("gpt-6-sol", "priority", 20.44),
        ("gpt-6-luna", None, 0.511),
        ("gpt-6-luna", "flex", 0.2555),
        ("gpt-6-luna", "priority", 1.022),
        ("gpt-5.6-sol", "batch", 30.55),
        ("gpt-5.6-sol", None, 30.55),
        ("gpt-5.6-sol", "flex", 15.275),
        ("gpt-5.6-sol", "priority", 61.1),
        ("gpt-5.6-sol", "fast", 61.1),
        ("gpt-5.6-terra", None, 12.22),
        ("gpt-5.6-terra", "flex", 6.11),
        ("gpt-5.6-terra", "priority", 24.44),
        ("gpt-5.6-terra", "fast", 24.44),
        ("gpt-5.6-luna", None, 1.222),
        ("gpt-5.6-luna", "flex", 0.611),
        ("gpt-5.6-luna", "priority", 2.444),
        ("gpt-5.6-luna", "fast", 2.444),
    ],
)
def test_calculate_cost_from_usage_gpt_family_service_tiers(
    model: str,
    service_tier: str | None,
    expected_cost: float,
) -> None:
    usage = UsageTokens(
        input_tokens=200_000.0,
        output_tokens=1_000_000.0,
        cached_input_tokens=100_000.0,
    )

    cost = calculate_cost_from_usage(usage, DEFAULT_PRICING_MODELS[model], service_tier=service_tier)

    assert cost == pytest.approx(expected_cost)


@pytest.mark.parametrize(
    ("model", "service_tier", "expected_cost"),
    [
        ("gpt-6.1-terra", None, 1.255),
        ("gpt-6.1-terra", "priority", 2.51),
        ("gpt-6.1-terra", "fast", 2.51),
        ("gpt-6.1-terra", "flex", 0.6275),
        ("gpt-6.1-terra", "batch", 0.6275),
        ("gpt-6-astra", None, 12.6),
        ("gpt-6-astra", "priority", 25.2),
        ("gpt-6-astra", "fast", 25.2),
        ("gpt-6-astra", "flex", 6.3),
        ("gpt-6-astra", "batch", 6.3),
        ("gpt-6-sol", None, 2.52),
        ("gpt-6-sol", "priority", 5.04),
        ("gpt-6-sol", "flex", 1.26),
        ("gpt-6-luna", None, 0.126),
        ("gpt-6-luna", "priority", 0.252),
        ("gpt-5.6-sol", "batch", 7.05),
        ("gpt-5.6-sol", None, 7.05),
        ("gpt-5.6-sol", "flex", 3.525),
        ("gpt-5.6-terra", None, 2.82),
        ("gpt-5.6-terra", "flex", 1.41),
        ("gpt-5.6-luna", None, 0.282),
        ("gpt-5.6-luna", "flex", 0.141),
    ],
)
def test_calculate_cost_from_usage_gpt_family_long_context(
    model: str,
    service_tier: str | None,
    expected_cost: float,
) -> None:
    usage = UsageTokens(
        input_tokens=300_000.0,
        output_tokens=100_000.0,
        cached_input_tokens=50_000.0,
    )

    cost = calculate_cost_from_usage(usage, DEFAULT_PRICING_MODELS[model], service_tier=service_tier)

    assert cost == pytest.approx(expected_cost)


@pytest.mark.parametrize(
    ("model", "standard_input_rate", "long_context_input_rate"),
    [
        ("gpt-6.1-terra", 1.0, 2.0),
        ("gpt-6-astra", 10.0, 20.0),
        ("gpt-6-sol", 2.0, 4.0),
        ("gpt-6-luna", 0.1, 0.2),
        ("gpt-5.6-sol", 5.0, 10.0),
        ("gpt-5.6-terra", 2.0, 4.0),
        ("gpt-5.6-luna", 0.2, 0.4),
    ],
)
def test_calculate_cost_from_usage_gpt_family_uses_272k_long_context_boundary(
    model: str,
    standard_input_rate: float,
    long_context_input_rate: float,
) -> None:
    price = DEFAULT_PRICING_MODELS[model]

    at_boundary = calculate_cost_from_usage(UsageTokens(input_tokens=272_000.0, output_tokens=0.0), price)
    above_boundary = calculate_cost_from_usage(UsageTokens(input_tokens=272_001.0, output_tokens=0.0), price)

    assert at_boundary == pytest.approx(272_000 / 1_000_000 * standard_input_rate)
    assert above_boundary == pytest.approx(272_001 / 1_000_000 * long_context_input_rate)


@pytest.mark.parametrize(
    ("service_tier", "short_rates", "long_rates"),
    [
        (None, (1.0, 0.05, 5.0), (2.0, 0.1, 7.5)),
        ("priority", (2.0, 0.1, 10.0), (4.0, 0.2, 15.0)),
        ("fast", (2.0, 0.1, 10.0), (4.0, 0.2, 15.0)),
        ("flex", (0.5, 0.025, 2.5), (1.0, 0.05, 3.75)),
        ("batch", (0.5, 0.025, 2.5), (1.0, 0.05, 3.75)),
    ],
)
@pytest.mark.parametrize("input_tokens", [272_000, 272_001])
def test_terra_rate_breakdown_and_cache_discount_at_long_context_boundary(
    service_tier: str | None,
    short_rates: tuple[float, float, float],
    long_rates: tuple[float, float, float],
    input_tokens: int,
) -> None:
    # Cached tokens count toward the threshold, but are charged separately.
    usage = UsageTokens(input_tokens=input_tokens, output_tokens=100_000, cached_input_tokens=100_000)
    input_rate, cached_rate, output_rate = short_rates if input_tokens == 272_000 else long_rates

    breakdown = calculate_cost_breakdown_from_usage(
        usage, DEFAULT_PRICING_MODELS["gpt-6.1-terra"], service_tier=service_tier
    )

    assert breakdown is not None
    assert breakdown.input_usd == pytest.approx((input_tokens - 100_000) / 1_000_000 * input_rate)
    assert breakdown.cached_input_usd == pytest.approx(100_000 / 1_000_000 * cached_rate)
    assert breakdown.output_usd == pytest.approx(100_000 / 1_000_000 * output_rate)
    assert breakdown.input_usd is not None
    assert breakdown.cached_input_usd is not None
    assert breakdown.cached_input_usd / 100_000 == pytest.approx(breakdown.input_usd / (input_tokens - 100_000) * 0.05)


def test_calculate_cost_from_usage_service_tier_trims_whitespace():
    usage = UsageTokens(input_tokens=1_000_000.0, output_tokens=1_000_000.0)
    priority_price = DEFAULT_PRICING_MODELS["gpt-5.4"]
    flex_price = DEFAULT_PRICING_MODELS["gpt-5.4-mini"]

    priority_cost = calculate_cost_from_usage(usage, priority_price, service_tier=" priority ")
    flex_cost = calculate_cost_from_usage(usage, flex_price, service_tier=" flex ")

    assert priority_cost == pytest.approx(35.0)
    assert flex_cost == pytest.approx(2.625)


def test_calculate_cost_from_usage_legacy_gpt_5_service_tiers() -> None:
    usage = UsageTokens(input_tokens=1_000_000.0, output_tokens=1_000_000.0)

    gpt_5_priority = calculate_cost_from_usage(usage, DEFAULT_PRICING_MODELS["gpt-5"], service_tier="priority")
    gpt_5_1_flex = calculate_cost_from_usage(usage, DEFAULT_PRICING_MODELS["gpt-5.1"], service_tier="flex")
    gpt_5_2_priority = calculate_cost_from_usage(usage, DEFAULT_PRICING_MODELS["gpt-5.2"], service_tier="priority")
    gpt_5_2_flex = calculate_cost_from_usage(usage, DEFAULT_PRICING_MODELS["gpt-5.2"], service_tier="flex")

    assert gpt_5_priority == pytest.approx(22.5)
    assert gpt_5_1_flex == pytest.approx(5.625)
    assert gpt_5_2_priority == pytest.approx(31.5)
    assert gpt_5_2_flex == pytest.approx(7.875)


def test_calculate_cost_from_usage_unsupported_tiers_fall_back_to_standard():
    usage = UsageTokens(input_tokens=1_000_000.0, output_tokens=1_000_000.0)
    codex_mini = DEFAULT_PRICING_MODELS["gpt-5.1-codex-mini"]
    gpt_5_3_chat = DEFAULT_PRICING_MODELS["gpt-5.3-chat-latest"]
    gpt_5_2_chat = DEFAULT_PRICING_MODELS["gpt-5.2-chat-latest"]

    codex_mini_priority = calculate_cost_from_usage(usage, codex_mini, service_tier="priority")
    codex_mini_flex = calculate_cost_from_usage(usage, codex_mini, service_tier="flex")
    gpt_5_3_chat_priority = calculate_cost_from_usage(usage, gpt_5_3_chat, service_tier="priority")
    gpt_5_2_chat_priority = calculate_cost_from_usage(usage, gpt_5_2_chat, service_tier="priority")
    gpt_5_2_chat_flex = calculate_cost_from_usage(usage, gpt_5_2_chat, service_tier="flex")

    assert codex_mini_priority == pytest.approx(2.25)
    assert codex_mini_flex == pytest.approx(2.25)
    assert gpt_5_3_chat_priority == pytest.approx(15.75)
    assert gpt_5_2_chat_priority == pytest.approx(15.75)
    assert gpt_5_2_chat_flex == pytest.approx(15.75)


def test_calculate_cost_from_usage_gpt_5_2_codex_priority():
    usage = UsageTokens(input_tokens=1_000_000.0, output_tokens=1_000_000.0)
    price = DEFAULT_PRICING_MODELS["gpt-5.2-codex"]

    cost = calculate_cost_from_usage(usage, price, service_tier="priority")

    assert cost == pytest.approx(31.5)


def test_calculate_cost_from_usage_gpt_5_4_pro_flex():
    usage = UsageTokens(input_tokens=200_000.0, output_tokens=1_000_000.0)
    price = DEFAULT_PRICING_MODELS["gpt-5.4-pro"]

    cost = calculate_cost_from_usage(usage, price, service_tier="flex")

    assert cost == pytest.approx(93.0)


def test_calculate_cost_from_usage_gpt_5_4_long_context():
    usage = UsageTokens(
        input_tokens=300_000.0,
        output_tokens=100_000.0,
        cached_input_tokens=50_000.0,
    )
    price = DEFAULT_PRICING_MODELS["gpt-5.4"]

    cost = calculate_cost_from_usage(usage, price)

    expected = (250_000 / 1_000_000) * 5.0 + (50_000 / 1_000_000) * 0.5 + (100_000 / 1_000_000) * 22.5
    assert cost == pytest.approx(expected)


def test_calculate_cost_from_usage_gpt_5_4_long_context_flex():
    usage = UsageTokens(
        input_tokens=300_000.0,
        output_tokens=100_000.0,
        cached_input_tokens=50_000.0,
    )
    price = DEFAULT_PRICING_MODELS["gpt-5.4"]

    cost = calculate_cost_from_usage(usage, price, service_tier="flex")

    expected = (250_000 / 1_000_000) * 2.5 + (50_000 / 1_000_000) * 0.25 + (100_000 / 1_000_000) * 11.25
    assert cost == pytest.approx(expected)


def test_calculate_cost_from_usage_gpt_5_4_mini():
    usage = UsageTokens(
        input_tokens=1_000_000.0,
        output_tokens=1_000_000.0,
        cached_input_tokens=100_000.0,
    )
    price = DEFAULT_PRICING_MODELS["gpt-5.4-mini"]

    cost = calculate_cost_from_usage(usage, price)

    expected = (900_000 / 1_000_000) * 0.75 + (100_000 / 1_000_000) * 0.075 + (1_000_000 / 1_000_000) * 4.5
    assert cost == pytest.approx(expected)


def test_calculate_cost_from_usage_gpt_5_4_nano():
    usage = UsageTokens(
        input_tokens=1_000_000.0,
        output_tokens=1_000_000.0,
        cached_input_tokens=100_000.0,
    )
    price = DEFAULT_PRICING_MODELS["gpt-5.4-nano"]

    cost = calculate_cost_from_usage(usage, price)

    expected = (900_000 / 1_000_000) * 0.20 + (100_000 / 1_000_000) * 0.02 + (1_000_000 / 1_000_000) * 1.25
    assert cost == pytest.approx(expected)


@pytest.mark.parametrize(
    ("model", "service_tier", "input_tokens", "expected_usd"),
    [
        # Half of the input is cached; every row has 100K output tokens.
        ("gpt-6.2-astra", None, 200_000.0, 0.1 * 8 + 0.1 * 0.4 + 0.1 * 40),
        ("gpt-6.2-astra", "priority", 200_000.0, 0.1 * 16 + 0.1 * 0.8 + 0.1 * 80),
        ("gpt-6.2-astra", "ultrafast", 200_000.0, 0.1 * 24 + 0.1 * 1.2 + 0.1 * 120),
        ("gpt-6.2-astra", "ultrafast", 400_000.0, 0.2 * 48 + 0.2 * 2.4 + 0.1 * 180),
        ("gpt-6.2-astra", "batch", 200_000.0, 0.1 * 4 + 0.1 * 0.2 + 0.1 * 20),
        ("gpt-6.2-astra", "flex", 200_000.0, 0.1 * 8 + 0.1 * 0.4 + 0.1 * 40),
        ("gpt-6.3-astra", None, 200_000.0, 0.1 * 8 + 0.1 * 0.4 + 0.1 * 40),
        ("gpt-6.3-astra", None, 400_000.0, 0.2 * 16 + 0.2 * 0.8 + 0.1 * 60),
        ("gpt-6.3-astra", "priority", 200_000.0, 0.1 * 16 + 0.1 * 0.8 + 0.1 * 80),
        # GPT-6.3 Astra has no Ultrafast tier: Fast rates apply.
        ("gpt-6.3-astra", "ultrafast", 200_000.0, 0.1 * 16 + 0.1 * 0.8 + 0.1 * 80),
        ("gpt-6.3-astra", "batch", 200_000.0, 0.1 * 4 + 0.1 * 0.2 + 0.1 * 20),
        ("gpt-6.3-astra", "flex", 200_000.0, 0.1 * 8 + 0.1 * 0.4 + 0.1 * 40),
        ("gpt-6.2-sol", None, 400_000.0, 0.2 * 4 + 0.2 * 0.2 + 0.1 * 15),
        ("gpt-6.2-sol", "priority", 400_000.0, 0.2 * 8 + 0.2 * 0.4 + 0.1 * 30),
        ("gpt-6.2-sol", "ultrafast", 200_000.0, 0.1 * 6 + 0.1 * 0.3 + 0.1 * 30),
        ("gpt-6.1-sol", "ultrafast", 200_000.0, 0.1 * 12 + 0.1 * 0.6 + 0.1 * 60),
        # Models without an Ultrafast multiplier keep Fast rates.
        ("gpt-6.1-terra", "ultrafast", 200_000.0, 0.1 * 2 + 0.1 * 0.1 + 0.1 * 10),
    ],
)
def test_gpt_6_2_rate_card_and_ultrafast_multiplier(
    model: str, service_tier: str | None, input_tokens: float, expected_usd: float
) -> None:
    resolved = get_pricing_for_model(model)
    assert resolved is not None
    usage = UsageTokens(input_tokens=input_tokens, output_tokens=100_000.0, cached_input_tokens=input_tokens / 2)

    cost = calculate_cost_from_usage(usage, resolved[1], service_tier=service_tier)

    assert cost == pytest.approx(expected_usd)


def test_calculate_costs_aggregates_by_model():
    items = [
        CostItem(model="gpt-5.1", usage=UsageTokens(input_tokens=1000.0, output_tokens=1000.0)),
        CostItem(model="gpt-5.1-variant", usage=UsageTokens(input_tokens=2000.0, output_tokens=1000.0)),
    ]
    result = calculate_costs(items, DEFAULT_PRICING_MODELS, DEFAULT_MODEL_ALIASES)
    assert result.currency == "USD"
    by_model = {entry.model: entry.usd for entry in result.by_model}
    assert "gpt-5.1" in by_model
    assert by_model["gpt-5.1"] > 0


def test_calculate_costs_uses_service_tier():
    items = [
        CostItem(
            model="gpt-5.4",
            service_tier="priority",
            usage=UsageTokens(input_tokens=1_000_000.0, output_tokens=1_000_000.0),
        ),
    ]

    result = calculate_costs(items, DEFAULT_PRICING_MODELS, DEFAULT_MODEL_ALIASES)

    assert result.total_usd_7d == pytest.approx(35.0)


@pytest.mark.parametrize(
    ("model", "short_write", "long_write", "ordinary"),
    [("gpt-5.6-sol", 10, 20, 10), ("gpt-5.6-terra", 5, 10, 4), ("gpt-5.6-luna", 0.5, 1, 0.4)],
)
def test_priority_long_write_rate_independent_of_ordinary_input(model, short_write, long_write, ordinary):
    price = DEFAULT_PRICING_MODELS[model]
    for tokens, rate in [(272_000, short_write), (272_001, long_write)]:
        usage = UsageTokens(tokens, 0, cache_write_input_tokens=tokens - 1)
        assert calculate_cost_from_usage(usage, price, service_tier="priority") == pytest.approx(
            ((tokens - 1) * rate + ordinary) / 1_000_000
        )


@pytest.mark.parametrize("model", ["gpt-6.2-astra", "gpt-6.3-astra", "gpt-6.2-sol", "gpt-6.1-sol"])
@pytest.mark.parametrize("tier", [None, "priority", "flex", "ultrafast", "batch"])
@pytest.mark.parametrize("tokens", [272_000, 272_001])
def test_fork_cards_without_write_prices_retain_effective_input_cost(model, tier, tokens):
    price = DEFAULT_PRICING_MODELS[model]
    plain = UsageTokens(tokens, 1, 10)
    mixed = UsageTokens(tokens, 1, 10, tokens // 2)
    if model == "gpt-6.3-astra" and tokens == 272_000 and tier in (None, "flex"):
        # Unsupported Flex resolves to the standard card.
        assert calculate_cost_from_usage(mixed, price, service_tier=tier) == 2.447964
        return
    assert calculate_cost_from_usage(mixed, price, service_tier=tier) == calculate_cost_from_usage(
        plain, price, service_tier=tier
    )


def test_cache_writes_truncate_only_after_summing_fractional_microdollars():
    price = ModelPrice(0.1, 0.3, 0.2, cache_write_input_per_1m=0.4)
    assert calculate_cost_microdollars_from_usage(UsageTokens(3, 1, 1, 1), price) == 1
    assert calculate_cost_microdollars_from_usage(UsageTokens(3, 0, 1, 1), price) == 0


def test_astra_63_standard_cache_write_rate() -> None:
    usage = UsageTokens(input_tokens=1000, output_tokens=0, cached_input_tokens=0, cache_write_input_tokens=500)
    assert calculate_cost_microdollars_from_usage(usage, DEFAULT_PRICING_MODELS["gpt-6.3-astra"]) == 9000
