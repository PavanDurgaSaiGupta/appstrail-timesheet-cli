"""CLI & REPL entrypoint for cli-anything-appstrail."""

from __future__ import annotations

import json
import shlex
import sys
from typing import Any, Callable, Dict, List, Optional

import click

from cli_anything.appstrail import __version__
from cli_anything.appstrail.core import portal
from cli_anything.appstrail.utils.firebase_client import (
    AppstrailClient,
    AuthError,
    FirestoreError,
)
from cli_anything.appstrail.utils.repl_skin import ReplSkin

skin = ReplSkin("appstrail", version=__version__)


def _emit(ctx: click.Context, data: Any, human_fn: Optional[Callable[[Any], None]] = None) -> None:
    if ctx.obj.get("json"):
        click.echo(json.dumps(data, indent=2, default=str))
    elif human_fn is not None:
        human_fn(data)
    else:
        click.echo(json.dumps(data, indent=2, default=str))


def _prompt_connect(client: AppstrailClient) -> bool:
    """Interactive first-time connection prompt (token or email/password)."""
    skin.warning("No active Appstrail session found. Let's connect your account.")
    mode = click.prompt(
        "Connect using [token / email]",
        type=click.Choice(["token", "email"], case_sensitive=False),
        default="email",
    )
    if mode.lower() == "token":
        tok = click.prompt("Paste your Appstrail/Firebase refresh token", hide_input=True)
        res = client.connect_with_token(tok)
    else:
        email = click.prompt("Appstrail email")
        password = click.prompt("Password", hide_input=True)
        res = client.login(email, password)
    skin.success(f"Connected as {res.get('displayName') or res.get('email')} ({res.get('uid')})")
    return True


def _handle_errors(ctx: click.Context, fn: Callable[[], Any]) -> Any:
    client: AppstrailClient = ctx.obj["client"]
    try:
        return fn()
    except AuthError as exc:
        if exc.code == "AUTH_REQUIRED" and not ctx.obj.get("json") and sys.stdin.isatty():
            try:
                _prompt_connect(client)
                return fn()
            except Exception as inner:
                skin.error(str(inner))
                ctx.exit(1)
        if ctx.obj.get("json"):
            payload: Dict[str, Any] = {"error": str(exc), "code": exc.code}
            if exc.code == "AUTH_REQUIRED":
                payload["actions"] = [
                    "cli-anything-appstrail auth connect --token <refresh_token>",
                    "cli-anything-appstrail auth login --email <email> --password <password>",
                    "Set APPSTRAIL_TOKEN or (APPSTRAIL_EMAIL + APPSTRAIL_PASSWORD)",
                ]
            click.echo(json.dumps(payload), err=True)
        else:
            skin.error(str(exc))
        ctx.exit(1)
    except (FirestoreError, ValueError, PermissionError) as exc:
        if ctx.obj.get("json"):
            click.echo(json.dumps({"error": str(exc)}), err=True)
        else:
            skin.error(str(exc))
        ctx.exit(1)


@click.group(invoke_without_command=True)
@click.option("--json", "as_json", is_flag=True, help="Output machine-readable JSON.")
@click.version_option(__version__, prog_name="cli-anything-appstrail")
@click.pass_context
def cli(ctx: click.Context, as_json: bool) -> None:
    """Appstrail Team & Timesheets CLI (https://timesheet.appstrail.in)."""
    ctx.ensure_object(dict)
    ctx.obj["json"] = as_json
    if "client" not in ctx.obj:
        ctx.obj["client"] = AppstrailClient()
    if ctx.invoked_subcommand is None:
        ctx.invoke(repl)


# ---------------------------------------------------------------------------
# AUTH
# ---------------------------------------------------------------------------
@cli.group()
def auth() -> None:
    """Manage Appstrail Firebase authentication & session."""


@auth.command("login")
@click.option("--email", prompt=True, envvar="APPSTRAIL_EMAIL", help="Appstrail account email.")
@click.option(
    "--password",
    prompt=True,
    hide_input=True,
    envvar="APPSTRAIL_PASSWORD",
    help="Account password.",
)
@click.pass_context
def auth_login(ctx: click.Context, email: str, password: str) -> None:
    """Sign in and cache the session token locally."""
    client: AppstrailClient = ctx.obj["client"]
    res = _handle_errors(ctx, lambda: client.login(email, password))
    _emit(
        ctx,
        res,
        lambda d: skin.success(f"Signed in as {d.get('displayName') or d.get('email')} ({d.get('uid')})"),
    )


@auth.command("status")
@click.pass_context
def auth_status(ctx: click.Context) -> None:
    """Show current authentication status."""
    client: AppstrailClient = ctx.obj["client"]
    info = client.auth_info()

    def _show(d: Dict[str, Any]) -> None:
        if not d.get("authenticated"):
            skin.warning("Not logged in. Run `auth login`.")
            return
        skin.status("Email", str(d.get("email")))
        skin.status("Name", str(d.get("displayName")))
        skin.status("UID", str(d.get("uid")))
        skin.status("Expires in", f"{d.get('expiresInSeconds')}s")

    _emit(ctx, info, _show)


@auth.command("refresh")
@click.pass_context
def auth_refresh(ctx: click.Context) -> None:
    """Refresh the Firebase ID token."""
    client: AppstrailClient = ctx.obj["client"]
    res = _handle_errors(ctx, client.refresh)
    _emit(ctx, res, lambda d: skin.success(f"Token refreshed (valid {d.get('expiresInSeconds')}s)"))


@auth.command("connect")
@click.option(
    "--token",
    prompt="Refresh token",
    hide_input=True,
    envvar="APPSTRAIL_TOKEN",
    help="Firebase refresh token (export via `auth token`).",
)
@click.pass_context
def auth_connect(ctx: click.Context, token: str) -> None:
    """Connect directly using a refresh token (no password needed)."""
    client: AppstrailClient = ctx.obj["client"]
    res = _handle_errors(ctx, lambda: client.connect_with_token(token))
    _emit(
        ctx,
        res,
        lambda d: skin.success(f"Connected via token as {d.get('displayName') or d.get('email')} ({d.get('uid')})"),
    )


@auth.command("token")
@click.pass_context
def auth_token(ctx: click.Context) -> None:
    """Print your portable refresh token (for APPSTRAIL_TOKEN / `auth connect`)."""
    client: AppstrailClient = ctx.obj["client"]
    tok = _handle_errors(ctx, client.export_token)
    _emit(ctx, {"refreshToken": tok}, lambda d: click.echo(d["refreshToken"]))


@auth.command("logout")
@click.pass_context
def auth_logout(ctx: click.Context) -> None:
    """Clear the saved local session."""
    client: AppstrailClient = ctx.obj["client"]
    client.clear_session()
    _emit(ctx, {"authenticated": False}, lambda _: skin.success("Logged out."))


# ---------------------------------------------------------------------------
# DASHBOARD
# ---------------------------------------------------------------------------
@cli.command("dashboard")
@click.pass_context
def dashboard_cmd(ctx: click.Context) -> None:
    """Show Dashboard summary (projects, allocation %, pending timesheets, this week)."""
    client: AppstrailClient = ctx.obj["client"]
    data = _handle_errors(ctx, lambda: portal.get_dashboard(client))

    def _show(d: Dict[str, Any]) -> None:
        u = d["user"]
        skin.section(f"{u.get('name')} — {u.get('designation')} ({u.get('department')})")
        skin.status("Active Projects", str(d["activeProjectsCount"]))
        skin.status("Total Allocation", f"{d['totalAllocationPct']}%")
        skin.status("Pending Timesheets", str(d["pendingTimesheetsCount"]))
        skin.status(f"Logged ({d['thisWeek']})", f"{d['thisWeekHours']}h")
        if d["activeProjects"]:
            rows = [[p["code"], p["name"], p["client"], p["status"]] for p in d["activeProjects"]]
            skin.table(["Code", "Project", "Client", "Status"], rows)

    _emit(ctx, data, _show)


# ---------------------------------------------------------------------------
# TIMESHEET
# ---------------------------------------------------------------------------
@cli.group()
def timesheet() -> None:
    """Log, inspect, update, and submit timesheets."""


@timesheet.command("list")
@click.option("--week", default=None, help="ISO week (e.g. 2026-W49, 'current', 'last').")
@click.option("--from", "date_from", default=None, help="Start date (YYYY-MM-DD).")
@click.option("--to", "date_to", default=None, help="End date (YYYY-MM-DD).")
@click.option("--status", default=None, help="Filter by status (draft, submitted, approved, rejected).")
@click.pass_context
def timesheet_list(
    ctx: click.Context,
    week: Optional[str],
    date_from: Optional[str],
    date_to: Optional[str],
    status: Optional[str],
) -> None:
    """List timesheet entries."""
    client: AppstrailClient = ctx.obj["client"]
    entries = _handle_errors(
        ctx, lambda: portal.list_timesheets(client, week=week, date_from=date_from, date_to=date_to, status=status)
    )

    def _show(items: List[Dict[str, Any]]) -> None:
        if not items:
            skin.info("No timesheet entries found.")
            return
        rows = [
            [
                e.get("id", ""),
                e.get("dateLocal", ""),
                e.get("week", ""),
                f"{e.get('hours', 0)}h",
                e.get("status", ""),
                str(e.get("projectName", ""))[:28],
                str(e.get("description", "")).replace("\n", " ")[:40],
            ]
            for e in items
        ]
        skin.table(["ID", "Date", "Week", "Hours", "Status", "Project", "Description"], rows)

    _emit(ctx, entries, _show)


@timesheet.command("week")
@click.option("--week", default="current", help="ISO week (e.g. 2026-W49, 'current', 'last').")
@click.pass_context
def timesheet_week(ctx: click.Context, week: str) -> None:
    """Show Mon-Sun weekly timesheet breakdown."""
    client: AppstrailClient = ctx.obj["client"]
    summary = _handle_errors(ctx, lambda: portal.get_week_summary(client, week=week))

    def _show(d: Dict[str, Any]) -> None:
        skin.section(f"Week {d['week']} ({d['from']} to {d['to']}) — Total: {d['totalHours']}h")
        rows = []
        for day in d["days"]:
            statuses = ", ".join(sorted({e.get("status", "") for e in day["entries"]})) or "-"
            projs = ", ".join(sorted({str(e.get("projectName", "")) for e in day["entries"]})) or "-"
            rows.append([day["day"], day["date"], f"{day['hours']}h", str(len(day["entries"])), statuses, projs[:32]])
        skin.table(["Day", "Date", "Hours", "Entries", "Status", "Projects"], rows)

    _emit(ctx, summary, _show)


@timesheet.command("get")
@click.argument("entry_id")
@click.pass_context
def timesheet_get(ctx: click.Context, entry_id: str) -> None:
    """Show full details of a single timesheet entry."""
    client: AppstrailClient = ctx.obj["client"]
    entry = _handle_errors(ctx, lambda: portal.get_timesheet(client, entry_id))

    def _show(e: Dict[str, Any]) -> None:
        skin.section(f"Timesheet {e.get('id')} ({e.get('status')})")
        for k in ("dateLocal", "week", "projectName", "entryMode", "startTime", "endTime", "hours", "billable", "jiraTickets", "description"):
            if e.get(k) not in (None, ""):
                skin.status(k, str(e[k]))

    _emit(ctx, entry, _show)


@timesheet.command("log")
@click.option("--project", required=True, help="Project ID, code, or name substring.")
@click.option("--date", "date_str", default="today", show_default=True, help="Date (YYYY-MM-DD, 'today', 'yesterday').")
@click.option("--hours", default=None, type=float, help="Hours worked (auto-calculated if --start-time/--end-time given).")
@click.option("--start-time", default=None, help="Start time HH:MM (24h, e.g. 09:00) for time-range mode.")
@click.option("--end-time", default=None, help="End time HH:MM (24h, e.g. 13:00) for time-range mode.")
@click.option("--description", "-d", required=True, help="Work description / comments.")
@click.option("--jira", default="", help="Jira ticket URL or key.")
@click.option("--billable/--non-billable", default=True, show_default=True, help="Billable flag.")
@click.option("--cr-id", default="", help="Change Request ID (optional).")
@click.option("--cr-code", default="", help="Change Request code (optional).")
@click.option("--cr-title", default="", help="Change Request title (optional).")
@click.option("--submit", is_flag=True, help="Submit immediately instead of saving as draft.")
@click.pass_context
def timesheet_log(
    ctx: click.Context,
    project: str,
    date_str: str,
    hours: Optional[float],
    start_time: Optional[str],
    end_time: Optional[str],
    description: str,
    jira: str,
    billable: bool,
    cr_id: str,
    cr_code: str,
    cr_title: str,
    submit: bool,
) -> None:
    """Log a timesheet entry (hourly or start/end time range)."""
    client: AppstrailClient = ctx.obj["client"]
    entry = _handle_errors(
        ctx,
        lambda: portal.log_time(
            client,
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
        ),
    )
    _emit(
        ctx,
        entry,
        lambda e: skin.success(
            f"Logged {e.get('hours')}h on {e.get('dateLocal')} [{e.get('status')}] "
            f"for {e.get('projectName')} (id={e.get('id')})"
        ),
    )


@timesheet.command("copy-week")
@click.option("--from-week", default="last", show_default=True, help="Source ISO week (e.g. 2026-W48 or 'last').")
@click.option("--to-week", default="current", show_default=True, help="Target ISO week (e.g. 2026-W49 or 'current').")
@click.option("--submit", is_flag=True, help="Submit copied entries immediately.")
@click.pass_context
def timesheet_copy_week(ctx: click.Context, from_week: str, to_week: str, submit: bool) -> None:
    """Copy all timesheet entries from one week into another."""
    client: AppstrailClient = ctx.obj["client"]
    entries = _handle_errors(
        ctx, lambda: portal.copy_week_timesheets(client, from_week=from_week, to_week=to_week, submit=submit)
    )
    _emit(ctx, entries, lambda items: skin.success(f"Copied {len(items)} entry(ies) from {from_week} to {to_week}."))


@timesheet.command("bulk-log")
@click.option("--project", required=True, help="Project ID, code, or name substring.")
@click.option("--from", "date_from", required=True, help="Start date (YYYY-MM-DD).")
@click.option("--to", "date_to", required=True, help="End date (YYYY-MM-DD).")
@click.option("--hours", required=True, type=float, help="Hours per day.")
@click.option("--description", "-d", required=True, help="Work description / comments.")
@click.option("--jira", default="", help="Jira ticket URL or key.")
@click.option("--billable/--non-billable", default=True, show_default=True)
@click.option("--include-weekends", is_flag=True, help="Include Saturday & Sunday.")
@click.option("--submit", is_flag=True, help="Submit immediately instead of saving as draft.")
@click.pass_context
def timesheet_bulk_log(
    ctx: click.Context,
    project: str,
    date_from: str,
    date_to: str,
    hours: float,
    description: str,
    jira: str,
    billable: bool,
    include_weekends: bool,
    submit: bool,
) -> None:
    """Log the same entry across a date range (skips weekends by default)."""
    client: AppstrailClient = ctx.obj["client"]
    entries = _handle_errors(
        ctx,
        lambda: portal.bulk_log_time(
            client,
            project=project,
            date_from=date_from,
            date_to=date_to,
            hours=hours,
            description=description,
            jira=jira,
            billable=billable,
            skip_weekends=not include_weekends,
            submit=submit,
        ),
    )
    _emit(ctx, entries, lambda items: skin.success(f"Created {len(items)} timesheet entries."))


@timesheet.command("update")
@click.argument("entry_id")
@click.option("--project", default=None)
@click.option("--date", "date_str", default=None)
@click.option("--hours", type=float, default=None)
@click.option("--description", "-d", default=None)
@click.option("--jira", default=None)
@click.option("--billable/--non-billable", default=None)
@click.pass_context
def timesheet_update(
    ctx: click.Context,
    entry_id: str,
    project: Optional[str],
    date_str: Optional[str],
    hours: Optional[float],
    description: Optional[str],
    jira: Optional[str],
    billable: Optional[bool],
) -> None:
    """Update a draft timesheet entry."""
    client: AppstrailClient = ctx.obj["client"]
    updated = _handle_errors(
        ctx,
        lambda: portal.update_timesheet(
            client,
            entry_id=entry_id,
            project=project,
            date_str=date_str,
            hours=hours,
            description=description,
            jira=jira,
            billable=billable,
        ),
    )
    _emit(ctx, updated, lambda e: skin.success(f"Updated entry {e.get('id')}"))


@timesheet.command("delete")
@click.argument("entry_id")
@click.pass_context
def timesheet_delete(ctx: click.Context, entry_id: str) -> None:
    """Delete a draft timesheet entry."""
    client: AppstrailClient = ctx.obj["client"]
    res = _handle_errors(ctx, lambda: portal.delete_timesheet(client, entry_id))
    _emit(ctx, res, lambda d: skin.success(f"Deleted entry {d.get('id')}"))


@timesheet.command("submit")
@click.option("--week", default="current", help="Submit all draft entries in this ISO week.")
@click.option("--id", "entry_id", default=None, help="Submit a single entry ID instead of a whole week.")
@click.pass_context
def timesheet_submit(ctx: click.Context, week: str, entry_id: Optional[str]) -> None:
    """Submit draft timesheet entries for approval."""
    client: AppstrailClient = ctx.obj["client"]
    res = _handle_errors(ctx, lambda: portal.submit_timesheets(client, week=week, entry_id=entry_id))
    _emit(ctx, res, lambda items: skin.success(f"Submitted {len(items)} timesheet entry(ies) for approval."))


# ---------------------------------------------------------------------------
# PROJECT
# ---------------------------------------------------------------------------
@cli.group()
def project() -> None:
    """Inspect projects."""


@project.command("list")
@click.option("--mine", is_flag=True, help="Only show projects you are allocated to.")
@click.option("--status", default=None, help="Filter by status (e.g. Active, Planning, Completed).")
@click.pass_context
def project_list(ctx: click.Context, mine: bool, status: Optional[str]) -> None:
    """List projects."""
    client: AppstrailClient = ctx.obj["client"]
    items = _handle_errors(ctx, lambda: portal.list_projects(client, mine_only=mine, status=status))

    def _show(projs: List[Dict[str, Any]]) -> None:
        if not projs:
            skin.info("No projects found.")
            return
        rows = [
            [p.get("id", ""), p.get("projectCode", ""), p.get("name", "")[:32], p.get("client", ""), p.get("status", "")]
            for p in projs
        ]
        skin.table(["ID", "Code", "Name", "Client", "Status"], rows)

    _emit(ctx, items, _show)


@project.command("get")
@click.argument("identifier")
@click.pass_context
def project_get(ctx: click.Context, identifier: str) -> None:
    """Get details for a project by ID, code, or name."""
    client: AppstrailClient = ctx.obj["client"]
    proj = _handle_errors(ctx, lambda: portal.get_project(client, identifier))

    def _show(p: Dict[str, Any]) -> None:
        skin.section(f"{p.get('name')} ({p.get('projectCode')})")
        for key in ("id", "client", "status", "type", "billingType", "criticality", "remarks", "description"):
            if p.get(key):
                skin.status(key, str(p[key]))

    _emit(ctx, proj, _show)


# ---------------------------------------------------------------------------
# ALLOCATION
# ---------------------------------------------------------------------------
@cli.group()
def allocation() -> None:
    """View your project allocations."""


@allocation.command("list")
@click.option("--active-only", is_flag=True, help="Hide ended/expired allocations.")
@click.pass_context
def allocation_list(ctx: click.Context, active_only: bool) -> None:
    """List your resource allocations."""
    client: AppstrailClient = ctx.obj["client"]
    items = _handle_errors(ctx, lambda: portal.list_allocations(client, active_only=active_only))

    def _show(allocs: List[Dict[str, Any]]) -> None:
        if not allocs:
            skin.info("No allocations found.")
            return
        rows = [
            [
                a.get("projectName", ""),
                f"{a.get('percentage', 0)}%",
                a.get("startDateLocal", ""),
                a.get("endDateLocal", "") or "—",
                a.get("bookingType", ""),
                a.get("status", ""),
            ]
            for a in allocs
        ]
        skin.table(["Project", "Allocation", "Start", "End", "Type", "Status"], rows)

    _emit(ctx, items, _show)


# ---------------------------------------------------------------------------
# PROJECT REQUESTS
# ---------------------------------------------------------------------------
@cli.group()
def request() -> None:
    """View and create project assignment requests."""


@request.command("list")
@click.pass_context
def request_list(ctx: click.Context) -> None:
    """List your project requests."""
    client: AppstrailClient = ctx.obj["client"]
    items = _handle_errors(ctx, lambda: portal.list_project_requests(client))

    def _show(reqs: List[Dict[str, Any]]) -> None:
        if not reqs:
            skin.info("No project requests found.")
            return
        rows = [
            [
                r.get("id", ""),
                r.get("projectName", ""),
                f"{r.get('requestedPct', 0)}%",
                r.get("preferredTeam", ""),
                r.get("status", ""),
            ]
            for r in reqs
        ]
        skin.table(["ID", "Project", "Requested %", "Team", "Status"], rows)

    _emit(ctx, items, _show)


@request.command("create")
@click.option("--project", required=True, help="Project ID, code, or name.")
@click.option("--pct", required=True, type=int, help="Requested allocation percentage (1-100).")
@click.option("--team", default="Developer", show_default=True, help="Preferred team.")
@click.option("--notes", default="", help="Optional notes for PM/HR.")
@click.pass_context
def request_create(ctx: click.Context, project: str, pct: int, team: str, notes: str) -> None:
    """Request assignment to a project."""
    client: AppstrailClient = ctx.obj["client"]
    req_doc = _handle_errors(
        ctx, lambda: portal.create_project_request(client, project=project, requested_pct=pct, preferred_team=team, notes=notes)
    )
    _emit(ctx, req_doc, lambda d: skin.success(f"Created request {d.get('id')} for {d.get('projectName')} ({pct}%)"))


@request.command("cancel")
@click.argument("request_id")
@click.pass_context
def request_cancel(ctx: click.Context, request_id: str) -> None:
    """Cancel a pending project request."""
    client: AppstrailClient = ctx.obj["client"]
    res = _handle_errors(ctx, lambda: portal.cancel_project_request(client, request_id))
    _emit(ctx, res, lambda d: skin.success(f"Cancelled request {d.get('id')}"))


# ---------------------------------------------------------------------------
# PROFILE
# ---------------------------------------------------------------------------
@cli.group()
def profile() -> None:
    """View and update your profile."""


@profile.command("show")
@click.pass_context
def profile_show(ctx: click.Context) -> None:
    """Show your Appstrail profile."""
    client: AppstrailClient = ctx.obj["client"]
    prof = _handle_errors(ctx, lambda: portal.get_profile(client))

    def _show(p: Dict[str, Any]) -> None:
        skin.section(f"{p.get('displayName')} ({p.get('email')})")
        for k in ("employeeId", "designation", "department", "employmentType", "phone", "availability", "role", "skills"):
            skin.status(k, str(p.get(k, "")))

    _emit(ctx, prof, _show)


@profile.command("update")
@click.option("--phone", default=None, help="Update phone number.")
@click.option("--skills", default=None, help="Comma-separated list of skills.")
@click.pass_context
def profile_update(ctx: click.Context, phone: Optional[str], skills: Optional[str]) -> None:
    """Update editable profile fields (phone, skills)."""
    client: AppstrailClient = ctx.obj["client"]
    skills_list = [s.strip() for s in skills.split(",") if s.strip()] if skills is not None else None
    updated = _handle_errors(ctx, lambda: portal.update_profile(client, phone=phone, skills=skills_list))
    _emit(ctx, updated, lambda _: skin.success("Profile updated."))


@profile.command("change-password")
@click.option("--new-password", prompt=True, hide_input=True, confirmation_prompt=True, help="New password (min 6 chars).")
@click.pass_context
def profile_change_password(ctx: click.Context, new_password: str) -> None:
    """Change your Appstrail account password."""
    client: AppstrailClient = ctx.obj["client"]
    res = _handle_errors(ctx, lambda: client.change_password(new_password))
    _emit(ctx, res, lambda d: skin.success(f"Password updated for {d.get('email')}."))


# ---------------------------------------------------------------------------
# REPL
# ---------------------------------------------------------------------------
REPL_COMMANDS = {
    "auth login|status|refresh|logout": "Authentication & session management",
    "dashboard": "Show dashboard summary",
    "timesheet list|week|log|bulk-log|update|delete|submit": "Manage timesheets",
    "project list|get": "Browse projects",
    "allocation list": "View your project allocations",
    "request list|create": "View or request project assignments",
    "profile show|update": "View or update your profile",
    "help": "Show this help message",
    "exit / quit": "Exit the REPL",
}


@cli.command("repl", hidden=True)
@click.pass_context
def repl(ctx: click.Context) -> None:
    """Start the interactive Appstrail REPL."""
    skin.print_banner()
    pt_session = skin.create_prompt_session()
    client: AppstrailClient = ctx.obj["client"]

    if not client.auth_info().get("authenticated") and sys.stdin.isatty():
        try:
            _prompt_connect(client)
        except (EOFError, KeyboardInterrupt, click.Abort):
            skin.info("Skipped login. Run `auth login` or `auth connect --token <token>` anytime.")
        except Exception as exc:
            skin.error(str(exc))

    while True:
        info = client.auth_info()
        label = info.get("email") if info.get("authenticated") else "logged-out"
        try:
            line = skin.get_input(pt_session, project_name=str(label))
        except (EOFError, KeyboardInterrupt):
            skin.print_goodbye()
            break

        line = line.strip()
        if not line:
            continue
        if line in ("exit", "quit", "q"):
            skin.print_goodbye()
            break
        if line in ("help", "?"):
            skin.help(REPL_COMMANDS)
            continue

        try:
            args = shlex.split(line)
        except ValueError as exc:
            skin.error(f"Parse error: {exc}")
            continue

        try:
            cli.main(args=args, prog_name="cli-anything-appstrail", standalone_mode=False, obj=ctx.obj)
        except SystemExit:
            pass
        except Exception as exc:
            skin.error(str(exc))


def main() -> None:
    cli(obj={})


if __name__ == "__main__":
    main()
