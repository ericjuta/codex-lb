## 1. Observed limits and plans

- [x] 1.1 Normalize poll and live monthly-only snapshots, including zero-duration placeholders.
- [x] 1.2 Share stale protection across account summaries, quota routing and background recovery.
- [x] 1.3 Recognize both plans, preserve explicit model permissions, estimate Pro Max capacity and label plans.
- [x] 1.4 Verify ingestion, stale transitions, recovery, account and dashboard accounting, model eligibility, labels and strict OpenSpec validation.
- [x] 1.5 Exclude superseded dashboard and usage rows before aggregation and projection history loading; verify both transition directions across plans (#735).
- [x] 1.6 Verify that a cancelled live quota writer does not return to its queue after session cleanup.
- [x] 1.7 Skip optional invalidation once stop is requested and log a consumer failure during a cancelled stop (review #771).
- [x] 1.8 Keep ordinary rows newer than a superseded monthly row without changing the projection history cutoff (#783).

## Local verification

- `uv run --no-sync pytest -q -W error::RuntimeWarning -W error::pytest.PytestUnraisableExceptionWarning` on unit usage, plan types, model registry, scheduler recovery, load balancer, updater, proxy load-balancer refresh and the Business Pro Lite proxy filter regression, plus integration accounts API extended, live usage ingest, dashboard overview and v1 models: 650 passed, 3 existing T21 skips.
- Vitest formatters, account-list-item, account-usage-panel, account-card and account-multi-select: 59 passed. ESLint passed on the changed TypeScript files.
- Ruff lint and format checks, application `ty check`, diff whitespace, strict change and all 39 canonical specs passed. Local SQLite/stubs only; no live accounts, PostgreSQL or deployment tested.
- #735: Dashboard overview, usage API, usage core, usage mappers, depletion metrics and dashboard trends: 96 tests passed with runtime and unraisable warnings treated as errors. Covered Pro Max, Team, free ledger preference, the 5/6-second boundary, resumed projections and mixed weekly-only history fetches. Ruff, scoped `ty check`, strict delta and all 39 canonical specs passed.
- Session-close cancellation regression failed before the fix and passed after it. Combined usage, plan, dashboard and routing check: 642 passed, 3 existing skips.
