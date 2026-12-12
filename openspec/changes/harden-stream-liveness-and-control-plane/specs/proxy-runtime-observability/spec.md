## ADDED Requirements

### Requirement: Metrics preserve logging and expose account status snapshots
The metrics listener MUST NOT reconfigure process logging or its levels. When Prometheus is available, routing refresh MUST set codex_lb_accounts_total for every status from the complete account snapshot before request-specific filtering, including zero counts.

#### Scenario: Scoped account selection after status change
- **WHEN** the last paused account resumes and a scoped selection refreshes the snapshot
- **THEN** paused reports zero and active includes accounts outside the selection scope
