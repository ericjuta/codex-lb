## ADDED Requirements

### Requirement: Heartbeats distinguish pending reads from failed reads
The SSE wrapper MUST emit an idle heartbeat only while the source read is pending. It MUST propagate source failures including timeouts, honor completed reads at the timer boundary and close an owned closeable iterator on early exit even when heartbeats are disabled. That cleanup MUST finish before cancellation of the closing caller propagates.

#### Scenario: Timeout after a heartbeat
- **WHEN** the source fails with a timeout after a quiet interval
- **THEN** the next read raises that failure rather than repeatedly returning heartbeats

#### Scenario: Close is cancelled while the source releases resources
- **WHEN** the task closing the wrapper is cancelled while the source is still unwinding
- **THEN** the pending read is joined and the source finishes closing before the cancellation is re-raised
