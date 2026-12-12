## ADDED Requirements

### Requirement: Log effective conversation effort
Request logs MUST use the last explicit nonblank configuration_update reasoning effort even after bridge trimming, falling back to the outbound request effort when absent.

#### Scenario: Updated prefix
- **WHEN** a low request contains a high update in a trimmed prefix
- **THEN** logs report high without rewriting the initial effort

#### Scenario: Client-plane update aliases
- **WHEN** the last explicit update selects ultra or minimal
- **THEN** the logged effort is max or low respectively and the original item is unchanged
