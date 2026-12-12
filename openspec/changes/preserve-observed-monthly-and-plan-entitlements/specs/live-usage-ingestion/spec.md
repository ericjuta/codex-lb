## ADDED Requirements

### Requirement: Stopped usage consumers do not resume consumption
When a live usage consumer is stopped during a quota write, it MUST finish required session cleanup without waiting for another snapshot, starting optional cache invalidation or leaving a scheduled trailing invalidation behind. A task failure during a cancelled stop MUST be logged and MUST NOT replace the cancellation.

#### Scenario: Cancellation is consumed during session close
- **WHEN** shutdown cancels the consumer while its session close is shielded and the session helper suppresses cancellation
- **THEN** the consumer exits after cleanup and stop returns even if the queue is empty

#### Scenario: Invalidation is due when stop is requested
- **WHEN** the stop request is absorbed by session cleanup and a cache invalidation is due immediately
- **THEN** the consumer exits without starting that invalidation and stop returns

#### Scenario: A task fails while stop is cancelled
- **WHEN** the consumer or the trailing invalidation fails and stop is cancelled during either join
- **THEN** both tasks are joined, the failure is logged and the caller observes cancellation
