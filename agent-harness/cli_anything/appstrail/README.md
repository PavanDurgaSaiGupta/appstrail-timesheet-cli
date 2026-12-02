# cli-anything-appstrail

Agent-native CLI & interactive REPL for **Appstrail Team & Timesheets** (`https://timesheet.appstrail.in`).

## Installation

```bash
cd appstrail-timesheet/agent-harness
pip install -e .
```

## Quick Start

```bash
# Sign in (caches token in ~/.config/cli-anything-appstrail/session.json)
cli-anything-appstrail auth login --email you@appstrail.com --password "..."

# View dashboard
cli-anything-appstrail dashboard

# View this week's timesheet
cli-anything-appstrail timesheet week

# Log time (saved as draft by default; add --submit to submit immediately)
cli-anything-appstrail timesheet log \
  --project "Raymond" \
  --date today \
  --hours 8 \
  --description "Implemented API integration and unit tests" \
  --jira "https://appstrail.atlassian.net/browse/RPTOP-483"

# Bulk-log Mon-Fri for a date range
cli-anything-appstrail timesheet bulk-log \
  --project "Raymond" \
  --from 2026-11-30 --to 2026-12-04 \
  --hours 8 \
  --description "Sprint implementation tasks"

# Submit all draft entries for the current week
cli-anything-appstrail timesheet submit --week current

# Machine-readable JSON output for agents
cli-anything-appstrail --json timesheet week
```

Running `cli-anything-appstrail` with no arguments launches the interactive REPL.
