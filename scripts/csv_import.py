import sys
import json
import csv
import hashlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from database import Database
from dataset_builder import DatasetBuilder


FAKE_WEBSITES = {
    "notavailable.com", "na.com", "no.co.in", "gsou.com", "www.ghjjk.com",
    "example.com", "test.com", "none.com", "nil.com", "null.com",
    "www.na.com", "www.notavailable.com", "www.no.co.in",
}


def clean_phone(phone: str) -> str:
    phone = phone.strip()
    if phone.startswith("p:"):
        phone = phone[2:]
    phone = phone.replace(" ", "").replace("-", "").replace("/", "")
    if phone.startswith("+91") and len(phone) == 13:
        return phone[3:]
    if len(phone) == 10 and phone.isdigit():
        return phone
    return phone


def clean_website(url: str) -> str:
    url = url.strip()
    if not url:
        return ""
    urls = [u.strip() for u in url.split(",") if u.strip()]
    for u in urls:
        if not u.startswith(("http://", "https://")):
            u = "https://" + u
        domain = u.replace("https://", "").replace("http://", "").split("/")[0].lower()
        if domain in FAKE_WEBSITES or any(domain.endswith("." + f) for f in FAKE_WEBSITES):
            continue
        return u
    return ""


def clean_linkedin(url: str) -> str:
    url = url.strip()
    if not url:
        return ""
    if not url.startswith("http"):
        return ""
    return url


def make_lead_id(name: str, company: str) -> str:
    raw = f"{name}_{company}".lower()
    for char in '<>:"/\\|?*':
        raw = raw.replace(char, "")
    raw = raw.replace(" ", "_")
    return raw


def format_turnover(raw: str) -> str:
    mapping = {
        "1cr_-_5cr": "₹1CR-5CR",
        "5cr_-_10cr": "₹5CR-10CR",
        "10cr_-_15cr": "₹10CR-15CR",
        "15cr_-_20cr": "₹15CR-20CR",
        "20cr": "₹20CR+",
    }
    key = raw.strip().lower().replace(" ", "")
    return mapping.get(key, raw)


def build_embedding_text(lead: dict) -> str:
    parts = []
    company = lead.get("company", "")
    if company:
        parts.append(company)
    name = lead.get("name", "")
    if name:
        parts.append(f"Contact: {name}")
    turnover = lead.get("turnover", "")
    if turnover:
        parts.append(f"Turnover: {turnover}")
    model = lead.get("business_model", "")
    if model:
        parts.append(f"Business model: {model}")
    website = lead.get("website", "")
    if website:
        parts.append(f"Website: {website}")
    return ". ".join(parts)


def map_lead(row: dict, campaign_id: str = "") -> dict:
    phone = clean_phone(row.get("phone_number", row.get("Phone Number", "")))
    if not phone:
        return None

    turnover_raw = row.get("what's_your_company's_turnover?", row.get("company_turnover", ""))

    return {
        "name": row.get("full_name", "").strip(),
        "phone": phone,
        "email": row.get("email", "").strip(),
        "company": row.get("company_name", row.get("Company Name", "")).strip(),
        "website": clean_website(row.get("website", row.get("Website", ""))),
        "business_model": "Service Based" if row.get("service_based", "").strip().lower() == "yes" else "",
        "turnover": format_turnover(turnover_raw),
        "lead_gen_methods": row.get("lead_source", ""),
        "meeting_time": row.get("pick_a_time_that_works_best_for_you", row.get("pick_a_time_that_works_best_for_you!", "")),
        "campaign_id": campaign_id,
        "meta_campaign": {
            "ad_id": row.get("ad_id", ""),
            "ad_name": row.get("ad_name", ""),
            "adset_id": row.get("adset_id", ""),
            "adset_name": row.get("adset_name", ""),
            "form_id": row.get("form_id", ""),
            "form_name": row.get("form_name", ""),
            "is_organic": row.get("is_organic", "FALSE").upper() == "TRUE",
            "created_time": row.get("created_time", ""),
        },
        "meta": {
            "lead_source": row.get("lead_source", ""),
            "platform": row.get("platform", ""),
            "turnover_tier": format_turnover(turnover_raw).replace("₹", "").lower().replace("-", "_").replace("+", "_plus"),
            "turnover_range": row.get("turnover_range", []),
            "lead_freshness": row.get("lead_freshness", ""),
            "lead_age_hours": row.get("lead_age_hours", 0),
            "meeting_date": row.get("meeting_date", ""),
            "meeting_status": row.get("meeting_status", "unknown"),
            "is_corporate_email": row.get("is_corporate_email", False),
            "linkedin_score": row.get("linkedin_score", 0),
            "company_linkedin": clean_linkedin(row.get("Company LinkedIn", row.get("company_linkedin", ""))),
            "personal_linkedin": clean_linkedin(row.get("LinkedIn", row.get("linkedin", ""))),
        },
    }


def read_meta_csv(csv_path: str) -> list:
    rows = []
    with open(csv_path, "r", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        for row in reader:
            if row.get("id", "").strip():
                rows.append(row)
    return rows


def auto_create_campaign(db, rows: list) -> str:
    campaign_ids = set()
    campaign_names = set()
    form_ids = set()
    for row in rows:
        cid = row.get("campaign_id", "").strip()
        cname = row.get("campaign_name", "").strip()
        fid = row.get("form_id", "").strip()
        if cid:
            campaign_ids.add(cid)
        if cname:
            campaign_names.add(cname)
        if fid:
            form_ids.add(fid)

    if not campaign_ids:
        return ""

    meta_campaign_id = list(campaign_ids)[0]
    existing = db.get_campaign(meta_campaign_id) if db else None
    if existing:
        return existing["id"]

    campaign_name = list(campaign_names)[0] if campaign_names else "Unknown Campaign"
    campaign = {
        "id": meta_campaign_id,
        "name": campaign_name,
        "platform": "meta",
        "status": "active",
        "meta_campaign_id": meta_campaign_id,
        "form_ids": list(form_ids),
    }
    return db.insert_campaign(campaign) if db else ""


def import_csv_leads(json_path: str = "output.json", db_path: str = "data/leads.db", campaign_id: str = ""):
    db = Database(db_path)
    start_count = db.count()
    builder = DatasetBuilder("founders", "datasets")

    if json_path.endswith(".csv"):
        rows = read_meta_csv(json_path)
    else:
        with open(json_path, "r", encoding="utf-8") as f:
            rows = json.load(f)

    if not campaign_id and rows:
        campaign_id = auto_create_campaign(db, rows)

    results = {"success": 0, "duplicate": 0, "error": 0, "skipped": 0, "errors": [], "campaign_id": campaign_id}

    for row in rows:
        lead = map_lead(row, campaign_id)
        if not lead:
            results["skipped"] += 1
            continue

        existing_id = db.lead_exists(phone=lead["phone"], email=lead.get("email", ""))
        if existing_id:
            results["duplicate"] += 1
            continue

        try:
            lead_id = make_lead_id(lead["name"], lead["company"])

            turnover = lead["turnover"]
            business_model = lead["business_model"]
            company = lead["company"]

            recommendation = builder._recommend_verticals(
                {"turnover": turnover, "business_model": business_model, "company_name": company},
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

            mc = lead.get("meta_campaign", {})
            db.insert_lead({
                "id": lead_id,
                "created_at": row.get("created_time", ""),
                "lead": {
                    "name": lead["name"],
                    "phone": lead["phone"],
                    "email": lead["email"],
                    "company": lead["company"],
                    "website": lead["website"],
                    "business_model": lead["business_model"],
                    "turnover": lead["turnover"],
                    "lead_gen_methods": lead["lead_gen_methods"],
                    "meeting_time": lead["meeting_time"],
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
                "source": "csv_import",
                "campaign_id": lead.get("campaign_id", ""),
                "meta_campaign": mc,
                "meta": lead["meta"],
                "embedding_text": build_embedding_text(lead),
            })
            results["success"] += 1
        except Exception as e:
            results["error"] += 1
            results["errors"].append(f"{lead['name']}: {str(e)}")

    end_count = db.count()
    results["new_total"] = end_count
    results["added"] = end_count - start_count

    return results


def main():
    import argparse
    parser = argparse.ArgumentParser(description="Import CSV/JSON leads into Lead Terminal")
    parser.add_argument("--json", default="output.json", help="Path to output.json or .csv file")
    parser.add_argument("--csv", default="", help="Path to Meta CSV file (alias for --json)")
    parser.add_argument("--db", default="data/leads.db", help="Path to SQLite database")
    parser.add_argument("--campaign-id", default="", help="Campaign ID to tag imported leads")
    args = parser.parse_args()

    source = args.csv if args.csv else args.json
    results = import_csv_leads(source, args.db, args.campaign_id)

    print("\n" + "=" * 50)
    print("  CSV Import Results")
    print("=" * 50)
    print(f"  Success:   {results['success']}")
    print(f"  Duplicate: {results['duplicate']}")
    print(f"  Error:     {results['error']}")
    print(f"  Skipped:   {results['skipped']}")
    print(f"  Added:     {results['added']}")
    print(f"  New Total: {results['new_total']}")
    if results.get("campaign_id"):
        print(f"  Campaign:  {results['campaign_id']}")
    if results["errors"]:
        print("\n  Errors:")
        for err in results["errors"]:
            print(f"    - {err}")
    print("=" * 50)

    return results


if __name__ == "__main__":
    main()
