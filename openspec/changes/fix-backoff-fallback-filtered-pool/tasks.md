# Tasks

## 1. Implementation

- [x] 1.1 Pass budget-excluded accounts as hard-blocked context into `select_account`.
- [x] 1.2 Include active `model_cooldown_until` accounts in the backoff fallback pool and expiry ordering.
- [x] 1.3 Use hard-blocked context for fallback decisions and retry hints.

## 2. Tests

- [x] 2.1 Unit: model cooldown joins the fallback pool (`tests/unit/test_load_balancer.py`).
- [x] 2.2 Unit: hard-blocked states enable fallback probing and retry hints (`tests/unit/test_load_balancer.py`).
- [x] 2.3 Unit: drain budget filter keeps the excluded account for fallback (`tests/unit/test_load_balancer.py`).
- [x] 2.4 Load balancer: reset_drain probes the backed-off account when the other account is over budget (`tests/unit/test_load_balancer_model_health.py`).

## 3. Validation

- [x] 3.1 Pytest for the balancer and load balancer suites.
- [x] 3.2 Ruff check and format.
