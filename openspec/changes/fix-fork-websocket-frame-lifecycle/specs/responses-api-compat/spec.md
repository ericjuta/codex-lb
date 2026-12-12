## ADDED Requirements

### Requirement: HTTP bridge parses each upstream websocket frame as one JSON document

The HTTP Responses bridge MUST parse each upstream websocket text frame as one JSON document, including a frame whose JSON spans several lines delimited by LF, CRLF, or CR. It MUST NOT apply SSE line rules to a websocket frame. When the bridge relays a multi-line frame downstream, it MUST re-encode the parsed payload as a single-line `data:` block. Single-line frames MAY keep relaying the upstream text unchanged.

#### Scenario: Multi-line upstream error settles the waiting request

- **GIVEN** a request is waiting on the HTTP bridge for `response.created`
- **WHEN** the upstream websocket sends a pretty-printed `type: "error"` frame with `status: 400`
- **THEN** the bridge matches the error to the waiting request and ends it with that error
- **AND** the client receives the upstream 400 without waiting for the idle timeout

#### Scenario: Multi-line frame is relayed as one data line

- **WHEN** the bridge relays a parsed multi-line websocket frame downstream
- **THEN** the relayed SSE block carries the whole payload in a single `data:` line


### Requirement: WebSocket close 1009 is terminal and account-neutral

On upstream WebSocket close 1009, the HTTP bridge and direct relay MUST report
`payload_too_large` for pending Responses work without replay, account
exclusion, rotation, or health penalties. They MUST settle reservations,
release response-create ownership, retire the socket, and honor explicit
request-state overrides.

#### Scenario: Single account rejects the message size

- **WHEN** the only selected account closes 1009 before response.created
- **THEN** the client receives payload_too_large without another dispatch or a no_accounts replacement
- **AND** a following valid request can select that same account

#### Scenario: Error envelope before and after commitment

- **WHEN** close 1009 occurs before HTTP commitment
- **THEN** the bridge MUST return HTTP 400 with `type=invalid_request_error` and `param=input`
- **AND** after HTTP commitment the bridge MUST use the terminal SSE error contract
- **AND** the direct WebSocket relay MUST use its existing terminal error envelope

#### Scenario: Close after output

- **WHEN** upstream closes 1009 after response creation or visible output
- **THEN** exactly one terminal size error is delivered without replaying the turn
- **AND** already-delivered output is not duplicated

#### Scenario: A replacement socket reports close 1009

- **WHEN** the direct relay's security-work retry receives close 1009 on the replacement socket
- **THEN** it MUST report the replacement socket's size rejection instead of the previous attempt's authorization error

#### Scenario: Other disconnects are unchanged

- **WHEN** the adapter exposes 1000, 1006, another close code, or no close code
- **THEN** this exception does not replace the existing retry and error classification


### Requirement: Idle upstream loss invalidates the Codex downstream transport
When an ordinary Codex WebSocket upstream ends after completed work and there are no pending or replay-owned requests, the proxy MUST close the downstream with reconnect code 1012 and retire only the continuity anchor belonging to that physical upstream. It MUST NOT silently attach a later delta to a new physical upstream. Durable account ownership MUST remain unchanged. Active request termination and public OpenAI-compatible WebSocket behavior MUST retain their existing contracts.

#### Scenario: Completed upstream disappears
- **WHEN** an upstream closes or fails after a completed Codex response with no pending request
- **THEN** the downstream receives close code 1012 before a subsequent turn
- **AND** a full-context reconnect does not receive an injected anchor from the lost socket

#### Scenario: Preparation overlaps the idle close
- **WHEN** a new turn is received but request preparation or admission has not completed when the idle close commits
- **THEN** that turn MUST NOT be dispatched upstream after the downstream reconnect notification
- **AND** its reservation and admission ownership MUST be finalized

#### Scenario: Another connection owns the newer anchor
- **WHEN** an idle upstream ends after another connection has established the shared continuity anchor
- **THEN** the newer connection's anchor remains intact

#### Scenario: Active work or public route
- **WHEN** an upstream ends while work is pending, replay-owned, or on the public OpenAI-compatible route
- **THEN** its existing terminal and replay behavior is preserved
