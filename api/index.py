"""Vercel serverless entrypoint exposing both FastAPI REST (/openapi.json) and MCP (/mcp)."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HARNESS = ROOT / "agent-harness"
if str(HARNESS) not in sys.path:
    sys.path.insert(0, str(HARNESS))

from cli_anything.appstrail.http_server import app  # noqa: E402,F401
