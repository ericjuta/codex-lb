## 1. Live ingestion

- [x] 1.1 Save all normalized windows in one transaction.
- [x] 1.2 Verify rollback on cancellation and second insert failure, then retry.
- [x] 1.3 Preserve bounded SQLite lock retries for live snapshots.
