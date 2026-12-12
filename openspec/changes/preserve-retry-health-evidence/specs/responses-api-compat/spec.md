## ADDED Requirements

### Requirement: Retry health preserves upstream quota reset evidence

When HTTP bridge or direct WebSocket retry handling records a rate-limit or
quota failure, the service MUST retain valid upstream `resets_at` and
`resets_in_seconds` evidence for account-health settlement. Deferred keyed
health MUST retain the evidence until API-key reservation settlement completes.
Existing reset validation, missing-metadata fallbacks, required account
ownership, and replay safety requirements MUST remain enforced.

#### Scenario: A long reset preserves existing ownership constraints

- **GIVEN** a hard-affinity HTTP bridge owner receives a usage-limit rejection with a reset beyond the next request's recovery budget
- **WHEN** retry handling records that owner's health
- **THEN** the stored reset reflects the upstream deadline
- **AND** an eligible unanchored retry can continue on a healthy replacement
- **AND** an explicit client anchor or a file pin does not authorize cross-account dispatch

#### Scenario: Keyed retry retains reset evidence until settlement

- **WHEN** a retryable upstream error with absolute or relative reset metadata arrives for a request with an unsettled API-key reservation
- **THEN** the deferred health penalty retains that metadata
- **AND** account health is written only after reservation settlement
- **AND** a relative reset is measured from receipt of the error, with a valid absolute reset taking precedence
- **AND** settlement at or after that deadline MUST NOT reapply the expired rate-limit or quota penalty

#### Scenario: Direct WebSocket retries retain equivalent evidence

- **WHEN** a direct WebSocket pre-created retry records upstream account health
- **THEN** it retains the parsed reset metadata from the original error frame
- **AND** existing file ownership and client-anchor restrictions remain enforced

#### Scenario: Invalid reset metadata retains fallback behavior

- **WHEN** an upstream limit error omits reset metadata or supplies invalid values, including JSON booleans
- **THEN** existing Retry-After or fallback cooldown behavior applies without a secondary parsing failure


### Requirement: Post-refresh retry exhaustion preserves the upstream reset timestamp

When a Responses streaming retry exhausts after account refresh, the proxy MUST
carry a valid numeric upstream reset timestamp in the terminal
`response.error.resets_at` and preserve the existing error code and message.

#### Scenario: Post-refresh retry exhaustion preserves the reset hint

- **GIVEN** a streaming Responses request whose post-refresh attempt fails with
  a retryable upstream error envelope carrying `resets_at`
- **AND** same-account retries are exhausted with no other account to try
- **WHEN** the proxy renders the terminal `response.failed` event
- **THEN** the event's `error.resets_at` equals the upstream timestamp


### Requirement: Post-terminal health failures preserve stream completion
After publishing a terminal Responses event, the proxy MUST log ordinary failures from subsequent account-error health writes without emitting another terminal event or aborting stream completion. This MUST apply to first-event, later-event, and raised upstream errors, with and without an API-key reservation. Required reservation settlement MUST precede the health write. Cancellation MUST retain its existing propagation and cleanup behavior.

#### Scenario: Account health persistence fails after a terminal response
- **WHEN** an upstream failure produces a terminal response and the subsequent account-error health write raises an ordinary exception
- **THEN** the client receives exactly one terminal event with the original response error and the stream completes normally
- **AND** the health-write failure is logged with exception information

#### Scenario: Keyed health persistence fails after ordered settlement
- **WHEN** a keyed continuation fails and its account-error health write raises after reservation settlement
- **THEN** settlement completes before the health write is attempted
- **AND** the client receives only the intended owner-unavailable terminal response
