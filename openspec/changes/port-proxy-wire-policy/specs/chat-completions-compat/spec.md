## MODIFIED Requirements

### Requirement: Map chat requests to Responses wire format

The service MUST merge system/developer text into `instructions` and forward other messages as `input`. In `json_object` mode it MUST keep instructions mentioning JSON (case-insensitive substring) in `input` as developer messages. Tools MUST use the Responses tool schema. `tool_choice`, `reasoning_effort`, and `response_format` MUST map consistently. Behavior-changing unsupported fields MUST NOT be silently ignored.

#### Scenario: System message normalization
- **WHEN** the client sends a `system` message followed by a `user` message
- **AND** the request does not use `response_format.type = "json_object"`
- **THEN** the service maps the system content to `instructions` and the user message to `input`

#### Scenario: JSON object response format preserves instruction-role messages
- **WHEN** the client sends `response_format: {"type":"json_object"}` with a `system` or `developer` message that instructs JSON output
- **THEN** the mapped Responses payload keeps that message in `input` in place with the `developer` role, without modifying user text
- **AND** the mapped `instructions` value does not contain that message content

#### Scenario: Tool choice values
- **WHEN** the client sets `tool_choice` to `none`, `auto`, or `required`
- **THEN** the service forwards the value consistently in the mapped Responses request
