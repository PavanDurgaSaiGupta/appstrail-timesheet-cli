"""MCP server for Appstrail Team & Timesheets (stdio, sse, streamable-http)."""

from __future__ import annotations

import argparse
from typing import Any, Callable, Dict, List, Optional

try:
    from mcp.server.mcpserver import MCPServer
except ImportError:  # pragma: no cover - mcp < 2.0 compatibility
    from mcp.server.fastmcp import FastMCP as MCPServer  # type: ignore

from cli_anything.appstrail.core import portal
from cli_anything.appstrail.utils.firebase_client import (
    AppstrailClient,
    AuthError,
    FirestoreError,
)

mcp = MCPServer("appstrail-timesheet")
_client = AppstrailClient()


def _safe(fn: Callable[[], Any]) -> Any:
    try:
        return fn()
    except AuthError as exc:
        return {
            "error": str(exc),
            "code": exc.code,
            "hint": "Call auth_connect(token=...) or auth_login(email=..., password=...) first.",
        }
    except (FirestoreError, ValueError, PermissionError) as exc:
        return {"error": str(exc)}


@mcp.tool()
def auth_status() -> Dict[str, Any]:
    """Check whether the Appstrail account is currently authenticated."""
    return _client.auth_info()


@mcp.tool()
def auth_login(email: str, password: str) -> Dict[str, Any]:
    """Sign in to Appstrail with email and password and cache the session."""
    return _safe(lambda: _client.login(email, password))


@mcp.tool()
def auth_connect(token: str) -> Dict[str, Any]:
    """Connect to Appstrail directly using a Firebase refresh token."""
    return _safe(lambda: _client.connect_with_token(token))


@mcp.tool()
def get_dashboard() -> Dict[str, Any]:
    """Get Dashboard summary: active projects, allocation %, pending timesheets, and this week's hours."""
    return _safe(lambda: portal.get_dashboard(_client))


@mcp.tool()
def timesheet_week(week: str = "current") -> Dict[str, Any]:
    """Get Mon-Sun weekly timesheet breakdown (week: 'current', 'last', or 'YYYY-Www')."""
    return _safe(lambda: portal.get_week_summary(_client, week=week))


@mcp.tool()
def timesheet_list(
    week: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    status: Optional[str] = None,
) -> Any:
    """List timesheet entries filtered by week, date range (YYYY-MM-DD), or status."""
    return _safe(
        lambda: portal.list_timesheets(
            _client, week=week, date_from=date_from, date_to=date_to, status=status
        )
    )


@mcp.tool()
def timesheet_get(entry_id: str) -> Dict[str, Any]:
    """Get full details of a single timesheet entry by ID."""
    return _safe(lambda: portal.get_timesheet(_client, entry_id))


@mcp.tool()
def timesheet_log(
    project: str,
    description: str,
    date_str: str = "today",
    hours: Optional[float] = None,
    start_time: Optional[str] = None,
    end_time: Optional[str] = None,
    jira: str = "",
    billable: bool = True,
    cr_id: str = "",
    cr_code: str = "",
    cr_title: str = "",
    submit: bool = False,
) -> Dict[str, Any]:
    """Log a timesheet entry (hourly or start_time/end_time HH:MM). Saved as draft unless submit=True."""
    return _safe(
        lambda: portal.log_time(
            _client,
            project=project,
            date_str=date_str,
            hours=hours,
            description=description,
            jira=jira,
            billable=billable,
            cr_id=cr_id,
            cr_code=cr_code,
            cr_title=cr_title,
            submit=submit,
            start_time=start_time,
            end_time=end_time,
        )
    )


@mcp.tool()
def timesheet_bulk_log(
    project: str,
    date_from: str,
    date_to: str,
    hours: float,
    description: str,
    jira: str = "",
    billable: bool = True,
    skip_weekends: bool = True,
    submit: bool = False,
) -> Any:
    """Log the same entry across a date range (YYYY-MM-DD), skipping weekends by default."""
    return _safe(
        lambda: portal.bulk_log_time(
            _client,
            project=project,
            date_from=date_from,
            date_to=date_to,
            hours=hours,
            description=description,
            jira=jira,
            billable=billable,
            skip_weekends=skip_weekends,
            submit=submit,
        )
    )


@mcp.tool()
def timesheet_copy_week(
    from_week: str = "last",
    to_week: str = "current",
    submit: bool = False,
) -> Any:
    """Copy all timesheet entries from one ISO week into another."""
    return _safe(
        lambda: portal.copy_week_timesheets(
            _client, from_week=from_week, to_week=to_week, submit=submit
        )
    )


@mcp.tool()
def timesheet_update(
    entry_id: str,
    project: Optional[str] = None,
    date_str: Optional[str] = None,
    hours: Optional[float] = None,
    description: Optional[str] = None,
    jira: Optional[str] = None,
    billable: Optional[bool] = None,
) -> Dict[str, Any]:
    """Update an existing draft or rejected timesheet entry."""
    return _safe(
        lambda: portal.update_timesheet(
            _client,
            entry_id=entry_id,
            project=project,
            date_str=date_str,
            hours=hours,
            description=description,
            jira=jira,
            billable=billable,
        )
    )


@mcp.tool()
def timesheet_delete(entry_id: str) -> Dict[str, Any]:
    """Delete a draft or rejected timesheet entry."""
    return _safe(lambda: portal.delete_timesheet(_client, entry_id))


@mcp.tool()
def timesheet_submit(week: str = "current", entry_id: Optional[str] = None) -> Any:
    """Submit draft timesheet entries for a week (or a single entry_id) for approval."""
    return _safe(lambda: portal.submit_timesheets(_client, week=week, entry_id=entry_id))


@mcp.tool()
def project_list(mine_only: bool = False, status: Optional[str] = None) -> Any:
    """List projects (optionally filtered to allocated projects or status like 'Active')."""
    return _safe(lambda: portal.list_projects(_client, mine_only=mine_only, status=status))


@mcp.tool()
def project_get(identifier: str) -> Dict[str, Any]:
    """Get project details by ID, project code, or name substring."""
    return _safe(lambda: portal.get_project(_client, identifier))


@mcp.tool()
def allocation_list(active_only: bool = False) -> Any:
    """List your project allocations and percentages."""
    return _safe(lambda: portal.list_allocations(_client, active_only=active_only))


@mcp.tool()
def request_list() -> Any:
    """List your project assignment requests."""
    return _safe(lambda: portal.list_project_requests(_client))


@mcp.tool()
def request_create(
    project: str,
    requested_pct: int,
    preferred_team: str = "Developer",
    notes: str = "",
) -> Dict[str, Any]:
    """Request assignment to a project."""
    return _safe(
        lambda: portal.create_project_request(
            _client,
            project=project,
            requested_pct=requested_pct,
            preferred_team=preferred_team,
            notes=notes,
        )
    )


@mcp.tool()
def request_cancel(request_id: str) -> Dict[str, Any]:
    """Cancel a pending project assignment request."""
    return _safe(lambda: portal.cancel_project_request(_client, request_id))


@mcp.tool()
def profile_show() -> Dict[str, Any]:
    """View your Appstrail user profile."""
    return _safe(lambda: portal.get_profile(_client))


@mcp.tool()
def profile_update(phone: Optional[str] = None, skills: Optional[List[str]] = None) -> Dict[str, Any]:
    """Update your phone number or skills list."""
    return _safe(lambda: portal.update_profile(_client, phone=phone, skills=skills))


def main() -> None:
    parser = argparse.ArgumentParser(description="Appstrail Timesheets MCP Server")
    parser.add_argument(
        "--transport",
        choices=["stdio", "sse", "streamable-http"],
        default="stdio",
        help="MCP transport ('stdio' for local IDE/CLI, 'streamable-http'/'sse' for web connectors).",
    )
    parser.add_argument("--host", default="127.0.0.1", help="Host for HTTP/SSE transport.")
    parser.add_argument("--port", type=int, default=8000, help="Port for HTTP/SSE transport.")
    args = parser.parse_args()

    if args.transport == "stdio":
        mcp.run(transport="stdio")
    else:
        try:
            mcp.run(transport=args.transport, host=args.host, port=args.port)
        except TypeError:  # pragma: no cover - mcp < 2.0 fallback
            if hasattr(mcp, "settings"):
                mcp.settings.host = args.host
                mcp.settings.port = args.port
            mcp.run(transport=args.transport)


if __name__ == "__main__":
    main()
