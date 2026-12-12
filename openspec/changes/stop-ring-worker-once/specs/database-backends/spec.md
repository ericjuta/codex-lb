## ADDED Requirements

### Requirement: Bridge ring worker shutdown
The service MUST wake an idle ring worker on shutdown, request cancellation at most once for an outstanding operation, and age the ring row only after worker cleanup finishes.

#### Scenario: Registration is blocked during shutdown
- **WHEN** registration exceeds the two-second shutdown grace period
- **THEN** the service requests cancellation once and allows database cleanup to finish before aging the row

#### Scenario: Deferred cleanup finishes after the grace period
- **WHEN** registration defers cancellation and finishes after the grace period
- **THEN** the service ages the row only after that registration stops, so it cannot refresh the row afterward

#### Scenario: Worker waits between attempts
- **WHEN** shutdown starts during a heartbeat interval or registration backoff
- **THEN** the worker exits without waiting for the interval to expire or issuing another write
