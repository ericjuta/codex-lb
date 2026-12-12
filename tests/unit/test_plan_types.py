from __future__ import annotations

import pytest

from app.core.plan_types import (
    account_plan_matches_allowed,
    coerce_account_plan_type,
    normalize_account_plan_type,
    normalize_rate_limit_plan_type,
)

pytestmark = pytest.mark.unit


@pytest.mark.parametrize("slug", ["self_serve_business_prolite", "promax"])
def test_paid_plan_identity_and_entitlements(slug):
    value = f" {slug.upper()} "
    assert normalize_account_plan_type(value) == slug
    assert normalize_rate_limit_plan_type(value) == slug
    assert coerce_account_plan_type(value, "free") == slug
    assert account_plan_matches_allowed(value, {slug})
    assert account_plan_matches_allowed(value, {"pro"}) is (slug == "promax")
    assert not account_plan_matches_allowed(value, {"prolite", "plus"})


def test_prolite_matches_pro_model_plan_entitlement():
    assert account_plan_matches_allowed("prolite", frozenset({"pro"})) is True
    assert account_plan_matches_allowed("prolite", frozenset({"plus"})) is False


def test_unknown_plan_passes_when_explicitly_allowed():
    assert account_plan_matches_allowed("future_plan", frozenset({"future_plan", "plus"})) is True


def test_unknown_plan_matching_is_case_insensitive_and_trims_account_value():
    assert account_plan_matches_allowed(" Future_Plan ", frozenset({"future_plan"})) is True


def test_unknown_plan_blocked_when_not_explicitly_allowed():
    assert account_plan_matches_allowed("future_plan", frozenset({"plus"})) is False
