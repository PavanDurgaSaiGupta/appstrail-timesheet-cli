# AGENTS.md — Appstrail Timesheets Plugin

This repository is a universal AI-agent plugin and CLI for **Appstrail Team & Timesheets** (`https://timesheet.appstrail.in`), built following the `HKUDS/CLI-Anything` harness standard.

- **Install:** `pip install -e ./agent-harness`
- **Invoke:** `python -m cli_anything.appstrail --json <command>` (or `cli-anything-appstrail --json <command>`)
- **First-time auth:** If `auth status` returns `authenticated: false` or any command returns `"code": "AUTH_REQUIRED"`, prompt the user to connect via `auth connect --token <refresh_token>` (`APPSTRAIL_TOKEN`) or `auth login --email <email> --password <password>`.
- **Skill definition:** See `skills/cli-anything-appstrail/SKILL.md`.
