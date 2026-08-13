import os
import json
import time
from pathlib import Path
from datetime import datetime

import sys
sys.path.insert(0, str(Path(__file__).parent))

from database import Database
from website_scraper import WebsiteScraper
from dataset_builder import DatasetBuilder


class LeadIngestion:
    def __init__(self, db_path: str = "data/leads.db", founders_dir: str = "founders"):
        self.db = Database(db_path)
        self.founders_dir = Path(founders_dir)
        self.founders_dir.mkdir(parents=True, exist_ok=True)

    def ingest(self, json_data: dict, source: str = "json_upload") -> dict:
        start_time = time.time()

        is_valid, errors = self.validate_lead(json_data)
        if not is_valid:
            return {
                "status": "error",
                "message": "Validation failed",
                "errors": errors,
                "processing_time": f"{time.time() - start_time:.1f}s",
            }

        phone = json_data.get("phone", "")
        email = json_data.get("email", "")
        existing_id = self.db.lead_exists(phone=phone, email=email)

        if existing_id:
            existing = self.db.get_lead(existing_id)
            return {
                "status": "duplicate",
                "lead_id": existing_id,
                "message": f"Lead already exists: {existing.get('lead', {}).get('company', '')}",
                "existing_lead": existing,
                "processing_time": f"{time.time() - start_time:.1f}s",
            }

        try:
            lead_record = self._process_lead(json_data, source)
            lead_id = self.db.insert_lead(lead_record)

            self.db.log_interaction(
                lead_id,
                "ingested",
                f"Lead ingested via {source}. Website scraped, analysis complete.",
            )

            processing_time = time.time() - start_time
            rec = lead_record.get("recommendation", {})

            return {
                "status": "success",
                "lead_id": lead_id,
                "message": f"Lead ingested and analysis complete",
                "recommendation": {
                    "primary_vertical": rec.get("primary_vertical", "Unknown"),
                    "confidence": rec.get("confidence", "Low"),
                    "score": rec.get("confidence_score", 0),
                },
                "scraped_pages": len(lead_record.get("company_profile", {}).get("services", [])),
                "processing_time": f"{processing_time:.1f}s",
            }

        except Exception as e:
            return {
                "status": "error",
                "message": f"Processing failed: {str(e)}",
                "processing_time": f"{time.time() - start_time:.1f}s",
            }

    def ingest_bulk(self, leads: list, source: str = "json_upload") -> dict:
        results = {"success": 0, "duplicate": 0, "error": 0, "details": []}

        for lead_data in leads:
            result = self.ingest(lead_data, source=source)
            results[result["status"]] = results.get(result["status"], 0) + 1
            results["details"].append(result)

        return results

    def validate_lead(self, data: dict) -> tuple:
        errors = []

        if not data.get("name", "").strip():
            errors.append("Name is required")
        elif len(data["name"].strip()) < 2 or len(data["name"].strip()) > 100:
            errors.append("Name must be 2-100 characters")

        phone = data.get("phone", "").strip()
        if not phone:
            errors.append("Phone is required")
        else:
            phone_clean = phone.replace(" ", "").replace("-", "")
            if not (phone_clean.startswith("+91") and len(phone_clean) == 13):
                if not (len(phone_clean) == 10 and phone_clean.isdigit()):
                    errors.append("Phone must be +91XXXXXXXXXX or 10-digit number")

        if not data.get("company", "").strip():
            errors.append("Company name is required")

        website = data.get("website", "").strip()
        if website:
            if not website.startswith(("http://", "https://")):
                errors.append("Website must start with http:// or https://")
            if "." not in website:
                errors.append("Website must be a valid URL")

        return (len(errors) == 0, errors)

    def _process_lead(self, json_data: dict, source: str) -> dict:
        name = json_data.get("name", "").strip()
        company = json_data.get("company", "").strip()

        lead_id = self._make_id(name, company)

        founder_folder = self.founders_dir / lead_id
        founder_folder.mkdir(parents=True, exist_ok=True)

        ocr_data = {
            "name": name,
            "phone": json_data.get("phone", ""),
            "email": json_data.get("email", ""),
            "company_name": company,
            "website": json_data.get("website", ""),
            "business_model": json_data.get("business_model", ""),
            "turnover": json_data.get("turnover", ""),
            "methods": json_data.get("lead_gen_methods", ""),
            "meeting_time": json_data.get("meeting_time", ""),
        }

        with open(founder_folder / "ocr_extracted.json", "w", encoding="utf-8") as f:
            json.dump(ocr_data, f, ensure_ascii=False, indent=2)

        website_data = {}
        website_url = json_data.get("website", "").strip()
        if website_url:
            try:
                if not website_url.startswith(("http://", "https://")):
                    website_url = "https://" + website_url

                scraper = WebsiteScraper()
                website_data = scraper.crawl_site(
                    website_url,
                    max_pages=30,
                    cache_dir=str(founder_folder),
                )

                with open(founder_folder / "website_data.json", "w", encoding="utf-8") as f:
                    json.dump(website_data, f, ensure_ascii=False, indent=2)

            except Exception as e:
                print(f"Warning: Website scraping failed for {website_url}: {e}")
                website_data = self._empty_website_data()

        else:
            website_data = self._empty_website_data()

        with open(founder_folder / "website_data.json", "w", encoding="utf-8") as f:
            json.dump(website_data, f, ensure_ascii=False, indent=2)

        builder = DatasetBuilder(str(self.founders_dir), "datasets")
        lead_record = builder._build_lead(founder_folder)

        if lead_record:
            lead_record["source"] = source
            lead_record["created_at"] = datetime.now().isoformat()

            founder_linkedin = {}
            team = website_data.get("team", [])
            if team:
                founder_linkedin = {
                    "name": team[0].get("name", ""),
                    "title": team[0].get("title", ""),
                    "linkedin": team[0].get("linkedin", ""),
                }
            with open(founder_folder / "founder_linkedin.json", "w", encoding="utf-8") as f:
                json.dump(founder_linkedin, f, ensure_ascii=False, indent=2)

            company_linkedin = {
                "about": website_data.get("about_us", ""),
                "industry": website_data.get("industry", ""),
                "website": website_url,
                "location": website_data.get("location", ""),
            }
            with open(founder_folder / "company_linkedin.json", "w", encoding="utf-8") as f:
                json.dump(company_linkedin, f, ensure_ascii=False, indent=2)

        return lead_record or self._build_fallback_lead(json_data, lead_id, source)

    def _make_id(self, name: str, company: str) -> str:
        raw = f"{name}_{company}".lower()
        for char in '<>:"/\\|?*':
            raw = raw.replace(char, "")
        raw = raw.replace(" ", "_")
        return raw

    def _empty_website_data(self) -> dict:
        return {
            "industry": "",
            "location": "",
            "about_us": "",
            "services": [],
            "target_customers": [],
            "team": [],
            "social_links": [],
            "contact_info": {"email": "", "phone": "", "address": ""},
            "founded": "",
            "company_size": "",
        }

    def _build_fallback_lead(self, json_data: dict, lead_id: str, source: str) -> dict:
        builder = DatasetBuilder(str(self.founders_dir), "datasets")
        industry = ""
        turnover = json_data.get("turnover", "")
        business_model = json_data.get("business_model", "")
        company = json_data.get("company", "")

        recommendation = builder._recommend_verticals(
            {"turnover": turnover, "business_model": business_model, "company_name": company},
            {"industry": industry, "location": ""}
        )

        return {
            "id": lead_id,
            "created_at": datetime.now().isoformat(),
            "lead": {
                "name": json_data.get("name", ""),
                "phone": json_data.get("phone", ""),
                "email": json_data.get("email", ""),
                "company": company,
                "website": json_data.get("website", ""),
                "business_model": business_model,
                "turnover": turnover,
                "lead_gen_methods": json_data.get("lead_gen_methods", ""),
                "meeting_time": json_data.get("meeting_time", ""),
            },
            "company_profile": self._empty_website_data(),
            "analysis": {
                "pain_points": builder._get_industry_pain_points(industry),
                "growth_opportunities": builder._get_industry_growth_opps(industry),
                "competitor_context": builder._get_industry_competitors(industry),
                "discovery_questions": builder._get_industry_questions(industry),
                "software_opportunity": builder._get_software_opportunity(industry, turnover),
            },
            "meeting_prep": {
                "positioning": builder._get_positioning(industry, company),
                "meeting_strategy": builder._get_meeting_strategy(industry, company),
                "key_talking_points": builder._get_talking_points(industry),
            },
            "recommendation": recommendation,
            "source": source,
            "embedding_text": f"{company} {industry} {business_model} {turnover}",
        }

