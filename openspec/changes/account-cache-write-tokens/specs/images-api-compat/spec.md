## ADDED Requirements

### Requirement: Image cache-write accounting
For streamed and collected image generations and edits, the system SHALL use `tool_usage.image_gen` for API-key settlement and request-log pricing under the public image model. It SHALL preserve `input_tokens_details.cache_write_tokens` separately from `cached_tokens` without adding writes to the input total.

#### Scenario: Reported cache writes
- **WHEN** an image tool reports three input tokens, one cache read and two cache writes
- **THEN** the reservation and request log each record three input tokens, one read and two writes

#### Scenario: Missing and zero counts
- **WHEN** the image tool omits the write count or explicitly reports zero
- **THEN** the reservation and request log each store null for omission and zero for explicit zero
