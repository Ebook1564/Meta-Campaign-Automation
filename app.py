import os
import sys
import json
import html
import secrets
import threading
from functools import wraps
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from flask import Flask, render_template, request, jsonify, send_file, session, Response, stream_with_context
from flask_cors import CORS

sys.path.insert(0, str(Path(__file__).parent / "src"))

from rag_engine import RAGEngine
from dataset_builder import DatasetBuilder
from database import Database
from ingestion import LeadIngestion
from web_search import WebSearch
from auth import AuthManager
from api_auth import APIKeyManager, meta_webhook_required
from calendar_service import CalendarService

app = Flask(__name__)
app.secret_key = secrets.token_hex(32)
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
CORS(app, supports_credentials=True)

BASE_DIR = Path(__file__).parent
DATASETS_DIR = BASE_DIR / "datasets"
FOUNDERS_DIR = BASE_DIR / "founders"
DATA_DIR = BASE_DIR / "data"
ALLOWED_DOWNLOAD_DIR = DATASETS_DIR

rag = None
db = None
ingestion = None
auth = None
api_keys = None
calendar = None

# Interaction `action` values worth surfacing in the notification bell.
# Deliberately excludes high-volume/security-audit-only actions (chat_query,
# user_login/logout, api_key_*, ollama_connected/disconnected, role_changed,
# user_created/deleted) — those stay in the full admin audit log only.
NOTIFIABLE_ACTIONS = {
    "lead_ingested": ("Lead Ingested", "success"),
    "webhook_lead": ("Lead from Webhook", "success"),
    "csv_imported": ("CSV Imported", "success"),
    "json_uploaded": ("JSON Uploaded", "success"),
    "enriched": ("Lead Enriched", "success"),
    "enrichment_triggered": ("Enrichment Started", "info"),
    "bulk_enrichment": ("Bulk Enrichment Started", "info"),
    "async_enrichment_started": ("Background Enrichment Started", "info"),
    "regen_triggered": ("AI Analysis Regeneration Started", "info"),
    "lead_stage_changed": ("Stage Changed", "info"),
    "brief_generated": ("Brief Generated", "success"),
    "brief_created": ("Brief Created", "success"),
    "brief_updated": ("Brief Updated", "info"),
    "brief_deleted": ("Brief Deleted", "error"),
    "meeting_scheduled": ("Meeting Scheduled", "success"),
    "meeting_updated": ("Meeting Updated", "info"),
    "meeting_cancelled": ("Meeting Cancelled", "error"),
    "dataset_reloaded": ("Dataset Reloaded", "info"),
    "campaign_created": ("Campaign Created", "success"),
    "campaign_updated": ("Campaign Updated", "info"),
    "campaign_deleted": ("Campaign Deleted", "error"),
}


def login_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        user_id = session.get("user_id")
        if not user_id:
            return jsonify({"error": "Authentication required"}), 401
        return f(*args, **kwargs)
    return decorated


def admin_required(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        user_id = session.get("user_id")
        if not user_id:
            return jsonify({"error": "Authentication required"}), 401
        if session.get("role") != "admin":
            return jsonify({"error": "Admin access required"}), 403
        return f(*args, **kwargs)
    return decorated


def current_user_id():
    return session.get("user_id", "")


def client_ip():
    return request.remote_addr or ""


def init_system():
    global rag, db, ingestion, auth, api_keys, calendar

    db = Database(str(DATA_DIR / "leads.db"))
    app.config["APP_DB"] = db
    from api_auth import set_app_db
    set_app_db(db)
    auth = AuthManager(db)
    api_keys = APIKeyManager(db)
    ingestion = LeadIngestion(str(DATA_DIR / "leads.db"), str(FOUNDERS_DIR))

    try:
        calendar = CalendarService()
        print("Google Calendar connected.")
    except Exception as e:
        print(f"Google Calendar not available: {e}")
        calendar = None

    jsonl_path = DATASETS_DIR / "leads_rag.jsonl"
    if jsonl_path.exists() and db.count() == 0:
        print("Migrating existing data to SQLite...")
        from scripts.migrate_to_sqlite import migrate_jsonl_to_sqlite
        migrate_jsonl_to_sqlite(str(jsonl_path), str(DATA_DIR / "leads.db"))

    web = WebSearch()
    rag = RAGEngine(str(jsonl_path), db=db, web_search=web)
    print(f"System initialized. {db.count()} leads in database.")


def static_version(filename: str) -> int:
    """mtime of a static asset, used to cache-bust <link>/<script> tags so a
    browser can never keep serving a stale terminal.css/terminal.js after a
    deploy — the URL itself changes whenever the file's content does."""
    try:
        return int((BASE_DIR / "static" / filename).stat().st_mtime)
    except OSError:
        return 0


app.jinja_env.globals["static_version"] = static_version


@app.route("/")
def index():
    return render_template("terminal.html")


@app.route("/api/auth/login", methods=["POST"])
def api_login():
    data = request.json
    pin = data.get("pin", "")
    if not pin:
        return jsonify({"error": "PIN is required"}), 400

    ip = client_ip()
    lockout = db.check_login_lockout(ip)
    if lockout["locked"]:
        return jsonify({
            "error": f"Too many failed attempts. Try again in {lockout['retry_after_seconds']}s.",
            "retry_after_seconds": lockout["retry_after_seconds"],
        }), 429

    result = auth.authenticate(pin) if auth else {"error": "Auth not initialized"}
    if "error" in result:
        db.record_login_failure(ip)
        return jsonify(result), 401

    db.record_login_success(ip)
    session["user_id"] = result["id"]
    session["user_name"] = result["name"]
    session["role"] = result["role"]
    db.log_audit("user_login", f"User {result['name']} logged in", user_id=result["id"], ip_address=ip)
    return jsonify(result)


@app.route("/api/auth/logout", methods=["POST"])
def api_logout():
    user_id = session.get("user_id", "")
    user_name = session.get("user_name", "")
    if user_id:
        db.log_audit("user_logout", f"User {user_name} logged out", user_id=user_id, ip_address=client_ip())
    session.clear()
    return jsonify({"success": True})


@app.route("/api/auth/me")
def api_auth_me():
    user_id = session.get("user_id")
    if not user_id:
        return jsonify({"authenticated": False}), 401
    user = auth.get_user(user_id) if auth else {}
    return jsonify({"authenticated": True, "user": user})


@app.route("/api/chat", methods=["POST"])
@login_required
def api_chat():
    data = request.json
    message = data.get("message", "").strip()
    view = data.get("view", "dashboard")
    model = data.get("model", "qwen2.5:7b")
    mode = data.get("mode", "internal")

    if not message:
        return jsonify({"response": "", "type": "empty"})

    if message.startswith("/"):
        return handle_command(message, model=model)

    uid = current_user_id()
    db.log_audit("chat_query", f"Query: {message[:200]}", user_id=uid, ip_address=client_ip())

    context = build_context(view)
    result = rag.generate(message, top_k=3, model=model, mode=mode, view_context=context) if rag else {"response": "RAG not initialized.", "sources": []}

    response = result["response"]

    if response.startswith("Error:"):
        return jsonify({"response": response, "type": "error"})
    sources = result.get("sources", [])

    if sources:
        internal_sources = [s for s in sources if s.get("type") == "internal"]
        web_sources = [s for s in sources if s.get("type") == "web"]
        parts = []
        if internal_sources:
            source_names = ", ".join(s["company"] for s in internal_sources[:3])
            parts.append(f"Internal: {source_names}")
        if web_sources:
            web_names = ", ".join(s["company"][:50] for s in web_sources[:3])
            parts.append(f"Web: {web_names}")
        if parts:
            response += f"\n\n_Sources: {' | '.join(parts)}_"

    return jsonify({"response": response, "type": "chat"})


@app.route("/api/chat/stream", methods=["POST"])
@login_required
def api_chat_stream():
    data = request.json
    message = data.get("message", "").strip()
    view = data.get("view", "dashboard")
    model = data.get("model", "qwen2.5:7b")
    mode = data.get("mode", "internal")

    # Slash commands aren't LLM calls (they're formatted instantly), so
    # there's nothing to stream — the client falls back to /api/chat for
    # those and for empty messages.
    if not message or message.startswith("/"):
        return jsonify({"error": "Not streamable"}), 400

    uid = current_user_id()
    db.log_audit("chat_query", f"Query: {message[:200]}", user_id=uid, ip_address=client_ip())

    context = build_context(view)

    def token_stream():
        if not rag:
            yield "RAG not initialized."
            return
        try:
            for token in rag.generate_stream(message, top_k=3, model=model, mode=mode, view_context=context):
                yield token
        except Exception as e:
            yield f"\n\nError: {e}"

    return Response(stream_with_context(token_stream()), mimetype="text/plain")


def handle_command(message, model="qwen2.5:7b"):
    parts = message.split(maxsplit=1)
    cmd = parts[0].lower()
    args = parts[1] if len(parts) > 1 else ""

    if cmd == "/help":
        return jsonify({"response": get_help_text(), "type": "help"})

    elif cmd == "/clear":
        return jsonify({"response": "__CLEAR__", "type": "clear"})

    elif cmd == "/leads":
        leads = db.get_all_leads() if db else []
        table = rag.format_lead_table(leads) if rag and leads else "No leads found."
        return jsonify({"response": table, "type": "table"})

    elif cmd == "/lead":
        if not args:
            return jsonify({"response": "Usage: /lead <name or company>", "type": "error"})
        leads = db.search_leads(args) if db else []
        if leads:
            detail = rag.format_lead_detail(leads[0]) if rag else ""
            return jsonify({"response": detail, "type": "detail"})
        return jsonify({"response": f"No lead found matching '{args}'", "type": "error"})

    elif cmd == "/industry":
        if not args:
            return jsonify({"response": "Usage: /industry <type> (e.g., interior_design, travel)", "type": "error"})
        leads = [l for l in (db.get_all_leads() if db else []) if args.lower() in l.get("company_profile", {}).get("industry", "").lower()]
        if leads:
            table = rag.format_lead_table(leads) if rag else ""
            return jsonify({"response": table, "type": "table"})
        return jsonify({"response": f"No leads found in industry '{args}'", "type": "error"})

    elif cmd == "/stats":
        stats = db.get_stats() if db else {"total": 0, "industries": {}, "turnovers": {}, "stages": {}, "confidences": {}}
        lines = []
        lines.append(f"  Total Leads:     {stats['total']}")
        lines.append("")
        lines.append("  Industries:")
        for ind, count in stats.get("industries", {}).items():
            lines.append(f"    {ind or 'Unknown':<25} {count}")
        lines.append("")
        lines.append("  Pipeline:")
        for stage, count in stats.get("stages", {}).items():
            lines.append(f"    {stage:<25} {count}")
        lines.append("")
        lines.append("  Confidence:")
        for conf, count in stats.get("confidences", {}).items():
            lines.append(f"    {conf:<25} {count}")
        return jsonify({"response": "\n".join(lines), "type": "stats"})

    elif cmd == "/search":
        if not args:
            return jsonify({"response": "Usage: /search <query> (natural language)", "type": "error"})
        result = rag.generate(args, top_k=3, model=model) if rag else {"response": "RAG not initialized", "sources": []}
        response = result["response"]
        sources = result.get("sources", [])
        if sources:
            response += "\n\n  Sources: " + ", ".join(s["company"] for s in sources)
        return jsonify({"response": response, "type": "search"})

    elif cmd == "/brief":
        if not args:
            return jsonify({"response": "Usage: /brief <company name>", "type": "error"})
        leads = db.search_leads(args) if db else []
        if not leads:
            return jsonify({"response": f"No lead found matching '{args}'", "type": "error"})
        lead = leads[0]
        query = f"Generate a meeting brief for {lead['lead']['company']} in the {lead['company_profile']['industry']} industry"
        result = rag.generate(query, top_k=3, model=model) if rag else {"response": "RAG not initialized", "sources": []}
        return jsonify({"response": result["response"], "type": "brief"})

    elif cmd == "/compare":
        if not args:
            return jsonify({"response": "Usage: /compare <company1> vs <company2>", "type": "error"})
        names = [n.strip() for n in args.split("vs")]
        if len(names) < 2:
            names = [n.strip() for n in args.split(",")]
        if len(names) < 2:
            return jsonify({"response": "Usage: /compare CompanyA vs CompanyB", "type": "error"})
        leads1 = db.search_leads(names[0]) if db else []
        leads2 = db.search_leads(names[1]) if db else []
        if not leads1 or not leads2:
            missing = names[0] if not leads1 else names[1]
            return jsonify({"response": f"Lead not found: {missing}", "type": "error"})
        l1, l2 = leads1[0], leads2[0]
        lines = []
        lines.append(f"{'Field':<20} {'Company A':<35} {'Company B':<35}")
        lines.append("-" * 90)
        fields = [
            ("Name", lambda l: l["lead"]["name"]),
            ("Company", lambda l: l["lead"]["company"]),
            ("Industry", lambda l: l["company_profile"]["industry"]),
            ("Turnover", lambda l: l["lead"]["turnover"]),
            ("Model", lambda l: l["lead"]["business_model"]),
            ("Confidence", lambda l: l.get("recommendation", {}).get("confidence", "")),
            ("Stage", lambda l: l.get("stage", "")),
        ]
        for field_name, getter in fields:
            v1 = str(getter(l1))[:33]
            v2 = str(getter(l2))[:33]
            lines.append(f"{field_name:<20} {v1:<35} {v2:<35}")
        return jsonify({"response": "\n".join(lines), "type": "compare"})

    elif cmd == "/ingest":
        if not args:
            return jsonify({"response": "Usage: /ingest <json_string>", "type": "error"})
        try:
            lead_data = json.loads(args)
            result = ingestion.ingest(lead_data, source="chat_command")
            rag.reload()
            return jsonify({"response": json.dumps(result, indent=2), "type": "ingest"})
        except json.JSONDecodeError as e:
            return jsonify({"response": f"Invalid JSON: {e}", "type": "error"})

    elif cmd == "/import-csv":
        json_path = BASE_DIR / "output.json"
        if not json_path.exists():
            return jsonify({"response": "output.json not found. Run csv_to_json.py first.", "type": "error"})
        try:
            sys.path.insert(0, str(BASE_DIR / "scripts"))
            from csv_import import import_csv_leads
            result = import_csv_leads(str(json_path), str(DATA_DIR / "leads.db"))
            if rag:
                rag.reload()
            uid = current_user_id()
            db.log_audit("csv_imported", f"CSV imported: {result['added']} added, {result['duplicate']} duplicates", user_id=uid, ip_address=client_ip())
            lines = [
                f"  Success:   {result['success']}",
                f"  Duplicate: {result['duplicate']}",
                f"  Error:     {result['error']}",
                f"  Skipped:   {result['skipped']}",
                f"  Added:     {result['added']}",
                f"  New Total: {result['new_total']}",
            ]
            return jsonify({"response": "\n".join(lines), "type": "import"})
        except Exception as e:
            return jsonify({"response": f"Import failed: {str(e)}", "type": "error"})

    elif cmd == "/stage":
        if not args:
            return jsonify({"response": "Usage: /stage <lead_name> <New|Contacted|Meeting Scheduled|Closed>", "type": "error"})
        parts = args.split(maxsplit=1)
        if len(parts) < 2:
            return jsonify({"response": "Usage: /stage <lead_name> <stage>", "type": "error"})
        lead_name, stage = parts
        leads = db.search_leads(lead_name) if db else []
        if not leads:
            return jsonify({"response": f"No lead found matching '{lead_name}'", "type": "error"})
        success = db.update_stage(leads[0]["id"], stage)
        if success:
            return jsonify({"response": f"Stage updated to '{stage}' for {leads[0]['lead']['company']}", "type": "info"})
        return jsonify({"response": f"Invalid stage. Use: New, Contacted, Meeting Scheduled, Closed", "type": "error"})

    elif cmd == "/reload":
        if rag:
            rag.reload()
            return jsonify({"response": f"Reloaded. {db.count() if db else 0} leads loaded.", "type": "info"})
        return jsonify({"response": "RAG engine not initialized.", "type": "error"})

    elif cmd == "/export":
        csv_path = DATASETS_DIR / "leads_crm.csv"
        if csv_path.exists():
            return jsonify({"response": f"__DOWNLOAD__{csv_path}", "type": "download"})
        return jsonify({"response": "CSV not found. Run /reload to rebuild.", "type": "error"})

    elif cmd == "/history":
        return jsonify({"response": "__HISTORY__", "type": "history"})

    else:
        return jsonify({"response": f"Unknown command: {cmd}. Type /help for available commands.", "type": "error"})


@app.route("/api/stats")
@login_required
def api_stats():
    stats = db.get_stats() if db else {"total": 0, "industries": {}, "turnovers": {}, "stages": {}, "confidences": {}}
    return jsonify(stats)


@app.route("/api/leads")
@login_required
def api_leads():
    leads = db.get_all_leads() if db else []
    return jsonify({"leads": leads, "total": len(leads)})


@app.route("/api/leads/<lead_id>")
@login_required
def api_lead_detail(lead_id):
    lead = db.get_lead(lead_id) if db else {}
    if not lead:
        return jsonify({"error": "Lead not found"}), 404
    return jsonify(lead)


@app.route("/api/leads/<lead_id>/stage", methods=["PUT"])
@login_required
def api_update_stage(lead_id):
    data = request.json
    stage = data.get("stage", "")
    if not stage:
        return jsonify({"error": "Stage is required"}), 400

    success = db.update_stage(lead_id, stage) if db else False
    if success:
        uid = current_user_id()
        db.log_audit("lead_stage_changed", f"Lead {lead_id} stage changed to {stage}", user_id=uid, ip_address=client_ip())
        return jsonify({"success": True, "stage": stage})
    return jsonify({"error": "Invalid stage or lead not found"}), 400


@app.route("/api/leads/<lead_id>/outcome", methods=["PUT"])
@login_required
def api_set_lead_outcome(lead_id):
    data = request.json or {}
    outcome = data.get("outcome", "")
    if outcome not in ("", "won", "lost", "no_show"):
        return jsonify({"error": "Outcome must be one of: won, lost, no_show, or empty to clear"}), 400

    lead = db.get_lead(lead_id) if db else {}
    if not lead:
        return jsonify({"error": "Lead not found"}), 404

    db.update_lead(lead_id, {"outcome": outcome})

    from dataset_builder import DatasetBuilder
    builder = DatasetBuilder(str(FOUNDERS_DIR), str(DATASETS_DIR), ollama_url=None)
    recommendation = builder.recompute_recommendation(lead, outcome)
    db.update_lead(lead_id, {
        "recommendation": recommendation,
        "confidence": recommendation["confidence"],
        "confidence_score": recommendation["confidence_score"],
    })

    uid = current_user_id()
    db.log_audit(
        "lead_outcome_set",
        f"Outcome set to '{outcome or 'cleared'}' for lead {lead_id}; recommendation recomputed "
        f"({recommendation['confidence']}, {recommendation['confidence_score']} pts)",
        user_id=uid, ip_address=client_ip(), lead_id=lead_id,
    )
    return jsonify({"success": True, "outcome": outcome, "recommendation": recommendation})


@app.route("/api/leads/<lead_id>", methods=["PUT"])
@login_required
def api_update_lead(lead_id):
    data = request.json
    if not data:
        return jsonify({"error": "No data provided"}), 400
    success = db.update_lead(lead_id, data) if db else False
    if success:
        uid = current_user_id()
        db.log_audit("lead_updated", f"Lead {lead_id} updated", user_id=uid, ip_address=client_ip())
        return jsonify({"success": True})
    return jsonify({"error": "Invalid fields or lead not found"}), 400


def _enrich_lead_updates(lead: dict, max_pages: int = 15) -> dict:
    """Scrape a lead's website and build the field updates for db.update_lead().
    Shared by the single, bulk, and background enrichment routes so the
    scrape/recommend logic lives in exactly one place."""
    website_url = lead.get("lead", {}).get("website", "").strip()
    if not website_url:
        raise ValueError("No website to scrape")
    if not website_url.startswith(("http://", "https://")):
        website_url = "https://" + website_url

    from website_scraper import WebsiteScraper
    scraper = WebsiteScraper()
    website_data = scraper.crawl_site(website_url, max_pages=max_pages)

    from dataset_builder import DatasetBuilder
    builder = DatasetBuilder(str(FOUNDERS_DIR), str(DATASETS_DIR))

    industry = website_data.get("industry", "")
    location = website_data.get("location", "")
    about_us = website_data.get("about_us", "")
    turnover = lead.get("lead", {}).get("turnover", "")
    business_model = lead.get("lead", {}).get("business_model", "")
    company = lead.get("lead", {}).get("company", "")

    recommendation = builder._recommend_verticals(
        {"turnover": turnover, "business_model": business_model, "company_name": company},
        {"industry": industry, "location": location}
    )

    return {
        "industry": industry,
        "location": location,
        "about_us": about_us,
        "services": website_data.get("services", []),
        "target_customers": website_data.get("target_customers", []),
        "social_links": website_data.get("social_links", []),
        "team": website_data.get("team", []),
        "pain_points": builder._get_industry_pain_points(industry),
        "growth_opps": builder._get_industry_growth_opps(industry),
        "competitors": builder._get_industry_competitors(industry),
        "discovery_questions": builder._get_industry_questions(industry),
        "software_opportunity": builder._get_software_opportunity(industry, turnover),
        "recommendation": recommendation,
        "positioning": builder._get_positioning(industry, company),
        "meeting_strategy": builder._get_meeting_strategy(industry, company),
        "key_talking_points": builder._get_talking_points(industry),
        "confidence": recommendation.get("confidence", ""),
        "confidence_score": recommendation.get("confidence_score", 0),
        "embedding_text": f"{company} {industry} {business_model} {turnover} {about_us}".strip(),
        "_website_url": website_url,
    }


@app.route("/api/enrich/<lead_id>", methods=["POST"])
@login_required
def api_enrich_lead(lead_id):
    lead = db.get_lead(lead_id) if db else {}
    if not lead:
        return jsonify({"error": "Lead not found"}), 404

    try:
        updates = _enrich_lead_updates(lead, max_pages=15)
    except ValueError as e:
        return jsonify({"error": str(e)}), 400
    except Exception as e:
        return jsonify({"error": f"Enrichment failed: {str(e)}"}), 500

    website_url = updates.pop("_website_url")
    db.update_lead(lead_id, updates)
    db.log_interaction(lead_id, "enriched", f"Website scraped: {website_url}")

    uid = current_user_id()
    db.log_audit("enrichment_triggered", f"Enrichment triggered for lead {lead_id}", user_id=uid, ip_address=client_ip())

    return jsonify({
        "success": True,
        "industry": updates["industry"],
        "confidence": updates["confidence"],
        "confidence_score": updates["confidence_score"],
    })


def _enrich_leads_parallel(leads: list, max_pages: int, max_workers: int = 4, on_progress=None) -> dict:
    """Enrich multiple leads concurrently (each lead's own page crawl is
    also concurrent, see WebsiteScraper.crawl_site)."""
    results = {"success": 0, "error": 0, "errors": []}

    def _run(lead):
        try:
            updates = _enrich_lead_updates(lead, max_pages=max_pages)
            updates.pop("_website_url", None)
            db.update_lead(lead["id"], updates)
            return True, None
        except Exception as e:
            company = lead.get("lead", {}).get("company", lead.get("id", ""))
            return False, f"{company}: {str(e)}"

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        for ok, err in executor.map(_run, leads):
            if ok:
                results["success"] += 1
            else:
                results["error"] += 1
                results["errors"].append(err)
            if on_progress:
                on_progress(ok, err)

    return results


@app.route("/api/enrich-bulk", methods=["POST"])
@login_required
def api_enrich_bulk():
    uid = current_user_id()
    db.log_audit("bulk_enrichment", f"Bulk enrichment triggered", user_id=uid, ip_address=client_ip())
    leads = db.get_leads_for_enrichment(limit=10) if db else []
    if not leads:
        return jsonify({"message": "No leads need enrichment", "processed": 0})

    results = _enrich_leads_parallel(leads, max_pages=10)
    return jsonify(results)


enrichment_status = {"running": False, "processed": 0, "total": 0, "errors": []}


def _background_enrich():
    global enrichment_status
    enrichment_status = {"running": True, "processed": 0, "total": 0, "errors": []}

    def _progress(ok, err):
        if ok:
            enrichment_status["processed"] += 1
        else:
            enrichment_status["errors"].append(err)

    try:
        leads = db.get_leads_for_enrichment(limit=50) if db else []
        enrichment_status["total"] = len(leads)
        _enrich_leads_parallel(leads, max_pages=10, on_progress=_progress)
    finally:
        enrichment_status["running"] = False


@app.route("/api/enrich-async", methods=["POST"])
@login_required
def api_enrich_async():
    if enrichment_status["running"]:
        return jsonify({"error": "Enrichment already in progress", "status": enrichment_status}), 409
    uid = current_user_id()
    db.log_audit("async_enrichment_started", f"Async enrichment started", user_id=uid, ip_address=client_ip())
    thread = threading.Thread(target=_background_enrich, daemon=True)
    thread.start()
    return jsonify({"message": "Enrichment started", "status": enrichment_status})


@app.route("/api/enrich-status")
@login_required
def api_enrich_status():
    return jsonify(enrichment_status)


regen_status = {"running": False, "processed": 0, "total": 0, "errors": []}


def _background_regen():
    global regen_status
    regen_status = {"running": True, "processed": 0, "total": 0, "errors": []}
    try:
        from dataset_builder import DatasetBuilder
        from ollama_client import OllamaClient
        ollama = OllamaClient()
        if not ollama.is_connected():
            regen_status["errors"].append("Ollama not connected")
            return
        builder = DatasetBuilder(ollama_url="http://localhost:11434")
        leads = db.get_all_leads() if db else []
        regen_status["total"] = len(leads)
        for lead in leads:
            try:
                lid = lead["id"]
                company = lead["lead"]["company"]
                industry = lead["company_profile"]["industry"]
                about = lead["company_profile"]["about_us"]
                services = lead["company_profile"]["services"]
                turnover = lead["lead"]["turnover"]
                business_model = lead["lead"]["business_model"]
                location = lead["company_profile"]["location"]
                name = lead["lead"]["name"]

                context_parts = [
                    f"Company: {company}",
                    f"Contact: {name}",
                    f"Industry: {industry}",
                    f"Location: {location}",
                    f"Turnover: {turnover}",
                    f"Business Model: {business_model}",
                ]
                if about:
                    context_parts.append(f"About: {about[:500]}")
                if services:
                    context_parts.append(f"Services: {', '.join(services[:8])}")

                context = "\n".join(context_parts)

                pain_points = builder._llm_generate_pain_points(context)
                growth_opps = builder._llm_generate_growth_opps(context)
                competitors = builder._llm_generate_competitors(context)
                positioning = builder._llm_generate_positioning(context)
                meeting_strategy = builder._llm_generate_meeting_strategy(context)
                key_talking_points = builder._llm_generate_talking_points(context)
                discovery_questions = builder._llm_generate_discovery_questions(context)
                software_opp = builder._llm_generate_software_opp(context)

                ai_analysis = {
                    "pain_points": pain_points,
                    "growth_opportunities": growth_opps,
                    "competitor_context": competitors,
                    "positioning": positioning,
                    "meeting_strategy": meeting_strategy,
                    "key_talking_points": key_talking_points,
                    "discovery_questions": discovery_questions,
                    "software_opportunity": software_opp,
                }

                db.update_ai_analysis(lid, ai_analysis)
                db.update_lead(lid, {
                    "pain_points": pain_points,
                    "growth_opps": growth_opps,
                    "competitors": competitors,
                    "positioning": positioning,
                    "meeting_strategy": meeting_strategy,
                    "key_talking_points": key_talking_points,
                    "discovery_questions": discovery_questions,
                    "software_opportunity": software_opp,
                })

                regen_status["processed"] += 1
            except Exception as e:
                regen_status["errors"].append(f"{lead['lead'].get('company', '')}: {str(e)}")
    finally:
        regen_status["running"] = False


@app.route("/api/regen-async", methods=["POST"])
@login_required
def api_regen_async():
    if regen_status["running"]:
        return jsonify({"error": "Regeneration already in progress", "status": regen_status}), 409
    uid = current_user_id()
    db.log_audit("regen_triggered", f"AI analysis regeneration triggered", user_id=uid, ip_address=client_ip())
    thread = threading.Thread(target=_background_regen, daemon=True)
    thread.start()
    return jsonify({"message": "Analysis regeneration started", "status": regen_status})


@app.route("/api/regen-status")
@login_required
def api_regen_status():
    return jsonify(regen_status)


def _parse_brief_sections(brief_text: str) -> dict:
    """Parse LLM-generated brief text into structured sections matching frontend expectations."""
    sections = {}

    section_patterns = [
        (["executive summary", "executive brief"], "executive_brief"),
        (["founder profile", "founder"], "founder_profile"),
        (["company overview", "company background", "about the company"], "company_background"),
        (["what they offer", "services offered", "services"], "what_they_offer"),
        (["target customers", "target audience", "customers"], "target_customers"),
        (["business model", "revenue model"], "business_model"),
        (["pain points", "challenges", "problems"], "pain_points"),
        (["growth opportunities", "growth", "opportunities"], "growth_opportunities"),
        (["competitor", "competition", "competitive"], "competitor_context"),
        (["recommended approach", "approach", "strategy"], "positioning"),
        (["key discussion points", "discussion points", "talking points"], "overall_assessment"),
        (["discovery questions", "questions to ask"], "discovery_questions"),
        (["software opportunity", "software"], "software_opportunity"),
        (["pricing", "pricing estimate", "cost"], "meeting_strategy"),
        (["next steps", "action items"], "next_steps"),
    ]

    current_section = None
    current_text = []

    def flush():
        nonlocal current_section, current_text
        if current_section and current_text:
            text = "\n".join(current_text).strip()
            if text:
                sections[current_section] = {"text": text, "items": _extract_list_items(text)}
        current_text = []

    for line in brief_text.split("\n"):
        stripped = line.strip()
        if not stripped:
            continue

        lower = stripped.lower().replace("**", "").replace("##", "").replace("###", "").strip()
        matched = False
        for patterns, key in section_patterns:
            if key in sections:
                continue
            for pattern in patterns:
                if lower.startswith(pattern) or lower.startswith(f"{pattern}:"):
                    flush()
                    current_section = key
                    matched = True
                    break
            if matched:
                break

        if not matched:
            current_text.append(stripped)

    flush()

    if not sections.get("executive_brief") and brief_text:
        sections["executive_brief"] = {"text": brief_text[:800], "items": []}

    return {"sections": sections}


def _extract_list_items(text: str) -> list:
    """Extract bullet/numbered list items from text."""
    items = []
    for line in text.split("\n"):
        stripped = line.strip()
        if stripped.startswith(("- ", "* ", "• ")):
            item = stripped[2:].strip()
            if item:
                items.append({"title": item, "description": ""})
        elif len(stripped) > 2 and stripped[0].isdigit() and stripped[1] in ".)":
            item = stripped.split(".", 1)[-1].strip() if "." in stripped else stripped.split(")", 1)[-1].strip()
            if item:
                items.append({"title": item, "description": ""})
    return items


@app.route("/api/brief/<lead_id>", methods=["POST"])
@login_required
def api_generate_brief(lead_id):
    lead = db.get_lead(lead_id) if db else {}
    if not lead:
        return jsonify({"error": "Lead not found"}), 404

    l = lead.get("lead", {})
    cp = lead.get("company_profile", {})
    an = lead.get("analysis", {})
    mp = lead.get("meeting_prep", {})
    rec = lead.get("recommendation", {})

    context_parts = [
        f"Company: {l.get('company', 'Unknown')}",
        f"Contact: {l.get('name', 'Unknown')}",
        f"Industry: {cp.get('industry', 'Unknown')}",
        f"Turnover: {l.get('turnover', 'Unknown')}",
        f"Business Model: {l.get('business_model', 'Unknown')}",
        f"Location: {cp.get('location', 'Unknown')}",
        f"About: {cp.get('about_us', 'Not available')[:500]}",
        f"Services: {', '.join(cp.get('services', [])[:5])}",
        f"Pain Points: {', '.join([p.get('title', '') for p in an.get('pain_points', [])[:3]])}",
        f"Growth Opps: {', '.join([o.get('title', '') for o in an.get('growth_opportunities', [])[:3]])}",
        f"Competitors: {', '.join(an.get('competitor_context', [])[:3])}",
        f"Recommended Vertical: {rec.get('primary_vertical', 'Unknown')}",
        f"Confidence: {rec.get('confidence', 'Unknown')} ({rec.get('confidence_score', 0)} pts)",
        f"Positioning: {mp.get('positioning', 'Not available')}",
        f"Meeting Strategy: {mp.get('meeting_strategy', 'Not available')}",
    ]
    context = "\n".join(context_parts)

    query = f"""Generate a detailed meeting brief for this lead:

{context}

Provide a comprehensive pre-meeting brief with:
1. Executive Summary
2. Company Overview
3. Recommended Approach
4. Key Discussion Points
5. Discovery Questions (8 questions)
6. Pricing Estimate
7. Next Steps"""

    try:
        result = rag.generate(query, top_k=3, model="lead-terminal-brief") if rag else {"response": "RAG not initialized"}
        brief_text = result.get("response", "Failed to generate brief")

        if brief_text.startswith("Error:"):
            return jsonify({"error": brief_text}), 503

        brief_body = _parse_brief_sections(brief_text)

        brief_id = db.insert_brief(lead_id, brief_body) if db else ""

        db.log_interaction(lead_id, "brief_generated", f"Meeting brief generated for {l.get('company', '')}")
        uid = current_user_id()
        db.log_audit("brief_generated", f"Brief generated for lead {lead_id} ({l.get('company', '')})", user_id=uid, ip_address=client_ip())

        return jsonify({
            "success": True,
            "brief_id": brief_id,
            "brief": brief_text,
            "brief_body": brief_body,
            "company": l.get("company", ""),
        })

    except Exception as e:
        return jsonify({"error": f"Brief generation failed: {str(e)}"}), 500


@app.route("/api/briefs", methods=["GET"])
@login_required
def api_list_briefs():
    query = request.args.get("q", "").strip()
    if query:
        briefs = db.search_briefs(query) if db else []
    else:
        briefs = db.get_all_briefs() if db else []
    return jsonify({"briefs": briefs, "total": len(briefs)})


@app.route("/api/briefs/<brief_id>", methods=["GET"])
@login_required
def api_get_brief(brief_id):
    brief = db.get_brief(brief_id) if db else {}
    if not brief:
        return jsonify({"error": "Brief not found"}), 404
    return jsonify(brief)


@app.route("/api/briefs", methods=["POST"])
@login_required
def api_create_brief():
    data = request.json
    if not data:
        return jsonify({"error": "No data provided"}), 400

    lead_id = data.get("lead_id", "")
    brief_body = data.get("brief_body", {})
    brief_date = data.get("brief_date", "")

    if not lead_id:
        return jsonify({"error": "lead_id is required"}), 400

    brief_id = db.insert_brief(lead_id, brief_body, brief_date) if db else ""
    if not brief_id:
        return jsonify({"error": "Failed to create brief. Lead not found."}), 400

    uid = current_user_id()
    db.log_audit("brief_created", f"Brief {brief_id} created for lead {lead_id}", user_id=uid, ip_address=client_ip())

    return jsonify({"success": True, "brief_id": brief_id})


@app.route("/api/briefs/<brief_id>", methods=["PUT"])
@login_required
def api_update_brief(brief_id):
    data = request.json
    if not data:
        return jsonify({"error": "No data provided"}), 400

    success = db.update_brief(brief_id, data) if db else False
    if not success:
        return jsonify({"error": "Failed to update brief"}), 400

    uid = current_user_id()
    db.log_audit("brief_updated", f"Brief {brief_id} updated", user_id=uid, ip_address=client_ip())

    return jsonify({"success": True})


@app.route("/api/briefs/<brief_id>", methods=["DELETE"])
@login_required
def api_delete_brief(brief_id):
    success = db.delete_brief(brief_id) if db else False
    if not success:
        return jsonify({"error": "Brief not found"}), 404
    uid = current_user_id()
    db.log_audit("brief_deleted", f"Brief {brief_id} deleted", user_id=uid, ip_address=client_ip())
    return jsonify({"success": True})


@app.route("/api/briefs/search", methods=["GET"])
@login_required
def api_search_briefs():
    query = request.args.get("q", "").strip()
    if not query:
        return jsonify({"error": "Query parameter 'q' is required"}), 400
    briefs = db.search_briefs(query) if db else []
    return jsonify({"briefs": briefs, "total": len(briefs)})


# Mirrors the section order/labels in renderBriefDetail() (static/terminal.js)
# so an exported brief matches what's shown in the app.
BRIEF_SECTION_ORDER = [
    ("executive_brief", "Executive Brief"),
    ("founder_profile", "Founder Profile"),
    ("company_background", "Company Background"),
    ("what_they_offer", "What They Offer"),
    ("target_customers", "Target Customers"),
    ("business_model", "Business Model"),
    ("pain_points", "Pain Points"),
    ("growth_opportunities", "Growth Opportunities"),
    ("competitor_context", "Competitor Context"),
    ("discovery_questions", "Discovery Questions"),
    ("software_opportunity", "Software Opportunity"),
    ("positioning", "How to Position"),
    ("overall_assessment", "Overall Assessment"),
    ("meeting_strategy", "Meeting Strategy"),
    ("next_steps", "Next Steps"),
]


def _render_brief_html(brief: dict) -> str:
    """Render a meeting brief as a standalone, print-ready HTML page — no PDF
    library dependency: it's email-ready as-is, and becomes a PDF via the
    browser's native Print > Save as PDF."""
    sections = (brief.get("brief_body") or {}).get("sections", {})

    parts = []
    for key, title in BRIEF_SECTION_ORDER:
        section = sections.get(key)
        if not section:
            continue
        parts.append(f'<div class="section"><h2>{html.escape(title)}</h2>')

        text = section.get("text", "")
        if text:
            parts.append(f'<div class="text">{html.escape(text).replace(chr(10), "<br>")}</div>')

        items = section.get("items")
        if items:
            parts.append('<ul class="items">')
            for item in items:
                if isinstance(item, str):
                    parts.append(f"<li>{html.escape(item)}</li>")
                elif isinstance(item, dict) and item.get("title"):
                    desc = f' — {html.escape(str(item["description"]))}' if item.get("description") else ""
                    parts.append(f'<li><strong>{html.escape(str(item["title"]))}</strong>{desc}</li>')
            parts.append("</ul>")

        for cat, questions in (section.get("categories") or {}).items():
            parts.append(f"<h3>{html.escape(cat)}</h3><ul class=\"items\">")
            for q in (questions or []):
                parts.append(f"<li>{html.escape(str(q))}</li>")
            parts.append("</ul>")

        if section.get("total_estimate"):
            parts.append(f'<p class="estimate"><strong>Total Estimate:</strong> {html.escape(str(section["total_estimate"]))}</p>')

        if section.get("talking_points"):
            parts.append('<ul class="items">')
            for tp in section["talking_points"]:
                parts.append(f"<li>{html.escape(str(tp))}</li>")
            parts.append("</ul>")

        if section.get("key_insight"):
            parts.append(f'<p class="insight"><strong>Key Insight:</strong> {html.escape(str(section["key_insight"]))}</p>')

        parts.append("</div>")

    post_meeting = brief.get("post_meeting") or {}
    post_meeting_html = ""
    if post_meeting.get("notes"):
        notes = html.escape(str(post_meeting["notes"])).replace(chr(10), "<br>")
        post_meeting_html = f'<div class="section"><h2>Post-Meeting Notes</h2><div class="text">{notes}</div></div>'

    title = html.escape(brief.get("brief_title", "Meeting Brief"))
    founder = html.escape(brief.get("founder_name", ""))
    company = html.escape(brief.get("company_name", ""))
    date = html.escape(brief.get("brief_date", ""))
    meta_bits = [b for b in (company, founder, date) if b]

    return f"""<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<title>{title}</title>
<style>
    body {{ font-family: -apple-system, "Segoe UI", Arial, sans-serif; max-width: 800px; margin: 40px auto; padding: 0 20px; color: #1a1a1a; line-height: 1.6; }}
    h1 {{ font-size: 22px; margin-bottom: 4px; }}
    .meta {{ color: #666; font-size: 13px; margin-bottom: 24px; }}
    .section {{ margin-bottom: 24px; page-break-inside: avoid; }}
    .section h2 {{ font-size: 15px; text-transform: uppercase; letter-spacing: 0.03em; border-bottom: 1px solid #ddd; padding-bottom: 6px; color: #333; }}
    .section h3 {{ font-size: 13px; margin: 12px 0 4px; color: #444; }}
    .text {{ font-size: 14px; }}
    ul.items {{ margin: 6px 0; padding-left: 20px; }}
    ul.items li {{ margin-bottom: 4px; font-size: 14px; }}
    .estimate, .insight {{ background: #f7f7f7; padding: 8px 12px; border-radius: 4px; font-size: 13px; }}
    @media print {{ body {{ margin: 0; }} }}
</style>
</head>
<body>
    <h1>{title}</h1>
    <div class="meta">{" · ".join(meta_bits)}</div>
    {"".join(parts)}
    {post_meeting_html}
</body>
</html>"""


@app.route("/api/briefs/<brief_id>/export", methods=["GET"])
@login_required
def api_export_brief(brief_id):
    brief = db.get_brief(brief_id) if db else {}
    if not brief:
        return jsonify({"error": "Brief not found"}), 404
    html_doc = _render_brief_html(brief)
    uid = current_user_id()
    db.log_audit("brief_exported", f"Brief {brief_id} exported", user_id=uid, ip_address=client_ip())
    return Response(html_doc, mimetype="text/html")


@app.route("/api/ingest", methods=["POST"])
@login_required
def api_ingest():
    data = request.json
    if not data:
        return jsonify({"error": "No data provided"}), 400

    if "leads" in data and isinstance(data["leads"], list):
        result = ingestion.ingest_bulk(data["leads"], source="api_webhook") if ingestion else {"error": "Ingestion not initialized"}
    else:
        result = ingestion.ingest(data, source="api_webhook") if ingestion else {"error": "Ingestion not initialized"}

    if result.get("status") == "success" and rag:
        rag.reload()

    uid = current_user_id()
    db.log_audit("lead_ingested", f"Lead ingested via API", user_id=uid, ip_address=client_ip())

    return jsonify(result)


@app.route("/api/upload-json", methods=["POST"])
@login_required
def api_upload_json():
    if "file" not in request.files:
        return jsonify({"error": "No file provided"}), 400

    file = request.files["file"]
    if not file.filename.endswith(".json"):
        return jsonify({"error": "File must be .json"}), 400

    try:
        content = file.read().decode("utf-8")
        data = json.loads(content)

        if isinstance(data, list):
            result = ingestion.ingest_bulk(data, source="json_upload") if ingestion else {"error": "Ingestion not initialized"}
        else:
            result = ingestion.ingest(data, source="json_upload") if ingestion else {"error": "Ingestion not initialized"}

        if result.get("status") == "success" and rag:
            rag.reload()

        uid = current_user_id()
        db.log_audit("json_uploaded", f"JSON file uploaded: {file.filename}", user_id=uid, ip_address=client_ip())

        return jsonify(result)
    except json.JSONDecodeError as e:
        return jsonify({"error": f"Invalid JSON: {e}"}), 400
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/api/import-csv", methods=["POST"])
@login_required
def api_import_csv():
    campaign_id = request.form.get("campaign_id", "")

    if "file" in request.files:
        file = request.files["file"]
        if not file.filename.endswith(".csv"):
            return jsonify({"error": "File must be a .csv"}), 400
        import tempfile
        tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".csv", mode="wb")
        tmp.write(file.read())
        tmp.close()
        csv_path = tmp.name
    else:
        csv_path = str(BASE_DIR / "output.json")
        import os
        if not os.path.exists(csv_path):
            return jsonify({"error": "No file uploaded and output.json not found."}), 400

    try:
        sys.path.insert(0, str(BASE_DIR / "scripts"))
        from csv_import import import_csv_leads
        result = import_csv_leads(csv_path, str(DATA_DIR / "leads.db"), campaign_id)
        if rag:
            rag.reload()
        uid = current_user_id()
        db.log_audit("csv_imported", f"CSV imported: {result.get('added', 0)} added, {result.get('duplicate', 0)} duplicates", user_id=uid, ip_address=client_ip())
        return jsonify(result)
    except Exception as e:
        return jsonify({"error": f"Import failed: {str(e)}"}), 500


@app.route("/api/reload-dataset", methods=["POST"])
@login_required
def api_reload_dataset():
    if rag:
        rag.reload()
        uid = current_user_id()
        db.log_audit("dataset_reloaded", "Dataset reloaded", user_id=uid, ip_address=client_ip())
        return jsonify({"success": True, "leads": db.count() if db else 0})
    return jsonify({"error": "RAG not initialized"}), 500


@app.route("/api/notifications", methods=["GET"])
@login_required
def api_notifications():
    limit = request.args.get("limit", 30, type=int)
    result = db.get_notifications(list(NOTIFIABLE_ACTIONS.keys()), limit=limit) if db else {"notifications": [], "unread_count": 0}

    items = []
    for row in result["notifications"]:
        action = row.get("action", "")
        title, ntype = NOTIFIABLE_ACTIONS.get(action, (action.replace("_", " ").title(), "info"))
        items.append({
            "id": row["id"],
            "title": title,
            "message": row.get("details", "") or "",
            "type": ntype,
            "lead_id": row.get("lead_id", "") or "",
            "created_at": row["created_at"],
            "is_read": bool(row.get("is_read", 0)),
        })

    return jsonify({"notifications": items, "unread_count": result["unread_count"]})


@app.route("/api/notifications/read", methods=["POST"])
@login_required
def api_notifications_read():
    data = request.json or {}
    ids = data.get("ids")
    if ids:
        db.mark_notifications_read(ids=ids) if db else None
    else:
        db.mark_notifications_read(actions=list(NOTIFIABLE_ACTIONS.keys())) if db else None
    return jsonify({"success": True})


@app.route("/api/meetings/schedule", methods=["POST"])
@login_required
def api_schedule_meeting():
    data = request.json
    lead_id = data.get("lead_id", "")
    scheduled_at = data.get("scheduled_at", "")
    duration_minutes = data.get("duration_minutes", 30)
    attendees = data.get("attendees", [])
    summary = data.get("summary", "")

    if not lead_id or not scheduled_at:
        return jsonify({"error": "lead_id and scheduled_at are required"}), 400

    lead = db.get_lead(lead_id) if db else {}
    if not lead:
        return jsonify({"error": "Lead not found"}), 404

    existing_meetings = db.get_meetings_for_lead(lead_id) if db else []
    for m in existing_meetings:
        if m["status"] == "scheduled" and m["scheduled_at"] == scheduled_at:
            return jsonify({"error": "A meeting is already scheduled for this lead at this time", "existing_meeting": m}), 409

    if not summary:
        name = lead.get("lead", {}).get("name", "")
        company = lead.get("lead", {}).get("company", "")
        summary = f"Meeting: {name} - {company}"

    from datetime import datetime
    start_dt = datetime.fromisoformat(scheduled_at)

    meet_result = None
    if calendar:
        try:
            meet_result = calendar.create_event(
                summary=summary,
                start_dt=start_dt,
                duration_minutes=duration_minutes,
                attendees=attendees,
                description=f"Meeting scheduled via Lead Terminal\nLead: {lead_id}",
            )
        except Exception as e:
            return jsonify({"error": f"Calendar event creation failed: {str(e)}"}), 500

    meeting_id = f"mtg_{lead_id}_{int(start_dt.timestamp())}"
    meeting = {
        "id": meeting_id,
        "lead_id": lead_id,
        "calendar_event_id": meet_result["id"] if meet_result else "",
        "meet_link": meet_result.get("meet_link", "") if meet_result else "",
        "scheduled_at": scheduled_at,
        "duration_minutes": duration_minutes,
        "status": "scheduled",
        "attendees": attendees,
    }

    db.insert_meeting(meeting) if db else None
    db.log_audit("meeting_scheduled", f"Meeting scheduled for {lead_id}", user_id=current_user_id(), ip_address=client_ip()) if db else None

    # Advance the pipeline stage so Pipeline view reflects the scheduled
    # meeting — insert_meeting() only updates calendar_event_id/meet_link,
    # not `stage` (the field Pipeline actually groups by). Don't downgrade
    # a lead that's already Closed.
    current_stage = lead.get("stage", "New")
    if db and current_stage != "Closed" and current_stage != "Meeting Scheduled":
        db.update_stage(lead_id, "Meeting Scheduled")

    return jsonify({"success": True, "meeting": meeting, "calendar": meet_result})


@app.route("/api/meetings/upcoming", methods=["GET"])
@login_required
def api_get_upcoming_meetings():
    hours = request.args.get("hours", 2, type=int)
    reminder_sent = request.args.get("reminder_sent", 0, type=int)
    meetings = db.get_upcoming_meetings(hours, reminder_sent) if db else []
    enriched = []
    for m in meetings:
        lead = db.get_lead(m["lead_id"]) if db else {}
        enriched.append({
            **m,
            "lead_name": lead.get("lead", {}).get("name", ""),
            "lead_company": lead.get("lead", {}).get("company", ""),
            "lead_phone": lead.get("lead", {}).get("phone", ""),
            "lead_email": lead.get("lead", {}).get("email", ""),
        })
    return jsonify({"meetings": enriched, "count": len(enriched)})


@app.route("/api/meetings/all", methods=["GET"])
@login_required
def api_get_all_meetings():
    meetings = db.get_all_meetings() if db else []
    enriched = []
    for m in meetings:
        lead = db.get_lead(m["lead_id"]) if db else {}
        enriched.append({
            **m,
            "lead_name": lead.get("lead", {}).get("name", ""),
            "lead_company": lead.get("lead", {}).get("company", ""),
            "lead_phone": lead.get("lead", {}).get("phone", ""),
            "lead_email": lead.get("lead", {}).get("email", ""),
        })
    return jsonify({"meetings": enriched, "count": len(enriched)})


@app.route("/api/meetings/update", methods=["POST"])
@login_required
def api_update_meeting():
    data = request.json
    meeting_id = data.get("meeting_id", "")
    if not meeting_id:
        return jsonify({"error": "meeting_id is required"}), 400

    meeting = db.get_meeting(meeting_id) if db else {}
    if not meeting:
        return jsonify({"error": "Meeting not found"}), 404

    updates = {}
    if "scheduled_at" in data:
        updates["scheduled_at"] = data["scheduled_at"]
    if "duration_minutes" in data:
        updates["duration_minutes"] = data["duration_minutes"]
    if "status" in data:
        updates["status"] = data["status"]
    if "attendees" in data:
        updates["attendees"] = data["attendees"]

    if meeting.get("calendar_event_id") and calendar and ("scheduled_at" in data or "duration_minutes" in data):
        try:
            from datetime import datetime
            start_dt = datetime.fromisoformat(data["scheduled_at"])
            duration = data.get("duration_minutes", meeting.get("duration_minutes", 30))
            calendar.update_event(
                event_id=meeting["calendar_event_id"],
                start_dt=start_dt,
                duration_minutes=duration,
            )
        except Exception as e:
            return jsonify({"error": f"Calendar update failed: {str(e)}"}), 500

    db.update_meeting(meeting_id, updates) if db else None
    db.log_audit("meeting_updated", f"Meeting {meeting_id} updated", user_id=current_user_id(), ip_address=client_ip()) if db else None

    return jsonify({"success": True})


@app.route("/api/meetings/<meeting_id>/cancel", methods=["POST"])
@login_required
def api_cancel_meeting(meeting_id):
    meeting = db.get_meeting(meeting_id) if db else {}
    if not meeting:
        return jsonify({"error": "Meeting not found"}), 404

    if meeting.get("calendar_event_id") and calendar:
        try:
            calendar.delete_event(meeting["calendar_event_id"])
        except Exception:
            pass

    db.update_meeting(meeting_id, {"status": "cancelled"}) if db else None
    db.log_audit("meeting_cancelled", f"Meeting {meeting_id} cancelled", user_id=current_user_id(), ip_address=client_ip()) if db else None

    return jsonify({"success": True})


@app.route("/api/meetings/<meeting_id>/reminder-sent", methods=["POST"])
@login_required
def api_mark_reminder_sent(meeting_id):
    db.update_meeting(meeting_id, {"reminder_sent": 1}) if db else None
    return jsonify({"success": True})


@app.route("/api/calendar/status")
@login_required
def api_calendar_status():
    if calendar:
        connected = calendar.is_connected()
        upcoming = db.get_upcoming_meetings(hours=168) if db else []
        return jsonify({
            "connected": connected,
            "upcoming_count": len(upcoming),
        })
    return jsonify({"connected": False, "upcoming_count": 0})


@app.route("/api/meetings/upcoming-widget")
@login_required
def api_upcoming_meetings_widget():
    hours = request.args.get("hours", 168, type=int)
    meetings = db.get_upcoming_meetings(hours, 0) if db else []
    enriched = []
    for m in meetings[:5]:
        lead = db.get_lead(m["lead_id"]) if db else {}
        enriched.append({
            "id": m["id"],
            "lead_id": m["lead_id"],
            "lead_name": lead.get("lead", {}).get("name", ""),
            "lead_company": lead.get("lead", {}).get("company", ""),
            "scheduled_at": m["scheduled_at"],
            "duration_minutes": m["duration_minutes"],
            "meet_link": m["meet_link"],
            "status": m["status"],
        })
    return jsonify({"meetings": enriched, "count": len(enriched)})


@app.route("/api/campaigns", methods=["GET"])
@login_required
def api_get_campaigns():
    campaigns = db.get_all_campaigns() if db else []
    enriched = []
    for c in campaigns:
        stats = db.get_campaign_stats(c["id"]) if db else {}
        enriched.append({**c, "stats": stats})
    return jsonify({"campaigns": enriched, "count": len(enriched)})


@app.route("/api/campaigns", methods=["POST"])
@login_required
def api_create_campaign():
    data = request.json
    if not data or not data.get("name"):
        return jsonify({"error": "name is required"}), 400
    campaign_id = db.insert_campaign(data) if db else ""
    uid = current_user_id()
    db.log_audit("campaign_created", f"Campaign created: {data['name']}", user_id=uid, ip_address=client_ip()) if db else None
    return jsonify({"success": True, "campaign_id": campaign_id})


@app.route("/api/campaigns/<campaign_id>", methods=["GET"])
@login_required
def api_get_campaign(campaign_id):
    campaign = db.get_campaign(campaign_id) if db else {}
    if not campaign:
        return jsonify({"error": "Campaign not found"}), 404
    stats = db.get_campaign_stats(campaign_id) if db else {}
    return jsonify({**campaign, "stats": stats})


@app.route("/api/campaigns/<campaign_id>", methods=["PUT"])
@login_required
def api_update_campaign(campaign_id):
    data = request.json
    if not data:
        return jsonify({"error": "No data provided"}), 400
    success = db.update_campaign(campaign_id, data) if db else False
    if not success:
        return jsonify({"error": "Failed to update campaign"}), 400
    uid = current_user_id()
    db.log_audit("campaign_updated", f"Campaign updated: {campaign_id}", user_id=uid, ip_address=client_ip()) if db else None
    return jsonify({"success": True})


@app.route("/api/campaigns/<campaign_id>", methods=["DELETE"])
@login_required
def api_delete_campaign(campaign_id):
    success = db.delete_campaign(campaign_id) if db else False
    if not success:
        return jsonify({"error": "Failed to delete campaign"}), 400
    uid = current_user_id()
    db.log_audit("campaign_deleted", f"Campaign deleted: {campaign_id}", user_id=uid, ip_address=client_ip()) if db else None
    return jsonify({"success": True})


@app.route("/api/campaigns/<campaign_id>/leads", methods=["GET"])
@login_required
def api_get_campaign_leads(campaign_id):
    limit = request.args.get("limit", 50, type=int)
    offset = request.args.get("offset", 0, type=int)
    with db._conn() as conn:
        rows = conn.execute(
            "SELECT * FROM leads WHERE campaign_id = ? ORDER BY created_at DESC LIMIT ? OFFSET ?",
            (campaign_id, limit, offset)
        ).fetchall()
        leads = [db._row_to_lead(r) for r in rows]
        total = conn.execute("SELECT COUNT(*) as c FROM leads WHERE campaign_id = ?", (campaign_id,)).fetchone()["c"]
    return jsonify({"leads": leads, "total": total, "count": len(leads)})


@app.route("/api/webhook/meta-leads", methods=["GET", "POST"])
@meta_webhook_required
def meta_leads_webhook():
    if request.method == "GET":
        verify_token = os.environ.get("META_VERIFY_TOKEN", "")
        mode = request.args.get("hub.mode", "")
        token = request.args.get("hub.verify_token", "")
        challenge = request.args.get("hub.challenge", "")
        if mode == "subscribe" and verify_token and token == verify_token:
            return challenge, 200
        return jsonify({"error": "Verification failed"}), 403

    data = request.json
    if not data:
        return jsonify({"error": "No data provided"}), 400

    sys.path.insert(0, str(BASE_DIR / "scripts"))
    from csv_import import clean_phone, clean_website, clean_linkedin, format_turnover, make_lead_id, build_embedding_text
    from datetime import datetime

    phone = clean_phone(data.get("Phone Number", data.get("phone_number", "")))
    name = data.get("full_name", data.get("name", "")).strip()
    if not phone and not name:
        return jsonify({"error": "Phone or name required"}), 400

    email = data.get("email", "").strip()
    company = data.get("Company Name", data.get("company_name", "")).strip()
    website = clean_website(data.get("Website", data.get("website", "")))
    turnover_raw = data.get("what's_your_company's_turnover?", data.get("company_turnover", ""))
    turnover = format_turnover(turnover_raw)
    meeting_time = data.get("pick_a_time_that_works_best_for_you!", data.get("pick_a_time_that_works_best_for_you", ""))

    campaign_meta_id = data.get("campaign_id", "").strip()
    campaign_name = data.get("campaign_name", "").strip()

    campaign_id = ""
    if campaign_meta_id and db:
        existing = db.get_campaign(campaign_meta_id)
        if existing:
            campaign_id = existing["id"]
        else:
            campaign_id = db.insert_campaign({
                "id": campaign_meta_id,
                "name": campaign_name or "Unknown Campaign",
                "platform": "meta",
                "status": "active",
                "meta_campaign_id": campaign_meta_id,
                "form_ids": [data.get("form_id", "")] if data.get("form_id") else [],
            })

    if db:
        existing = db.lead_exists(phone=phone, email=email)
        if existing:
            return jsonify({"status": "duplicate", "existing_id": existing})

    lead_id = make_lead_id(name, company) if name and company else f"lead_{int(datetime.now().timestamp())}"

    meta_campaign = {
        "ad_id": data.get("ad_id", ""),
        "ad_name": data.get("ad_name", ""),
        "adset_id": data.get("adset_id", ""),
        "adset_name": data.get("adset_name", ""),
        "form_id": data.get("form_id", ""),
        "form_name": data.get("form_name", ""),
        "is_organic": data.get("is_organic", "FALSE").upper() == "TRUE",
        "created_time": data.get("created_time", ""),
    }

    platform = data.get("platform", "")
    lead_source = f"Meta {'FB' if platform == 'fb' else 'IG' if platform == 'ig' else 'Meta'}"

    turnover_tier = ""
    if turnover:
        t = turnover.replace("₹", "").lower()
        if "1cr" in t and "5cr" in t:
            turnover_tier = "B"
        elif "5cr" in t and "10cr" in t:
            turnover_tier = "A"
        elif "10cr" in t:
            turnover_tier = "A"
        elif "20cr" in t:
            turnover_tier = "A+"

    builder = None
    try:
        builder = DatasetBuilder(str(FOUNDERS_DIR), str(DATASETS_DIR))
    except Exception:
        pass

    recommendation = {}
    pain_points = []
    growth_opps = []
    competitors = []
    discovery_questions = {}
    software_opp = {}
    positioning = ""
    meeting_strategy = ""
    key_talking_points = []

    if builder:
        try:
            recommendation = builder._recommend_verticals(
                {"turnover": turnover, "business_model": "Service Based", "company_name": company},
                {"industry": "", "location": ""}
            )
            pain_points = builder._get_industry_pain_points("")
            growth_opps = builder._get_industry_growth_opps("")
            competitors = builder._get_industry_competitors("")
            discovery_questions = builder._get_industry_questions("")
            software_opp = builder._get_software_opportunity("", turnover)
            positioning = builder._get_positioning("", company)
            meeting_strategy = builder._get_meeting_strategy("", company)
            key_talking_points = builder._get_talking_points("")
        except Exception:
            pass

    lead_data = {
        "id": lead_id,
        "created_at": data.get("created_time", datetime.now().isoformat()),
        "lead": {
            "name": name,
            "phone": phone,
            "email": email,
            "company": company,
            "website": website,
            "business_model": "Service Based",
            "turnover": turnover,
            "lead_gen_methods": lead_source,
            "meeting_time": meeting_time,
        },
        "company_profile": {
            "industry": "",
            "location": "",
            "about_us": "",
            "services": [],
            "target_customers": [],
            "social_links": [],
            "team": [],
        },
        "analysis": {
            "pain_points": pain_points,
            "growth_opportunities": growth_opps,
            "competitor_context": competitors,
            "discovery_questions": discovery_questions,
            "software_opportunity": software_opp,
        },
        "meeting_prep": {
            "positioning": positioning,
            "meeting_strategy": meeting_strategy,
            "key_talking_points": key_talking_points,
        },
        "recommendation": recommendation,
        "source": "meta_webhook",
        "campaign_id": campaign_id,
        "meta_campaign": meta_campaign,
        "meta": {
            "lead_source": lead_source,
            "platform": platform,
            "turnover_tier": turnover_tier,
            "turnover_range": [],
            "lead_freshness": "",
            "lead_age_hours": 0,
            "meeting_date": "",
            "meeting_status": "unknown",
            "is_corporate_email": False,
            "linkedin_score": 0,
            "company_linkedin": clean_linkedin(data.get("Company LinkedIn", "")),
            "personal_linkedin": clean_linkedin(data.get("LinkedIn", "")),
        },
        "embedding_text": build_embedding_text({"name": name, "company": company, "turnover": turnover, "business_model": "Service Based", "website": website}),
    }

    if db:
        db.insert_lead(lead_data)
        db.log_audit("webhook_lead", f"Lead from Meta webhook: {name or phone}", user_id="n8n", ip_address=client_ip())

    if rag:
        try:
            rag.reload()
        except Exception:
            pass

    return jsonify({"status": "success", "lead_id": lead_id})


@app.route("/api/ollama-status")
@login_required
def ollama_status():
    if rag and rag.ollama:
        connected = rag.ollama.is_connected()
        models = rag.ollama.list_models() if connected else []
        return jsonify({"connected": connected, "models": models})
    return jsonify({"connected": False, "models": []})


@app.route("/api/ollama-toggle", methods=["POST"])
@login_required
def ollama_toggle():
    global rag
    data = request.json or {}
    action = data.get("action", "connect")

    if action == "disconnect":
        if rag:
            rag.ollama = None
        uid = current_user_id()
        db.log_audit("ollama_disconnected", "Ollama disconnected by user", user_id=uid, ip_address=client_ip()) if db else None
        return jsonify({"connected": False, "message": "Ollama disconnected"})

    elif action == "connect":
        try:
            from ollama_client import OllamaClient
            new_ollama = OllamaClient()
            if new_ollama.is_connected():
                if rag:
                    rag.ollama = new_ollama
                models = new_ollama.list_models()
                uid = current_user_id()
                db.log_audit("ollama_connected", "Ollama connected by user", user_id=uid, ip_address=client_ip()) if db else None
                return jsonify({"connected": True, "models": models, "message": "Ollama connected"})
            else:
                return jsonify({"connected": False, "message": "Ollama is not reachable"}), 503
        except Exception as e:
            return jsonify({"connected": False, "message": f"Failed to connect: {str(e)}"}), 500

    return jsonify({"error": "Invalid action"}), 400


@app.route("/api/download/<path:filename>")
@login_required
def download_file(filename):
    file_path = ALLOWED_DOWNLOAD_DIR / filename
    if not file_path.resolve().is_relative_to(ALLOWED_DOWNLOAD_DIR.resolve()):
        return jsonify({"error": "Access denied"}), 403
    if file_path.exists():
        return send_file(str(file_path), as_attachment=True)
    return jsonify({"error": "File not found"}), 404


# ── Admin Routes ──

@app.route("/api/admin/users", methods=["GET"])
@admin_required
def api_admin_list_users():
    users = auth.get_all_users() if auth else []
    return jsonify({"users": users})


@app.route("/api/admin/users", methods=["POST"])
@admin_required
def api_admin_create_user():
    data = request.json
    name = data.get("name", "").strip()
    pin = data.get("pin", "")
    role = data.get("role", "user")
    if not name or not pin:
        return jsonify({"error": "Name and PIN are required"}), 400
    result = auth.create_user(name, pin, role) if auth else {"error": "Auth not initialized"}
    if "error" in result:
        return jsonify(result), 400
    uid = current_user_id()
    db.log_audit("user_created", f"Created user: {name} (role: {role})", user_id=uid, ip_address=client_ip())
    return jsonify(result)


@app.route("/api/admin/users/<user_id>", methods=["DELETE"])
@admin_required
def api_admin_delete_user(user_id):
    user = auth.get_user(user_id) if auth else {}
    if not user:
        return jsonify({"error": "User not found"}), 404
    success = auth.delete_user(user_id) if auth else False
    if not success:
        return jsonify({"error": "Cannot delete user (may be last admin)"}), 400
    uid = current_user_id()
    db.log_audit("user_deleted", f"Deleted user: {user.get('name', '')}", user_id=uid, ip_address=client_ip())
    return jsonify({"success": True})


@app.route("/api/admin/users/<user_id>/role", methods=["PUT"])
@admin_required
def api_admin_update_role(user_id):
    data = request.json
    role = data.get("role", "")
    if role not in ("admin", "user"):
        return jsonify({"error": "Role must be 'admin' or 'user'"}), 400
    success = auth.update_role(user_id, role) if auth else False
    if not success:
        return jsonify({"error": "User not found"}), 404
    uid = current_user_id()
    db.log_audit("role_changed", f"Changed role of {user_id} to {role}", user_id=uid, ip_address=client_ip())
    return jsonify({"success": True})


@app.route("/api/admin/audit-log")
@admin_required
def api_admin_audit_log():
    limit = request.args.get("limit", 50, type=int)
    offset = request.args.get("offset", 0, type=int)
    user_id = request.args.get("user_id", "")
    action = request.args.get("action", "")
    date_from = request.args.get("from", "")
    date_to = request.args.get("to", "")
    result = db.get_audit_log(limit, offset, user_id, action, date_from, date_to) if db else {"logs": [], "total": 0}
    return jsonify(result)


@app.route("/api/admin/system-health")
@admin_required
def api_admin_system_health():
    health = {
        "leads_count": db.count() if db else 0,
        "briefs_count": len(db.get_all_briefs()) if db else 0,
        "interactions_count": 0,
        "users_count": len(auth.get_all_users()) if auth else 0,
        "ollama_connected": False,
        "ollama_models": [],
        "chromadb_count": rag.vector_store.count() if rag else 0,
        "enrichment_status": enrichment_status,
        "regen_status": regen_status,
    }
    if rag and rag.ollama:
        health["ollama_connected"] = rag.ollama.is_connected()
        if health["ollama_connected"]:
            health["ollama_models"] = rag.ollama.list_models()
    if db:
        with db._conn() as conn:
            health["interactions_count"] = conn.execute("SELECT COUNT(*) as c FROM interactions").fetchone()["c"]
    return jsonify(health)


@app.route("/api/admin/api-keys", methods=["GET"])
@admin_required
def api_admin_list_keys():
    keys = api_keys.list_keys() if api_keys else []
    return jsonify({"keys": keys})


@app.route("/api/admin/api-keys", methods=["POST"])
@admin_required
def api_admin_create_key():
    data = request.json
    name = data.get("name", "").strip()
    prefix = data.get("prefix", "")
    if not name:
        return jsonify({"error": "Name is required"}), 400
    key = api_keys.get_or_create(name, prefix) if api_keys else None
    if not key:
        return jsonify({"error": "Failed to create key"}), 500
    uid = current_user_id()
    db.log_audit("api_key_created", f"API key created: {name}", user_id=uid, ip_address=client_ip())
    return jsonify({"name": name, "key": key, "prefix": prefix})


@app.route("/api/admin/api-keys/<name>", methods=["DELETE"])
@admin_required
def api_admin_revoke_key(name):
    success = api_keys.revoke(name) if api_keys else False
    if not success:
        return jsonify({"error": "Key not found"}), 404
    uid = current_user_id()
    db.log_audit("api_key_revoked", f"API key revoked: {name}", user_id=uid, ip_address=client_ip())
    return jsonify({"success": True})


@app.route("/api/admin/api-keys/<name>/regenerate", methods=["POST"])
@admin_required
def api_admin_regenerate_key(name):
    new_key = api_keys.regenerate(name) if api_keys else None
    if not new_key:
        return jsonify({"error": "Key not found"}), 404
    uid = current_user_id()
    db.log_audit("api_key_regenerated", f"API key regenerated: {name}", user_id=uid, ip_address=client_ip())
    return jsonify({"name": name, "key": new_key})


def build_context(view):
    stats = db.get_stats() if db else {}
    ctx_parts = [f"Current view: {view}"]
    ctx_parts.append(f"Total leads: {stats.get('total', 0)}")
    ctx_parts.append(f"Industries: {list(stats.get('industries', {}).keys())}")
    ctx_parts.append(f"Stages: {list(stats.get('stages', {}).keys())}")
    return "\n".join(ctx_parts)


def get_help_text():
    return """  Available Commands:
  ─────────────────────────────────────────────────
  /help                    Show this help message
  /leads                   List all leads
  /lead <name>             Show full lead details
  /industry <type>         Filter by industry
  /search <query>          Natural language search (AI)
  /brief <company>         Generate meeting brief (AI)
  /compare <A> vs <B>      Compare two companies
  /stats                   Dashboard statistics
  /ingest <json>           Ingest a new lead from JSON
  /import-csv              Import leads from output.json (CSV pipeline)
  /stage <name> <stage>    Update lead pipeline stage
  /reload                  Reload dataset from disk
  /export                  Download CRM CSV
  /history                 Show command history
  /clear                   Clear terminal screen

  Pipeline Stages: New, Contacted, Meeting Scheduled, Closed"""


if __name__ == "__main__":
    init_system()
    app.run(debug=False, port=5000, host="0.0.0.0")
