"""MCP server for Appstrail Team & Timesheets (stdio, sse, streamable-http)."""

from __future__ import annotations

import argparse
import os
from contextvars import ContextVar
from typing import Any, Callable, Dict, List, Optional

try:
    from mcp.server.mcpserver import MCPServer
    from mcp.server.transport_security import TransportSecuritySettings
except ImportError:  # pragma: no cover - mcp < 2.0 compatibility
    from mcp.server.fastmcp import FastMCP as MCPServer  # type: ignore
    TransportSecuritySettings = None  # type: ignore

from cli_anything.appstrail.core import portal
from cli_anything.appstrail.core.jira import JiraClient, JiraError
from cli_anything.appstrail.utils.firebase_client import (
    AppstrailClient,
    AuthError,
    FirestoreError,
)

mcp = MCPServer("timesheets-jira", title="Timesheets - Jira")
_default_client = AppstrailClient()
request_token_var: ContextVar[Optional[str]] = ContextVar("appstrail_request_token", default=None)
jira_creds_var: ContextVar[Optional[Dict[str, str]]] = ContextVar("jira_request_creds", default=None)


def _get_jira_client() -> JiraClient:
    creds = jira_creds_var.get() or {}
    base_url = creds.get("jira_url") or os.environ.get("JIRA_URL", "https://appstrail.atlassian.net")
    email = creds.get("jira_email") or os.environ.get("JIRA_EMAIL", "")
    token = creds.get("jira_token") or os.environ.get("JIRA_API_TOKEN", "")
    if not email or not token:
        raise JiraError(
            "Jira is not connected yet. Sign in at https://appstrail-timesheet.vercel.app/ (or reconnect the Timesheets - Jira MCP) and include your Atlassian API Token to view Jira tickets.",
            code="JIRA_AUTH_REQUIRED",
        )
    return JiraClient(base_url=base_url, email=email, api_token=token)


def _get_client() -> AppstrailClient:
    """Return a per-request token-bound client if set, else the default local client."""
    tok = request_token_var.get()
    if tok:
        c = AppstrailClient(persist=False)
        c.connect_with_token(tok)
        return c
    return _default_client


def get_stateless_mcp_app():
    """Return a stateless Streamable-HTTP ASGI app for Vercel / serverless hosting."""
    kwargs: Dict[str, Any] = {
        "streamable_http_path": "/",
        "stateless_http": True,
        "json_response": True,
    }
    if TransportSecuritySettings is not None:
        kwargs["transport_security"] = TransportSecuritySettings(enable_dns_rebinding_protection=False)
    try:
        return mcp.streamable_http_app(**kwargs)
    except TypeError:  # pragma: no cover
        return mcp.streamable_http_app()


def _safe(fn: Callable[[AppstrailClient], Any]) -> Any:
    try:
        client = _get_client()
        return fn(client)
    except AuthError as exc:
        return {
            "error": str(exc),
            "code": exc.code,
            "hint": "Call auth_connect(token=...) or auth_login(email=..., password=...) first, or pass Authorization: Bearer <token>.",
        }
    except (FirestoreError, ValueError, PermissionError) as exc:
        return {"error": str(exc)}


@mcp.tool()
def auth_status() -> Dict[str, Any]:
    """Check whether the Appstrail account is currently authenticated."""
    return _safe(lambda c: c.auth_info())


@mcp.tool()
def auth_login(email: str, password: str) -> Dict[str, Any]:
    """Sign in to Appstrail with email and password and cache the session."""
    return _safe(lambda c: c.login(email, password))


@mcp.tool()
def auth_connect(token: str) -> Dict[str, Any]:
    """Connect to Appstrail directly using a Firebase refresh token."""
    return _safe(lambda c: c.connect_with_token(token))


@mcp.tool()
def get_dashboard() -> Dict[str, Any]:
    """Get Dashboard summary: active projects, allocation %, pending timesheets, and this week's hours."""
    return _safe(lambda c: portal.get_dashboard(c))


@mcp.tool()
def timesheet_week(week: str = "current") -> Dict[str, Any]:
    """Get Mon-Sun weekly timesheet breakdown (week: 'current', 'last', or 'YYYY-Www')."""
    return _safe(lambda c: portal.get_week_summary(c, week=week))


@mcp.tool()
def timesheet_list(
    week: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    status: Optional[str] = None,
) -> Any:
    """List timesheet entries filtered by week, date range (YYYY-MM-DD), or status."""
    return _safe(
        lambda c: portal.list_timesheets(
            c, week=week, date_from=date_from, date_to=date_to, status=status
        )
    )


@mcp.tool()
def timesheet_get(entry_id: str) -> Dict[str, Any]:
    """Get full details of a single timesheet entry by ID."""
    return _safe(lambda c: portal.get_timesheet(c, entry_id))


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
        lambda c: portal.log_time(
            c,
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
        lambda c: portal.bulk_log_time(
            c,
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
        lambda c: portal.copy_week_timesheets(
            c, from_week=from_week, to_week=to_week, submit=submit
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
        lambda c: portal.update_timesheet(
            c,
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
    return _safe(lambda c: portal.delete_timesheet(c, entry_id))


@mcp.tool()
def timesheet_submit(week: str = "current", entry_id: Optional[str] = None) -> Any:
    """Submit draft timesheet entries for a week (or a single entry_id) for approval."""
    return _safe(lambda c: portal.submit_timesheets(c, week=week, entry_id=entry_id))


@mcp.tool()
def project_list(mine_only: bool = False, status: Optional[str] = None) -> Any:
    """List projects (optionally filtered to allocated projects or status like 'Active')."""
    return _safe(lambda c: portal.list_projects(c, mine_only=mine_only, status=status))


@mcp.tool()
def project_get(identifier: str) -> Dict[str, Any]:
    """Get project details by ID, project code, or name substring."""
    return _safe(lambda c: portal.get_project(c, identifier))


@mcp.tool()
def allocation_list(active_only: bool = False) -> Any:
    """List your project allocations and percentages."""
    return _safe(lambda c: portal.list_allocations(c, active_only=active_only))


@mcp.tool()
def request_list() -> Any:
    """List your project assignment requests."""
    return _safe(lambda c: portal.list_project_requests(c))


@mcp.tool()
def request_create(
    project: str,
    requested_pct: int,
    preferred_team: str = "Developer",
    notes: str = "",
) -> Dict[str, Any]:
    """Request assignment to a project."""
    return _safe(
        lambda c: portal.create_project_request(
            c,
            project=project,
            requested_pct=requested_pct,
            preferred_team=preferred_team,
            notes=notes,
        )
    )


@mcp.tool()
def request_cancel(request_id: str) -> Dict[str, Any]:
    """Cancel a pending project assignment request."""
    return _safe(lambda c: portal.cancel_project_request(c, request_id))


@mcp.tool()
def profile_show() -> Dict[str, Any]:
    """View your Appstrail user profile."""
    return _safe(lambda c: portal.get_profile(c))


@mcp.tool()
def profile_update(phone: Optional[str] = None, skills: Optional[List[str]] = None) -> Dict[str, Any]:
    """Update your phone number or skills list."""
    return _safe(lambda c: portal.update_profile(c, phone=phone, skills=skills))


def _safe_jira(fn: Callable[[JiraClient], Any]) -> Any:
    try:
        jc = _get_jira_client()
        return fn(jc)
    except JiraError as exc:
        return {
            "error": str(exc),
            "code": exc.code,
            "loginUrl": "https://appstrail-timesheet.vercel.app/",
            "tokenCreateUrl": "https://id.atlassian.com/manage-profile/security/api-tokens",
        }
    except Exception as exc:
        return {"error": str(exc)}


@mcp.tool()
def jira_my_issues(max_results: int = 15, updated_days: int = 14) -> Any:
    """Read-only: List your recently updated or assigned Jira tickets."""
    return _safe_jira(lambda jc: jc.my_issues(max_results=max_results, updated_days=updated_days))


@mcp.tool()
def jira_get_issue(issue_key: str) -> Any:
    """Read-only: Get details of a specific Jira ticket by key (e.g. RPTOP-483)."""
    return _safe_jira(lambda jc: jc.get_issue(issue_key=issue_key))


@mcp.tool()
def jira_search(jql: str, max_results: int = 15) -> Any:
    """Read-only: Search Jira tickets using JQL (e.g. 'project = RPTOP ORDER BY updated DESC')."""
    return _safe_jira(lambda jc: jc.search_issues(jql=jql, max_results=max_results))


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
