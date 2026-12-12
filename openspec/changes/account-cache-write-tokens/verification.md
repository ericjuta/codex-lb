# Fork verification — Board 850

Adapted 0e2693ca0 to the static price table and the shared native/continuation accounting path. Imported explicit writes for 5.6 Cyber/Sol/Terra/Luna and 6 Astra/Sol/Luna only. GPT-6.3 Astra additionally uses the documented $10/M standard write price (2026-12-11). Other fork-only cards and batch rates with no explicit write price use effective input. No base prices changed: notably 5.6 Sol standard input remains $5/M rather than upstream $4/M, with explicit writes $5/M. Long priority write prices remain independent of missing long priority I/O pairs. The mixed Ultrafast HTTP test injects a multiplier on the test card only.

## Database and rollback

On isolated PostgreSQL 16 Alpine (loopback ephemeral port, tmpfs data, container removed), ran fork `run_upgrade` to `20260728_000000_add_http_bridge_pending_tool_calls` then `20260927_190000_add_cache_write_usage`. Inspected nullable columns on both tables, used Alembic downgrade to the parent, verified removal, then re-upgraded. Repeated with a 100,000-write request: $1.25 survived rollback and re-upgrade, write count returned NULL. SQLite regression additionally checks historical data and schema drift. Roll back writers before dropping columns. Downgrade permanently discards write counts; retain a backup if those counts are required. No historical repricing or inferred counts.

## Scope

473 focused tests passed, 1,225 deselected, one Starlette TestClient deprecation warning. Includes HTTP stream/nonstream limits, replay, log breakdown, WebSocket log forwarding, continuation accounting, automation and warmups. Ruff check/format and ty passed on 28 scoped files; strict OpenSpec delta passed. Not a full-suite or live-provider run. PostgreSQL verification covered migration/rollback, not the application suite. The fork has no upstream snapshot importer or standalone upstream missing-cost repair job; the shared log calculator includes writes. Other lanes own image, chat and continuation adapters.
