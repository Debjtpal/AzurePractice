"""SQLite-backed users and signed bearer tokens for layer access control."""

import base64
import hashlib
import hmac
import json
import os
import sqlite3
import time
from pathlib import Path
from typing import Any

from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

LAYERS = {"bronze", "silver", "gold"}
bearer = HTTPBearer(auto_error=False)


def _db_path() -> Path:
    return Path(os.getenv("RBAC_DB_PATH", ".data/users.sqlite3"))


def _connect() -> sqlite3.Connection:
    path = _db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path)
    connection.row_factory = sqlite3.Row
    return connection


def _password_hash(password: str, salt: bytes | None = None) -> str:
    salt = salt or os.urandom(16)
    derived = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 310_000)
    return f"{salt.hex()}:{derived.hex()}"


def _password_matches(password: str, stored_hash: str) -> bool:
    try:
        salt_hex, digest_hex = stored_hash.split(":", 1)
        candidate = _password_hash(password, bytes.fromhex(salt_hex)).split(":", 1)[1]
        return hmac.compare_digest(candidate, digest_hex)
    except (ValueError, TypeError):
        return False


def initialize_users() -> None:
    """Create the user store and ensure the configured bootstrap admin exists."""
    admin_username = os.getenv("RBAC_ADMIN_USERNAME", "admin").strip()
    admin_password = os.getenv("RBAC_ADMIN_PASSWORD", "")
    if len(admin_password) < 12:
        raise RuntimeError("Set RBAC_ADMIN_PASSWORD to at least 12 characters")
    if len(os.getenv("JWT_SECRET", "")) < 32:
        raise RuntimeError("Set JWT_SECRET to at least 32 characters")

    with _connect() as db:
        db.execute(
            "CREATE TABLE IF NOT EXISTS users ("
            "username TEXT PRIMARY KEY, password_hash TEXT NOT NULL, "
            "role TEXT NOT NULL CHECK(role IN ('admin', 'user')), "
            "layers TEXT NOT NULL)"
        )
        row = db.execute("SELECT role FROM users WHERE username = ?", (admin_username,)).fetchone()
        if row is None:
            db.execute(
                "INSERT INTO users(username, password_hash, role, layers) VALUES (?, ?, 'admin', ?)",
                (admin_username, _password_hash(admin_password), json.dumps(sorted(LAYERS))),
            )


def add_user(username: str, password: str, layers: list[str]) -> None:
    with _connect() as db:
        db.execute(
            "INSERT INTO users(username, password_hash, role, layers) VALUES (?, ?, 'user', ?)",
            (username, _password_hash(password), json.dumps(sorted(set(layers)))),
        )


def authenticate(username: str, password: str) -> dict[str, Any] | None:
    with _connect() as db:
        row = db.execute("SELECT * FROM users WHERE username = ?", (username,)).fetchone()
    if row is None or not _password_matches(password, row["password_hash"]):
        return None
    return {"sub": row["username"], "role": row["role"], "layers": json.loads(row["layers"])}


def _b64encode(value: bytes) -> str:
    return base64.urlsafe_b64encode(value).rstrip(b"=").decode()


def create_token(user: dict[str, Any]) -> str:
    now = int(time.time())
    header = _b64encode(b'{"alg":"HS256","typ":"JWT"}')
    payload = _b64encode(json.dumps({**user, "iat": now, "exp": now + 3600}, separators=(",", ":")).encode())
    message = f"{header}.{payload}"
    signature = hmac.new(os.environ["JWT_SECRET"].encode(), message.encode(), hashlib.sha256).digest()
    return f"{message}.{_b64encode(signature)}"


def current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer)) -> dict[str, Any]:
    unauthorized = HTTPException(
        status_code=401,
        detail="Missing or invalid bearer token",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None:
        raise unauthorized
    try:
        header, payload, signature = credentials.credentials.split(".")
        message = f"{header}.{payload}"
        expected = hmac.new(os.environ["JWT_SECRET"].encode(), message.encode(), hashlib.sha256).digest()
        padded_signature = signature + "=" * (-len(signature) % 4)
        actual = base64.urlsafe_b64decode(padded_signature)
        padded_payload = payload + "=" * (-len(payload) % 4)
        user = json.loads(base64.urlsafe_b64decode(padded_payload))
        if not hmac.compare_digest(actual, expected) or user["exp"] <= time.time():
            raise unauthorized
        if user["role"] not in {"admin", "user"} or not isinstance(user["layers"], list):
            raise unauthorized
        return user
    except HTTPException:
        raise
    except (ValueError, KeyError, TypeError, json.JSONDecodeError):
        raise unauthorized


def require_admin(user: dict[str, Any] = Depends(current_user)) -> dict[str, Any]:
    if user["role"] != "admin":
        raise HTTPException(status_code=403, detail="Admin role required")
    return user


def require_layer_access(layer: str, user: dict[str, Any]) -> None:
    if user["role"] != "admin" and layer not in user["layers"]:
        raise HTTPException(status_code=403, detail=f"No access to the {layer} layer")
