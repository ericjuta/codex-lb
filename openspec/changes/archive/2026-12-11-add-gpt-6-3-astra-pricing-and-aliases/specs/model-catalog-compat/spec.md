## ADDED Requirements

### Requirement: Astra 6.3 startup discovery
Before registry refresh, both model endpoints MUST include `gpt-6.3-astra` with 272000 context. The native catalog MUST advertise 872000 maximum context, medium default reasoning, text/image/audio, Fast only, minimum client 0.166.0 and the captured Astra paid plans. Refreshed data MUST supersede bootstrap.

#### Scenario: Startup before refresh
- **WHEN** a client lists models before the first successful refresh
- **THEN** `/v1/models` reports 128000 maximum output tokens for Astra 6.3
- **AND** the native catalog advertises WebSocket preference for that model
