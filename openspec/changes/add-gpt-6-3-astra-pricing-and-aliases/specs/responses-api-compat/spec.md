## ADDED Requirements

### Requirement: GPT-6.3 Astra Cursor aliases use existing suffix normalization

The existing Cursor reasoning and speed suffix normalization MUST support `gpt-6.3-astra` with unchanged precedence rules.

#### Scenario: GPT-6.3 Astra reasoning and speed labels normalize
- **WHEN** a request names `gpt-6.3-astra-extra-high-fast` without explicit reasoning or service-tier fields
- **THEN** the forwarded model is `gpt-6.3-astra`, reasoning effort is `high`, and service tier is `priority`
