## ADDED Requirements

### Requirement: Continuation cache-write details
Folded responses SHALL expose first-round cache writes in agent usage and sum reported writes once per round in proxy_billed_usage. Chat prompt details SHALL preserve reported writes independently of reads. Writes SHALL NOT increase input or total token counts.

#### Scenario: Two rounds with writes
- **WHEN** the first round reports seven writes and the second reports eleven
- **THEN** agent usage reports seven writes and proxy_billed_usage reports eighteen
