## ADDED Requirements

### Requirement: Responses consumers release upstream stream leases on exit
Responses stream wrappers MUST propagate closure to their inner stream on early return, failure, cancellation or consumer close. Normal completion MUST preserve terminal events and release the account stream lease exactly once.

#### Scenario: Consumer closes after a response event
- **GIVEN** a Responses stream suspended at a yielded event on the HTTP bridge bypass
- **WHEN** the client closes the body before the terminal event
- **THEN** the retry iterator closes and releases its account stream lease before teardown returns

#### Scenario: Disconnect during startup handoff
- **GIVEN** the startup probe started a source pull
- **WHEN** ASGI delivery fails on headers or the initial heartbeat, or startup is cancelled
- **THEN** the proxy cancels and joins any pending pull before closing the source even if normalization has not begun

#### Scenario: Normal terminal delivery
- **WHEN** the upstream completes normally
- **THEN** the terminal response is delivered unchanged by cleanup and the lease is released once

### Requirement: Local Responses stream reservations have one settlement owner
For both streamed and collected Responses, the proxy MUST release an unassigned local reservation on exit. After transfer, only the selected retry iterator, bridge request or forwarded owner MAY settle it. The receiving API MUST NOT release a forwarded override unless it committed an HTTP 200 stream and the override remains unassigned at stream close. In that case it MUST release the override exactly once.

#### Scenario: Cancellation before routing
- **WHEN** cancellation interrupts settings or file lookup before routing
- **THEN** cleanup releases the local reservation once and propagates cancellation

#### Scenario: Early or late upstream error
- **WHEN** the direct retry iterator reports an error before or after stream startup
- **THEN** the API does not repeat the iterator's release or race a pending settlement

#### Scenario: Recovery disconnect
- **WHEN** a client disconnects after a nonterminal event from a local or owner-forward recovery attempt
- **THEN** the proxy closes the session iterator and leaves settlement of its replacement reservation to the pending request or terminal handler

#### Scenario: Owner forwarding fails
- **WHEN** an owner connection fails before dispatch or the internal owner explicitly rejects a reservation before adoption
- **THEN** the origin releases its local reservation once
- **AND** the origin does not release a reservation after successful handoff or when delivery is uncertain

#### Scenario: Relay fails while the receiver finalizes a collected response
- **GIVEN** the origin forwards a `/v1/responses` request with `stream: false` and the receiver starts finalizing its reservation
- **WHEN** the relay fails before finalization completes
- **THEN** the origin does not release the reservation and the receiver finalizes it once

#### Scenario: Receiver declines a collected request
- **WHEN** the receiver declines a forwarded `stream: false` request before adoption
- **THEN** the origin releases its reservation exactly once

#### Scenario: Collected request is cancelled while releasing
- **WHEN** the request is cancelled while the collected path is releasing an unassigned reservation
- **THEN** the release completes before the cancellation propagates

#### Scenario: Forwarded stream closes before adoption
- **GIVEN** the receiving instance committed HTTP 200 after its startup probe
- **WHEN** the stream closes without a retry iterator or bridge request taking the forwarded reservation
- **THEN** the receiving API releases that reservation once and the origin does not release it
- **AND** a recovery request settles its own replacement reservation independently

### Requirement: Only verified forwards can signal a declined reservation
If a verified forward carries a reservation, the receiver MUST send `x-codex-bridge-reservation-declined: 1` when it rejects the request before adoption. It MUST NOT send the marker for an unverified request or after adoption.

#### Scenario: Rejection before streaming
- **WHEN** the receiving instance rejects a forward that carries a reservation before adoption
- **THEN** it preserves the rejection status and body and sends the decline marker only if it verified the forward context
- **AND** the receiving API does not release the forwarded reservation

#### Scenario: Recovery hits a rate limit during startup
- **GIVEN** a verified forward with a reservation
- **WHEN** the receiver cannot reserve replacement usage because of a rate limit
- **THEN** the receiver returns HTTP 429 with the normal rate limit error body
- **AND** if no request adopted the original reservation, the receiver sends the decline marker without releasing it
- **AND** if a request adopted the original reservation, the receiver omits the marker

#### Scenario: Forward without a reservation
- **WHEN** the receiver rejects a verified forward without a reservation to prevent a forwarding loop
- **THEN** the receiver MAY omit the decline marker from its HTTP 503 response
