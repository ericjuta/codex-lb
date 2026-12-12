## Evidence

Probe: a real SQLite write lock was held while lifespan registration ran. With the lock released at 6 s, shutdown still hit 20 s and 14 s test timeouts. Stacks showed `_session` cleanup inside SQLAlchemy's `_terminate_graceful_close`. Removing the explicit `heartbeat_task.cancel()` made the same probe finish at 6.09 s.

No trace from the original parallel-suite failure was kept. The defect above is a separate, reproduced shutdown hang.

## Limits

- A worker that defers cancellation past the grace period still delays shutdown until its cleanup finishes. The wait is bounded only by that cleanup, as before.
- The probe covers SQLite only. No live PostgreSQL or multi-replica proof exists.
