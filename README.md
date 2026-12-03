# Timesheets - Jira — CLI, MCP & AI Connector

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![Setup Guide](https://img.shields.io/badge/Setup%20Guide-GitHub%20Pages-38bdf8.svg)](https://pavandurgasaigupta.github.io/appstrail-timesheet-cli/)
[![Live on Vercel](https://img.shields.io/badge/Vercel-Live%20MCP%20%26%20API-black.svg)](https://appstrail-timesheet.vercel.app/)
[![MCP Compatible](https://img.shields.io/badge/MCP-OAuth%202.0%20%7C%20Streamable%20HTTP%20%7C%20stdio-green.svg)](https://modelcontextprotocol.io/)
[![OpenAPI 3.1](https://img.shields.io/badge/OpenAPI-3.1-orange.svg)](https://appstrail-timesheet.vercel.app/openapi.json)

> **Interactive Setup & Connector Guide:** **[https://pavandurgasaigupta.github.io/appstrail-timesheet-cli/](https://pavandurgasaigupta.github.io/appstrail-timesheet-cli/)**

An agent-native CLI, interactive REPL, **OAuth 2.0 MCP server (`Timesheets - Jira`)**, and **OpenAPI 3.1 REST connector** for **Appstrail Team & Timesheets** (`https://timesheet.appstrail.in`) + **read-only Atlassian Jira**, built following the [HKUDS/CLI-Anything](https://github.com/HKUDS/CLI-Anything) harness architecture.

Instead of fragile browser automation, it talks directly to Appstrail's **Firebase Auth** / **Cloud Firestore** APIs and **Atlassian Jira REST API v3 (read-only)**—allowing you and your colleagues to view your Jira tickets and log/copy/submit timesheets from **Gemini**, **ChatGPT**, **Claude**, or your **terminal**.

---

## Table of Contents

- [1. Quick Start: Web AI Connectors (Zero Install)](#1-quick-start-web-ai-connectors-zero-install)
  - [Gemini Web (`gemini.google.com`)](#gemini-web-geminigooglecom)
  - [Claude Web / Claude Desktop](#claude-web--claude-desktop)
  - [ChatGPT Web (MCP Connectors)](#chatgpt-web-mcp-connectors)
  - [ChatGPT Web (Custom GPT Actions)](#chatgpt-web-custom-gpt-actions)
- [2. Coding Harnesses (Antigravity, Claude Code, Codex, Cursor, Gemini CLI)](#2-coding-harnesses)
- [3. Local CLI Installation & First-Time Login](#3-local-cli-installation--first-time-login)
- [4. Complete CLI Command Reference](#4-complete-cli-command-reference)
- [5. Architecture, Self-Hosting & Tests](#5-architecture-self-hosting--tests)

---

## 1. Quick Start: Web AI Connectors (Zero Install)

A hosted, stateless instance is live at **`https://appstrail-timesheet.vercel.app`**. It never stores your password and supports **OAuth 2.0 (PKCE)** redirects as well as per-user tokens.

### Gemini Web (`gemini.google.com`)
1. Open **Gemini → Settings / Connectors → Connect to an MCP server**.
2. In **MCP server URL**, paste:
   ```text
   https://appstrail-timesheet.vercel.app/mcp/
   ```
3. Click **Next** (if Gemini asks for OAuth credentials under **Additional settings**, enter Client ID `timesheets-jira` and Client secret `timesheets-jira-secret`).
4. Gemini will automatically redirect you to the **Timesheets - Jira** sign-in page:
   - Enter your **Appstrail email & password**.
   - *(Optional, for read-only Jira tickets):* Enter your **Classic Jira API Token** (click **Create token** right on the page to open `id.atlassian.com/manage-profile/security/api-tokens`).
   - Click **Sign In & Connect** — you'll be redirected back to Gemini with both Timesheets and read-only Jira (`jira_my_issues`, `jira_get_issue`, `jira_search`) enabled!

> **Alternative (Direct Token URL):** If your client doesn't trigger OAuth automatically, open **[https://appstrail-timesheet.vercel.app/](https://appstrail-timesheet.vercel.app/)**, sign in with your Appstrail credentials, click **Copy** next to **Gemini Web MCP URL**, and paste `https://appstrail-timesheet.vercel.app/mcp/?token=...`.

---

### Claude Web / Claude Desktop
1. Open **Claude → Settings → Connectors → Add Custom Connector**.
2. Enter the **MCP Server URL**:
   ```text
   https://appstrail-timesheet.vercel.app/mcp/
   ```
3. Click **Connect** and sign in on the Appstrail OAuth redirect page.

*(For local stdio MCP in Claude Desktop without using the cloud URL, see [Section 2](#2-coding-harnesses).)*

---

### ChatGPT Web (MCP Connectors)
1. In **ChatGPT → Settings → Connectors → Add MCP Server**, enter:
   ```text
   https://appstrail-timesheet.vercel.app/mcp/
   ```
2. Complete the Appstrail OAuth login redirect when prompted.

---

### ChatGPT Web (Custom GPT Actions)
1. Open **[https://appstrail-timesheet.vercel.app/](https://appstrail-timesheet.vercel.app/)**, sign in with your Appstrail email & password, and copy your **Portable Token**.
2. In **ChatGPT → Explore GPTs → Create → Configure → Actions → Create new action**:
   - Click **Import from URL** and enter:
     ```text
     https://appstrail-timesheet.vercel.app/openapi.json
     ```
   - Set **Authentication** → **API Key** → **Auth Type: Bearer**, and paste your copied token.
3. Click **Save** and ask your GPT: *"Show my Appstrail dashboard"* or *"Log 4 hours today on Raymond CR for Primary Orders"*.

---

## 2. Coding Harnesses

First, install the CLI package locally (see [Section 3](#3-local-cli-installation--first-time-login)) and sign in once with `python -m cli_anything.appstrail auth login`.

### Antigravity
- **Skill / Plugin:** Copy or symlink `skills/cli-anything-appstrail` into `~/.gemini/config/skills/cli-anything-appstrail` (or open this repo so Antigravity reads `AGENTS.md`).
- **MCP (optional):** Add to your Antigravity MCP config:
  ```json
  {
    "mcpServers": {
      "appstrail-timesheet": {
        "command": "python",
        "args": ["-m", "cli_anything.appstrail.mcp_server", "--transport", "stdio"]
      }
    }
  }
  ```

### Claude Code
```bash
# Add as a Claude Code plugin
claude plugin add https://github.com/PavanDurgaSaiGupta/appstrail-timesheet-cli

# Or register as a local MCP server
claude mcp add appstrail-timesheet -- python -m cli_anything.appstrail.mcp_server --transport stdio
```

### OpenAI Codex CLI
1. Copy `skills/cli-anything-appstrail/SKILL.md` into your project or `~/.codex/skills/`.
2. Add to `~/.codex/config.toml`:
   ```toml
   [mcp_servers.appstrail-timesheet]
   command = "python"
   args = ["-m", "cli_anything.appstrail.mcp_server", "--transport", "stdio"]
   ```

### Gemini CLI
Add to `~/.gemini/settings.json`:
```json
{
  "mcpServers": {
    "appstrail-timesheet": {
      "command": "python",
      "args": ["-m", "cli_anything.appstrail.mcp_server", "--transport", "stdio"]
    }
  }
}
```
Restart `gemini` and run `/mcp` to verify `appstrail-timesheet` is connected.

### Cursor / VS Code
- **Cursor Plugin:** Load this repository via `.cursor-plugin/plugin.json`.
- **MCP (`.cursor/mcp.json` or `.vscode/mcp.json`):** Copy [`connectors/mcp_stdio.json`](connectors/mcp_stdio.json).

---

## 3. Local CLI Installation & First-Time Login

### Install from GitHub
```bash
pip install "git+https://github.com/PavanDurgaSaiGupta/appstrail-timesheet-cli.git#subdirectory=agent-harness"
```

### Or Clone for Development / Plugins
```bash
git clone https://github.com/PavanDurgaSaiGupta/appstrail-timesheet-cli.git
cd appstrail-timesheet-cli/agent-harness
pip install -e .
```

> **Windows PATH note:** If `cli-anything-appstrail` is not on your `PATH`, use `python -m cli_anything.appstrail ...`.

### First-Time Connection
When newly installed with no active session, the CLI/REPL prompts you to connect automatically (and `--json` mode returns `AUTH_REQUIRED`):
```bash
# Sign in with email & password (caches auto-refreshing session in ~/.config/cli-anything-appstrail/session.json)
python -m cli_anything.appstrail auth login --email "you@appstrail.com" --password "your-password"

# Or connect directly with a portable token
python -m cli_anything.appstrail auth connect --token "<YOUR_REFRESH_TOKEN>"
```

---

## 4. Complete CLI Command Reference

Pass `--json` right after `cli_anything.appstrail` on any command for machine-readable JSON output.

### Authentication (`auth`)
| Command | Description |
|---|---|
| `auth login [--email ... --password ...]` | Sign in with email & password and cache session |
| `auth connect [--token ...]` | Connect directly using a Firebase refresh token |
| `auth token` | Print your portable refresh token (`APPSTRAIL_TOKEN`) |
| `auth status` | Show current signed-in user and token expiry |
| `auth refresh` | Manually refresh the ID token |
| `auth logout` | Clear the cached local session |

### Dashboard (`dashboard`)
| Command | Description |
|---|---|
| `dashboard` | Active projects count, allocation %, pending timesheets, and this week's hours |

### Timesheets (`timesheet`)
| Command | Description |
|---|---|
| `timesheet week [--week current\|last\|YYYY-Www]` | Mon–Sun breakdown and total hours |
| `timesheet list [--week ...] [--from YYYY-MM-DD] [--to YYYY-MM-DD] [--status ...]` | List timesheet entries |
| `timesheet get <entry_id>` | View full details of a single entry |
| `timesheet log --project <id\|code\|name> --date <YYYY-MM-DD\|today\|yesterday> [--hours <float> \| --start-time HH:MM --end-time HH:MM] -d <text> [--jira <url>] [--billable\|--non-billable] [--cr-id ... --cr-code ... --cr-title ...] [--submit]` | Log an entry (hourly or time-range mode; `draft` by default) |
| `timesheet bulk-log --project <...> --from YYYY-MM-DD --to YYYY-MM-DD --hours <float> -d <text> [--include-weekends] [--submit]` | Fill multiple days at once (skips weekends by default) |
| `timesheet copy-week [--from-week last] [--to-week current] [--submit]` | Copy all entries from one week to another |
| `timesheet update <entry_id> [--project ...] [--date ...] [--hours ...] [-d ...] [--jira ...]` | Edit a `draft` or `rejected` entry |
| `timesheet delete <entry_id>` | Delete a `draft` or `rejected` entry |
| `timesheet submit [--week current\|YYYY-Www] [--id <entry_id>]` | Submit draft entries for approval |

### Projects, Allocations, Requests & Profile
| Command | Description |
|---|---|
| `project list [--mine] [--status Active\|Planning\|Completed]` | List all or allocated projects |
| `project get <id\|code\|name>` | Show full project details |
| `allocation list [--active-only]` | List your project allocations |
| `request list` | List your project assignment requests |
| `request create --project <id\|code\|name> --pct <1-100> [--team Developer] [--notes ...]` | Request assignment to a project |
| `request cancel <request_id>` | Cancel a `pending` request |
| `profile show` | View your profile details |
| `profile update [--phone ...] [--skills a,b,c]` | Update phone number or skills |
| `profile change-password` | Change your account password |

### Interactive REPL
Run `python -m cli_anything.appstrail` with no arguments to launch the interactive REPL (`help` to list commands, `exit` to quit).

---

## 5. Architecture, Self-Hosting & Tests

```text
appstrail-timesheet/
├── api/index.py                     # Vercel serverless entrypoint
├── vercel.json                      # Vercel config
├── requirements.txt                 # Vercel Python dependencies
├── .claude-plugin/                  # Claude Code plugin & marketplace manifests
├── .cursor-plugin/                  # Cursor plugin manifest
├── skills/cli-anything-appstrail/   # Universal agent SKILL.md
├── connectors/                      # MCP & OpenAPI templates
├── AGENTS.md
└── agent-harness/
    ├── setup.py
    └── cli_anything/appstrail/
        ├── appstrail_cli.py         # Click CLI & ReplSkin REPL
        ├── mcp_server.py            # MCPServer (stdio, sse, streamable-http)
        ├── http_server.py           # FastAPI OpenAPI REST + mounted stateless /mcp
        ├── oauth.py                 # Stateless OAuth 2.0 (PKCE + DCR) & Web Login UI
        ├── core/portal.py           # Domain operations & IST/ISO-week helpers
        ├── utils/firebase_client.py # Firebase Auth + Firestore REST v1 client
        └── tests/test_core.py       # Unit & integration tests
```

### Deploy Your Own Copy to Vercel
```bash
npm i -g vercel
vercel login
vercel --prod --yes
```

### Run Tests
```bash
cd agent-harness
pip install -e ".[dev]"
python -m pytest cli_anything/appstrail/tests/test_core.py -v
```

---

## 6. Safety Rules (What To Do & What Not To Do)

### Do
- **Use your own credentials:** Every colleague should sign in with their own Appstrail & Jira account.
- **Use Classic Jira API tokens:** Create a classic token at `id.atlassian.com/manage-profile/security/api-tokens` (our MCP server enforces strictly read-only `GET` requests).
- **Review drafts before submitting:** Log entries as `draft` first, verify hours/project, then submit.
- **Prefer OAuth (`https://appstrail-timesheet.vercel.app/mcp/`)** over sharing raw `?token=` URLs.

### Do Not
- **Never share your `v2...` token or `?token=...` URL** in screenshots, public chats, or GitHub repos.
- **Never commit `.env`, `session.json`, or tokens** to Git.
- **Do not use scoped Jira tokens** against `appstrail.atlassian.net/rest/api/3/...` (use Classic tokens).
- **Do not attempt to bypass organization admin restrictions.**
