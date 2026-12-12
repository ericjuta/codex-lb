## Why

A lifespan probe held a SQLite write lock while registration ran. After the lock was released, shutdown still hung past 14 s. Shutdown cancelled the ring worker twice: once directly and again through `asyncio.wait_for`. The second cancellation interrupted SQLAlchemy's connection close, so cleanup never finished. With one cancellation the probe finished 0.09 s after the lock was released.

## What Changes

- Wake an idle ring worker on shutdown instead of waiting for a heartbeat interval or retry backoff.
- Request cancellation at most once for an outstanding operation.
- Finish worker cleanup before aging the ring row, so a late registration cannot refresh the row.

## Impact

Only bridge ring lifecycle management changes. No schema, retry policy, stale threshold, or grace window changes.
