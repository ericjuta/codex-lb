## ADDED Requirements

### Requirement: Accounts page supports filtering by plan

The Accounts page SHALL provide a plan filter populated from the account pool. The plan filter SHALL combine with the existing search and status filters.

#### Scenario: Filter accounts by plan and status

- **WHEN** an operator selects Plus and Active
- **THEN** the list shows active Plus accounts that match the current search

#### Scenario: A filtered plan disappears from the pool

- **WHEN** the last account of the selected plan disappears
- **THEN** the filter SHALL reset to All plans and stay cleared if the plan returns

#### Scenario: Keep detail controls scoped to visible rows

- **WHEN** search, plan or status filters hide the selected account
- **THEN** the detail panel SHALL show the first visible account in display order or no account if there are no matches
- **AND** clearing the filters SHALL restore an explicit URL selection unless the user selected another row

### Requirement: Accounts page remembers the selected sort

The Accounts page SHALL remember the selected sort in the current browser. When the saved sort is unavailable or unsupported, the page SHALL use the default sort.

#### Scenario: Restore a selected sort

- **WHEN** an operator changes the sort and reloads the Accounts page
- **THEN** the previously selected sort is applied
