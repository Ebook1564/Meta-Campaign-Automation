import uuid
import bcrypt
from datetime import datetime


class AuthManager:
    def __init__(self, db):
        self.db = db
        self._ensure_default_admin()

    def _ensure_default_admin(self):
        users = self.get_all_users()
        if not users:
            self.create_user("Admin", "0000", role="admin")
            print("Default admin user created (PIN: 0000). Change it after first login.")

    def create_user(self, name: str, pin: str, role: str = "user") -> dict:
        if not name or not pin:
            return {"error": "Name and PIN are required"}
        if len(pin) != 4 or not pin.isdigit():
            return {"error": "PIN must be exactly 4 digits"}

        user_id = str(uuid.uuid4())[:8]
        pin_hash = bcrypt.hashpw(pin.encode(), bcrypt.gensalt()).decode()
        now = datetime.now().isoformat()

        with self.db._conn() as conn:
            existing = conn.execute("SELECT id FROM users WHERE name = ?", (name,)).fetchone()
            if existing:
                return {"error": f"User '{name}' already exists"}
            conn.execute(
                "INSERT INTO users (id, name, pin_hash, role, created_at, last_login) VALUES (?, ?, ?, ?, ?, ?)",
                (user_id, name, pin_hash, role, now, ""),
            )

        return {"id": user_id, "name": name, "role": role}

    def authenticate(self, pin: str) -> dict:
        if not pin or len(pin) != 4 or not pin.isdigit():
            return {"error": "Invalid PIN format"}

        with self.db._conn() as conn:
            rows = conn.execute("SELECT * FROM users").fetchall()
            for row in rows:
                if bcrypt.checkpw(pin.encode(), row["pin_hash"].encode()):
                    now = datetime.now().isoformat()
                    conn.execute("UPDATE users SET last_login = ? WHERE id = ?", (now, row["id"]))
                    return {
                        "id": row["id"],
                        "name": row["name"],
                        "role": row["role"],
                        "last_login": now,
                    }
        return {"error": "Invalid PIN"}

    def get_user(self, user_id: str) -> dict:
        with self.db._conn() as conn:
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            if not row:
                return {}
            return {"id": row["id"], "name": row["name"], "role": row["role"],
                    "created_at": row["created_at"], "last_login": row["last_login"]}

    def get_all_users(self) -> list:
        with self.db._conn() as conn:
            rows = conn.execute("SELECT * FROM users ORDER BY created_at DESC").fetchall()
            return [{"id": r["id"], "name": r["name"], "role": r["role"],
                     "created_at": r["created_at"], "last_login": r["last_login"]} for r in rows]

    def delete_user(self, user_id: str) -> bool:
        with self.db._conn() as conn:
            row = conn.execute("SELECT role FROM users WHERE id = ?", (user_id,)).fetchone()
            if not row:
                return False
            admin_count = conn.execute("SELECT COUNT(*) as c FROM users WHERE role = 'admin'").fetchone()["c"]
            if row["role"] == "admin" and admin_count <= 1:
                return False
            conn.execute("DELETE FROM users WHERE id = ?", (user_id,))
        return True

    def change_pin(self, user_id: str, old_pin: str, new_pin: str) -> dict:
        if not new_pin or len(new_pin) != 4 or not new_pin.isdigit():
            return {"error": "New PIN must be exactly 4 digits"}

        with self.db._conn() as conn:
            row = conn.execute("SELECT pin_hash FROM users WHERE id = ?", (user_id,)).fetchone()
            if not row:
                return {"error": "User not found"}
            if not bcrypt.checkpw(old_pin.encode(), row["pin_hash"].encode()):
                return {"error": "Current PIN is incorrect"}
            new_hash = bcrypt.hashpw(new_pin.encode(), bcrypt.gensalt()).decode()
            conn.execute("UPDATE users SET pin_hash = ? WHERE id = ?", (new_hash, user_id))
        return {"success": True}

    def update_role(self, user_id: str, role: str) -> bool:
        if role not in ("admin", "user"):
            return False
        with self.db._conn() as conn:
            conn.execute("UPDATE users SET role = ? WHERE id = ?", (role, user_id))
        return True
