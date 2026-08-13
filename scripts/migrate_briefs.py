"""
Migration script: Convert existing DOCX meeting briefs to JSON and store in database.

Usage:
    python scripts/migrate_briefs.py

Scans output/ and founders/ for *_brief.docx files, extracts text,
converts to JSON structure, and inserts into meeting_briefs table.
"""

import sys
import json
import re
from pathlib import Path
from datetime import datetime

sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

from database import Database


def extract_text_from_docx(docx_path: str) -> str:
    try:
        from docx import Document
        doc = Document(docx_path)
        paragraphs = []
        for para in doc.paragraphs:
            if para.text.strip():
                paragraphs.append(para.text.strip())
        return "\n\n".join(paragraphs)
    except Exception as e:
        print(f"  Error reading {docx_path}: {e}")
        return ""


def parse_docx_to_json(text: str, filename: str) -> dict:
    sections = {}
    current_section = None
    current_content = []

    section_map = {
        "Contact Information": "contact_info",
        "Executive Brief": "executive_brief",
        "Founder Profile": "founder_profile",
        "Company Background": "company_background",
        "What They Offer": "what_they_offer",
        "Target Customers": "target_customers",
        "Business Model": "business_model",
        "Pain Points": "pain_points",
        "Biggest Business Pain Points": "pain_points",
        "Growth Opportunities": "growth_opportunities",
        "Competitor Context": "competitor_context",
        "Discovery Questions": "discovery_questions",
        "Software Opportunity": "software_opportunity",
        "Estimated Software Opportunity": "software_opportunity",
        "Positioning": "positioning",
        "How to Position": "positioning",
        "Overall Assessment": "overall_assessment",
        "Meeting Strategy": "meeting_strategy",
    }

    for line in text.split("\n"):
        line = line.strip()
        if not line:
            continue

        matched = False
        for header, key in section_map.items():
            if header.lower() in line.lower() and (line.startswith(header) or line.startswith(f"# {header}") or line.startswith(f"## {header}")):
                if current_section:
                    sections[current_section] = "\n".join(current_content)
                current_section = key
                current_content = []
                matched = True
                break

        if not matched and current_section:
            current_content.append(line)

    if current_section:
        sections[current_section] = "\n".join(current_content)

    lead_snapshot = {}
    contact_text = sections.get("contact_info", "")
    for field in ["Founder Name", "Phone", "Email", "Company Name", "Website", "Business Model", "Turnover"]:
        match = re.search(rf"{field}:\s*(.+)", contact_text, re.IGNORECASE)
        if match:
            lead_snapshot[field.lower().replace(" ", "_")] = match.group(1).strip()

    return {
        "lead_snapshot": lead_snapshot,
        "sections": {k: {"text": v} for k, v in sections.items()},
    }


def extract_metadata_from_path(docx_path: Path) -> dict:
    parts = docx_path.parts
    founder_name = ""
    company_name = ""

    if "founders" in parts:
        idx = list(parts).index("founders")
        if idx + 1 < len(parts):
            folder_name = parts[idx + 1]
            founder_name = folder_name.replace("_", " ").replace("-", " ").title()

    filename = docx_path.stem
    name_match = re.match(r"^(.+?)_brief", filename)
    if name_match:
        extracted_name = name_match.group(1).replace("_", " ").replace("-", " ")
        if not founder_name:
            founder_name = extracted_name

    return {
        "founder_name": founder_name,
        "company_name": company_name,
    }


def main():
    db = Database()
    base_dir = Path(__file__).parent.parent

    docx_files = []
    for pattern in ["output/*_brief.docx", "founders/**/*_brief.docx"]:
        docx_files.extend(base_dir.glob(pattern))

    if not docx_files:
        print("No DOCX brief files found.")
        return

    print(f"Found {len(docx_files)} DOCX brief(s) to migrate.\n")

    migrated = 0
    errors = 0

    for docx_path in docx_files:
        print(f"Processing: {docx_path.name}")

        meta = extract_metadata_from_path(docx_path)
        founder_name = meta["founder_name"]

        text = extract_text_from_docx(str(docx_path))
        if not text:
            print(f"  Skipped: Could not extract text")
            errors += 1
            continue

        brief_body = parse_docx_to_json(text, docx_path.name)

        lead_rows = []
        if founder_name:
            with db._conn() as conn:
                lead_rows = conn.execute(
                    "SELECT id FROM leads WHERE name LIKE ? OR company LIKE ?",
                    (f"%{founder_name}%", f"%{founder_name}%")
                ).fetchall()

        if not lead_rows:
            all_leads = db.get_all_leads()
            for lead in all_leads:
                lead_name = lead.get("lead", {}).get("name", "").lower()
                if founder_name and founder_name.lower() in lead_name:
                    lead_rows = [{"id": lead["id"]}]
                    break

        if not lead_rows:
            print(f"  Skipped: No matching lead found for '{founder_name}'")
            errors += 1
            continue

        lead_id = lead_rows[0]["id"]
        brief_id = db.insert_brief(lead_id, brief_body)

        if brief_id:
            print(f"  Migrated: {brief_id} (lead: {lead_id})")
            migrated += 1
        else:
            print(f"  Error: Failed to insert brief")
            errors += 1

    print(f"\nMigration complete: {migrated} migrated, {errors} errors")


if __name__ == "__main__":
    main()
