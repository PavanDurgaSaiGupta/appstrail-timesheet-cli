# Appstrail Timesheets — CLI, MCP & AI Connector

[![Python 3.10+](https://img.shields.io/badge/python-3.10+-blue.svg)](https://www.python.org/downloads/)
[![MCP Compatible](https://img.shields.io/badge/MCP-stdio%20%7C%20streamable--http-green.svg)](https://modelcontextprotocol.io/)
[![OpenAPI 3.1](https://img.shields.io/badge/OpenAPI-3.1-orange.svg)](connectors/openapi.json)

An agent-native CLI, interactive REPL, **MCP server**, and **OpenAPI 3.1 REST connector** for **Appstrail Team & Timesheets** (`https://timesheet.appstrail.in`), built following the [HKUDS/CLI-Anything](https://github.com/HKUDS/CLI-Anything) harness architecture.

Instead of fragile browser automation, it communicates directly with Appstrail's **Firebase Auth** and **Cloud Firestore** APIs—giving humans and AI assistants fast, deterministic access to everything on the portal.

---

## Table of Contents

- [1. Installation](#1-installation)
- [2. First-Time Authentication (Token or Login)](#2-first-time-authentication-token-or-login)
- [3. Connecting Coding Harnesses (Antigravity, Claude Code, Codex, Cursor)](#3-connecting-coding-harnesses)
- [4. Connecting ChatGPT (Web Custom GPT & MCP)](#4-connecting-chatgpt)
- [5. Connecting Google Gemini (Gemini CLI, Extensions & AI Studio)](#5-connecting-google-gemini)
- [6. Complete CLI Command Reference](#6-complete-cli-command-reference)
- [7. Architecture & Development](#7-architecture--development)

---

## 1. Installation

### Option A — Direct `pip` install from GitHub
```bash
pip install "git+https://github.com/PavanDurgaSaiGupta/appstrail-timesheet-cli.git#subdirectory=agent-harness"
```

### Option B — Clone as a Plugin / Local Repo (Recommended for AI Harnesses)
```bash
git clone https://github.com/PavanDurgaSaiGupta/appstrail-timesheet-cli.git
cd appstrail-timesheet-cli/agent-harness
pip install -e .
```

> **Windows PATH note:** If `cli-anything-appstrail` is not recognized after install, either add Python's `Scripts` folder to `PATH` or prefix commands with `python -m cli_anything.appstrail` (and `python -m cli_anything.appstrail.mcp_server` / `python -m cli_anything.appstrail.http_server`).

---

## 2. First-Time Authentication (Token or Login)

When newly installed or added as a plugin, **authentication is required before accessing portal data**:
- **Interactive terminal / REPL:** Prompts you automatically to connect via **Token** or **Email + Password**.
- **AI Agents (`--json` or MCP):** Returns `"code": "AUTH_REQUIRED"` with exact instructions so the agent asks you to sign in.

### Sign in with Email & Password (caches local session)
```bash
python -m cli_anything.appstrail auth login --email "you@appstrail.com" --password "your-password"
```
Your session is cached at `~/.config/cli-anything-appstrail/session.json` (`0600` permissions) and **auto-refreshes** your 1-hour Firebase ID token automatically.

### Get a Portable Token (for Web ChatGPT, Gemini, or MCP configs)
Once signed in, export your refresh token without ever sharing your password:
```bash
python -m cli_anything.appstrail auth token
```
You can use that token anywhere via:
```bash
python -m cli_anything.appstrail auth connect --token "<YOUR_REFRESH_TOKEN>"
# or environment variable:
export APPSTRAIL_TOKEN="<YOUR_REFRESH_TOKEN>"   # PowerShell: $env:APPSTRAIL_TOKEN="..."
```

---

## 3. Connecting Coding Harnesses

This repository includes native plugin manifests and skills for all major coding agents:
- `.claude-plugin/plugin.json` & `.claude-plugin/marketplace.json` (Claude Code)
- `.cursor-plugin/plugin.json` (Cursor)
- `skills/cli-anything-appstrail/SKILL.md` (Antigravity, Codex, Gemini CLI)
- `AGENTS.md` (Repo-level instructions)
- `connectors/mcp_stdio.json` (MCP `stdio` server config)

### Antigravity
1. **Skill / Plugin:** Copy or symlink `skills/cli-anything-appstrail` into `~/.gemini/config/skills/cli-anything-appstrail` (or open this repo directly so Antigravity reads `AGENTS.md`).
2. **MCP (optional):** Add to your Antigravity MCP config:
   ```json
   {
     "mcpServers": {
       "appstrail-timesheet": {
         "command": "python",
         "args": ["-m", "cli_anything.appstrail.mcp_server", "--transport", "stdio"],
         "env": {
           "APPSTRAIL_TOKEN": "<YOUR_REFRESH_TOKEN>"
         }
       }
     }
   }
   ```
   *(You can omit `env` if you already ran `auth login` locally—it uses your cached `session.json`.)*

### Claude Code / Claude Desktop
- **As a Claude Code Plugin:**
  ```bash
  claude plugin add https://github.com/PavanDurgaSaiGupta/appstrail-timesheet-cli
  ```
  *(Or point Claude Code to your cloned local directory.)*
- **As an MCP Server (Claude Code):**
  ```bash
  claude mcp add appstrail-timesheet -- python -m cli_anything.appstrail.mcp_server --transport stdio
  ```
- **Claude Desktop (`claude_desktop_config.json`):** Paste the contents of [`connectors/mcp_stdio.json`](connectors/mcp_stdio.json).

### OpenAI Codex CLI
1. Ensure `skills/cli-anything-appstrail/SKILL.md` is available in your project or `~/.codex/skills/`.
2. Add the MCP server to `~/.codex/config.toml`:
   ```toml
   [mcp_servers.appstrail-timesheet]
   command = "python"
   args = ["-m", "cli_anything.appstrail.mcp_server", "--transport", "stdio"]
   ```
   *(Or set `env = { APPSTRAIL_TOKEN = "<YOUR_REFRESH_TOKEN>" }` if not logged in locally.)*

### Cursor / VS Code
- **Cursor Plugin:** Add this repo directory in Cursor Plugins (uses `.cursor-plugin/plugin.json`).
- **MCP (`.cursor/mcp.json` or `.vscode/mcp.json`):** Paste [`connectors/mcp_stdio.json`](connectors/mcp_stdio.json).

---

## 4. Connecting ChatGPT

### Option A — ChatGPT Web (Custom GPT Actions via OpenAPI)
ChatGPT Web connects to HTTPS REST APIs using an OpenAPI schema and Bearer token authentication.

1. **Start the OpenAPI REST server:**
   ```bash
   python -m cli_anything.appstrail.http_server --host 127.0.0.1 --port 8080
   ```
2. **Expose it over HTTPS** (if running on your laptop, use Cloudflare Tunnel or ngrok):
   ```bash
   cloudflared tunnel --url http://127.0.0.1:8080
   # or: ngrok http 8080
   ```
   Copy the generated `https://...` URL.
3. **Create the Custom GPT in ChatGPT Web:**
   - Go to **Explore GPTs → Create → Configure → Actions → Create new action**.
   - Import the schema from `https://<your-https-url>/openapi.json` (or paste [`connectors/openapi.json`](connectors/openapi.json) and add `"servers": [{"url": "https://<your-https-url>"}]`).
   - Click **Authentication → API Key → Auth Type: Bearer**.
   - Paste your refresh token from `python -m cli_anything.appstrail auth token`.
4. **Test:** Ask your GPT *"Show my Appstrail dashboard"* or *"Log 4 hours today on Raymond CR for Primary Orders"*.

### Option B — ChatGPT Remote MCP Connector (`streamable-http`)
If your ChatGPT workspace supports MCP Connectors:
1. Run the MCP server in HTTP mode:
   ```bash
   python -m cli_anything.appstrail.mcp_server --transport streamable-http --host 0.0.0.0 --port 8000
   ```
2. Expose port `8000` over HTTPS (`cloudflared tunnel --url http://127.0.0.1:8000`) and connect ChatGPT to `https://<your-https-url>/mcp`.

### Option C — Free Always-On Cloud Hosting on Vercel (Zero Local Process)

Deploy this repo directly to **Vercel** (free Hobby tier) to get a permanent `https://...vercel.app/mcp` URL for **Gemini Web Connectors** and `https://...vercel.app/openapi.json` for **ChatGPT Custom GPT Actions**:

1. Go to [vercel.com/new](https://vercel.com/new) and import `PavanDurgaSaiGupta/appstrail-timesheet-cli`.
2. Click **Deploy** (Vercel automatically detects `vercel.json`, `requirements.txt`, and `api/index.py`).
3. **Connect from Gemini Web (`gemini.google.com`):**
   - Open **Connectors → Connect to an MCP server**.
   - **MCP server URL:**
     - If you set `APPSTRAIL_TOKEN` in Vercel **Settings → Environment Variables**: enter `https://<your-app>.vercel.app/mcp/`
     - Or pass your personal token per-request (safe for shared team deployments):
       `https://<your-app>.vercel.app/mcp/?token=<YOUR_REFRESH_TOKEN>`
       *(or put `Authorization: Bearer <YOUR_REFRESH_TOKEN>` in **Additional settings**).*
4. **Connect from ChatGPT Web (Custom GPT Actions):**
   - Import `https://<your-app>.vercel.app/openapi.json` and set **Authentication → Bearer** to your token from `auth token`.

---

## 5. Connecting Google Gemini

### Option A — Gemini CLI (MCP)
Add to `~/.gemini/settings.json`:
```json
{
  "mcpServers": {
    "appstrail-timesheet": {
      "command": "python",
      "args": ["-m", "cli_anything.appstrail.mcp_server", "--transport", "stdio"],
      "env": {
        "APPSTRAIL_TOKEN": "<YOUR_REFRESH_TOKEN>"
      }
    }
  }
}
```
Restart `gemini` and run `/mcp` to verify `appstrail-timesheet` tools are loaded.

### Option B — Gemini Web / Vertex AI / Google AI Studio (OpenAPI Extensions)
1. Start the REST server (`python -m cli_anything.appstrail.http_server --port 8080`) and expose it via HTTPS (`cloudflared` / `ngrok` / Cloud Run).
2. Import [`connectors/openapi.json`](connectors/openapi.json) as an **OpenAPI Tool / Extension** in Vertex AI Agent Builder or your Gemini app.
3. Pass `Authorization: Bearer <YOUR_REFRESH_TOKEN>` (from `auth token`) in the request headers.

---

## 6. Complete CLI Command Reference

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

## 7. Architecture & Development

```text
appstrail-timesheet/
├── .claude-plugin/                  # Claude Code plugin & marketplace manifests
├── .cursor-plugin/                  # Cursor plugin manifest
├── skills/cli-anything-appstrail/   # Universal agent SKILL.md
├── connectors/
│   ├── mcp_stdio.json               # MCP stdio config (Antigravity, Claude, Cursor, Gemini CLI)
│   ├── mcp_http.json                # MCP streamable-http config (Web MCP)
│   └── openapi.json                 # OpenAPI 3.1 spec (Web ChatGPT Actions & Gemini)
├── AGENTS.md
└── agent-harness/
    ├── setup.py
    └── cli_anything/appstrail/
        ├── appstrail_cli.py         # Click CLI & ReplSkin REPL
        ├── mcp_server.py            # FastMCP / MCPServer (stdio, sse, streamable-http)
        ├── http_server.py           # FastAPI OpenAPI REST connector
        ├── core/portal.py           # Domain operations & IST/ISO-week helpers
        ├── utils/firebase_client.py # Firebase Auth + Firestore REST v1 client
        └── tests/test_core.py       # Unit tests
```

Run tests:
```bash
cd agent-harness
pip install -e ".[dev]"
python -m pytest cli_anything/appstrail/tests/test_core.py -v
```
