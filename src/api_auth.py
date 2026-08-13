import os
import hmac
import hashlib
import secrets
import string
from datetime import datetime
from functools import wraps
from flask import request, jsonify, session


class APIKeyManager:
    def __init__(self, db):
        self.db = db
        self._ensure_table()

    def _ensure_table(self):
        with self.db._conn() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS api_keys (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT UNIQUE NOT NULL,
                    key TEXT UNIQUE NOT NULL,
                    prefix TEXT DEFAULT '',
                    active INTEGER DEFAULT 1,
                    created_at TEXT,
                    last_used_at TEXT
                )
            """)

    def generate_key(self, prefix: str = "", length: int = 32) -> str:
        chars = string.ascii_lowercase + string.digits
        random_part = ''.join(secrets.choice(chars) for _ in range(length))
        return f"{prefix}{random_part}" if prefix else random_part

    def get_or_create(self, name: str, prefix: str = "") -> str:
        with self.db._conn() as conn:
            row = conn.execute(
                "SELECT key FROM api_keys WHERE name = ? AND active = 1",
                (name,)
            ).fetchone()
            if row:
                return row["key"]

            key = self.generate_key(prefix)
            conn.execute(
                "INSERT INTO api_keys (name, key, prefix, created_at) VALUES (?, ?, ?, ?)",
                (name, key, prefix, datetime.now().isoformat())
            )
            return key

    def validate(self, key: str) -> bool:
        if not key:
            return False
        with self.db._conn() as conn:
            row = conn.execute(
                "SELECT id FROM api_keys WHERE key = ? AND active = 1",
                (key,)
            ).fetchone()
            if row:
                conn.execute(
                    "UPDATE api_keys SET last_used_at = ? WHERE id = ?",
                    (datetime.now().isoformat(), row["id"])
                )
                return True
            return False

    def list_keys(self) -> list:
        with self.db._conn() as conn:
            rows = conn.execute(
                "SELECT id, name, prefix, active, created_at, last_used_at FROM api_keys ORDER BY created_at DESC"
            ).fetchall()
            return [dict(r) for r in rows]

    def revoke(self, name: str) -> bool:
        with self.db._conn() as conn:
            conn.execute("UPDATE api_keys SET active = 0 WHERE name = ?", (name,))
            return conn.total_changes > 0

    def regenerate(self, name: str) -> str:
        with self.db._conn() as conn:
            row = conn.execute(
                "SELECT prefix FROM api_keys WHERE name = ?",
                (name,)
            ).fetchone()
            prefix = row["prefix"] if row else ""
            new_key = self.generate_key(prefix)
            conn.execute(
                "UPDATE api_keys SET key = ?, active = 1, created_at = ? WHERE name = ?",
                (new_key, datetime.now().isoformat(), name)
            )
            return new_key


_app_db = None


def set_app_db(db_ref):
    global _app_db
    _app_db = db_ref


def api_key_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        api_key = request.headers.get("X-API-Key", "")
        session_user = session.get("user_id")

        if session_user:
            return f(*args, **kwargs)

        if api_key and _app_db:
            manager = APIKeyManager(_app_db)
            if manager.validate(api_key):
                return f(*args, **kwargs)

        return jsonify({"error": "Authentication required"}), 401
    return decorated


def verify_meta_signature(body: bytes, signature: str, app_secret: str) -> bool:
    """Check an X-Hub-Signature-256 header against the raw request body."""
    if not app_secret or not signature:
        return False
    expected = "sha256=" + hmac.new(app_secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


def meta_webhook_required(f):
    """Auth for Meta Lead Ads webhook routes.

    GET requests are left to the view itself (Meta's hub.challenge
    verification handshake is unauthenticated by design, gated only by
    a matching hub.verify_token). POST requests are accepted either via
    a valid X-Hub-Signature-256 (real Meta webhook calls, once
    META_APP_SECRET is configured) or the existing session/API-key auth
    (the current n8n-driven ingestion flow), so neither path breaks the
    other.
    """
    @wraps(f)
    def decorated(*args, **kwargs):
        if request.method == "GET":
            return f(*args, **kwargs)

        app_secret = os.environ.get("META_APP_SECRET", "")
        signature = request.headers.get("X-Hub-Signature-256", "")
        if app_secret and signature:
            if verify_meta_signature(request.get_data(), signature, app_secret):
                return f(*args, **kwargs)
            return jsonify({"error": "Invalid webhook signature"}), 401

        if session.get("user_id"):
            return f(*args, **kwargs)

        api_key = request.headers.get("X-API-Key", "")
        if api_key and _app_db:
            manager = APIKeyManager(_app_db)
            if manager.validate(api_key):
                return f(*args, **kwargs)

        return jsonify({"error": "Authentication required"}), 401
    return decorated
