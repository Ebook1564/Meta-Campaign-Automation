import csv
import json
from datetime import datetime, timezone, timedelta

CSV_FILE = "Tech agency with appointement-copy_36642309258717105_Leads_2026-06-29_2026-06-29 - Tech agency with appointement.csv"
JSON_FILE = "output.json"
NOW = datetime.now(timezone(timedelta(hours=5, minutes=30)))


def parse_turnover(raw):
    if not raw or not raw.strip():
        return [], None
    raw = raw.strip().replace("+", "")
    mapping = {
        "1cr_-_5cr": [1, 5],
        "5cr_-_10cr": [5, 10],
        "10cr_-_15cr": [10, 15],
        "15cr_-_20cr": [15, 20],
        "20cr": [20, 50],
    }
    for key, val in mapping.items():
        if key in raw.lower().replace(" ", ""):
            mid = (val[0] + val[1]) / 2
            tier = "A" if mid > 5 else "B" if mid >= 1 else "C"
            return val, tier
    return [], None


def compute_lead_age(created_time_str):
    if not created_time_str:
        return None, None
    try:
        ct = datetime.fromisoformat(created_time_str)
        if ct.tzinfo is None:
            ct = ct.replace(tzinfo=timezone(timedelta(hours=5, minutes=30)))
        delta = NOW - ct
        hours = round(delta.total_seconds() / 3600, 1)
        if hours < 0:
            hours = abs(hours)
        if hours < 24:
            freshness = "hot"
        elif hours < 72:
            freshness = "warm"
        else:
            freshness = "cold"
        return hours, freshness
    except Exception:
        return None, None


def parse_meeting_time(raw):
    if not raw:
        return None
    try:
        raw_clean = raw.strip().strip('"')
        month_map = {
            "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
            "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
        }
        parts = raw_clean.split(",")
        if len(parts) < 2:
            return None
        day_part = parts[-1].strip()
        day_tokens = day_part.split()
        if len(day_tokens) < 2:
            return None
        day_num = int(day_tokens[0])
        month_str = day_tokens[1].lower()[:3]
        month = month_map.get(month_str)
        if not month:
            return None
        return f"2026-{month:02d}-{day_num:02d}"
    except Exception:
        return None


def get_email_info(email):
    if not email:
        return "", False, ""
    email = email.strip()
    if "@" not in email:
        return "", False, ""
    domain = email.split("@")[-1].lower()
    personal_domains = {"gmail.com", "yahoo.com", "hotmail.com", "outlook.com", "live.com", "aol.com", "icloud.com", "mail.com", "protonmail.com"}
    is_corporate = domain not in personal_domains
    providers = {
        "gmail.com": "Gmail",
        "yahoo.com": "Yahoo",
        "hotmail.com": "Hotmail",
        "outlook.com": "Outlook",
        "live.com": "Live",
    }
    provider = providers.get(domain, domain)
    return domain, is_corporate, provider


def get_linkedin_score(company_li, personal_li, req_sent):
    score = 0
    if company_li and company_li.strip():
        score += 1
    if personal_li and personal_li.strip():
        score += 1
    if req_sent and req_sent.strip().lower() == "yes":
        score += 1
    return score


results = []

with open(CSV_FILE, "r", encoding="utf-8") as f:
    reader = csv.DictReader(f)
    for row in reader:
        full_name = row.get("full_name", "").strip()
        if not full_name:
            continue

        # Base fields
        raw_turnover = row.get("what's_your_company's_turnover?", "")
        meeting_time = row.get("pick_a_time_that_works_best_for_you!", "")
        email = row.get("email", "")
        phone = row.get("Phone Number", "")
        company_name = row.get("Company Name", "")
        website = row.get("Website", "")
        company_li = row.get("Company LinkedIn", "")
        personal_li = row.get("LinkedIn", "")

        # Additional raw fields
        platform = row.get("platform", "")
        created_time = row.get("created_time", "")
        meeting_brief = row.get("Meeting Brief", "")
        li_req_sent = row.get("Linkedin Req sent", "")

        # The meeting status (Shifted/Mised) is in an unnamed empty column at index 13
        if not meeting_brief:
            keys = list(row.keys())
            if len(keys) > 13:
                meeting_brief = row[keys[13]]
        is_organic = row.get("is_organic", "")

        # Feature engineering
        turnover_range, turnover_tier = parse_turnover(raw_turnover)
        lead_age_hours, lead_freshness = compute_lead_age(created_time)
        meeting_date = parse_meeting_time(meeting_time)

        meeting_status = "unknown"
        if meeting_brief:
            mb = meeting_brief.strip().lower()
            if "mised" in mb or "missed" in mb:
                meeting_status = "missed"
            elif "shifted" in mb:
                meeting_status = "scheduled"

        email_domain, is_corporate_email, email_provider = get_email_info(email)
        has_company_li = bool(company_li and company_li.strip())
        has_personal_li = bool(personal_li and personal_li.strip())
        linkedin_score = get_linkedin_score(company_li, personal_li, li_req_sent)
        has_website = bool(website and website.strip())

        lead_source = ""
        if platform:
            lead_source = f"Meta {'FB' if platform.lower() == 'fb' else 'IG' if platform.lower() == 'ig' else platform.upper()}"

        is_paid_lead = True

        results.append({
            # Base fields
            "company_turnover": raw_turnover,
            "pick_a_time_that_works_best_for_you": meeting_time,
            "full_name": full_name,
            "email": email,
            "phone_number": phone,
            "company_name": company_name,
            "website": website,
            "company_linkedin": company_li,
            "linkedin": personal_li,
            # Additional raw fields
            "platform": platform,
            "created_time": created_time,
            "meeting_brief": meeting_brief,
            "linkedin_req_sent": li_req_sent,
            "is_organic": is_organic,
            # Engineered fields
            "lead_source": lead_source,
            "is_paid_lead": is_paid_lead,
            "turnover_range": turnover_range,
            "turnover_tier": turnover_tier,
            "lead_age_hours": lead_age_hours,
            "lead_freshness": lead_freshness,
            "meeting_date": meeting_date,
            "meeting_status": meeting_status,
            "email_domain": email_domain,
            "email_provider": email_provider,
            "is_corporate_email": is_corporate_email,
            "has_company_linkedin": has_company_li,
            "has_personal_linkedin": has_personal_li,
            "linkedin_score": linkedin_score,
            "has_website": has_website,
        })

with open(JSON_FILE, "w", encoding="utf-8") as f:
    json.dump(results, f, indent=2, ensure_ascii=False)

print(f"Converted {len(results)} leads to {JSON_FILE}")
print(f"Fields per lead: {len(results[0]) if results else 0}")
