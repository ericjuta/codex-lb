## ADDED Requirements

### Requirement: Verify WebSocket anchor coverage before fresh replay
The proxy SHALL remove a WebSocket anchor for replay only when the completed anchor matches, its stored input covers the context, and the self-contained resend extends the stored prefix. HTTP retries using WebSocket continuity SHALL require the same proof.

#### Scenario: Unknown or partial anchor
- **WHEN** the upstream rejects an unknown anchor or one completed from a delta
- **THEN** the proxy exposes the continuity failure without replaying the delta alone

#### Scenario: Worker recovers verified history
- **WHEN** a worker restores a covered completion and receives a matching full resend
- **THEN** the resend remains eligible for fresh replay subject to existing ownership checks

#### Scenario: Legacy snapshot
- **WHEN** the snapshot lacks coverage evidence
- **THEN** the proxy retains anchor and alias recovery but does not infer coverage

## MODIFIED Requirements

### Requirement: WebSocket full-resend previous-response misses retry without stale anchor
Direct WebSocket `response.create` MUST retain an anchorless replay body only for a verified self-contained full resend covering the completed `previous_response_id`. On `previous_response_not_found` before `response.created`, the service MUST reconnect and replay that verified body subject to ownership constraints, not forward the raw error. Incremental tool outputs without their calls MUST NOT replay fresh.

#### Scenario: full-resend WebSocket follow-up loses just-completed anchor
- **WHEN** a WebSocket `/v1/responses` or `/backend-api/codex/responses` follow-up has `previous_response_id`
- **AND** the request extends the verified complete stored prefix with self-contained input
- **AND** upstream emits `previous_response_not_found` before assigning a response id
- **THEN** the service reconnects the upstream WebSocket
- **AND** it replays the same request without `previous_response_id`
- **AND** the downstream client receives the recovered response events, not the raw `previous_response_not_found` error

#### Scenario: output-only WebSocket tool delta is not replayed as a fresh turn
- **WHEN** a WebSocket `/v1/responses` or `/backend-api/codex/responses` follow-up has `previous_response_id`
- **AND** the request payload carries `function_call_output`, `custom_tool_call_output`, or `apply_patch_call_output` items without their matching tool-call items in the same payload
- **AND** upstream emits `previous_response_not_found` before assigning a response id
- **THEN** the service MUST NOT replay that payload as a fresh turn without `previous_response_id`
- **AND** the downstream client receives a retryable continuity failure rather than a fabricated fresh turn
