# Context

## Why

The trigger route wrapped compact settlement in its own `owns_reservation` release. The compact service already settles the same reservation through its sole-settler path. Tests that count calls show two releases or finalize plus release after the service takes ownership.

## Behavior

- The route holds a one-shot holder and the service takes it inside its protected block.
- A pre-handoff failure leaves the holder unclaimed; the route declines a forwarded override or releases a local one, shielded from repeated cancellation.
- After handoff only the service settles. The route releases only an unclaimed remainder.

## Evidence

- Pre-fix counted regressions: budget and success cases reported `['release','release']` and `['finalize','release']`.
- Post-fix: 143 focused tests, Ruff, ty and strict OpenSpec validation pass.

## Limits

In-process tests only; no live multi-instance ring proof. Change stays unarchived until deployed.
