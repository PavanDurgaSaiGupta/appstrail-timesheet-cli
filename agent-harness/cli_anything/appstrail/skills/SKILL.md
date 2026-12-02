---
name: cli-anything-appstrail
description: Operate the Appstrail Team & Timesheets portal (https://timesheet.appstrail.in) from the command line.
---

# cli-anything-appstrail

Use `cli-anything-appstrail --json <command>` for structured JSON output.

## Commands

- `auth login --email <email> --password <password>` — Authenticate via Firebase Auth.
- `auth status` / `auth refresh` / `auth logout` — Manage session.
- `dashboard` — View active projects, allocation %, pending timesheets, and this week's hours.
- `timesheet list [--week YYYY-Www] [--from YYYY-MM-DD] [--to YYYY-MM-DD] [--status draft|submitted|approved|rejected]`
- `timesheet week [--week current|last|YYYY-Www]`
- `timesheet log --project <id|code|name> --date <YYYY-MM-DD|today|yesterday> --hours <float> -d <description> [--jira <url>] [--billable|--non-billable] [--submit]`
- `timesheet bulk-log --project <id|code|name> --from <YYYY-MM-DD> --to <YYYY-MM-DD> --hours <float> -d <description> [--submit]`
- `timesheet update <entry_id> [--hours ...] [-d ...] [--date ...] [--jira ...]`
- `timesheet delete <entry_id>`
- `timesheet submit [--week current|YYYY-Www] [--id <entry_id>]`
- `project list [--mine] [--status Active]` / `project get <id|code|name>`
- `allocation list [--active-only]`
- `request list` / `request create --project <id|code|name> --pct <1-100> [--team Developer] [--notes ...]`
- `profile show` / `profile update [--phone ...] [--skills a,b,c]`
