# Appstrail Timesheets CLI & AI Agent Plugin (`cli-anything-appstrail`)

An agent-native CLI, interactive REPL, and universal AI-agent plugin for **Appstrail Team & Timesheets** (`https://timesheet.appstrail.in`), built using the [HKUDS/CLI-Anything](https://github.com/HKUDS/CLI-Anything) harness architecture.

Instead of fragile browser automation, this plugin communicates directly with the portal's **Firebase Authentication** and **Cloud Firestore REST APIs**, giving both humans and AI agents fast, deterministic, `--json`-structured access to every feature on the website.

---

## What Was Created

```text
appstrail-timesheet/
├── .claude-plugin/
│   ├── plugin.json                  # Claude Code / plugin-standard manifest
│   └── marketplace.json             # Local plugin marketplace manifest
├── .cursor-plugin/
│   └── plugin.json                  # Cursor plugin manifest
├── skills/
│   └── cli-anything-appstrail/
│       └── SKILL.md                 # Universal agent skill (Antigravity, Codex, Claude, Gemini CLI)
├── AGENTS.md                        # Root instructions for coding agents
├── README.md                        # This documentation
├── .gitignore
└── agent-harness/
    ├── setup.py                     # Installable Python package (cli-anything-appstrail)
    └── cli_anything/appstrail/
        ├── appstrail_cli.py         # Click CLI + ReplSkin interactive REPL
        ├── core/portal.py           # Domain logic (timesheets, projects, allocations, requests, profile)
        ├── utils/firebase_client.py # Firebase Auth (login, token connect, auto-refresh) & Firestore REST
        ├── utils/repl_skin.py       # Unified CLI-Anything REPL skin
        └── tests/
            ├── TEST.md              # Test plan
            └── test_core.py         # Unit tests
```

---

## How It Works

1. **Authentication & Token Lifecycle (`firebase_client.py`)**
   - Authenticates via Firebase Identity Toolkit (`accounts:signInWithPassword`) or directly via a **Firebase Refresh Token** (`auth connect --token <token>` or `APPSTRAIL_TOKEN` env var).
   - Caches `idToken`, `refreshToken`, `uid`, and expiry in `~/.config/cli-anything-appstrail/session.json` (with `0600` file permissions; never stored in git).
   - Automatically refreshes the 1-hour `idToken` using `securetoken.googleapis.com/v1/token` whenever it is within 60 seconds of expiry.
   - **First-Time Plugin Behavior:** When newly installed/added with no active session:
     - **Interactive terminal / REPL:** Automatically prompts you to connect using either a **refresh token** or **email + password**.
     - **AI Agent (`--json` mode):** Returns a structured `AUTH_REQUIRED` error payload with exact connection commands so the agent immediately asks you for a token or login.

2. **Direct Firestore REST Backend (`portal.py`)**
   - Encodes/decodes Firestore `v1` typed values (`stringValue`, `integerValue`, `doubleValue`, `booleanValue`, `timestampValue`, `arrayValue`, `mapValue`).
   - Handles **IST (`UTC+05:30`) midnight timestamps** and **ISO week (`YYYY-Www`)** calculations to match the web portal's exact schema.
   - Resolves projects flexibly by **Document ID**, **Project Code** (e.g. `RCSYMNDR-IMP-200225-0037`), or **Name substring** (e.g. `"Raymond CR"`).

---

## Installation & First-Time Connection

### 1. Install Directly from GitHub (or Clone)

**One-command pip install from GitHub:**
```bash
pip install "git+https://github.com/PavanDurgaSaiGupta/appstrail-timesheet-cli.git#subdirectory=agent-harness"
```

**Or clone & install in editable mode (recommended for AI agent plugins):**
```bash
git clone https://github.com/PavanDurgaSaiGupta/appstrail-timesheet-cli.git
cd appstrail-timesheet-cli/agent-harness
pip install -e .
```

> **Windows PATH tip:** If `cli-anything-appstrail` is not on your `PATH`, either add Python's `Scripts` directory to `PATH` or run `python -m cli_anything.appstrail ...`.

### 2. Connect Your Account (Required on First Use)

**Option A — Connect with a Token (recommended for sharing with agents without passing your password):**
```bash
cli-anything-appstrail auth connect --token "<YOUR_REFRESH_TOKEN>"
# Or via environment variable:
export APPSTRAIL_TOKEN="<YOUR_REFRESH_TOKEN>"   # PowerShell: $env:APPSTRAIL_TOKEN="..."
```
*(To export a token from an already-signed-in machine, run `cli-anything-appstrail auth token`.)*

**Option B — Connect with Email & Password:**
```bash
cli-anything-appstrail auth login --email "you@appstrail.com" --password "your-password"
```

**Verify connection:**
```bash
cli-anything-appstrail auth status
```

---

## Using as a Plugin with Any AI Agent

- **Claude Code / Cursor:** Point the plugin loader at this repository directory (uses `.claude-plugin/plugin.json` or `.cursor-plugin/plugin.json`).
- **Antigravity / Codex / Gemini CLI / Other Agents:** Copy or symlink `skills/cli-anything-appstrail/` into your agent's skills directory, or open this repo where `AGENTS.md` is automatically discovered.
- **Agent Invocation:** Agents should always pass `--json` right after the root command:
  ```bash
  python -m cli_anything.appstrail --json dashboard
  ```

---

## Connectors: MCP, Web ChatGPT & Gemini

This package ships **two connector servers** in addition to the CLI:
1. **`cli-anything-appstrail-mcp`** — Model Context Protocol (MCP) server (`stdio`, `sse`, and `streamable-http`).
2. **`cli-anything-appstrail-api`** — FastAPI REST server with **OpenAPI 3.1** schema (`connectors/openapi.json`) and Bearer token auth.

### 1. MCP (Claude Desktop, Cursor, Antigravity, Gemini CLI, VS Code)

Copy `connectors/mcp_stdio.json` into your client's MCP config (`claude_desktop_config.json`, `.cursor/mcp.json`, Gemini CLI `settings.json`, etc.):

```json
{
  "mcpServers": {
    "appstrail-timesheet": {
      "command": "python",
      "args": ["-m", "cli_anything.appstrail.mcp_server", "--transport", "stdio"],
      "env": {
        "APPSTRAIL_TOKEN": "YOUR_REFRESH_TOKEN_HERE"
      }
    }
  }
}
```
*(Or omit `env` if you already ran `cli-anything-appstrail auth login` / `auth connect` locally — it will reuse `~/.config/cli-anything-appstrail/session.json`, or prompt you via `auth_connect` / `auth_login` tool calls.)*

**Remote / Web MCP (`streamable-http`):**
```bash
python -m cli_anything.appstrail.mcp_server --transport streamable-http --host 0.0.0.0 --port 8000
```
Point your MCP-compatible web client (e.g. ChatGPT MCP / remote MCP connector) at `https://<your-public-https-url>/mcp` (see `connectors/mcp_http.json`).

### 2. Web ChatGPT (Custom GPT Actions)

1. Start the OpenAPI REST server locally (or deploy it to any Python host):
   ```bash
   python -m cli_anything.appstrail.http_server --host 127.0.0.1 --port 8080
   ```
2. Expose it over HTTPS if running locally (e.g., `cloudflared tunnel --url http://127.0.0.1:8080` or `ngrok http 8080`).
3. In **ChatGPT Web → Explore GPTs → Create → Configure → Actions**:
   - Paste `connectors/openapi.json` (or import from `https://<your-https-url>/openapi.json`), and set the `servers` URL to your HTTPS URL.
   - Set **Authentication** to **API Key** → **Auth Type: Bearer**, and paste your token from `cli-anything-appstrail auth token`.

### 3. Google Gemini (Gemini CLI & Gemini Web / Extensions)

- **Gemini CLI / Antigravity:** Add `connectors/mcp_stdio.json` to your MCP servers, or point Gemini at `skills/cli-anything-appstrail/SKILL.md`.
- **Gemini Extensions / Function Calling / Vertex:** Import `connectors/openapi.json` against your running `cli-anything-appstrail-api` HTTPS endpoint with `Authorization: Bearer <REFRESH_TOKEN>`.

---

## Complete Command Reference

### Authentication (`auth`)
| Command | Description |
|---|---|
| `auth login [--email ... --password ...]` | Sign in with email & password and cache session |
| `auth connect [--token ...]` | Connect directly using a Firebase refresh token |
| `auth token` | Print your current refresh token for portable reuse |
| `auth status` | Show current signed-in user and token expiry |
| `auth refresh` | Manually refresh the ID token |
| `auth logout` | Clear the cached local session |

### Dashboard (`dashboard`)
| Command | Description |
|---|---|
| `dashboard` | Show active projects, total allocation %, pending timesheets, and this week's hours |

### Timesheets (`timesheet`)
| Command | Description |
|---|---|
| `timesheet week [--week current\|last\|YYYY-Www]` | Mon–Sun breakdown and total hours for a week |
| `timesheet list [--week ...] [--from YYYY-MM-DD] [--to YYYY-MM-DD] [--status ...]` | List timesheet entries |
| `timesheet get <entry_id>` | View full details of a single entry |
| `timesheet log --project <id\|code\|name> --date <YYYY-MM-DD\|today\|yesterday> [--hours <float> \| --start-time HH:MM --end-time HH:MM] -d <text> [--jira <url>] [--billable\|--non-billable] [--cr-id ... --cr-code ... --cr-title ...] [--submit]` | Log an entry (hourly or time-range mode; `draft` by default) |
| `timesheet bulk-log --project <...> --from YYYY-MM-DD --to YYYY-MM-DD --hours <float> -d <text> [--include-weekends] [--submit]` | Fill multiple days in one command (skips weekends by default) |
| `timesheet copy-week [--from-week last] [--to-week current] [--submit]` | Copy all entries from one week to another |
| `timesheet update <entry_id> [--project ...] [--date ...] [--hours ...] [-d ...] [--jira ...]` | Edit a `draft` or `rejected` entry |
| `timesheet delete <entry_id>` | Delete a `draft` or `rejected` entry |
| `timesheet submit [--week current\|YYYY-Www] [--id <entry_id>]` | Submit draft entries for approval |

### Projects (`project`)
| Command | Description |
|---|---|
| `project list [--mine] [--status Active\|Planning\|Completed]` | List all projects or only your allocated projects |
| `project get <id\|code\|name>` | Show full project details |

### Allocations (`allocation`)
| Command | Description |
|---|---|
| `allocation list [--active-only]` | List your project allocations and percentages |

### Project Requests (`request`)
| Command | Description |
|---|---|
| `request list` | List your project assignment requests |
| `request create --project <id\|code\|name> --pct <1-100> [--team Developer] [--notes ...]` | Request assignment to a project |
| `request cancel <request_id>` | Cancel a `pending` project request |

### Profile & Security (`profile`)
| Command | Description |
|---|---|
| `profile show` | View your profile details |
| `profile update [--phone ...] [--skills a,b,c]` | Update phone number or skills |
| `profile change-password` | Update your account password |

### Interactive REPL
Run `cli-anything-appstrail` (or `python -m cli_anything.appstrail`) with no arguments to enter the interactive REPL. Type `help` to list commands or `exit` to quit.

---

## Running Tests

```bash
cd appstrail-timesheet/agent-harness
pip install -e ".[dev]"
python -m pytest cli_anything/appstrail/tests/test_core.py -v
```
