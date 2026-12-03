"""Firebase Auth & Cloud Firestore REST client for Appstrail Team."""

from __future__ import annotations

import json
import os
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import requests

FIREBASE_PROJECT_ID = "project-management-prod-49160"
FIREBASE_API_KEY = os.environ.get(
    "APPSTRAIL_FIREBASE_API_KEY",
    "AIzaSyAWeXzwAwvaCvcZxkuAHOGo7GtSlJeSwXI",
)
AUTH_SIGNIN_URL = f"https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key={FIREBASE_API_KEY}"
AUTH_REFRESH_URL = f"https://securetoken.googleapis.com/v1/token?key={FIREBASE_API_KEY}"
AUTH_LOOKUP_URL = f"https://identitytoolkit.googleapis.com/v1/accounts:lookup?key={FIREBASE_API_KEY}"
AUTH_UPDATE_URL = f"https://identitytoolkit.googleapis.com/v1/accounts:update?key={FIREBASE_API_KEY}"
FIRESTORE_BASE = f"https://firestore.googleapis.com/v1/projects/{FIREBASE_PROJECT_ID}/databases/(default)/documents"

DEFAULT_SESSION_PATH = Path.home() / ".config" / "cli-anything-appstrail" / "session.json"


class AuthError(RuntimeError):
    """Raised when authentication or token refresh fails."""

    def __init__(self, message: str, code: str = "AUTH_ERROR"):
        super().__init__(message)
        self.code = code


class FirestoreError(RuntimeError):
    """Raised when a Firestore REST API call fails."""


def encode_value(val: Any) -> Dict[str, Any]:
    """Encode a Python value into a Firestore v1 Value dict."""
    if val is None:
        return {"nullValue": None}
    if isinstance(val, bool):
        return {"booleanValue": val}
    if isinstance(val, int):
        return {"integerValue": str(val)}
    if isinstance(val, float):
        return {"doubleValue": val}
    if isinstance(val, datetime):
        utc_dt = val.astimezone(timezone.utc) if val.tzinfo else val.replace(tzinfo=timezone.utc)
        return {"timestampValue": utc_dt.strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z"}
    if isinstance(val, str):
        return {"stringValue": val}
    if isinstance(val, list):
        return {"arrayValue": {"values": [encode_value(v) for v in val]}}
    if isinstance(val, dict):
        return {"mapValue": {"fields": {k: encode_value(v) for k, v in val.items()}}}
    return {"stringValue": str(val)}


def decode_value(fs_val: Dict[str, Any]) -> Any:
    """Decode a Firestore v1 Value dict into a native Python value."""
    if "nullValue" in fs_val:
        return None
    if "booleanValue" in fs_val:
        return bool(fs_val["booleanValue"])
    if "integerValue" in fs_val:
        return int(fs_val["integerValue"])
    if "doubleValue" in fs_val:
        return float(fs_val["doubleValue"])
    if "timestampValue" in fs_val:
        return fs_val["timestampValue"]
    if "stringValue" in fs_val:
        return fs_val["stringValue"]
    if "arrayValue" in fs_val:
        return [decode_value(v) for v in fs_val["arrayValue"].get("values", [])]
    if "mapValue" in fs_val:
        return {k: decode_value(v) for k, v in fs_val["mapValue"].get("fields", {}).items()}
    return fs_val


def decode_doc(doc: Dict[str, Any]) -> Dict[str, Any]:
    """Decode a Firestore document resource into a flat dict with `id`."""
    name = doc.get("name", "")
    doc_id = name.rsplit("/", 1)[-1] if "/" in name else ""
    fields = {k: decode_value(v) for k, v in doc.get("fields", {}).items()}
    fields["id"] = doc_id
    return fields


def encode_doc(data: Dict[str, Any]) -> Dict[str, Any]:
    """Encode a Python dict into a Firestore `fields` payload."""
    return {"fields": {k: encode_value(v) for k, v in data.items() if k != "id"}}


class AppstrailClient:
    """Stateful client managing Firebase Auth tokens and Firestore REST calls."""

    def __init__(self, session_path: Optional[Path] = None, timeout: int = 20, persist: bool = True):
        self.persist = persist
        self.session_path = session_path or DEFAULT_SESSION_PATH
        self.timeout = timeout
        self.session: Dict[str, Any] = self._load_session() if persist else {}

    def _load_session(self) -> Dict[str, Any]:
        if self.session_path.exists():
            try:
                return json.loads(self.session_path.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                return {}
        return {}

    def _save_session(self) -> None:
        if not self.persist:
            return
        try:
            self.session_path.parent.mkdir(parents=True, exist_ok=True)
            self.session_path.write_text(json.dumps(self.session, indent=2), encoding="utf-8")
            os.chmod(self.session_path, 0o600)
        except OSError:
            pass

    def clear_session(self) -> None:
        self.session = {}
        if self.session_path.exists():
            self.session_path.unlink()

    def login(self, email: str, password: str) -> Dict[str, Any]:
        """Sign in with email & password and persist the session."""
        resp = requests.post(
            AUTH_SIGNIN_URL,
            json={"email": email, "password": password, "returnSecureToken": True},
            timeout=self.timeout,
        )
        data = resp.json()
        if resp.status_code != 200 or "idToken" not in data:
            msg = data.get("error", {}).get("message", resp.text)
            raise AuthError(f"Login failed: {msg}")

        expires_in = int(data.get("expiresIn", 3600))
        self.session = {
            "uid": data["localId"],
            "email": data.get("email", email),
            "displayName": data.get("displayName", ""),
            "idToken": data["idToken"],
            "refreshToken": data["refreshToken"],
            "expiresAt": time.time() + expires_in,
        }
        self._save_session()
        return self.auth_info()

    def refresh(self) -> Dict[str, Any]:
        """Refresh the Firebase ID token using the stored refresh token."""
        refresh_token = self.session.get("refreshToken")
        if not refresh_token:
            raise AuthError("Not logged in. Run `auth login` first.")

        resp = requests.post(
            AUTH_REFRESH_URL,
            data={"grant_type": "refresh_token", "refresh_token": refresh_token},
            timeout=self.timeout,
        )
        data = resp.json()
        if resp.status_code != 200 or "id_token" not in data:
            msg = data.get("error", {}).get("message", resp.text)
            raise AuthError(f"Token refresh failed: {msg}")

        expires_in = int(data.get("expires_in", 3600))
        self.session["idToken"] = data["id_token"]
        self.session["refreshToken"] = data.get("refresh_token", refresh_token)
        self.session["uid"] = data.get("user_id", self.session.get("uid", ""))
        self.session["expiresAt"] = time.time() + expires_in
        self._save_session()
        return self.auth_info()

    def connect_with_token(self, refresh_token: str) -> Dict[str, Any]:
        """Connect directly using a Firebase refresh token (no password needed)."""
        token_str = refresh_token.strip()
        if not token_str:
            raise AuthError("Token cannot be empty.", code="AUTH_REQUIRED")

        resp = requests.post(
            AUTH_REFRESH_URL,
            data={"grant_type": "refresh_token", "refresh_token": token_str},
            timeout=self.timeout,
        )
        data = resp.json()
        if resp.status_code != 200 or "id_token" not in data:
            msg = data.get("error", {}).get("message", resp.text)
            raise AuthError(f"Token connection failed: {msg}", code="AUTH_REQUIRED")

        id_token = data["id_token"]
        expires_in = int(data.get("expires_in", 3600))
        uid = data.get("user_id", "")
        email = ""
        display_name = ""

        # Lookup user metadata so session info is complete
        lookup = requests.post(AUTH_LOOKUP_URL, json={"idToken": id_token}, timeout=self.timeout)
        if lookup.status_code == 200:
            users = lookup.json().get("users", [])
            if users:
                email = users[0].get("email", "")
                display_name = users[0].get("displayName", "")
                uid = users[0].get("localId", uid)

        self.session = {
            "uid": uid,
            "email": email,
            "displayName": display_name,
            "idToken": id_token,
            "refreshToken": data.get("refresh_token", token_str),
            "expiresAt": time.time() + expires_in,
        }
        self._save_session()
        return self.auth_info()

    def export_token(self) -> str:
        """Return the current refresh token for portable reuse (APPSTRAIL_TOKEN)."""
        self.ensure_token()
        rt = self.session.get("refreshToken", "")
        if not rt:
            raise AuthError("No refresh token available.", code="AUTH_REQUIRED")
        return rt

    def change_password(self, new_password: str) -> Dict[str, Any]:
        """Change the signed-in user's password via Firebase Auth."""
        if len(new_password) < 6:
            raise ValueError("New password must be at least 6 characters.")
        id_token = self.ensure_token()
        resp = requests.post(
            AUTH_UPDATE_URL,
            json={"idToken": id_token, "password": new_password, "returnSecureToken": True},
            timeout=self.timeout,
        )
        data = resp.json()
        if resp.status_code != 200 or "idToken" not in data:
            msg = data.get("error", {}).get("message", resp.text)
            raise AuthError(f"Password update failed: {msg}")
        expires_in = int(data.get("expiresIn", 3600))
        self.session["idToken"] = data["idToken"]
        self.session["refreshToken"] = data.get("refreshToken", self.session.get("refreshToken"))
        self.session["expiresAt"] = time.time() + expires_in
        self._save_session()
        return {"passwordUpdated": True, "email": self.session.get("email")}

    def ensure_token(self) -> str:
        """Return a valid ID token, refreshing or auto-logging in from env if needed."""
        if not self.session.get("idToken"):
            env_token = os.environ.get("APPSTRAIL_TOKEN")
            env_email = os.environ.get("APPSTRAIL_EMAIL")
            env_pass = os.environ.get("APPSTRAIL_PASSWORD")
            if env_token:
                self.connect_with_token(env_token)
            elif env_email and env_pass:
                self.login(env_email, env_pass)
            else:
                raise AuthError(
                    "Authentication required. Connect with `auth login` or `auth connect --token <refresh_token>`, "
                    "or set APPSTRAIL_TOKEN / (APPSTRAIL_EMAIL + APPSTRAIL_PASSWORD).",
                    code="AUTH_REQUIRED",
                )

        if time.time() >= float(self.session.get("expiresAt", 0)) - 60:
            self.refresh()
        return self.session["idToken"]

    @property
    def uid(self) -> str:
        self.ensure_token()
        return self.session["uid"]

    def auth_info(self) -> Dict[str, Any]:
        if not self.session.get("idToken"):
            return {"authenticated": False}
        expires_in = max(0, int(float(self.session.get("expiresAt", 0)) - time.time()))
        return {
            "authenticated": True,
            "uid": self.session.get("uid"),
            "email": self.session.get("email"),
            "displayName": self.session.get("displayName"),
            "expiresInSeconds": expires_in,
        }

    def _headers(self) -> Dict[str, str]:
        return {
            "Authorization": f"Bearer {self.ensure_token()}",
            "Content-Type": "application/json",
        }

    def get_doc(self, collection: str, doc_id: str) -> Dict[str, Any]:
        url = f"{FIRESTORE_BASE}/{collection}/{doc_id}"
        resp = requests.get(url, headers=self._headers(), timeout=self.timeout)
        if resp.status_code != 200:
            raise FirestoreError(f"GET {collection}/{doc_id} failed ({resp.status_code}): {resp.text}")
        return decode_doc(resp.json())

    def list_docs(self, collection: str, page_size: int = 200) -> List[Dict[str, Any]]:
        docs: List[Dict[str, Any]] = []
        page_token: Optional[str] = None
        while True:
            params: Dict[str, Any] = {"pageSize": page_size}
            if page_token:
                params["pageToken"] = page_token
            resp = requests.get(
                f"{FIRESTORE_BASE}/{collection}",
                headers=self._headers(),
                params=params,
                timeout=self.timeout,
            )
            if resp.status_code != 200:
                raise FirestoreError(f"LIST {collection} failed ({resp.status_code}): {resp.text}")
            payload = resp.json()
            for raw in payload.get("documents", []):
                docs.append(decode_doc(raw))
            page_token = payload.get("nextPageToken")
            if not page_token:
                break
        return docs

    def run_query(self, structured_query: Dict[str, Any]) -> List[Dict[str, Any]]:
        resp = requests.post(
            f"{FIRESTORE_BASE}:runQuery",
            headers=self._headers(),
            json={"structuredQuery": structured_query},
            timeout=self.timeout,
        )
        if resp.status_code != 200:
            raise FirestoreError(f"runQuery failed ({resp.status_code}): {resp.text}")
        results: List[Dict[str, Any]] = []
        for item in resp.json():
            if "document" in item:
                results.append(decode_doc(item["document"]))
        return results

    def create_doc(self, collection: str, data: Dict[str, Any]) -> Dict[str, Any]:
        resp = requests.post(
            f"{FIRESTORE_BASE}/{collection}",
            headers=self._headers(),
            json=encode_doc(data),
            timeout=self.timeout,
        )
        if resp.status_code != 200:
            raise FirestoreError(f"CREATE {collection} failed ({resp.status_code}): {resp.text}")
        return decode_doc(resp.json())

    def patch_doc(
        self,
        collection: str,
        doc_id: str,
        data: Dict[str, Any],
        update_mask: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        fields = update_mask or [k for k in data.keys() if k != "id"]
        params = [("updateMask.fieldPaths", f) for f in fields]
        resp = requests.patch(
            f"{FIRESTORE_BASE}/{collection}/{doc_id}",
            headers=self._headers(),
            params=params,
            json=encode_doc(data),
            timeout=self.timeout,
        )
        if resp.status_code != 200:
            raise FirestoreError(f"PATCH {collection}/{doc_id} failed ({resp.status_code}): {resp.text}")
        return decode_doc(resp.json())

    def delete_doc(self, collection: str, doc_id: str) -> None:
        resp = requests.delete(
            f"{FIRESTORE_BASE}/{collection}/{doc_id}",
            headers=self._headers(),
            timeout=self.timeout,
        )
        if resp.status_code != 200:
            raise FirestoreError(f"DELETE {collection}/{doc_id} failed ({resp.status_code}): {resp.text}")
