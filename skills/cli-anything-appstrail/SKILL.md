---
name: cli-anything-appstrail
description: Universal AI agent skill & CLI plugin for Appstrail Team & Timesheets (https://timesheet.appstrail.in). Use when logging, viewing, updating, copying, or submitting timesheets, checking projects/allocations, requesting project assignments, or managing your Appstrail profile.
---

# cli-anything-appstrail

Operate `https://timesheet.appstrail.in` deterministically via `python -m cli_anything.appstrail --json ...` (or `cli-anything-appstrail --json ...`).

## 1. First-Time Connection / Authentication

Always check authentication first or handle `code: "AUTH_REQUIRED"`:

```bash
python -m cli_anything.appstrail --json auth status
```

If `authenticated` is `false` (or a command returns `"code": "AUTH_REQUIRED"`), ask the user for either:
- **Option A (Token — recommended for agents):** A Firebase refresh token via `APPSTRAIL_TOKEN` env var or:
  ```bash
  python -m cli_anything.appstrail auth connect --token "<REFRESH_TOKEN>"
  ```
- **Option B (Email & Password):**
  ```bash
  python -m cli_anything.appstrail auth login --email "<EMAIL>" --password "<PASSWORD>"
  ```
Once connected, the session is cached in `~/.config/cli-anything-appstrail/session.json` and auto-refreshes. Export a portable token anytime with `auth token`.

## 2. Full Command Reference

- **Dashboard:** `dashboard`
- **Timesheets:**
  - `timesheet week [--week current|last|YYYY-Www]`
  - `timesheet list [--week ...] [--from YYYY-MM-DD] [--to YYYY-MM-DD] [--status draft|submitted|approved|rejected]`
  - `timesheet get <entry_id>`
  - `timesheet log --project <id|code|name> --date <YYYY-MM-DD|today|yesterday> [--hours <float> | --start-time HH:MM --end-time HH:MM] -d <description> [--jira <url>] [--billable|--non-billable] [--submit]`
  - `timesheet bulk-log --project <id|code|name> --from <YYYY-MM-DD> --to <YYYY-MM-DD> --hours <float> -d <description> [--include-weekends] [--submit]`
  - `timesheet copy-week [--from-week last] [--to-week current] [--submit]`
  - `timesheet update <entry_id> [--project ...] [--date ...] [--hours ...] [-d ...] [--jira ...]`
  - `timesheet delete <entry_id>`
  - `timesheet submit [--week current|YYYY-Www] [--id <entry_id>]`
- **Projects:** `project list [--mine] [--status Active]` | `project get <id|code|name>`
- **Allocations:** `allocation list [--active-only]`
- **Project Requests:** `request list` | `request create --project <id|code|name> --pct <1-100> [--team Developer] [--notes ...]` | `request cancel <request_id>`
- **Profile & Security:** `profile show` | `profile update [--phone ...] [--skills a,b,c]` | `profile change-password`
