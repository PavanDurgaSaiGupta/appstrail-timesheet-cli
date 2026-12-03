"""Stateless OAuth 2.0 (PKCE + Dynamic Client Registration) & Web Login UI for Timesheets - Jira."""

from __future__ import annotations

import base64
import hashlib
import hmac
import html
import json
import os
import secrets
import time
import urllib.parse
from typing import Any, Dict, Optional, Tuple

from fastapi import APIRouter, Form, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse

from cli_anything.appstrail.core.jira import JiraClient, JiraError
from cli_anything.appstrail.utils.firebase_client import AppstrailClient, AuthError

router = APIRouter()

# Signing key for stateless auth codes and v2 token bundles.
# Set APPSTRAIL_OAUTH_SECRET in production (Vercel Env Vars); ephemeral random fallback for local dev.
_EPHEMERAL_FALLBACK = secrets.token_hex(32)


def _get_signing_secret() -> bytes:
    return os.environ.get("APPSTRAIL_OAUTH_SECRET", _EPHEMERAL_FALLBACK).encode("utf-8")


def _validate_redirect_uri(uri: str) -> str:
    parsed = urllib.parse.urlparse(uri.strip())
    host = (parsed.hostname or "").lower()
    if parsed.scheme == "https" and host:
        return uri.strip()
    if parsed.scheme == "http" and host in ("localhost", "127.0.0.1"):
        return uri.strip()
    raise HTTPException(status_code=400, detail="Invalid redirect_uri: must be https:// (or http://localhost).")


def _b64u_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64u_decode(text: str) -> bytes:
    pad = "=" * (-len(text) % 4)
    return base64.urlsafe_b64decode(text + pad)


def _sign_code(payload: Dict[str, Any]) -> str:
    raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    body = _b64u_encode(raw)
    sig = hmac.new(_get_signing_secret(), body.encode("ascii"), hashlib.sha256).digest()
    return f"{body}.{_b64u_encode(sig)}"


def _verify_code(code: str, check_exp: bool = True) -> Dict[str, Any]:
    if "." not in code:
        raise ValueError("Invalid code.")
    body, sig_b64 = code.split(".", 1)
    expected = hmac.new(_get_signing_secret(), body.encode("ascii"), hashlib.sha256).digest()
    if not hmac.compare_digest(expected, _b64u_decode(sig_b64)):
        raise ValueError("Invalid signature.")
    payload = json.loads(_b64u_decode(body).decode("utf-8"))
    if check_exp and time.time() > float(payload.get("exp", 0)):
        raise ValueError("Code expired.")
    return payload


def encode_token_bundle(
    rt: str,
    jira_url: str = "",
    jira_email: str = "",
    jira_token: str = "",
) -> str:
    """Encode Appstrail refresh token + optional read-only Jira creds into a signed v2 token."""
    if not jira_token:
        return rt
    return "v2." + _sign_code(
        {
            "rt": rt,
            "ju": jira_url.strip(),
            "je": jira_email.strip(),
            "jt": jira_token.strip(),
        }
    )


def decode_token_bundle(token: Optional[str]) -> Tuple[Optional[str], Optional[Dict[str, str]]]:
    """Decode either a raw Firebase refresh token or a v2.<signed> bundle."""
    if not token:
        return None, None
    if token.startswith("v2."):
        try:
            payload = _verify_code(token[3:], check_exp=False)
            rt = payload.get("rt")
            jira_creds = None
            if payload.get("jt"):
                jira_creds = {
                    "jira_url": payload.get("ju") or "https://appstrail.atlassian.net",
                    "jira_email": payload.get("je") or "",
                    "jira_token": payload.get("jt") or "",
                }
            return rt, jira_creds
        except ValueError:
            return token, None
    return token, None


def _base_url(request: Request) -> str:
    proto = request.headers.get("x-forwarded-proto", request.url.scheme)
    host = request.headers.get("x-forwarded-host", request.headers.get("host", request.url.netloc))
    return f"{proto}://{host}".rstrip("/")


def _render_login_html(
    *,
    title: str = "Timesheets - Jira",
    subtitle: str = "Sign in to Appstrail Timesheets (and optionally connect read-only Jira).",
    error: str = "",
    hidden_fields: Optional[Dict[str, str]] = None,
    action: str = "/",
    connected_token: str = "",
    connected_email: str = "",
    jira_connected: bool = False,
    base_url: str = "",
) -> str:
    hidden_html = ""
    if hidden_fields:
        for k, v in hidden_fields.items():
            hidden_html += f'<input type="hidden" name="{html.escape(k)}" value="{html.escape(v)}" />\n'

    err_html = f'<div class="err">{html.escape(error)}</div>' if error else ""

    if connected_token:
        mcp_url = f"{base_url}/mcp/?token={urllib.parse.quote(connected_token)}"
        jira_badge = " + Jira (Read-Only)" if jira_connected else ""
        content = f"""
        <div class="ok">Connected as <strong>{html.escape(connected_email)}</strong>{jira_badge}</div>
        <label>Gemini / Claude / ChatGPT MCP URL</label>
        <div class="copy-row">
          <input id="mcpUrl" type="text" readonly value="{html.escape(mcp_url)}" />
          <button type="button" onclick="copyVal('mcpUrl', this)">Copy</button>
        </div>
        <label>Portable Bearer Token</label>
        <div class="copy-row">
          <input id="tokVal" type="text" readonly value="{html.escape(connected_token)}" />
          <button type="button" onclick="copyVal('tokVal', this)">Copy</button>
        </div>
        <script>
          function copyVal(id, btn) {{
            const el = document.getElementById(id);
            el.select();
            navigator.clipboard.writeText(el.value);
            btn.textContent = 'Copied!';
            setTimeout(() => btn.textContent = 'Copy', 1500);
          }}
        </script>
        """
    else:
        content = f"""
        {err_html}
        <form method="post" action="{html.escape(action)}">
          {hidden_html}
          <label for="email">Appstrail Email</label>
          <input id="email" name="email" type="email" required placeholder="you@appstrail.com" autofocus />
          <label for="password">Appstrail Password</label>
          <input id="password" name="password" type="password" required placeholder="••••••••" />

          <div class="divider">Optional: Connect Atlassian Jira (Read-Only)</div>
          <label for="jira_url">Jira Site URL</label>
          <input id="jira_url" name="jira_url" type="text" value="https://appstrail.atlassian.net" />
          <label for="jira_email">Jira Email (defaults to Appstrail email)</label>
          <input id="jira_email" name="jira_email" type="email" placeholder="you@appstrail.com" />
          <label for="jira_token">
            Jira API Token (<a href="https://id.atlassian.com/manage-profile/security/api-tokens" target="_blank" rel="noopener">Create token</a>)
          </label>
          <input id="jira_token" name="jira_token" type="password" placeholder="Optional — paste Atlassian API token" />

          <button class="primary" type="submit">Sign In &amp; Connect</button>
        </form>
        """

    return f"""<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>{html.escape(title)}</title>
  <style>
    body {{ font-family: system-ui, -apple-system, sans-serif; background: #0f172a; color: #e2e8f0;
           display: flex; align-items: center; justify-content: center; min-height: 100vh; margin: 0; padding: 16px; }}
    .card {{ background: #1e293b; border: 1px solid #334155; border-radius: 14px; padding: 28px;
             width: 100%; max-width: 460px; box-shadow: 0 20px 50px rgba(0,0,0,.4); }}
    h1 {{ font-size: 1.25rem; margin: 0 0 6px; color: #fff; }}
    p.sub {{ font-size: 0.9rem; color: #94a3b8; margin: 0 0 18px; }}
    label {{ display: block; font-size: 0.8rem; color: #cbd5e1; margin: 12px 0 6px; }}
    label a {{ color: #60a5fa; text-decoration: none; }}
    label a:hover {{ text-decoration: underline; }}
    input[type=email], input[type=password], input[type=text] {{
      width: 100%; box-sizing: border-box; padding: 10px 12px; border-radius: 8px;
      border: 1px solid #475569; background: #0f172a; color: #fff; font-size: 0.92rem;
    }}
    .divider {{ margin: 18px 0 6px; padding-top: 14px; border-top: 1px solid #334155;
                font-size: 0.78rem; font-weight: 600; color: #94a3b8; text-transform: uppercase; letter-spacing: .04em; }}
    button.primary {{
      width: 100%; margin-top: 18px; padding: 11px; border: 0; border-radius: 8px;
      background: #3b82f6; color: #fff; font-weight: 600; font-size: 0.95rem; cursor: pointer;
    }}
    button.primary:hover {{ background: #2563eb; }}
    .copy-row {{ display: flex; gap: 8px; }}
    .copy-row button {{ padding: 0 14px; border: 0; border-radius: 8px; background: #334155; color: #fff; cursor: pointer; }}
    .err {{ background: #7f1d1d; border: 1px solid #ef4444; color: #fecaca; padding: 10px; border-radius: 8px; font-size: 0.85rem; }}
    .ok {{ background: #064e3b; border: 1px solid #10b981; color: #a7f3d0; padding: 10px; border-radius: 8px; font-size: 0.9rem; }}
  </style>
</head>
<body>
  <div class="card">
    <h1>{html.escape(title)}</h1>
    <p class="sub">{html.escape(subtitle)}</p>
    {content}
  </div>
</body>
</html>"""


def _authenticate_and_bundle(
    email: str,
    password: str,
    jira_url: str,
    jira_email: str,
    jira_token: str,
) -> Tuple[str, str, bool]:
    client = AppstrailClient(persist=False)
    info = client.login(email, password)
    rt = client.export_token()
    j_tok = jira_token.strip()
    j_url = (jira_url or "https://appstrail.atlassian.net").strip()
    j_email = (jira_email or email).strip()
    if j_tok:
        JiraClient(base_url=j_url, email=j_email, api_token=j_tok).myself()
    bundle = encode_token_bundle(rt=rt, jira_url=j_url, jira_email=j_email, jira_token=j_tok)
    return bundle, str(info.get("email") or email), bool(j_tok)


@router.get("/", response_class=HTMLResponse, include_in_schema=False)
def home_login_page(request: Request) -> HTMLResponse:
    return HTMLResponse(
        _render_login_html(
            title="Timesheets - Jira",
            subtitle="Sign in to Appstrail Timesheets and optionally connect read-only Atlassian Jira.",
            action="/",
            base_url=_base_url(request),
        )
    )


@router.post("/", response_class=HTMLResponse, include_in_schema=False)
def home_login_submit(
    request: Request,
    email: str = Form(...),
    password: str = Form(...),
    jira_url: str = Form("https://appstrail.atlassian.net"),
    jira_email: str = Form(""),
    jira_token: str = Form(""),
) -> HTMLResponse:
    try:
        bundle, user_email, has_jira = _authenticate_and_bundle(
            email, password, jira_url, jira_email, jira_token
        )
    except (AuthError, JiraError) as exc:
        return HTMLResponse(
            _render_login_html(
                title="Timesheets - Jira",
                subtitle="Sign in to Appstrail Timesheets and optionally connect read-only Atlassian Jira.",
                error=str(exc),
                action="/",
                base_url=_base_url(request),
            ),
            status_code=401,
        )
    return HTMLResponse(
        _render_login_html(
            title="Timesheets - Jira Connected",
            subtitle="Copy your MCP URL for Gemini/Claude/ChatGPT or your Bearer token.",
            connected_token=bundle,
            connected_email=user_email,
            jira_connected=has_jira,
            base_url=_base_url(request),
        )
    )


@router.get("/.well-known/oauth-protected-resource", include_in_schema=False)
@router.get("/.well-known/oauth-protected-resource/mcp", include_in_schema=False)
def oauth_protected_resource(request: Request) -> JSONResponse:
    base = _base_url(request)
    return JSONResponse(
        {
            "resource": f"{base}/mcp/",
            "authorization_servers": [base],
            "bearer_methods_supported": ["header"],
        }
    )


@router.get("/.well-known/oauth-authorization-server", include_in_schema=False)
def oauth_authorization_server(request: Request) -> JSONResponse:
    base = _base_url(request)
    return JSONResponse(
        {
            "issuer": base,
            "authorization_endpoint": f"{base}/oauth/authorize",
            "token_endpoint": f"{base}/oauth/token",
            "registration_endpoint": f"{base}/oauth/register",
            "response_types_supported": ["code"],
            "grant_types_supported": ["authorization_code"],
            "code_challenge_methods_supported": ["S256", "plain"],
            "token_endpoint_auth_methods_supported": ["none", "client_secret_post"],
        }
    )


@router.post("/oauth/register", include_in_schema=False)
async def oauth_register(request: Request) -> JSONResponse:
    try:
        body = await request.json()
    except Exception:
        body = {}
    return JSONResponse(
        {
            "client_id": "timesheets-jira-mcp-client",
            "client_name": body.get("client_name", "MCP Client"),
            "redirect_uris": body.get("redirect_uris", []),
            "grant_types": ["authorization_code"],
            "response_types": ["code"],
            "token_endpoint_auth_method": "none",
        },
        status_code=201,
    )


@router.get("/oauth/authorize", response_class=HTMLResponse, include_in_schema=False)
def oauth_authorize_get(
    redirect_uri: str = Query(...),
    state: str = Query(""),
    code_challenge: str = Query(""),
    code_challenge_method: str = Query("S256"),
    client_id: str = Query(""),
) -> HTMLResponse:
    safe_redirect = _validate_redirect_uri(redirect_uri)
    return HTMLResponse(
        _render_login_html(
            title="Timesheets - Jira",
            subtitle="Authorize your AI assistant to access Appstrail Timesheets & read-only Jira.",
            action="/oauth/authorize",
            hidden_fields={
                "redirect_uri": safe_redirect,
                "state": state,
                "code_challenge": code_challenge,
                "code_challenge_method": code_challenge_method,
                "client_id": client_id,
            },
        )
    )


@router.post("/oauth/authorize", include_in_schema=False)
def oauth_authorize_post(
    email: str = Form(...),
    password: str = Form(...),
    jira_url: str = Form("https://appstrail.atlassian.net"),
    jira_email: str = Form(""),
    jira_token: str = Form(""),
    redirect_uri: str = Form(...),
    state: str = Form(""),
    code_challenge: str = Form(""),
    code_challenge_method: str = Form("S256"),
    client_id: str = Form(""),
):
    safe_redirect = _validate_redirect_uri(redirect_uri)
    try:
        bundle, _, _ = _authenticate_and_bundle(
            email, password, jira_url, jira_email, jira_token
        )
    except (AuthError, JiraError) as exc:
        return HTMLResponse(
            _render_login_html(
                title="Timesheets - Jira",
                subtitle="Authorize your AI assistant to access Appstrail Timesheets & read-only Jira.",
                error=str(exc),
                action="/oauth/authorize",
                hidden_fields={
                    "redirect_uri": safe_redirect,
                    "state": state,
                    "code_challenge": code_challenge,
                    "code_challenge_method": code_challenge_method,
                    "client_id": client_id,
                },
            ),
            status_code=401,
        )

    code = _sign_code(
        {
            "rt": bundle,
            "redirect_uri": safe_redirect,
            "cc": code_challenge,
            "ccm": code_challenge_method,
            "exp": time.time() + 300,
        }
    )
    sep = "&" if "?" in safe_redirect else "?"
    params = {"code": code}
    if state:
        params["state"] = state
    return RedirectResponse(url=f"{safe_redirect}{sep}{urllib.parse.urlencode(params)}", status_code=302)


@router.post("/oauth/token", include_in_schema=False)
async def oauth_token(request: Request) -> JSONResponse:
    content_type = request.headers.get("content-type", "")
    if "application/json" in content_type:
        data = await request.json()
    else:
        form = await request.form()
        data = dict(form)

    code = str(data.get("code", ""))
    code_verifier = str(data.get("code_verifier", ""))
    redirect_uri = str(data.get("redirect_uri", ""))

    try:
        payload = _verify_code(code)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if redirect_uri and payload.get("redirect_uri") and redirect_uri != payload["redirect_uri"]:
        raise HTTPException(status_code=400, detail="redirect_uri mismatch.")

    cc = payload.get("cc") or ""
    ccm = (payload.get("ccm") or "S256").upper()
    if cc:
        if ccm == "S256":
            digest = hashlib.sha256(code_verifier.encode("ascii")).digest()
            computed = _b64u_encode(digest)
            if not hmac.compare_digest(computed, cc):
                raise HTTPException(status_code=400, detail="PKCE verification failed.")
        elif code_verifier != cc:
            raise HTTPException(status_code=400, detail="PKCE verification failed.")

    return JSONResponse(
        {
            "access_token": payload["rt"],
            "token_type": "Bearer",
            "expires_in": 31536000,
        }
    )
