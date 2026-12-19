# Proposal

## Why

On 2026-12-19 `gpt-6.1-terra` requests failed with HTTP 503 "No available accounts" while one Terra account was in model-scoped error backoff and the other was over its primary budget window. The drain-routing path filtered the over-budget account out before `select_account` ran, so the selector could not see that another account was blocked and refused to probe the backed-off account. An account in a model cooldown was also skipped without joining the fallback pool, so it could not be probed or reported with the right recovery time.

## What Changes

- `_select_account_preferring_budget_safe` passes budget-excluded accounts to `select_account` as hard-blocked context instead of discarding them.
- `select_account` accepts caller-supplied hard-blocked states for the backoff fallback decision and retry hints.
- An account in an active `model_cooldown_until` joins the error-backoff fallback pool, and its cooldown expiry participates in fallback ordering.
- One account in error backoff or model cooldown plus one budget-excluded or hard-blocked account now probes the backed-off account (or returns a retry hint when fallback is disabled) instead of returning "No available accounts".

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `account-routing`: the backoff fallback sees accounts excluded by the drain budget filter, and model-cooldown accounts are eligible fallback probes.

## Impact

The selection filter in `app/core/balancer/logic.py` and the budget-safe wrapper in `app/modules/proxy/load_balancer.py`. No database, API schema, setting, or dashboard change.
