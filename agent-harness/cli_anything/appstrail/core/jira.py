"""Read-only Atlassian Jira REST API v3 client for Timesheets - Jira."""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse
import requests

_ISSUE_KEY_RE = re.compile(r"^[A-Z][A-Z0-9_]{1,20}-\d{1,10}$")


class JiraError(RuntimeError):
    """Raised when Jira authentication or read-only query fails."""

    def __init__(self, message: str, code: str = "JIRA_ERROR"):
        super().__init__(message)
        self.code = code


class JiraClient:
    """Strictly read-only Jira REST API v3 client (GET requests only)."""

    def __init__(
        self,
        base_url: str,
        email: str,
        api_token: str,
        timeout: int = 15,
    ):
        raw_url = base_url.strip().rstrip("/")
        if not raw_url.startswith("http"):
            raw_url = f"https://{raw_url}"
        parsed = urlparse(raw_url)
        host = (parsed.hostname or "").lower()
        if parsed.scheme != "https" or not host or host in ("localhost", "127.0.0.1", "0.0.0.0") or host.startswith(("169.254.", "10.", "192.168.")):
            raise JiraError("Jira Site URL must be a valid public https:// Atlassian domain.")
        self.base_url = f"https://{parsed.netloc}"
        self.email = email.strip()
        self.api_token = api_token.strip()
        self.timeout = timeout

    def _get(self, path: str, params: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        url = f"{self.base_url}{path}"
        resp = requests.get(
            url,
            auth=(self.email, self.api_token),
            headers={"Accept": "application/json"},
            params=params,
            timeout=self.timeout,
        )
        if resp.status_code == 401:
            raise JiraError("Jira authentication failed. Check your Jira email and API token.", code="JIRA_AUTH_REQUIRED")
        if resp.status_code == 403:
            raise JiraError("Jira access denied for this account or token.", code="JIRA_FORBIDDEN")
        if resp.status_code != 200:
            raise JiraError(f"Jira API error ({resp.status_code}): {resp.text[:300]}")
        return resp.json()

    def myself(self) -> Dict[str, Any]:
        """Verify Jira credentials and return account info."""
        data = self._get("/rest/api/3/myself")
        return {
            "accountId": data.get("accountId"),
            "displayName": data.get("displayName"),
            "emailAddress": data.get("emailAddress"),
        }

    def _format_issue(self, raw: Dict[str, Any]) -> Dict[str, Any]:
        fields = raw.get("fields", {})
        key = raw.get("key", "")
        status = (fields.get("status") or {}).get("name", "")
        issue_type = (fields.get("issuetype") or {}).get("name", "")
        priority = (fields.get("priority") or {}).get("name", "")
        assignee = (fields.get("assignee") or {}).get("displayName", "")
        project = (fields.get("project") or {}).get("name", "")
        return {
            "key": key,
            "url": f"{self.base_url}/browse/{key}",
            "summary": fields.get("summary", ""),
            "status": status,
            "issueType": issue_type,
            "priority": priority,
            "assignee": assignee,
            "project": project,
            "updated": fields.get("updated", ""),
        }

    def search_issues(self, jql: str, max_results: int = 15) -> List[Dict[str, Any]]:
        """Run a read-only JQL search."""
        clamped = max(1, min(int(max_results), 50))
        params = {
            "jql": jql,
            "maxResults": clamped,
            "fields": "summary,status,issuetype,priority,assignee,updated,project",
        }
        data = self._get("/rest/api/3/search/jql", params=params)
        return [self._format_issue(item) for item in data.get("issues", [])]

    def my_issues(self, max_results: int = 15, updated_days: int = 14) -> List[Dict[str, Any]]:
        """List issues assigned to or recently updated by the current user."""
        days = max(1, min(int(updated_days), 90))
        jql = f"(assignee = currentUser() OR reporter = currentUser()) AND updated >= -{days}d ORDER BY updated DESC"
        return self.search_issues(jql=jql, max_results=max_results)

    def get_issue(self, issue_key: str) -> Dict[str, Any]:
        """Get read-only details of a single Jira issue by key (e.g. RPTOP-483)."""
        key = issue_key.strip().upper()
        if not _ISSUE_KEY_RE.match(key):
            raise JiraError(f"Invalid Jira issue key '{issue_key}'. Expected format like RPTOP-483.")
        data = self._get(
            f"/rest/api/3/issue/{key}",
            params={"fields": "summary,status,issuetype,priority,assignee,updated,project,description"},
        )
        formatted = self._format_issue(data)
        desc = data.get("fields", {}).get("description")
        formatted["descriptionText"] = _extract_adf_text(desc) if isinstance(desc, dict) else (desc or "")
        return formatted


def _extract_adf_text(node: Any) -> str:
    """Extract plain text from Atlassian Document Format (ADF) JSON."""
    if isinstance(node, dict):
        parts: List[str] = []
        if node.get("type") == "text" and "text" in node:
            parts.append(str(node["text"]))
        for child in node.get("content", []):
            txt = _extract_adf_text(child)
            if txt:
                parts.append(txt)
        return " ".join(parts).strip()
    if isinstance(node, list):
        return " ".join(_extract_adf_text(item) for item in node).strip()
    return ""
