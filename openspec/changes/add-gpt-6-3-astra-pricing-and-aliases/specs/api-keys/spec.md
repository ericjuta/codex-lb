## ADDED Requirements

### Requirement: GPT-6.3 Astra costs use model-specific published pricing

The system MUST resolve `gpt-6.3-astra*` to the rates below. Long-context rates MUST apply to the full request only when input exceeds `272000` tokens. Flex requests MUST price at Standard and `ultrafast` requests MUST price at Priority/Fast, because neither tier is published for this model.

#### Scenario: GPT-6.3 Astra costs follow the published rate card
- **WHEN** accounting prices a `gpt-6.3-astra` request
- **THEN** it uses these USD rates per million tokens:

| Tier | Input | Cached input | Output | Long input | Long cached input | Long output |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Standard | 8 | 0.40 | 40 | 16 | 0.80 | 60 |
| Priority/Fast | 16 | 0.80 | 80 | 32 | 1.60 | 120 |
| Batch | 4 | 0.20 | 20 | 8 | 0.40 | 30 |

#### Scenario: Ultrafast falls back to Fast rates
- **WHEN** a `gpt-6.3-astra` request uses the `ultrafast` tier
- **THEN** short-context rates are `16` input, `0.80` cached input and `80` output
