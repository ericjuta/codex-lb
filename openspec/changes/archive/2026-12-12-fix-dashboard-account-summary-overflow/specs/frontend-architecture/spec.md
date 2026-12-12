## ADDED Requirements

### Requirement: Responsive dashboard account summary
The dashboard Accounts header SHALL keep all three count-label pairs fully visible at 320 CSS pixels without horizontal scrolling, wrapping between pairs as needed.

#### Scenario: Narrow dashboard
- **WHEN** the dashboard is displayed at 320 CSS pixels in weekly pace or request heatmap mode
- **THEN** registered, active, and unavailable are each visible on the same line as their respective count
- **AND** the account summary fits within the dashboard content width
