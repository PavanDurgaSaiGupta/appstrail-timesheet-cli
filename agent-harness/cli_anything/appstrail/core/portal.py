"""Core Appstrail Team & Timesheets domain operations."""

from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from cli_anything.appstrail.utils.firebase_client import AppstrailClient

IST = timezone(timedelta(hours=5, minutes=30))


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def today_ist() -> date:
    return datetime.now(IST).date()


def parse_date_str(date_str: str) -> date:
    """Parse YYYY-MM-DD (or 'today'/'yesterday') into a date object."""
    low = date_str.strip().lower()
    if low == "today":
        return today_ist()
    if low == "yesterday":
        return today_ist() - timedelta(days=1)
    return date.fromisoformat(date_str.strip())


def date_to_ist_midnight(d: date) -> datetime:
    return datetime(d.year, d.month, d.day, 0, 0, 0, tzinfo=IST)


def timestamp_to_ist_date(ts: Any) -> Optional[date]:
    if not ts or not isinstance(ts, str):
        return None
    cleaned = ts.replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(cleaned)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(IST).date()
    except ValueError:
        return None


def iso_week_str(d: date) -> str:
    iso = d.isocalendar()
    return f"{iso.year}-W{iso.week:02d}"


def week_bounds(week: Optional[str] = None) -> Tuple[str, date, date]:
    """Return (YYYY-Www, monday_date, sunday_date)."""
    if not week or week.lower() in ("current", "this"):
        ref = today_ist()
        week = iso_week_str(ref)
    elif week.lower() in ("last", "prev"):
        ref = today_ist() - timedelta(days=7)
        week = iso_week_str(ref)

    parts = week.upper().split("-W")
    if len(parts) != 2:
        raise ValueError(f"Invalid week format '{week}'. Expected YYYY-Www (e.g. 2026-W49).")
    year, wk = int(parts[0]), int(parts[1])
    monday = date.fromisocalendar(year, wk, 1)
    sunday = monday + timedelta(days=6)
    return f"{year}-W{wk:02d}", monday, sunday


def _user_query(collection: str, uid: str) -> Dict[str, Any]:
    return {
        "from": [{"collectionId": collection}],
        "where": {
            "fieldFilter": {
                "field": {"fieldPath": "userId"},
                "op": "EQUAL",
                "value": {"stringValue": uid},
            }
        },
    }


def list_projects(
    client: AppstrailClient,
    mine_only: bool = False,
    status: Optional[str] = None,
) -> List[Dict[str, Any]]:
    projects = client.list_docs("projects")
    if mine_only:
        allocs = list_allocations(client, active_only=False)
        my_ids = {a.get("projectId") for a in allocs}
        projects = [p for p in projects if p.get("id") in my_ids]
    if status:
        target = status.strip().lower()
        projects = [p for p in projects if str(p.get("status", "")).lower() == target]
    projects.sort(key=lambda p: str(p.get("name", "")).lower())
    return projects


def resolve_project(client: AppstrailClient, identifier: str) -> Dict[str, Any]:
    """Resolve a project by ID, projectCode, or case-insensitive name substring."""
    projects = client.list_docs("projects")
    needle = identifier.strip().lower()

    for p in projects:
        if p.get("id", "").lower() == needle:
            return p
    for p in projects:
        if str(p.get("projectCode", "")).lower() == needle:
            return p
    exact = [p for p in projects if str(p.get("name", "")).lower() == needle]
    if len(exact) == 1:
        return exact[0]
    partial = [p for p in projects if needle in str(p.get("name", "")).lower()]
    if len(partial) == 1:
        return partial[0]
    if len(partial) > 1:
        names = ", ".join(f"{p.get('name')} ({p.get('id')})" for p in partial[:5])
        raise ValueError(f"Ambiguous project '{identifier}'. Matches: {names}")
    raise ValueError(f"Project '{identifier}' not found.")


def get_project(client: AppstrailClient, identifier: str) -> Dict[str, Any]:
    return resolve_project(client, identifier)


def list_allocations(client: AppstrailClient, active_only: bool = False) -> List[Dict[str, Any]]:
    allocs = client.run_query(_user_query("allocations", client.uid))
    projects_by_id = {p["id"]: p for p in client.list_docs("projects")}
    today = today_ist()
    enriched: List[Dict[str, Any]] = []
    for a in allocs:
        proj = projects_by_id.get(a.get("projectId", ""), {})
        end_d = timestamp_to_ist_date(a.get("endDate"))
        is_ended = end_d is not None and end_d < today
        if active_only and is_ended:
            continue
        a["projectName"] = proj.get("name", a.get("projectId"))
        a["projectCode"] = proj.get("projectCode", "")
        a["startDateLocal"] = str(timestamp_to_ist_date(a.get("startDate")) or "")
        a["endDateLocal"] = str(end_d or "")
        enriched.append(a)
    return enriched


def list_timesheets(
    client: AppstrailClient,
    week: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    status: Optional[str] = None,
) -> List[Dict[str, Any]]:
    entries = client.run_query(_user_query("timesheets", client.uid))
    projects_by_id = {p["id"]: p for p in client.list_docs("projects")}

    start_d = parse_date_str(date_from) if date_from else None
    end_d = parse_date_str(date_to) if date_to else None
    target_week = None
    if week:
        target_week, _, _ = week_bounds(week)

    filtered: List[Dict[str, Any]] = []
    for e in entries:
        local_d = timestamp_to_ist_date(e.get("date"))
        e["dateLocal"] = str(local_d) if local_d else ""
        e["projectName"] = projects_by_id.get(e.get("projectId", ""), {}).get("name", e.get("projectId", ""))

        if target_week and e.get("week") != target_week:
            continue
        if start_d and (not local_d or local_d < start_d):
            continue
        if end_d and (not local_d or local_d > end_d):
            continue
        if status and str(e.get("status", "")).lower() != status.strip().lower():
            continue
        filtered.append(e)

    filtered.sort(key=lambda x: (x.get("dateLocal", ""), x.get("createdAt", "")))
    return filtered


def get_week_summary(client: AppstrailClient, week: Optional[str] = None) -> Dict[str, Any]:
    wk_str, monday, sunday = week_bounds(week)
    entries = list_timesheets(client, week=wk_str)
    days: Dict[str, Dict[str, Any]] = {}
    for offset in range(7):
        d = monday + timedelta(days=offset)
        days[str(d)] = {
            "date": str(d),
            "day": d.strftime("%a"),
            "hours": 0.0,
            "entries": [],
        }
    total_hours = 0.0
    for e in entries:
        h = float(e.get("hours") or 0)
        total_hours += h
        d_key = e.get("dateLocal", "")
        if d_key in days:
            days[d_key]["hours"] += h
            days[d_key]["entries"].append(e)

    return {
        "week": wk_str,
        "from": str(monday),
        "to": str(sunday),
        "totalHours": total_hours,
        "entryCount": len(entries),
        "days": list(days.values()),
    }


def _compute_hours_from_times(start_time: str, end_time: str) -> float:
    """Compute decimal hours between HH:MM start and end times."""
    sh, sm = map(int, start_time.strip().split(":"))
    eh, em = map(int, end_time.strip().split(":"))
    mins = (eh * 60 + em) - (sh * 60 + sm)
    if mins <= 0:
        raise ValueError(f"end_time ({end_time}) must be after start_time ({start_time}).")
    return round(mins / 60.0, 2)


def get_timesheet(client: AppstrailClient, entry_id: str) -> Dict[str, Any]:
    doc = client.get_doc("timesheets", entry_id)
    if doc.get("userId") != client.uid:
        raise PermissionError("Cannot view another user's timesheet entry.")
    local_d = timestamp_to_ist_date(doc.get("date"))
    doc["dateLocal"] = str(local_d) if local_d else ""
    try:
        proj = client.get_doc("projects", doc.get("projectId", ""))
        doc["projectName"] = proj.get("name", doc.get("projectId", ""))
    except Exception:
        doc["projectName"] = doc.get("projectId", "")
    return doc


def log_time(
    client: AppstrailClient,
    project: str,
    date_str: str,
    hours: Optional[float],
    description: str,
    jira: str = "",
    billable: bool = True,
    cr_id: str = "",
    cr_code: str = "",
    cr_title: str = "",
    submit: bool = False,
    start_time: Optional[str] = None,
    end_time: Optional[str] = None,
) -> Dict[str, Any]:
    if start_time and end_time:
        entry_mode = "time"
        if hours is None:
            hours = _compute_hours_from_times(start_time, end_time)
    elif start_time or end_time:
        raise ValueError("Provide both --start-time and --end-time for time-range mode.")
    else:
        entry_mode = "hours"
        if hours is None:
            raise ValueError("Provide --hours (or both --start-time and --end-time).")

    if hours <= 0 or hours > 24:
        raise ValueError("Hours must be between 0 and 24.")
    proj = resolve_project(client, project)
    d = parse_date_str(date_str)
    ts_now = now_utc()
    hours_val: Any = int(hours) if float(hours).is_integer() else float(hours)

    payload: Dict[str, Any] = {
        "userId": client.uid,
        "projectId": proj["id"],
        "crId": cr_id,
        "crCode": cr_code,
        "crTitle": cr_title,
        "date": date_to_ist_midnight(d),
        "entryMode": entry_mode,
        "startTime": start_time,
        "endTime": end_time,
        "hours": hours_val,
        "billable": billable,
        "comments": description,
        "description": description,
        "jiraTickets": jira,
        "week": iso_week_str(d),
        "status": "submitted" if submit else "draft",
        "createdAt": ts_now,
        "updatedAt": ts_now,
    }
    created = client.create_doc("timesheets", payload)
    created["dateLocal"] = str(d)
    created["projectName"] = proj.get("name", proj["id"])
    return created


def bulk_log_time(
    client: AppstrailClient,
    project: str,
    date_from: str,
    date_to: str,
    hours: float,
    description: str,
    jira: str = "",
    billable: bool = True,
    skip_weekends: bool = True,
    submit: bool = False,
) -> List[Dict[str, Any]]:
    start_d = parse_date_str(date_from)
    end_d = parse_date_str(date_to)
    if end_d < start_d:
        raise ValueError("date_to must be on or after date_from.")

    created: List[Dict[str, Any]] = []
    cur = start_d
    while cur <= end_d:
        if skip_weekends and cur.weekday() >= 5:
            cur += timedelta(days=1)
            continue
        entry = log_time(
            client=client,
            project=project,
            date_str=str(cur),
            hours=hours,
            description=description,
            jira=jira,
            billable=billable,
            submit=submit,
        )
        created.append(entry)
        cur += timedelta(days=1)
    return created


def update_timesheet(
    client: AppstrailClient,
    entry_id: str,
    project: Optional[str] = None,
    date_str: Optional[str] = None,
    hours: Optional[float] = None,
    description: Optional[str] = None,
    jira: Optional[str] = None,
    billable: Optional[bool] = None,
) -> Dict[str, Any]:
    existing = client.get_doc("timesheets", entry_id)
    if existing.get("userId") != client.uid:
        raise PermissionError("Cannot modify another user's timesheet entry.")
    if existing.get("status") not in ("draft", "rejected"):
        raise ValueError(f"Entry '{entry_id}' has status '{existing.get('status')}' and cannot be edited.")

    updates: Dict[str, Any] = {"updatedAt": now_utc()}
    if project is not None:
        updates["projectId"] = resolve_project(client, project)["id"]
    if date_str is not None:
        d = parse_date_str(date_str)
        updates["date"] = date_to_ist_midnight(d)
        updates["week"] = iso_week_str(d)
    if hours is not None:
        if hours <= 0 or hours > 24:
            raise ValueError("Hours must be between 0 and 24.")
        updates["hours"] = int(hours) if float(hours).is_integer() else float(hours)
    if description is not None:
        updates["description"] = description
        updates["comments"] = description
    if jira is not None:
        updates["jiraTickets"] = jira
    if billable is not None:
        updates["billable"] = billable

    return client.patch_doc("timesheets", entry_id, updates)


def delete_timesheet(client: AppstrailClient, entry_id: str) -> Dict[str, Any]:
    existing = client.get_doc("timesheets", entry_id)
    if existing.get("userId") != client.uid:
        raise PermissionError("Cannot delete another user's timesheet entry.")
    if existing.get("status") not in ("draft", "rejected"):
        raise ValueError(f"Entry '{entry_id}' has status '{existing.get('status')}' and cannot be deleted.")
    client.delete_doc("timesheets", entry_id)
    return {"deleted": True, "id": entry_id}


def submit_timesheets(
    client: AppstrailClient,
    week: Optional[str] = None,
    entry_id: Optional[str] = None,
) -> List[Dict[str, Any]]:
    if entry_id:
        existing = client.get_doc("timesheets", entry_id)
        if existing.get("userId") != client.uid:
            raise PermissionError("Cannot submit another user's timesheet entry.")
        if existing.get("status") == "submitted":
            return [existing]
        return [client.patch_doc("timesheets", entry_id, {"status": "submitted", "updatedAt": now_utc()})]

    wk_str, _, _ = week_bounds(week)
    drafts = list_timesheets(client, week=wk_str, status="draft")
    submitted: List[Dict[str, Any]] = []
    for d in drafts:
        res = client.patch_doc("timesheets", d["id"], {"status": "submitted", "updatedAt": now_utc()})
        submitted.append(res)
    return submitted


def copy_week_timesheets(
    client: AppstrailClient,
    from_week: str = "last",
    to_week: str = "current",
    submit: bool = False,
) -> List[Dict[str, Any]]:
    src_wk, src_mon, _ = week_bounds(from_week)
    dst_wk, dst_mon, _ = week_bounds(to_week)
    if src_wk == dst_wk:
        raise ValueError("Source and target weeks must be different.")
    delta_days = (dst_mon - src_mon).days
    entries = list_timesheets(client, week=src_wk)
    created: List[Dict[str, Any]] = []
    for e in entries:
        src_date = parse_date_str(e["dateLocal"])
        dst_date = src_date + timedelta(days=delta_days)
        new_entry = log_time(
            client=client,
            project=e["projectId"],
            date_str=str(dst_date),
            hours=float(e.get("hours") or 0),
            description=str(e.get("description") or e.get("comments") or ""),
            jira=str(e.get("jiraTickets") or ""),
            billable=bool(e.get("billable", True)),
            cr_id=str(e.get("crId") or ""),
            cr_code=str(e.get("crCode") or ""),
            cr_title=str(e.get("crTitle") or ""),
            submit=submit,
            start_time=e.get("startTime"),
            end_time=e.get("endTime"),
        )
        created.append(new_entry)
    return created


def cancel_project_request(client: AppstrailClient, request_id: str) -> Dict[str, Any]:
    existing = client.get_doc("projectRequests", request_id)
    if existing.get("userId") != client.uid:
        raise PermissionError("Cannot cancel another user's project request.")
    if existing.get("status") != "pending":
        raise ValueError(f"Request '{request_id}' has status '{existing.get('status')}' and cannot be cancelled.")
    client.delete_doc("projectRequests", request_id)
    return {"cancelled": True, "id": request_id}


def list_project_requests(client: AppstrailClient) -> List[Dict[str, Any]]:
    return client.run_query(_user_query("projectRequests", client.uid))


def create_project_request(
    client: AppstrailClient,
    project: str,
    requested_pct: int,
    preferred_team: str = "Developer",
    notes: str = "",
) -> Dict[str, Any]:
    if requested_pct <= 0 or requested_pct > 100:
        raise ValueError("requested_pct must be between 1 and 100.")
    proj = resolve_project(client, project)
    profile = get_profile(client)
    ts_now = now_utc()
    payload: Dict[str, Any] = {
        "userId": client.uid,
        "employeeName": profile.get("displayName", ""),
        "employeeDesignation": profile.get("designation", ""),
        "projectId": proj["id"],
        "projectName": proj.get("name", ""),
        "projectCode": proj.get("projectCode", ""),
        "pmId": proj.get("pmId", ""),
        "requestedPct": int(requested_pct),
        "preferredTeam": preferred_team,
        "notes": notes,
        "status": "pending",
        "pmStatus": "pending",
        "hrStatus": "pending",
        "assignedPct": None,
        "pmActionAt": None,
        "pmActionBy": None,
        "pmActionByName": "",
        "pmNote": "",
        "hrActionAt": None,
        "hrActionBy": None,
        "hrActionByName": "",
        "createdAt": ts_now,
        "updatedAt": ts_now,
    }
    return client.create_doc("projectRequests", payload)


def get_profile(client: AppstrailClient) -> Dict[str, Any]:
    return client.get_doc("users", client.uid)


def update_profile(
    client: AppstrailClient,
    phone: Optional[str] = None,
    skills: Optional[List[str]] = None,
) -> Dict[str, Any]:
    updates: Dict[str, Any] = {"updatedAt": now_utc()}
    if phone is not None:
        updates["phone"] = phone
    if skills is not None:
        updates["skills"] = skills
    return client.patch_doc("users", client.uid, updates)


def get_dashboard(client: AppstrailClient) -> Dict[str, Any]:
    profile = get_profile(client)
    allocs = list_allocations(client, active_only=True)
    my_projects = list_projects(client, mine_only=True, status="Active")
    all_ts = list_timesheets(client)
    pending_ts = [t for t in all_ts if t.get("status") in ("draft", "submitted")]
    this_week = get_week_summary(client, "current")
    total_alloc_pct = sum(int(a.get("percentage") or 0) for a in allocs)

    return {
        "user": {
            "name": profile.get("displayName"),
            "email": profile.get("email"),
            "designation": profile.get("designation"),
            "department": profile.get("department"),
            "employeeId": profile.get("employeeId"),
        },
        "activeProjectsCount": len(my_projects),
        "totalAllocationPct": total_alloc_pct,
        "pendingTimesheetsCount": len(pending_ts),
        "thisWeekHours": this_week["totalHours"],
        "thisWeek": this_week["week"],
        "activeProjects": [
            {
                "id": p.get("id"),
                "name": p.get("name"),
                "code": p.get("projectCode"),
                "client": p.get("client"),
                "status": p.get("status"),
            }
            for p in my_projects
        ],
    }
