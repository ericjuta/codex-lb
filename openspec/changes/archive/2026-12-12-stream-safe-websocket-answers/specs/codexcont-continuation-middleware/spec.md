## ADDED Requirements

### Requirement: Progressive WebSocket answer delivery
The WebSocket fold SHALL forward leading assistant message events before the terminal when no reasoning item has started or the continuation budget is exhausted. It SHALL NOT stream past buffered outputs, expose speculative encrypted-round answers, duplicate committed messages or initiate a hidden round after visible answer output. Client tool calls retain their existing stop and delivery rules.

#### Scenario: Plain answer
- **WHEN** an assistant message starts before any reasoning or buffered item
- **THEN** each delta is sent immediately and the completed item appears once in terminal output

#### Scenario: Late reasoning
- **WHEN** encrypted reasoning follows a visible answer and matches the truncation fingerprint
- **THEN** no hidden replay starts
