import sqlite3
import json
from pathlib import Path
from datetime import datetime, timedelta
from contextlib import contextmanager


class Database:
    def __init__(self, db_path: str = "data/leads.db"):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    @contextmanager
    def _conn(self):
        conn = sqlite3.connect(str(self.db_path), timeout=30)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA busy_timeout=5000")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_db(self):
        with self._conn() as conn:
            conn.executescript("""
                CREATE TABLE IF NOT EXISTS users (
                    id TEXT PRIMARY KEY,
                    name TEXT UNIQUE NOT NULL,
                    pin_hash TEXT NOT NULL,
                    role TEXT DEFAULT 'user',
                    created_at TEXT,
                    last_login TEXT
                );

                CREATE TABLE IF NOT EXISTS leads (
                    id TEXT PRIMARY KEY,
                    created_at TEXT,
                    name TEXT,
                    phone TEXT UNIQUE,
                    email TEXT,
                    company TEXT,
                    website TEXT,
                    business_model TEXT,
                    turnover TEXT,
                    lead_gen_methods TEXT,
                    meeting_time TEXT,
                    industry TEXT,
                    location TEXT,
                    about_us TEXT,
                    services TEXT DEFAULT '[]',
                    target_customers TEXT DEFAULT '[]',
                    social_links TEXT DEFAULT '[]',
                    team TEXT DEFAULT '[]',
                    pain_points TEXT DEFAULT '[]',
                    growth_opps TEXT DEFAULT '[]',
                    competitors TEXT DEFAULT '[]',
                    discovery_questions TEXT DEFAULT '{}',
                    software_opportunity TEXT DEFAULT '{}',
                    recommendation TEXT DEFAULT '{}',
                    positioning TEXT,
                    meeting_strategy TEXT,
                    key_talking_points TEXT DEFAULT '[]',
                    stage TEXT DEFAULT 'New',
                    confidence TEXT,
                    confidence_score INTEGER,
                    source TEXT DEFAULT 'json_upload',
                    embedding_text TEXT,
                    -- CSV pipeline fields
                    lead_source TEXT DEFAULT '',
                    platform TEXT DEFAULT '',
                    turnover_tier TEXT DEFAULT '',
                    turnover_range TEXT DEFAULT '[]',
                    lead_freshness TEXT DEFAULT '',
                    lead_age_hours REAL DEFAULT 0,
                    meeting_date TEXT DEFAULT '',
                    meeting_status TEXT DEFAULT 'unknown',
                    is_corporate_email INTEGER DEFAULT 0,
                    linkedin_score INTEGER DEFAULT 0,
                    company_linkedin TEXT DEFAULT '',
                    personal_linkedin TEXT DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS interactions (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    lead_id TEXT,
                    action TEXT NOT NULL,
                    details TEXT,
                    created_at TEXT NOT NULL,
                    user_id TEXT DEFAULT '',
                    ip_address TEXT DEFAULT '',
                    FOREIGN KEY (lead_id) REFERENCES leads(id)
                );

                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT
                );

                CREATE TABLE IF NOT EXISTS api_keys (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    name TEXT UNIQUE NOT NULL,
                    key TEXT UNIQUE NOT NULL,
                    prefix TEXT DEFAULT '',
                    active INTEGER DEFAULT 1,
                    created_at TEXT,
                    last_used_at TEXT
                );

                CREATE TABLE IF NOT EXISTS campaigns (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    platform TEXT DEFAULT 'meta',
                    status TEXT DEFAULT 'active',
                    meta_campaign_id TEXT DEFAULT '',
                    form_ids TEXT DEFAULT '[]',
                    ad_account_id TEXT DEFAULT '',
                    created_at TEXT,
                    updated_at TEXT
                );

                CREATE INDEX IF NOT EXISTS idx_campaigns_status ON campaigns(status);
                CREATE INDEX IF NOT EXISTS idx_campaigns_platform ON campaigns(platform);

                CREATE TABLE IF NOT EXISTS login_attempts (
                    ip_address TEXT PRIMARY KEY,
                    fail_count INTEGER DEFAULT 0,
                    locked_until TEXT DEFAULT '',
                    updated_at TEXT
                );

                CREATE TABLE IF NOT EXISTS meeting_briefs (
                    id TEXT PRIMARY KEY,
                    lead_id TEXT NOT NULL,
                    brief_date TEXT,
                    brief_title TEXT,
                    brief_body TEXT DEFAULT '{}',
                    post_meeting TEXT DEFAULT '{}',
                    version INTEGER DEFAULT 1,
                    created_at TEXT,
                    updated_at TEXT,
                    FOREIGN KEY (lead_id) REFERENCES leads(id)
                );

                CREATE TABLE IF NOT EXISTS meetings (
                    id TEXT PRIMARY KEY,
                    lead_id TEXT NOT NULL,
                    calendar_event_id TEXT,
                    meet_link TEXT,
                    scheduled_at TEXT NOT NULL,
                    duration_minutes INTEGER DEFAULT 30,
                    status TEXT DEFAULT 'scheduled',
                    attendees TEXT DEFAULT '[]',
                    reminder_sent INTEGER DEFAULT 0,
                    created_at TEXT,
                    updated_at TEXT,
                    FOREIGN KEY (lead_id) REFERENCES leads(id)
                );

                CREATE INDEX IF NOT EXISTS idx_briefs_lead ON meeting_briefs(lead_id);
                CREATE INDEX IF NOT EXISTS idx_briefs_date ON meeting_briefs(brief_date);
                CREATE INDEX IF NOT EXISTS idx_meetings_lead ON meetings(lead_id);
                CREATE INDEX IF NOT EXISTS idx_meetings_status ON meetings(status);
                CREATE INDEX IF NOT EXISTS idx_meetings_scheduled ON meetings(scheduled_at);

                CREATE INDEX IF NOT EXISTS idx_leads_phone ON leads(phone);
                CREATE INDEX IF NOT EXISTS idx_leads_email ON leads(email);
                CREATE INDEX IF NOT EXISTS idx_leads_stage ON leads(stage);
                CREATE INDEX IF NOT EXISTS idx_leads_industry ON leads(industry);
                CREATE INDEX IF NOT EXISTS idx_interactions_lead ON interactions(lead_id);
            """)
            self._init_fts5(conn)
            self._migrate_schema(conn)

    def _migrate_schema(self, conn):
        new_columns = [
            ("lead_source", "TEXT DEFAULT ''"),
            ("platform", "TEXT DEFAULT ''"),
            ("turnover_tier", "TEXT DEFAULT ''"),
            ("turnover_range", "TEXT DEFAULT '[]'"),
            ("lead_freshness", "TEXT DEFAULT ''"),
            ("lead_age_hours", "REAL DEFAULT 0"),
            ("meeting_date", "TEXT DEFAULT ''"),
            ("meeting_status", "TEXT DEFAULT 'unknown'"),
            ("is_corporate_email", "INTEGER DEFAULT 0"),
            ("linkedin_score", "INTEGER DEFAULT 0"),
            ("company_linkedin", "TEXT DEFAULT ''"),
            ("personal_linkedin", "TEXT DEFAULT ''"),
            ("ai_analysis", "TEXT DEFAULT '{}'"),
            ("ai_analysis_at", "TEXT DEFAULT ''"),
            ("calendar_event_id", "TEXT DEFAULT ''"),
            ("meet_link", "TEXT DEFAULT ''"),
            ("meeting_scheduled_at", "TEXT DEFAULT ''"),
            ("campaign_id", "TEXT DEFAULT ''"),
            ("meta_ad_id", "TEXT DEFAULT ''"),
            ("meta_ad_name", "TEXT DEFAULT ''"),
            ("meta_adset_id", "TEXT DEFAULT ''"),
            ("meta_adset_name", "TEXT DEFAULT ''"),
            ("meta_form_id", "TEXT DEFAULT ''"),
            ("meta_form_name", "TEXT DEFAULT ''"),
            ("meta_is_organic", "INTEGER DEFAULT 0"),
            ("meta_created_time", "TEXT DEFAULT ''"),
            ("outcome", "TEXT DEFAULT ''"),
        ]
        existing_cols = {row[1] for row in conn.execute("PRAGMA table_info(leads)").fetchall()}
        for col_name, col_def in new_columns:
            if col_name not in existing_cols:
                conn.execute(f"ALTER TABLE leads ADD COLUMN {col_name} {col_def}")

        interaction_cols = {row[1] for row in conn.execute("PRAGMA table_info(interactions)").fetchall()}
        if "user_id" not in interaction_cols:
            conn.execute("ALTER TABLE interactions ADD COLUMN user_id TEXT DEFAULT ''")
        if "ip_address" not in interaction_cols:
            conn.execute("ALTER TABLE interactions ADD COLUMN ip_address TEXT DEFAULT ''")
        if "is_read" not in interaction_cols:
            conn.execute("ALTER TABLE interactions ADD COLUMN is_read INTEGER DEFAULT 0")

        try:
            conn.execute("CREATE INDEX IF NOT EXISTS idx_leads_lead_source ON leads(lead_source)")
        except Exception:
            pass
        try:
            conn.execute("CREATE INDEX IF NOT EXISTS idx_interactions_user ON interactions(user_id)")
        except Exception:
            pass
        try:
            conn.execute("CREATE INDEX IF NOT EXISTS idx_interactions_action ON interactions(action)")
        except Exception:
            pass
        try:
            conn.execute("CREATE INDEX IF NOT EXISTS idx_leads_campaign ON leads(campaign_id)")
        except Exception:
            pass

    def _init_fts5(self, conn):
        try:
            conn.execute("""
                CREATE VIRTUAL TABLE IF NOT EXISTS meeting_briefs_fts USING fts5(
                    brief_id UNINDEXED,
                    brief_title,
                    brief_body,
                    post_meeting
                )
            """)
        except Exception:
            pass

    def insert_lead(self, lead: dict) -> str:
        lead_id = lead.get("id", "")
        phone = lead.get("lead", {}).get("phone", "")
        email = lead.get("lead", {}).get("email", "")

        with self._conn() as conn:
            existing = None
            if phone:
                row = conn.execute("SELECT id FROM leads WHERE phone = ?", (phone,)).fetchone()
                if row:
                    existing = row["id"]
            if not existing and email:
                row = conn.execute("SELECT id FROM leads WHERE email = ?", (email,)).fetchone()
                if row:
                    existing = row["id"]

            if existing:
                return existing

            l = lead.get("lead", {})
            cp = lead.get("company_profile", {})
            an = lead.get("analysis", {})
            mp = lead.get("meeting_prep", {})
            rec = lead.get("recommendation", {})

            meta = lead.get("meta", {})
            mc = lead.get("meta_campaign", {})

            conn.execute("""
                INSERT OR REPLACE INTO leads (
                    id, created_at, name, phone, email, company, website,
                    business_model, turnover, lead_gen_methods, meeting_time,
                    industry, location, about_us, services, target_customers,
                    social_links, team, pain_points, growth_opps, competitors,
                    discovery_questions, software_opportunity, recommendation,
                    positioning, meeting_strategy, key_talking_points,
                    stage, confidence, confidence_score, source, embedding_text,
                    lead_source, platform, turnover_tier, turnover_range,
                    lead_freshness, lead_age_hours, meeting_date, meeting_status,
                    is_corporate_email, linkedin_score, company_linkedin, personal_linkedin,
                    campaign_id, meta_ad_id, meta_ad_name, meta_adset_id, meta_adset_name,
                    meta_form_id, meta_form_name, meta_is_organic, meta_created_time
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                lead_id,
                lead.get("created_at", datetime.now().isoformat()),
                l.get("name", ""),
                l.get("phone", ""),
                l.get("email", ""),
                l.get("company", ""),
                l.get("website", ""),
                l.get("business_model", ""),
                l.get("turnover", ""),
                l.get("lead_gen_methods", ""),
                l.get("meeting_time", ""),
                cp.get("industry", ""),
                cp.get("location", ""),
                cp.get("about_us", ""),
                json.dumps(cp.get("services", [])),
                json.dumps(cp.get("target_customers", [])),
                json.dumps(cp.get("social_links", [])),
                json.dumps(cp.get("team", [])),
                json.dumps(an.get("pain_points", [])),
                json.dumps(an.get("growth_opportunities", [])),
                json.dumps(an.get("competitor_context", [])),
                json.dumps(an.get("discovery_questions", {})),
                json.dumps(an.get("software_opportunity", {})),
                json.dumps(rec),
                mp.get("positioning", ""),
                mp.get("meeting_strategy", ""),
                json.dumps(mp.get("key_talking_points", [])),
                lead.get("stage", "New"),
                rec.get("confidence", ""),
                rec.get("confidence_score", 0),
                lead.get("source", "json_upload"),
                lead.get("embedding_text", ""),
                meta.get("lead_source", ""),
                meta.get("platform", ""),
                meta.get("turnover_tier", ""),
                json.dumps(meta.get("turnover_range", [])),
                meta.get("lead_freshness", ""),
                meta.get("lead_age_hours", 0),
                meta.get("meeting_date", ""),
                meta.get("meeting_status", "unknown"),
                1 if meta.get("is_corporate_email", False) else 0,
                meta.get("linkedin_score", 0),
                meta.get("company_linkedin", ""),
                meta.get("personal_linkedin", ""),
                lead.get("campaign_id", ""),
                mc.get("ad_id", ""),
                mc.get("ad_name", ""),
                mc.get("adset_id", ""),
                mc.get("adset_name", ""),
                mc.get("form_id", ""),
                mc.get("form_name", ""),
                1 if mc.get("is_organic", False) else 0,
                mc.get("created_time", ""),
            ))

            conn.execute(
                "INSERT INTO interactions (lead_id, action, details, created_at) VALUES (?, ?, ?, ?)",
                (lead_id, "created", f"Lead ingested via {lead.get('source', 'json_upload')}", datetime.now().isoformat()),
            )

        return lead_id

    def get_lead(self, lead_id: str) -> dict:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM leads WHERE id = ?", (lead_id,)).fetchone()
            if not row:
                return {}
            return self._row_to_lead(row)

    def get_lead_by_phone(self, phone: str) -> dict:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM leads WHERE phone = ?", (phone,)).fetchone()
            if not row:
                return {}
            return self._row_to_lead(row)

    def get_lead_by_email(self, email: str) -> dict:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM leads WHERE email = ?", (email,)).fetchone()
            if not row:
                return {}
            return self._row_to_lead(row)

    def get_all_leads(self) -> list:
        with self._conn() as conn:
            rows = conn.execute("SELECT * FROM leads ORDER BY created_at DESC").fetchall()
            return [self._row_to_lead(row) for row in rows]

    def search_leads(self, query: str) -> list:
        q = f"%{query}%"
        with self._conn() as conn:
            rows = conn.execute("""
                SELECT * FROM leads
                WHERE name LIKE ? OR company LIKE ? OR industry LIKE ?
                   OR phone LIKE ? OR email LIKE ? OR about_us LIKE ?
                ORDER BY created_at DESC
            """, (q, q, q, q, q, q)).fetchall()
            return [self._row_to_lead(row) for row in rows]

    def update_stage(self, lead_id: str, stage: str) -> bool:
        valid_stages = ["New", "Contacted", "Meeting Scheduled", "Closed"]
        if stage not in valid_stages:
            return False
        with self._conn() as conn:
            conn.execute("UPDATE leads SET stage = ? WHERE id = ?", (stage, lead_id))
            conn.execute(
                "INSERT INTO interactions (lead_id, action, details, created_at) VALUES (?, ?, ?, ?)",
                (lead_id, "stage_changed", f"Stage changed to {stage}", datetime.now().isoformat()),
            )
        return True

    def update_lead(self, lead_id: str, fields: dict) -> bool:
        allowed_fields = {
            "name", "phone", "email", "company", "website", "business_model",
            "turnover", "lead_gen_methods", "meeting_time", "industry", "location",
            "about_us", "services", "target_customers", "social_links", "team",
            "pain_points", "growth_opps", "competitors", "discovery_questions",
            "software_opportunity", "recommendation", "positioning", "meeting_strategy",
            "key_talking_points", "confidence", "confidence_score", "embedding_text",
            "lead_source", "platform", "turnover_tier", "turnover_range",
            "lead_freshness", "lead_age_hours", "meeting_date", "meeting_status",
            "is_corporate_email", "linkedin_score", "company_linkedin", "personal_linkedin",
            "ai_analysis", "ai_analysis_at", "outcome",
        }
        updates = {k: v for k, v in fields.items() if k in allowed_fields}
        if not updates:
            return False
        set_parts = []
        values = []
        for k, v in updates.items():
            if isinstance(v, (list, dict)):
                set_parts.append(f"{k} = ?")
                values.append(json.dumps(v))
            else:
                set_parts.append(f"{k} = ?")
                values.append(v)
        values.append(lead_id)
        set_clause = ", ".join(set_parts)
        with self._conn() as conn:
            conn.execute(f"UPDATE leads SET {set_clause} WHERE id = ?", values)
            conn.execute(
                "INSERT INTO interactions (lead_id, action, details, created_at) VALUES (?, ?, ?, ?)",
                (lead_id, "updated", f"Fields updated: {list(updates.keys())}", datetime.now().isoformat()),
            )
        return True

    def get_leads_for_enrichment(self, limit: int = 50) -> list:
        with self._conn() as conn:
            rows = conn.execute("""
                SELECT * FROM leads
                WHERE (industry = '' OR industry IS NULL)
                AND (website IS NOT NULL AND website != '')
                AND (about_us = '' OR about_us IS NULL)
                ORDER BY created_at DESC
                LIMIT ?
            """, (limit,)).fetchall()
            return [self._row_to_lead(row) for row in rows]

    def get_leads_needing_qualification(self, limit: int = 50) -> list:
        with self._conn() as conn:
            rows = conn.execute("""
                SELECT * FROM leads
                WHERE (confidence = '' OR confidence IS NULL)
                AND (confidence_score = 0 OR confidence_score IS NULL)
                ORDER BY created_at DESC
                LIMIT ?
            """, (limit,)).fetchall()
            return [self._row_to_lead(row) for row in rows]

    def get_stats(self) -> dict:
        with self._conn() as conn:
            total = conn.execute("SELECT COUNT(*) as c FROM leads").fetchone()["c"]

            industries = {}
            for row in conn.execute("SELECT industry, COUNT(*) as c FROM leads GROUP BY industry"):
                industries[row["industry"] or "unknown"] = row["c"]

            turnovers = {}
            for row in conn.execute("SELECT turnover, COUNT(*) as c FROM leads WHERE turnover != '' GROUP BY turnover"):
                turnovers[row["turnover"]] = row["c"]

            stages = {}
            for row in conn.execute("SELECT stage, COUNT(*) as c FROM leads GROUP BY stage"):
                stages[row["stage"]] = row["c"]

            confidences = {}
            for row in conn.execute("SELECT confidence, COUNT(*) as c FROM leads WHERE confidence != '' GROUP BY confidence"):
                confidences[row["confidence"]] = row["c"]

            return {
                "total": total,
                "industries": industries,
                "turnovers": turnovers,
                "stages": stages,
                "confidences": confidences,
            }

    def log_interaction(self, lead_id: str, action: str, details: str = "", user_id: str = "", ip_address: str = ""):
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO interactions (lead_id, action, details, created_at, user_id, ip_address) VALUES (?, ?, ?, ?, ?, ?)",
                (lead_id if lead_id else None, action, details, datetime.now().isoformat(), user_id, ip_address),
            )

    def log_audit(self, action: str, details: str = "", user_id: str = "", ip_address: str = "", lead_id: str = ""):
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO interactions (lead_id, action, details, created_at, user_id, ip_address) VALUES (?, ?, ?, ?, ?, ?)",
                (lead_id if lead_id else None, action, details, datetime.now().isoformat(), user_id, ip_address),
            )

    def get_audit_log(self, limit: int = 50, offset: int = 0, user_id: str = "", action: str = "", date_from: str = "", date_to: str = "") -> list:
        conditions = []
        params = []
        if user_id:
            conditions.append("i.user_id = ?")
            params.append(user_id)
        if action:
            conditions.append("i.action = ?")
            params.append(action)
        if date_from:
            conditions.append("i.created_at >= ?")
            params.append(date_from)
        if date_to:
            conditions.append("i.created_at <= ?")
            params.append(date_to)

        where = f"WHERE {' AND '.join(conditions)}" if conditions else ""

        with self._conn() as conn:
            count = conn.execute(f"SELECT COUNT(*) as c FROM interactions i {where}", params).fetchone()["c"]
            rows = conn.execute(f"""
                SELECT i.*, u.name as user_name
                FROM interactions i
                LEFT JOIN users u ON i.user_id = u.id
                {where}
                ORDER BY i.created_at DESC
                LIMIT ? OFFSET ?
            """, params + [limit, offset]).fetchall()
            return {"logs": [dict(r) for r in rows], "total": count}

    def get_user_stats(self) -> list:
        with self._conn() as conn:
            rows = conn.execute("""
                SELECT u.id, u.name, u.role, u.last_login,
                       COUNT(i.id) as action_count,
                       MAX(i.created_at) as last_action
                FROM users u
                LEFT JOIN interactions i ON u.id = i.user_id
                GROUP BY u.id
                ORDER BY u.name
            """).fetchall()
            return [dict(r) for r in rows]

    def get_lead_interactions(self, lead_id: str) -> list:
        with self._conn() as conn:
            rows = conn.execute("""
                SELECT i.*, u.name as user_name
                FROM interactions i
                LEFT JOIN users u ON i.user_id = u.id
                WHERE i.lead_id = ?
                ORDER BY i.created_at DESC
            """, (lead_id,)).fetchall()
            return [dict(row) for row in rows]

    def get_notifications(self, actions: list, limit: int = 30) -> dict:
        if not actions:
            return {"notifications": [], "unread_count": 0}
        placeholders = ",".join("?" * len(actions))
        with self._conn() as conn:
            rows = conn.execute(
                f"SELECT * FROM interactions WHERE action IN ({placeholders}) ORDER BY created_at DESC LIMIT ?",
                (*actions, limit),
            ).fetchall()
            unread = conn.execute(
                f"SELECT COUNT(*) as c FROM interactions WHERE action IN ({placeholders}) AND is_read = 0",
                actions,
            ).fetchone()["c"]
            return {
                "notifications": [dict(r) for r in rows],
                "unread_count": unread,
            }

    def mark_notifications_read(self, ids: list = None, actions: list = None) -> bool:
        with self._conn() as conn:
            if ids:
                placeholders = ",".join("?" * len(ids))
                conn.execute(f"UPDATE interactions SET is_read = 1 WHERE id IN ({placeholders})", ids)
            elif actions:
                placeholders = ",".join("?" * len(actions))
                conn.execute(
                    f"UPDATE interactions SET is_read = 1 WHERE action IN ({placeholders}) AND is_read = 0",
                    actions,
                )
        return True

    def lead_exists(self, phone: str = "", email: str = "") -> str:
        with self._conn() as conn:
            if phone:
                row = conn.execute("SELECT id FROM leads WHERE phone = ?", (phone,)).fetchone()
                if row:
                    return row["id"]
            if email:
                row = conn.execute("SELECT id FROM leads WHERE email = ?", (email,)).fetchone()
                if row:
                    return row["id"]
        return ""

    def count(self) -> int:
        with self._conn() as conn:
            return conn.execute("SELECT COUNT(*) as c FROM leads").fetchone()["c"]

    # ── Login rate limiting ──

    LOGIN_MAX_ATTEMPTS = 5
    LOGIN_LOCKOUT_SECONDS = 60

    def check_login_lockout(self, ip_address: str) -> dict:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT locked_until FROM login_attempts WHERE ip_address = ?", (ip_address,)
            ).fetchone()
            if not row or not row["locked_until"]:
                return {"locked": False, "retry_after_seconds": 0}
            locked_until = datetime.fromisoformat(row["locked_until"])
            remaining = (locked_until - datetime.now()).total_seconds()
            if remaining <= 0:
                return {"locked": False, "retry_after_seconds": 0}
            return {"locked": True, "retry_after_seconds": int(remaining) + 1}

    def record_login_failure(self, ip_address: str) -> None:
        now = datetime.now()
        with self._conn() as conn:
            row = conn.execute(
                "SELECT fail_count, locked_until FROM login_attempts WHERE ip_address = ?", (ip_address,)
            ).fetchone()
            if row and row["locked_until"]:
                existing_lock = datetime.fromisoformat(row["locked_until"])
                if existing_lock > now:
                    # Already locked out — leave the active lockout untouched
                    # instead of letting a stray failure reset the counter.
                    return
            fail_count = (row["fail_count"] if row else 0) + 1
            locked_until = ""
            if fail_count >= self.LOGIN_MAX_ATTEMPTS:
                locked_until = (now + timedelta(seconds=self.LOGIN_LOCKOUT_SECONDS)).isoformat()
                fail_count = 0
            conn.execute(
                """
                INSERT INTO login_attempts (ip_address, fail_count, locked_until, updated_at)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(ip_address) DO UPDATE SET
                    fail_count = excluded.fail_count,
                    locked_until = excluded.locked_until,
                    updated_at = excluded.updated_at
                """,
                (ip_address, fail_count, locked_until, now.isoformat()),
            )

    def record_login_success(self, ip_address: str) -> None:
        with self._conn() as conn:
            conn.execute("DELETE FROM login_attempts WHERE ip_address = ?", (ip_address,))

    def update_ai_analysis(self, lead_id: str, analysis: dict) -> bool:
        now = datetime.now().isoformat()
        with self._conn() as conn:
            conn.execute(
                "UPDATE leads SET ai_analysis = ?, ai_analysis_at = ? WHERE id = ?",
                (json.dumps(analysis), now, lead_id),
            )
        return True

    def get_ai_analysis(self, lead_id: str) -> dict:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT ai_analysis, ai_analysis_at FROM leads WHERE id = ?",
                (lead_id,),
            ).fetchone()
            if not row:
                return {}
            return {
                "analysis": json.loads(row["ai_analysis"] or "{}"),
                "generated_at": row["ai_analysis_at"] or "",
            }

    # ── Meeting Briefs CRUD ──

    def insert_brief(self, lead_id: str, brief_body: dict, brief_date: str = None) -> str:
        now = datetime.now().isoformat()
        brief_id = f"brief_{lead_id}_{int(datetime.now().timestamp())}"
        if not brief_date:
            brief_date = now[:10]

        with self._conn() as conn:
            lead_row = conn.execute("SELECT name, company FROM leads WHERE id = ?", (lead_id,)).fetchone()
            if not lead_row:
                return ""
            founder_name = lead_row["name"] or "Unknown"
            company_name = lead_row["company"] or "Unknown"
            brief_title = f"Meeting Brief: {founder_name} — {company_name}"

            conn.execute("""
                INSERT INTO meeting_briefs (id, lead_id, brief_date, brief_title, brief_body, post_meeting, version, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, 1, ?, ?)
            """, (brief_id, lead_id, brief_date, brief_title, json.dumps(brief_body), json.dumps({}), now, now))

            conn.execute("""
                INSERT INTO meeting_briefs_fts (brief_id, brief_title, brief_body, post_meeting)
                VALUES (?, ?, ?, ?)
            """, (brief_id, brief_title, json.dumps(brief_body), json.dumps({})))

            conn.execute(
                "INSERT INTO interactions (lead_id, action, details, created_at) VALUES (?, ?, ?, ?)",
                (lead_id, "brief_created", f"Brief created: {brief_title}", now),
            )

        return brief_id

    def get_brief(self, brief_id: str) -> dict:
        with self._conn() as conn:
            row = conn.execute("""
                SELECT b.*, l.name as founder_name, l.company as company_name
                FROM meeting_briefs b
                LEFT JOIN leads l ON b.lead_id = l.id
                WHERE b.id = ?
            """, (brief_id,)).fetchone()
            if not row:
                return {}
            return self._row_to_brief(row)

    def get_briefs_for_lead(self, lead_id: str) -> list:
        with self._conn() as conn:
            rows = conn.execute("""
                SELECT b.*, l.name as founder_name, l.company as company_name
                FROM meeting_briefs b
                LEFT JOIN leads l ON b.lead_id = l.id
                WHERE b.lead_id = ?
                ORDER BY b.brief_date DESC
            """, (lead_id,)).fetchall()
            return [self._row_to_brief(r) for r in rows]

    def get_all_briefs(self) -> list:
        with self._conn() as conn:
            rows = conn.execute("""
                SELECT b.*, l.name as founder_name, l.company as company_name
                FROM meeting_briefs b
                LEFT JOIN leads l ON b.lead_id = l.id
                ORDER BY b.brief_date DESC
            """).fetchall()
            return [self._row_to_brief(r) for r in rows]

    def update_brief(self, brief_id: str, fields: dict) -> bool:
        allowed = {"brief_body", "post_meeting", "brief_date", "brief_title"}
        updates = {k: v for k, v in fields.items() if k in allowed}
        if not updates:
            return False

        now = datetime.now().isoformat()
        set_parts = ["updated_at = ?", "version = version + 1"]
        values = [now]

        for k, v in updates.items():
            set_parts.append(f"{k} = ?")
            values.append(json.dumps(v) if isinstance(v, (dict, list)) else v)

        values.append(brief_id)
        set_clause = ", ".join(set_parts)

        with self._conn() as conn:
            conn.execute(f"UPDATE meeting_briefs SET {set_clause} WHERE id = ?", values)

            fts_updates = []
            fts_vals = []
            if "brief_title" in updates:
                fts_updates.append("brief_title = ?")
                fts_vals.append(updates["brief_title"])
            if "brief_body" in updates:
                fts_updates.append("brief_body = ?")
                fts_vals.append(json.dumps(updates["brief_body"]))
            if "post_meeting" in updates:
                fts_updates.append("post_meeting = ?")
                fts_vals.append(json.dumps(updates["post_meeting"]))
            if fts_updates:
                fts_vals.append(brief_id)
                conn.execute(f"UPDATE meeting_briefs_fts SET {', '.join(fts_updates)} WHERE brief_id = ?", fts_vals)

            lead_id_row = conn.execute("SELECT lead_id FROM meeting_briefs WHERE id = ?", (brief_id,)).fetchone()
            if lead_id_row:
                conn.execute(
                    "INSERT INTO interactions (lead_id, action, details, created_at) VALUES (?, ?, ?, ?)",
                    (lead_id_row["lead_id"], "brief_updated", f"Brief updated: {brief_id}", now),
                )

        return True

    def search_briefs(self, query: str) -> list:
        with self._conn() as conn:
            try:
                rows = conn.execute("""
                    SELECT b.*, l.name as founder_name, l.company as company_name
                    FROM meeting_briefs b
                    LEFT JOIN leads l ON b.lead_id = l.id
                    WHERE b.id IN (
                        SELECT brief_id FROM meeting_briefs_fts WHERE meeting_briefs_fts MATCH ?
                    )
                    ORDER BY b.brief_date DESC
                """, (query,)).fetchall()
                return [self._row_to_brief(r) for r in rows]
            except Exception:
                q = f"%{query}%"
                rows = conn.execute("""
                    SELECT b.*, l.name as founder_name, l.company as company_name
                    FROM meeting_briefs b
                    LEFT JOIN leads l ON b.lead_id = l.id
                    WHERE b.brief_title LIKE ? OR b.brief_body LIKE ? OR b.post_meeting LIKE ?
                    ORDER BY b.brief_date DESC
                """, (q, q, q)).fetchall()
                return [self._row_to_brief(r) for r in rows]

    def delete_brief(self, brief_id: str) -> bool:
        with self._conn() as conn:
            row = conn.execute("SELECT lead_id FROM meeting_briefs WHERE id = ?", (brief_id,)).fetchone()
            if not row:
                return False
            conn.execute("DELETE FROM meeting_briefs_fts WHERE brief_id = ?", (brief_id,))
            conn.execute("DELETE FROM meeting_briefs WHERE id = ?", (brief_id,))
            conn.execute(
                "INSERT INTO interactions (lead_id, action, details, created_at) VALUES (?, ?, ?, ?)",
                (row["lead_id"], "brief_deleted", f"Brief deleted: {brief_id}", datetime.now().isoformat()),
            )
        return True

    def insert_meeting(self, meeting: dict) -> str:
        meeting_id = meeting.get("id", "")
        with self._conn() as conn:
            conn.execute("""
                INSERT OR REPLACE INTO meetings (
                    id, lead_id, calendar_event_id, meet_link, scheduled_at,
                    duration_minutes, status, attendees, reminder_sent,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                meeting_id,
                meeting["lead_id"],
                meeting.get("calendar_event_id", ""),
                meeting.get("meet_link", ""),
                meeting["scheduled_at"],
                meeting.get("duration_minutes", 30),
                meeting.get("status", "scheduled"),
                json.dumps(meeting.get("attendees", [])),
                meeting.get("reminder_sent", 0),
                meeting.get("created_at", datetime.now().isoformat()),
                meeting.get("updated_at", datetime.now().isoformat()),
            ))
            conn.execute(
                "UPDATE leads SET calendar_event_id = ?, meet_link = ?, meeting_scheduled_at = ? WHERE id = ?",
                (meeting.get("calendar_event_id", ""), meeting.get("meet_link", ""),
                 meeting["scheduled_at"], meeting["lead_id"])
            )
        return meeting_id

    def get_meeting(self, meeting_id: str) -> dict:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM meetings WHERE id = ?", (meeting_id,)).fetchone()
            return self._row_to_meeting(row) if row else {}

    def get_meetings_for_lead(self, lead_id: str) -> list:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM meetings WHERE lead_id = ? ORDER BY scheduled_at DESC", (lead_id,)
            ).fetchall()
            return [self._row_to_meeting(r) for r in rows]

    def get_upcoming_meetings(self, hours: int = 2, reminder_sent: int = 0) -> list:
        with self._conn() as conn:
            from datetime import timedelta
            now = datetime.now()
            future = now + timedelta(hours=hours)
            rows = conn.execute(
                "SELECT * FROM meetings WHERE scheduled_at BETWEEN ? AND ? AND status = 'scheduled' AND reminder_sent <= ? ORDER BY scheduled_at",
                (now.isoformat(), future.isoformat(), reminder_sent)
            ).fetchall()
            return [self._row_to_meeting(r) for r in rows]

    def get_all_meetings(self) -> list:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM meetings ORDER BY scheduled_at DESC"
            ).fetchall()
            return [self._row_to_meeting(r) for r in rows]

    def update_meeting(self, meeting_id: str, fields: dict) -> bool:
        allowed = {"calendar_event_id", "meet_link", "scheduled_at", "duration_minutes", "status", "attendees", "reminder_sent"}
        updates = {k: v for k, v in fields.items() if k in allowed}
        if not updates:
            return False
        updates["updated_at"] = datetime.now().isoformat()
        if "attendees" in updates and isinstance(updates["attendees"], list):
            updates["attendees"] = json.dumps(updates["attendees"])
        set_clause = ", ".join(f"{k} = ?" for k in updates)
        values = list(updates.values()) + [meeting_id]
        with self._conn() as conn:
            conn.execute(f"UPDATE meetings SET {set_clause} WHERE id = ?", values)
            if "status" in updates:
                row = conn.execute("SELECT lead_id FROM meetings WHERE id = ?", (meeting_id,)).fetchone()
                if row:
                    conn.execute(
                        "UPDATE leads SET meeting_status = ? WHERE id = ?",
                        (updates["status"], row["lead_id"])
                    )
        return True

    def delete_meeting(self, meeting_id: str) -> bool:
        with self._conn() as conn:
            row = conn.execute("SELECT lead_id FROM meetings WHERE id = ?", (meeting_id,)).fetchone()
            if not row:
                return False
            conn.execute("DELETE FROM meetings WHERE id = ?", (meeting_id,))
            conn.execute(
                "UPDATE leads SET calendar_event_id = '', meet_link = '', meeting_scheduled_at = '' WHERE id = ?",
                (row["lead_id"],)
            )
        return True

    def _row_to_meeting(self, row) -> dict:
        return {
            "id": row["id"],
            "lead_id": row["lead_id"],
            "calendar_event_id": row["calendar_event_id"] or "",
            "meet_link": row["meet_link"] or "",
            "scheduled_at": row["scheduled_at"],
            "duration_minutes": row["duration_minutes"],
            "status": row["status"],
            "attendees": json.loads(row["attendees"] or "[]"),
            "reminder_sent": row["reminder_sent"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def _row_to_brief(self, row) -> dict:
        return {
            "id": row["id"],
            "lead_id": row["lead_id"],
            "brief_date": row["brief_date"],
            "brief_title": row["brief_title"],
            "brief_body": json.loads(row["brief_body"] or "{}"),
            "post_meeting": json.loads(row["post_meeting"] or "{}"),
            "version": row["version"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "founder_name": row["founder_name"] or "",
            "company_name": row["company_name"] or "",
        }

    def _row_to_lead(self, row) -> dict:
        return {
            "id": row["id"],
            "created_at": row["created_at"],
            "lead": {
                "name": row["name"],
                "phone": row["phone"],
                "email": row["email"],
                "company": row["company"],
                "website": row["website"],
                "business_model": row["business_model"],
                "turnover": row["turnover"],
                "lead_gen_methods": row["lead_gen_methods"],
                "meeting_time": row["meeting_time"],
            },
            "company_profile": {
                "industry": row["industry"],
                "location": row["location"],
                "about_us": row["about_us"],
                "services": json.loads(row["services"] or "[]"),
                "target_customers": json.loads(row["target_customers"] or "[]"),
                "social_links": json.loads(row["social_links"] or "[]"),
                "team": json.loads(row["team"] or "[]"),
                "contact_from_website": {},
                "founded": "",
                "company_size": "",
            },
            "analysis": {
                "pain_points": json.loads(row["pain_points"] or "[]"),
                "growth_opportunities": json.loads(row["growth_opps"] or "[]"),
                "competitor_context": json.loads(row["competitors"] or "[]"),
                "discovery_questions": json.loads(row["discovery_questions"] or "{}"),
                "software_opportunity": json.loads(row["software_opportunity"] or "{}"),
            },
            "meeting_prep": {
                "positioning": row["positioning"] or "",
                "meeting_strategy": row["meeting_strategy"] or "",
                "key_talking_points": json.loads(row["key_talking_points"] or "[]"),
            },
            "recommendation": json.loads(row["recommendation"] or "{}"),
            "stage": row["stage"],
            "source": row["source"],
            "embedding_text": row["embedding_text"] or "",
            "confidence": row["confidence"] or "",
            "confidence_score": row["confidence_score"] or 0,
            "outcome": row["outcome"] or "",
            "meta": {
                "lead_source": row["lead_source"] or "",
                "platform": row["platform"] or "",
                "turnover_tier": row["turnover_tier"] or "",
                "turnover_range": json.loads(row["turnover_range"] or "[]"),
                "lead_freshness": row["lead_freshness"] or "",
                "lead_age_hours": row["lead_age_hours"] or 0,
                "meeting_date": row["meeting_date"] or "",
                "meeting_status": row["meeting_status"] or "unknown",
                "is_corporate_email": bool(row["is_corporate_email"]),
                "linkedin_score": row["linkedin_score"] or 0,
                "company_linkedin": row["company_linkedin"] or "",
                "personal_linkedin": row["personal_linkedin"] or "",
            },
            "campaign_id": row["campaign_id"] or "",
            "meta_campaign": {
                "ad_id": row["meta_ad_id"] or "",
                "ad_name": row["meta_ad_name"] or "",
                "adset_id": row["meta_adset_id"] or "",
                "adset_name": row["meta_adset_name"] or "",
                "form_id": row["meta_form_id"] or "",
                "form_name": row["meta_form_name"] or "",
                "is_organic": bool(row["meta_is_organic"]),
                "created_time": row["meta_created_time"] or "",
            },
        }

    def insert_campaign(self, campaign: dict) -> str:
        now = datetime.now().isoformat()
        campaign_id = campaign.get("id", f"camp_{int(datetime.now().timestamp())}")
        with self._conn() as conn:
            conn.execute("""
                INSERT OR REPLACE INTO campaigns (id, name, platform, status, meta_campaign_id, form_ids, ad_account_id, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                campaign_id,
                campaign.get("name", ""),
                campaign.get("platform", "meta"),
                campaign.get("status", "active"),
                campaign.get("meta_campaign_id", ""),
                json.dumps(campaign.get("form_ids", [])),
                campaign.get("ad_account_id", ""),
                now,
                now,
            ))
        return campaign_id

    def get_campaign(self, campaign_id: str) -> dict:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM campaigns WHERE id = ?", (campaign_id,)).fetchone()
            return self._row_to_campaign(row) if row else {}

    def get_all_campaigns(self) -> list:
        with self._conn() as conn:
            rows = conn.execute("SELECT * FROM campaigns ORDER BY created_at DESC").fetchall()
            return [self._row_to_campaign(r) for r in rows]

    def update_campaign(self, campaign_id: str, fields: dict) -> bool:
        allowed = {"name", "platform", "status", "meta_campaign_id", "form_ids", "ad_account_id"}
        updates = {k: v for k, v in fields.items() if k in allowed}
        if not updates:
            return False
        updates["updated_at"] = datetime.now().isoformat()
        if "form_ids" in updates and isinstance(updates["form_ids"], list):
            updates["form_ids"] = json.dumps(updates["form_ids"])
        set_clause = ", ".join(f"{k} = ?" for k in updates)
        values = list(updates.values()) + [campaign_id]
        with self._conn() as conn:
            conn.execute(f"UPDATE campaigns SET {set_clause} WHERE id = ?", values)
        return True

    def delete_campaign(self, campaign_id: str) -> bool:
        with self._conn() as conn:
            conn.execute("DELETE FROM campaigns WHERE id = ?", (campaign_id,))
        return True

    def get_campaign_stats(self, campaign_id: str) -> dict:
        with self._conn() as conn:
            lead_count = conn.execute("SELECT COUNT(*) as c FROM leads WHERE campaign_id = ?", (campaign_id,)).fetchone()["c"]
            fb_count = conn.execute("SELECT COUNT(*) as c FROM leads WHERE campaign_id = ? AND platform = 'fb'", (campaign_id,)).fetchone()["c"]
            ig_count = conn.execute("SELECT COUNT(*) as c FROM leads WHERE campaign_id = ? AND platform = 'ig'", (campaign_id,)).fetchone()["c"]
            turnover_dist = conn.execute(
                "SELECT turnover_tier, COUNT(*) as c FROM leads WHERE campaign_id = ? AND turnover_tier != '' GROUP BY turnover_tier ORDER BY c DESC",
                (campaign_id,)
            ).fetchall()
            stage_dist = conn.execute(
                "SELECT stage, COUNT(*) as c FROM leads WHERE campaign_id = ? GROUP BY stage",
                (campaign_id,)
            ).fetchall()
            recent_leads = conn.execute(
                "SELECT id, name, company, phone, email, stage, created_at FROM leads WHERE campaign_id = ? ORDER BY created_at DESC LIMIT 10",
                (campaign_id,)
            ).fetchall()
            return {
                "total_leads": lead_count,
                "fb_leads": fb_count,
                "ig_leads": ig_count,
                "turnover_distribution": {row["turnover_tier"]: row["c"] for row in turnover_dist},
                "stage_distribution": {(row["stage"] or "New"): row["c"] for row in stage_dist},
                "recent_leads": [dict(row) for row in recent_leads],
            }

    def _row_to_campaign(self, row) -> dict:
        return {
            "id": row["id"],
            "name": row["name"],
            "platform": row["platform"] or "meta",
            "status": row["status"] or "active",
            "meta_campaign_id": row["meta_campaign_id"] or "",
            "form_ids": json.loads(row["form_ids"] or "[]"),
            "ad_account_id": row["ad_account_id"] or "",
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }


if __name__ == "__main__":
    db = Database()
    print(f"Database initialized at {db.db_path}")
    print(f"Current leads: {db.count()}")
