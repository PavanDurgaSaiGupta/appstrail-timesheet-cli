"""OpenAPI / REST API connector for Web ChatGPT Actions, Gemini Extensions, and HTTP clients."""

from __future__ import annotations

import os
import argparse
import json
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from cli_anything.appstrail import __version__
from cli_anything.appstrail.core import portal
from cli_anything.appstrail.mcp_server import (
    get_stateless_mcp_app,
    jira_creds_var,
    mcp as mcp_server,
    request_token_var,
)
from cli_anything.appstrail.oauth import _base_url, decode_token_bundle, router as oauth_router
from cli_anything.appstrail.utils.firebase_client import (
    AppstrailClient,
    AuthError,
    FirestoreError,
)

_mcp_app = get_stateless_mcp_app()


@asynccontextmanager
async def _lifespan(_app: FastAPI):
    sm = getattr(mcp_server, "session_manager", None)
    if sm is not None:
        async with sm.run():
            yield
    else:
        yield


app = FastAPI(
    title="Timesheets - Jira Connector API",
    version=__version__,
    description=(
        "REST / OpenAPI 3.1 & MCP connector for Appstrail Team & Timesheets "
        "(https://timesheet.appstrail.in) + read-only Atlassian Jira. "
        "Compatible with Gemini Web Connectors (/mcp/), Claude, ChatGPT Custom GPT Actions (/openapi.json)."
    ),
    lifespan=_lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "Accept", "X-Appstrail-Token"],
)


@app.middleware("http")
async def _token_context_middleware(request: Request, call_next):
    auth_header = request.headers.get("authorization", "")
    token_val: Optional[str] = None
    if auth_header.lower().startswith("bearer "):
        token_val = auth_header.split(" ", 1)[1].strip() or None
    if not token_val:
        token_val = request.headers.get("x-appstrail-token") or request.query_params.get("token")

    # Trigger OAuth 2.0 redirect flow when an unauthenticated MCP client connects
    if request.url.path.startswith("/mcp") and not token_val and not os.environ.get("APPSTRAIL_TOKEN"):
        base = _base_url(request)
        return JSONResponse(
            {"error": "unauthorized", "error_description": "Sign in to Appstrail to connect."},
            status_code=401,
            headers={
                "WWW-Authenticate": f'Bearer resource_metadata="{base}/.well-known/oauth-protected-resource"'
            },
        )

    # In stateless serverless mode (Vercel), GET /mcp SSE streams would hang for 300s.
    # Per MCP Streamable HTTP spec, return 405 Method Not Allowed when GET SSE is not offered.
    if request.url.path in ("/mcp", "/mcp/") and request.method == "GET":
        return JSONResponse(
            {"error": "method_not_allowed", "detail": "Stateless MCP server uses POST /mcp/."},
            status_code=405,
            headers={"Allow": "POST, DELETE"},
        )

    rt_val, jira_creds = decode_token_bundle(token_val)
    reset_tok = request_token_var.set(rt_val)
    reset_jira = jira_creds_var.set(jira_creds)
    try:
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("Cache-Control", "no-store")
        return response
    finally:
        jira_creds_var.reset(reset_jira)
        request_token_var.reset(reset_tok)


app.include_router(oauth_router)
app.mount("/mcp", _mcp_app)


def _get_client(
    authorization: Optional[str] = Header(default=None),
    x_appstrail_token: Optional[str] = Header(default=None),
) -> AppstrailClient:
    """Resolve an AppstrailClient from Bearer/X-Appstrail-Token header or local/env session."""
    token: Optional[str] = None
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization.split(" ", 1)[1].strip() or None
    elif x_appstrail_token:
        token = x_appstrail_token.strip() or None

    if token:
        rt_val, _ = decode_token_bundle(token)
        client = AppstrailClient(persist=False)
        try:
            client.connect_with_token(rt_val or token)
        except AuthError as exc:
            raise HTTPException(status_code=401, detail=str(exc)) from exc
        return client
    return AppstrailClient()


def _run(fn):
    try:
        return fn()
    except AuthError as exc:
        raise HTTPException(status_code=401, detail={"error": str(exc), "code": exc.code}) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FirestoreError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


# ---------------------------------------------------------------------------
# Request Models
# ---------------------------------------------------------------------------
class LoginRequest(BaseModel):
    email: str
    password: str


class TokenConnectRequest(BaseModel):
    token: str = Field(..., description="Firebase refresh token from `cli-anything-appstrail auth token`.")


class LogTimeRequest(BaseModel):
    project: str = Field(..., description="Project ID, code, or name substring.")
    date_str: str = Field("today", description="YYYY-MM-DD, 'today', or 'yesterday'.")
    hours: Optional[float] = Field(None, description="Hours worked (auto-calculated if start_time/end_time set).")
    start_time: Optional[str] = Field(None, description="HH:MM 24h start time.")
    end_time: Optional[str] = Field(None, description="HH:MM 24h end time.")
    description: str = Field(..., description="Work description / comments.")
    jira: str = Field("", description="Jira ticket URL or key.")
    billable: bool = True
    submit: bool = False


class BulkLogRequest(BaseModel):
    project: str
    date_from: str = Field(..., description="Start date YYYY-MM-DD.")
    date_to: str = Field(..., description="End date YYYY-MM-DD.")
    hours: float
    description: str
    jira: str = ""
    billable: bool = True
    skip_weekends: bool = True
    submit: bool = False


class CopyWeekRequest(BaseModel):
    from_week: str = "last"
    to_week: str = "current"
    submit: bool = False


class UpdateTimesheetRequest(BaseModel):
    project: Optional[str] = None
    date_str: Optional[str] = None
    hours: Optional[float] = None
    description: Optional[str] = None
    jira: Optional[str] = None
    billable: Optional[bool] = None


class SubmitTimesheetRequest(BaseModel):
    week: str = "current"
    entry_id: Optional[str] = None


class CreateProjectRequestBody(BaseModel):
    project: str
    requested_pct: int = Field(..., ge=1, le=100)
    preferred_team: str = "Developer"
    notes: str = ""


class UpdateProfileRequest(BaseModel):
    phone: Optional[str] = None
    skills: Optional[List[str]] = None


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------
@app.get("/health", operation_id="healthCheck")
def health() -> Dict[str, str]:
    return {"status": "ok", "version": __version__}


@app.get("/auth/status", operation_id="getAuthStatus")
def auth_status(client: AppstrailClient = Depends(_get_client)) -> Dict[str, Any]:
    return client.auth_info()


@app.post("/auth/login", operation_id="authLogin")
def auth_login(body: LoginRequest) -> Dict[str, Any]:
    client = AppstrailClient()
    return _run(lambda: client.login(body.email, body.password))


@app.post("/auth/connect", operation_id="authConnect")
def auth_connect(body: TokenConnectRequest) -> Dict[str, Any]:
    client = AppstrailClient()
    return _run(lambda: client.connect_with_token(body.token))


@app.get("/dashboard", operation_id="getDashboard")
def get_dashboard(client: AppstrailClient = Depends(_get_client)) -> Dict[str, Any]:
    return _run(lambda: portal.get_dashboard(client))


@app.get("/timesheets/week", operation_id="getTimesheetWeek")
def get_timesheet_week(
    week: str = Query("current", description="ISO week ('current', 'last', or 'YYYY-Www')."),
    client: AppstrailClient = Depends(_get_client),
) -> Dict[str, Any]:
    return _run(lambda: portal.get_week_summary(client, week=week))


@app.get("/timesheets", operation_id="listTimesheets")
def list_timesheets(
    week: Optional[str] = None,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    status: Optional[str] = None,
    client: AppstrailClient = Depends(_get_client),
) -> List[Dict[str, Any]]:
    return _run(
        lambda: portal.list_timesheets(
            client, week=week, date_from=date_from, date_to=date_to, status=status
        )
    )


@app.get("/timesheets/{entry_id}", operation_id="getTimesheet")
def get_timesheet(entry_id: str, client: AppstrailClient = Depends(_get_client)) -> Dict[str, Any]:
    return _run(lambda: portal.get_timesheet(client, entry_id))


@app.post("/timesheets", operation_id="logTime")
def log_time(body: LogTimeRequest, client: AppstrailClient = Depends(_get_client)) -> Dict[str, Any]:
    return _run(
        lambda: portal.log_time(
            client,
            project=body.project,
            date_str=body.date_str,
            hours=body.hours,
            description=body.description,
            jira=body.jira,
            billable=body.billable,
            submit=body.submit,
            start_time=body.start_time,
            end_time=body.end_time,
        )
    )


@app.post("/timesheets/bulk-log", operation_id="bulkLogTime")
def bulk_log_time(body: BulkLogRequest, client: AppstrailClient = Depends(_get_client)) -> List[Dict[str, Any]]:
    return _run(
        lambda: portal.bulk_log_time(
            client,
            project=body.project,
            date_from=body.date_from,
            date_to=body.date_to,
            hours=body.hours,
            description=body.description,
            jira=body.jira,
            billable=body.billable,
            skip_weekends=body.skip_weekends,
            submit=body.submit,
        )
    )


@app.post("/timesheets/copy-week", operation_id="copyWeekTimesheets")
def copy_week(body: CopyWeekRequest, client: AppstrailClient = Depends(_get_client)) -> List[Dict[str, Any]]:
    return _run(
        lambda: portal.copy_week_timesheets(
            client, from_week=body.from_week, to_week=body.to_week, submit=body.submit
        )
    )


@app.patch("/timesheets/{entry_id}", operation_id="updateTimesheet")
def update_timesheet(
    entry_id: str,
    body: UpdateTimesheetRequest,
    client: AppstrailClient = Depends(_get_client),
) -> Dict[str, Any]:
    return _run(
        lambda: portal.update_timesheet(
            client,
            entry_id=entry_id,
            project=body.project,
            date_str=body.date_str,
            hours=body.hours,
            description=body.description,
            jira=body.jira,
            billable=body.billable,
        )
    )


@app.delete("/timesheets/{entry_id}", operation_id="deleteTimesheet")
def delete_timesheet(entry_id: str, client: AppstrailClient = Depends(_get_client)) -> Dict[str, Any]:
    return _run(lambda: portal.delete_timesheet(client, entry_id))


@app.post("/timesheets/submit", operation_id="submitTimesheets")
def submit_timesheets(
    body: SubmitTimesheetRequest,
    client: AppstrailClient = Depends(_get_client),
) -> List[Dict[str, Any]]:
    return _run(lambda: portal.submit_timesheets(client, week=body.week, entry_id=body.entry_id))


@app.get("/projects", operation_id="listProjects")
def list_projects(
    mine_only: bool = False,
    status: Optional[str] = None,
    client: AppstrailClient = Depends(_get_client),
) -> List[Dict[str, Any]]:
    return _run(lambda: portal.list_projects(client, mine_only=mine_only, status=status))


@app.get("/projects/{identifier}", operation_id="getProject")
def get_project(identifier: str, client: AppstrailClient = Depends(_get_client)) -> Dict[str, Any]:
    return _run(lambda: portal.get_project(client, identifier))


@app.get("/allocations", operation_id="listAllocations")
def list_allocations(
    active_only: bool = False,
    client: AppstrailClient = Depends(_get_client),
) -> List[Dict[str, Any]]:
    return _run(lambda: portal.list_allocations(client, active_only=active_only))


@app.get("/requests", operation_id="listProjectRequests")
def list_project_requests(client: AppstrailClient = Depends(_get_client)) -> List[Dict[str, Any]]:
    return _run(lambda: portal.list_project_requests(client))


@app.post("/requests", operation_id="createProjectRequest")
def create_project_request(
    body: CreateProjectRequestBody,
    client: AppstrailClient = Depends(_get_client),
) -> Dict[str, Any]:
    return _run(
        lambda: portal.create_project_request(
            client,
            project=body.project,
            requested_pct=body.requested_pct,
            preferred_team=body.preferred_team,
            notes=body.notes,
        )
    )


@app.delete("/requests/{request_id}", operation_id="cancelProjectRequest")
def cancel_project_request(request_id: str, client: AppstrailClient = Depends(_get_client)) -> Dict[str, Any]:
    return _run(lambda: portal.cancel_project_request(client, request_id))


@app.get("/profile", operation_id="getProfile")
def get_profile(client: AppstrailClient = Depends(_get_client)) -> Dict[str, Any]:
    return _run(lambda: portal.get_profile(client))


@app.patch("/profile", operation_id="updateProfile")
def update_profile(
    body: UpdateProfileRequest,
    client: AppstrailClient = Depends(_get_client),
) -> Dict[str, Any]:
    return _run(lambda: portal.update_profile(client, phone=body.phone, skills=body.skills))


def main() -> None:
    import uvicorn

    parser = argparse.ArgumentParser(description="Appstrail Timesheets OpenAPI / REST Server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--export-openapi", default=None, help="Write openapi.json to path and exit.")
    args = parser.parse_args()

    if args.export_openapi:
        Path(args.export_openapi).write_text(json.dumps(app.openapi(), indent=2), encoding="utf-8")
        print(f"Wrote OpenAPI schema to {args.export_openapi}")
        return

    uvicorn.run(app, host=args.host, port=args.port)


if __name__ == "__main__":
    main()
