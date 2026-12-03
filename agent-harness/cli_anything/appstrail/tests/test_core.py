"""Unit tests for cli_anything.appstrail."""

from datetime import date, datetime, timezone
import pytest

from cli_anything.appstrail.core.portal import (
    _compute_hours_from_times,
    date_to_ist_midnight,
    iso_week_str,
    parse_date_str,
    timestamp_to_ist_date,
    week_bounds,
)
from cli_anything.appstrail.utils.firebase_client import (
    AppstrailClient,
    AuthError,
    decode_doc,
    decode_value,
    encode_doc,
    encode_value,
)


def test_encode_decode_primitives():
    assert decode_value(encode_value(None)) is None
    assert decode_value(encode_value(True)) is True
    assert decode_value(encode_value(42)) == 42
    assert decode_value(encode_value(3.5)) == 3.5
    assert decode_value(encode_value("hello")) == "hello"


def test_encode_decode_nested():
    payload = {"tags": ["a", "b"], "meta": {"count": 2, "active": False}}
    encoded = encode_value(payload)
    assert decode_value(encoded) == payload


def test_decode_doc_extracts_id():
    raw = {
        "name": "projects/p/databases/(default)/documents/timesheets/abc123",
        "fields": {"hours": {"integerValue": "8"}, "billable": {"booleanValue": True}},
    }
    doc = decode_doc(raw)
    assert doc == {"id": "abc123", "hours": 8, "billable": True}


def test_encode_doc_excludes_id():
    encoded = encode_doc({"id": "abc123", "hours": 4})
    assert "id" not in encoded["fields"]
    assert encoded["fields"]["hours"] == {"integerValue": "4"}


def test_ist_midnight_roundtrip():
    d = date(2026, 10, 12)
    dt = date_to_ist_midnight(d)
    utc_str = dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    assert utc_str == "2026-10-11T18:30:00Z"
    assert timestamp_to_ist_date(utc_str) == d


def test_iso_week_and_bounds():
    assert iso_week_str(date(2026, 10, 12)) == "2026-W42"
    wk, mon, sun = week_bounds("2026-W42")
    assert wk == "2026-W42"
    assert mon == date(2026, 10, 12)
    assert sun == date(2026, 10, 18)


def test_invalid_week_raises():
    with pytest.raises(ValueError):
        week_bounds("2026-99")


def test_parse_date_str():
    assert parse_date_str("2026-12-02") == date(2026, 12, 2)
    with pytest.raises(ValueError):
        parse_date_str("not-a-date")


def test_compute_hours_from_times():
    assert _compute_hours_from_times("09:00", "13:00") == 4.0
    assert _compute_hours_from_times("13:00", "18:30") == 5.5
    with pytest.raises(ValueError):
        _compute_hours_from_times("14:00", "13:00")


def test_unauthenticated_client_raises_auth_required(tmp_path, monkeypatch):
    monkeypatch.delenv("APPSTRAIL_TOKEN", raising=False)
    monkeypatch.delenv("APPSTRAIL_EMAIL", raising=False)
    monkeypatch.delenv("APPSTRAIL_PASSWORD", raising=False)
    client = AppstrailClient(session_path=tmp_path / "missing_session.json")
    with pytest.raises(AuthError) as exc_info:
        client.ensure_token()
    assert exc_info.value.code == "AUTH_REQUIRED"


def test_http_server_health_openapi_and_stateless_mcp(monkeypatch):
    import hashlib
    from fastapi.testclient import TestClient
    from cli_anything.appstrail.http_server import app
    from cli_anything.appstrail.oauth import _b64u_encode, _sign_code

    monkeypatch.delenv("APPSTRAIL_TOKEN", raising=False)

    with TestClient(app) as tc:
        res = tc.get("/health")
        assert res.status_code == 200
        assert res.json()["status"] == "ok"

        # Home login page
        home = tc.get("/")
        assert home.status_code == 200
        assert "Timesheets - Jira" in home.text

        # OAuth discovery
        prm = tc.get("/.well-known/oauth-protected-resource")
        assert prm.status_code == 200
        assert "authorization_servers" in prm.json()

        asm = tc.get("/.well-known/oauth-authorization-server")
        assert asm.status_code == 200
        assert asm.json()["token_endpoint"].endswith("/oauth/token")

        reg = tc.post("/oauth/register", json={"client_name": "Gemini"})
        assert reg.status_code == 201
        assert "client_id" in reg.json()

        # PKCE code exchange
        verifier = "test_pkce_verifier_123456"
        challenge = _b64u_encode(hashlib.sha256(verifier.encode("ascii")).digest())
        code = _sign_code({
            "rt": "sample-refresh-token",
            "redirect_uri": "https://gemini.google.com/cb",
            "cc": challenge,
            "ccm": "S256",
            "exp": 9999999999,
        })
        tok_res = tc.post(
            "/oauth/token",
            data={
                "grant_type": "authorization_code",
                "code": code,
                "code_verifier": verifier,
                "redirect_uri": "https://gemini.google.com/cb",
            },
        )
        assert tok_res.status_code == 200
        assert tok_res.json()["access_token"] == "sample-refresh-token"

        schema = tc.get("/openapi.json").json()
        assert "/timesheets" in schema["paths"]
        assert "/timesheets/week" in schema["paths"]

        # Unauthenticated /mcp/ triggers 401 OAuth challenge
        unauth_mcp = tc.post("/mcp/", json={"jsonrpc": "2.0", "id": 1, "method": "initialize"})
        assert unauth_mcp.status_code == 401
        assert "oauth-protected-resource" in unauth_mcp.headers.get("www-authenticate", "")

        # Authenticated GET /mcp/ returns 405 immediately (no 300s SSE hang on serverless)
        get_mcp = tc.get("/mcp/", headers={"Authorization": "Bearer sample-refresh-token"})
        assert get_mcp.status_code == 405

        # Open-redirect guard on /oauth/authorize & security headers
        bad_redir = tc.get("/oauth/authorize?redirect_uri=http://evil.com/steal")
        assert bad_redir.status_code == 400
        assert bad_redir.headers.get("x-content-type-options") == "nosniff"
        assert bad_redir.headers.get("x-frame-options") == "DENY"

        # Authenticated /mcp/ succeeds
        mcp_res = tc.post(
            "/mcp/",
            headers={
                "Authorization": "Bearer sample-refresh-token",
                "Accept": "application/json, text/event-stream",
                "Content-Type": "application/json",
            },
            json={
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "pytest", "version": "1.0"},
                },
            },
        )
        assert mcp_res.status_code == 200
        body = mcp_res.json()
        assert body["result"]["serverInfo"]["name"] == "timesheets-jira"


def test_v2_token_bundle_and_jira_auth_required(monkeypatch):
    from cli_anything.appstrail.oauth import decode_token_bundle, encode_token_bundle
    from cli_anything.appstrail.mcp_server import jira_my_issues

    bundle = encode_token_bundle("rt-123", "https://appstrail.atlassian.net", "u@appstrail.com", "jira-tok")
    assert bundle.startswith("v2.")
    rt, jc = decode_token_bundle(bundle)
    assert rt == "rt-123"
    assert jc == {
        "jira_url": "https://appstrail.atlassian.net",
        "jira_email": "u@appstrail.com",
        "jira_token": "jira-tok",
    }

    monkeypatch.delenv("JIRA_EMAIL", raising=False)
    monkeypatch.delenv("JIRA_API_TOKEN", raising=False)
    res = jira_my_issues()
    assert res["code"] == "JIRA_AUTH_REQUIRED"


def test_security_guards_redirect_ssrf_and_issue_key():
    from fastapi import HTTPException
    from cli_anything.appstrail.core.jira import JiraClient, JiraError
    from cli_anything.appstrail.oauth import _validate_redirect_uri

    # SSRF guard on JiraClient
    with pytest.raises(JiraError):
        JiraClient("http://169.254.169.254", "u@appstrail.com", "tok")

    # Path traversal guard on get_issue
    jc = JiraClient("https://appstrail.atlassian.net", "u@appstrail.com", "tok")
    with pytest.raises(JiraError):
        jc.get_issue("../../etc/passwd")

    # Open-redirect guard
    with pytest.raises(HTTPException) as exc_info:
        _validate_redirect_uri("http://evil.com/steal")
    assert exc_info.value.status_code == 400


def test_mcp_server_registers_tools():
    from cli_anything.appstrail.mcp_server import mcp

    assert mcp is not None
    assert hasattr(mcp, "tool")
