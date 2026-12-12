# Observed limits and plan metadata

Plan labels describe entitlements, not the actual windows reported by a particular workspace. For example, a Team account with an observed monthly-only window has real remaining usage even without a known monthly credit estimate. An older weekly observation must not contribute to aggregate totals or projection history after that transition. Newer ordinary windows can supersede monthly evidence after the shared capture margin, except where the free ledger takes precedence. Business Pro Lite does not imply personal Pro access; Pro Max shares Pro estimates.

### Shutdown during quota ingestion

The first live ingestion integration test sometimes hung after reading both rows. A bounded probe of the actual session close helper showed that a cancellation during close can be consumed, leaving a consumer with a pending cancellation count waiting for its next queue item. Detect this at the consumer boundary; do not change the shared session policy or relax the test timeout.
