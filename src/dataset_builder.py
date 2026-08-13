import os
import json
import csv
import hashlib
from pathlib import Path
from datetime import datetime
from ollama_client import OllamaClient


class DatasetBuilder:
    # How a recorded meeting outcome nudges an already-computed recommendation
    # score when recompute_recommendation() is called. Deliberately small
    # relative to the ingestion-time scoring (max ~9 points) so one outcome
    # shifts confidence by roughly one tier rather than overriding it.
    OUTCOME_SCORE_ADJUSTMENT = {"won": 2, "lost": -2, "no_show": -1}

    def __init__(self, founders_dir="founders", output_dir="datasets", ollama_url="http://localhost:11434"):
        self.founders_dir = Path(founders_dir)
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.ollama = OllamaClient(ollama_url) if ollama_url else None

    def build(self):
        leads = []
        for founder_folder in self.founders_dir.iterdir():
            if not founder_folder.is_dir():
                continue

            lead = self._build_lead(founder_folder)
            if lead:
                leads.append(lead)

        self._write_jsonl(leads)
        self._write_csv(leads)
        print(f"Built dataset: {len(leads)} leads")
        print(f"  JSONL: {self.output_dir / 'leads_rag.jsonl'}")
        print(f"  CSV:   {self.output_dir / 'leads_crm.csv'}")
        return leads

    def _build_lead(self, folder: Path) -> dict:
        ocr_data = self._load_json(folder / "ocr_extracted.json")
        website_data = self._load_json(folder / "website_data.json")

        if not ocr_data:
            return None

        company = ocr_data.get("company_name", "")
        name = ocr_data.get("name", "")
        lead_id = self._make_id(name, company)

        embedding_text = self._build_embedding_text(ocr_data, website_data)

        company_context = self._build_company_context(ocr_data, website_data)

        if self.ollama and self.ollama.is_connected():
            pain_points = self._llm_generate_pain_points(company_context)
            growth_opps = self._llm_generate_growth_opps(company_context)
            competitors = self._llm_generate_competitors(company_context)
            positioning = self._llm_generate_positioning(company_context)
            meeting_strategy = self._llm_generate_meeting_strategy(company_context)
            key_talking_points = self._llm_generate_talking_points(company_context)
            discovery_questions = self._llm_generate_discovery_questions(company_context)
            software_opp = self._llm_generate_software_opp(company_context)
        else:
            pain_points = self._get_industry_pain_points(website_data.get("industry", ""))
            growth_opps = self._get_industry_growth_opps(website_data.get("industry", ""))
            competitors = self._get_industry_competitors(website_data.get("industry", ""))
            positioning = self._get_positioning(website_data.get("industry", ""), company)
            meeting_strategy = self._get_meeting_strategy(website_data.get("industry", ""), company)
            key_talking_points = self._get_talking_points(website_data.get("industry", ""))
            discovery_questions = self._get_industry_questions(website_data.get("industry", ""))
            software_opp = self._get_software_opportunity(website_data.get("industry", ""), ocr_data.get("turnover", ""))

        recommendation = self._recommend_verticals(ocr_data, website_data)

        return {
            "id": lead_id,
            "created_at": datetime.now().isoformat(),
            "lead": {
                "name": name,
                "phone": ocr_data.get("number", ""),
                "email": ocr_data.get("email", ""),
                "company": company,
                "website": ocr_data.get("website", ""),
                "business_model": ocr_data.get("business_model", ""),
                "turnover": ocr_data.get("turnover", ""),
                "lead_gen_methods": ocr_data.get("methods", ""),
                "meeting_time": ocr_data.get("meeting_time", ""),
            },
            "company_profile": {
                "industry": website_data.get("industry", ""),
                "location": website_data.get("location", ""),
                "about_us": website_data.get("about_us", ""),
                "services": website_data.get("services", [])[:10],
                "target_customers": website_data.get("target_customers", [])[:5],
                "team": website_data.get("team", []),
                "social_links": website_data.get("social_links", []),
                "contact_from_website": website_data.get("contact_info", {}),
                "founded": website_data.get("founded", ""),
                "company_size": website_data.get("company_size", ""),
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
            "embedding_text": embedding_text,
        }

    def _build_embedding_text(self, ocr: dict, website: dict) -> str:
        parts = []
        company = ocr.get("company_name", "")
        if company:
            parts.append(f"{company}")
        industry = website.get("industry", "").replace("_", " ")
        if industry:
            parts.append(f"is a {industry} company")
        about = website.get("about_us", "")
        if about:
            parts.append(about[:500])
        services = website.get("services", [])
        if services:
            parts.append(f"Services: {', '.join(services[:5])}")
        turnover = ocr.get("turnover", "")
        if turnover:
            parts.append(f"Turnover: {turnover}")
        model = ocr.get("business_model", "")
        if model:
            parts.append(f"Business model: {model}")
        location = website.get("location", "")
        if location:
            parts.append(f"Location: {location}")
        return ". ".join(parts)

    def _write_jsonl(self, leads: list):
        path = self.output_dir / "leads_rag.jsonl"
        with open(path, "w", encoding="utf-8") as f:
            for lead in leads:
                f.write(json.dumps(lead, ensure_ascii=False) + "\n")

    def _write_csv(self, leads: list):
        path = self.output_dir / "leads_crm.csv"
        if not leads:
            return

        headers = [
            "lead_name", "phone", "email", "company_name", "website",
            "industry", "location", "business_model", "turnover",
            "services_count", "social_links_count", "pages_crawled",
            "pain_point_top", "software_estimate", "meeting_date",
            "meeting_strategy", "primary_vertical", "confidence",
        ]

        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=headers)
            writer.writeheader()
            for lead in leads:
                row = {
                    "lead_name": lead["lead"]["name"],
                    "phone": lead["lead"]["phone"],
                    "email": lead["lead"]["email"],
                    "company_name": lead["lead"]["company"],
                    "website": lead["lead"]["website"],
                    "industry": lead["company_profile"]["industry"],
                    "location": lead["company_profile"]["location"],
                    "business_model": lead["lead"]["business_model"],
                    "turnover": lead["lead"]["turnover"],
                    "services_count": len(lead["company_profile"]["services"]),
                    "social_links_count": len(lead["company_profile"]["social_links"]),
                    "pages_crawled": 0,
                    "pain_point_top": lead["analysis"]["pain_points"][0]["title"] if lead["analysis"]["pain_points"] else "",
                    "software_estimate": lead["analysis"]["software_opportunity"].get("total_estimate", ""),
                    "meeting_date": lead["lead"]["meeting_time"],
                    "meeting_strategy": lead["meeting_prep"]["meeting_strategy"][:200] if lead["meeting_prep"]["meeting_strategy"] else "",
                    "primary_vertical": lead.get("recommendation", {}).get("primary_vertical", ""),
                    "confidence": lead.get("recommendation", {}).get("confidence", ""),
                }
                writer.writerow(row)

    def _load_json(self, path: Path) -> dict:
        if not path.exists():
            return {}
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return {}

    def _make_id(self, name: str, company: str) -> str:
        raw = f"{name}_{company}".lower().replace(" ", "_")
        return raw

    def _get_industry_pain_points(self, industry: str) -> list:
        if "interior" in industry.lower() or "design" in industry.lower():
            return [
                {"title": "Project Delay & Cost Overruns", "description": "Interior design firms face challenges with project timelines and budget management."},
                {"title": "Client Communication Overhead", "description": "Significant time spent on design presentations, revision cycles, and status updates."},
                {"title": "Lead Conversion Leakage", "description": "Enquiries from website, referrals, and social media fall through cracks."},
                {"title": "Vendor & Material Management", "description": "Coordinating with multiple vendors without centralized system."},
                {"title": "Cash Flow & Payment Tracking", "description": "Milestone-based payments across multiple projects."},
            ]
        elif "travel" in industry.lower():
            return [
                {"title": "Lead Generation", "description": "Dependence on paid ads and referrals."},
                {"title": "High Competition", "description": "Competing with established travel aggregators."},
                {"title": "Manual Customer Management", "description": "Multiple communication channels without centralization."},
                {"title": "Quote Preparation", "description": "Custom itineraries and pricing revisions."},
            ]
        elif "technology" in industry.lower():
            return [
                {"title": "Customer Onboarding Friction", "description": "Manual onboarding and support processes slow down user activation."},
                {"title": "Churn & Retention Tracking", "description": "No systematic way to spot at-risk accounts before they churn."},
                {"title": "Sales Pipeline Visibility", "description": "Deals tracked across spreadsheets and inboxes instead of a single system."},
                {"title": "Support Ticket Overload", "description": "Repetitive queries eat into engineering/support bandwidth."},
            ]
        elif "healthcare" in industry.lower():
            return [
                {"title": "Appointment Scheduling Chaos", "description": "Manual booking leads to no-shows and double-bookings."},
                {"title": "Patient Record Fragmentation", "description": "Records scattered across paper and disconnected systems."},
                {"title": "Follow-up & Recall Gaps", "description": "No automated reminders for follow-ups, refills, or checkups."},
                {"title": "Billing & Insurance Delays", "description": "Manual claims processing slows down cash flow."},
            ]
        elif "finance" in industry.lower():
            return [
                {"title": "Client Onboarding Compliance", "description": "KYC and documentation handled manually, slowing conversions."},
                {"title": "Lead Qualification", "description": "High enquiry volume with no systematic scoring of prospects."},
                {"title": "Portfolio/Policy Tracking", "description": "Client data and renewals tracked in spreadsheets."},
                {"title": "Cross-sell Visibility", "description": "No unified view of a client's products to identify upsell opportunities."},
            ]
        elif "marketing" in industry.lower():
            return [
                {"title": "Campaign ROI Tracking", "description": "Difficult to attribute revenue back to specific campaigns/channels."},
                {"title": "Client Reporting Overhead", "description": "Manual report creation for every client, every month."},
                {"title": "Lead Handoff Gaps", "description": "Leads generated for clients aren't tracked through to conversion."},
                {"title": "Resource/Project Load", "description": "Account and creative workload not visible across the team."},
            ]
        elif "restaurant" in industry.lower():
            return [
                {"title": "Table & Reservation Management", "description": "Manual booking leads to overbooking or empty tables."},
                {"title": "Order & Inventory Tracking", "description": "Stock and wastage tracked manually, hurting margins."},
                {"title": "Customer Retention", "description": "No loyalty or repeat-visit tracking system."},
                {"title": "Multi-channel Order Chaos", "description": "Dine-in, delivery apps, and phone orders managed separately."},
            ]
        elif "ecommerce" in industry.lower():
            return [
                {"title": "Cart Abandonment", "description": "No systematic recovery flow for incomplete purchases."},
                {"title": "Inventory & Order Sync", "description": "Stock levels out of sync across channels, causing overselling."},
                {"title": "Customer Support Load", "description": "Order status and return queries consume support bandwidth."},
                {"title": "Repeat Purchase Rate", "description": "Limited visibility into customer lifetime value and retention."},
            ]
        elif "education" in industry.lower():
            return [
                {"title": "Admissions & Enquiry Leakage", "description": "Prospective student enquiries fall through the cracks."},
                {"title": "Fee & Payment Tracking", "description": "Manual tracking of installments and dues across students."},
                {"title": "Attendance & Progress Tracking", "description": "No centralized system for tracking student performance."},
                {"title": "Parent/Student Communication", "description": "Updates sent through fragmented, ad-hoc channels."},
            ]
        else:
            return [
                {"title": "Lead Generation", "description": "Dependence on paid ads and referrals."},
                {"title": "High Competition", "description": "Competing with established players."},
                {"title": "Manual Customer Management", "description": "Multiple communication channels."},
                {"title": "Customer Follow-up", "description": "Tracking enquiries and conversions."},
            ]

    def _get_industry_growth_opps(self, industry: str) -> list:
        if "interior" in industry.lower() or "design" in industry.lower():
            return [
                {"title": "Project Management Platform", "description": "Track project stages, timelines, materials, contractors."},
                {"title": "CRM & Lead Management", "description": "Capture and convert enquiries systematically."},
                {"title": "Client Portal", "description": "Design approvals, progress tracking, payments."},
                {"title": "Proposal Automation", "description": "Generate professional proposals with cost breakdowns."},
                {"title": "Analytics Dashboard", "description": "Track project profitability and team utilization."},
            ]
        elif "travel" in industry.lower():
            return [
                {"title": "Travel CRM", "description": "Manage leads, follow-ups, quotations."},
                {"title": "Customer Portal", "description": "Self-service booking and itinerary management."},
                {"title": "Mobile App", "description": "Mobile presence for customers."},
                {"title": "Marketing Automation", "description": "Automated campaigns and follow-ups."},
            ]
        elif "technology" in industry.lower():
            return [
                {"title": "CRM & Sales Pipeline", "description": "Centralize deal tracking and forecasting."},
                {"title": "Customer Success Dashboard", "description": "Surface churn risk and usage trends proactively."},
                {"title": "Support Automation", "description": "Deflect repetitive tickets with self-service and workflows."},
            ]
        elif "healthcare" in industry.lower():
            return [
                {"title": "Appointment & Scheduling System", "description": "Online booking with automated reminders reduces no-shows."},
                {"title": "Patient Portal", "description": "Centralized records, history, and follow-up tracking."},
                {"title": "Billing Automation", "description": "Faster claims processing and payment tracking."},
            ]
        elif "finance" in industry.lower():
            return [
                {"title": "CRM & Client Lifecycle Platform", "description": "Track leads, onboarding, and renewals in one place."},
                {"title": "Client Portal", "description": "Self-service access to policies, portfolios, and documents."},
                {"title": "Compliance & Document Automation", "description": "Streamline KYC and paperwork."},
            ]
        elif "marketing" in industry.lower():
            return [
                {"title": "Client Reporting Dashboard", "description": "Automated, real-time campaign performance reports."},
                {"title": "Lead Attribution Platform", "description": "Track leads from campaign to conversion."},
                {"title": "Project & Resource Management", "description": "Visibility into account workload and deadlines."},
            ]
        elif "restaurant" in industry.lower():
            return [
                {"title": "Reservation & Table Management System", "description": "Reduce no-shows and optimize table turnover."},
                {"title": "Unified Order Management", "description": "Single dashboard for dine-in, delivery, and takeout."},
                {"title": "Loyalty & CRM Platform", "description": "Track repeat customers and automate offers."},
            ]
        elif "ecommerce" in industry.lower():
            return [
                {"title": "Cart Recovery Automation", "description": "Automated flows to recover abandoned carts."},
                {"title": "Inventory Sync Platform", "description": "Real-time stock sync across all sales channels."},
                {"title": "Customer Analytics Dashboard", "description": "Track lifetime value and repeat purchase behavior."},
            ]
        elif "education" in industry.lower():
            return [
                {"title": "Admissions CRM", "description": "Capture and nurture enquiries through to enrollment."},
                {"title": "Fee Management System", "description": "Automated invoicing, reminders, and payment tracking."},
                {"title": "Student & Parent Portal", "description": "Centralized attendance, progress, and communication."},
            ]
        else:
            return [
                {"title": "CRM System", "description": "Manage leads and customer data."},
                {"title": "Customer Portal", "description": "Self-service options."},
                {"title": "Analytics Dashboard", "description": "Business insights and reporting."},
            ]

    def _get_industry_competitors(self, industry: str) -> list:
        if "interior" in industry.lower() or "design" in industry.lower():
            return ["Livspace", "HomeLane", "Bonito Designs", "DesignCafe", "Local contractors"]
        elif "travel" in industry.lower():
            return ["MakeMyTrip", "Thomas Cook", "SOTC", "Yatra", "Cleartrip"]
        elif "technology" in industry.lower():
            return ["Freshworks", "Zoho", "HubSpot", "Local SaaS vendors"]
        elif "healthcare" in industry.lower():
            return ["Practo", "Apollo 24|7", "Local clinic chains"]
        elif "finance" in industry.lower():
            return ["Policybazaar", "Groww", "Paytm Money", "Local advisory firms"]
        elif "marketing" in industry.lower():
            return ["WATConsult", "Social Beat", "Local agencies"]
        elif "restaurant" in industry.lower():
            return ["Zomato/Swiggy-listed chains", "Local franchise brands"]
        elif "ecommerce" in industry.lower():
            return ["Amazon/Flipkart sellers", "Meesho", "Local D2C brands"]
        elif "education" in industry.lower():
            return ["BYJU'S", "Unacademy", "Local coaching institutes"]
        else:
            return []

    def _get_industry_questions(self, industry: str) -> dict:
        if "interior" in industry.lower() or "design" in industry.lower():
            return {
                "business": ["How many projects do you handle simultaneously?", "What is your average project value and timeline?"],
                "sales": ["How do you currently track enquiries?", "What is your lead-to-conversion rate?"],
                "operations": ["How do you manage project timelines?", "Do you use any software today?"],
                "technology": ["What tools are you currently using?", "If you could automate one process, what would it be?"],
            }
        elif "travel" in industry.lower():
            return {
                "business": ["What is your primary revenue stream?", "What percentage is repeat business?"],
                "sales": ["How do you manage enquiries?", "How long to prepare a quotation?"],
                "operations": ["Do you use any CRM today?", "Which process is most manual?"],
                "technology": ["What tech investment would have biggest impact?"],
            }
        elif "technology" in industry.lower():
            return {
                "business": ["What's your current MRR/ARR trend?", "What's your biggest blocker to scaling?"],
                "sales": ["How do you track your sales pipeline today?", "What's your average sales cycle length?"],
                "operations": ["How do you currently manage support tickets?", "What's your customer churn rate?"],
                "technology": ["What's your current tech stack?", "What would you automate first if you could?"],
            }
        elif "healthcare" in industry.lower():
            return {
                "business": ["How many patients do you see monthly?", "What's your primary revenue stream?"],
                "sales": ["How do new patients typically find you?", "How do you handle appointment scheduling today?"],
                "operations": ["How are patient records currently maintained?", "What's your no-show rate?"],
                "technology": ["Do you use any practice management software today?"],
            }
        elif "finance" in industry.lower():
            return {
                "business": ["What's your average client portfolio size?", "What's your primary revenue stream?"],
                "sales": ["How do you qualify and track leads today?", "What's your client acquisition cost?"],
                "operations": ["How is client documentation currently managed?", "How do you track renewals?"],
                "technology": ["What CRM or portfolio tools do you use today?"],
            }
        elif "marketing" in industry.lower():
            return {
                "business": ["How many active clients do you manage?", "What's your average client retainer size?"],
                "sales": ["How do you track leads generated for clients?"],
                "operations": ["How is campaign performance reported today?", "How is team workload tracked?"],
                "technology": ["What tools do you currently use for reporting?"],
            }
        elif "restaurant" in industry.lower():
            return {
                "business": ["How many covers do you average per day?", "What's your dine-in vs delivery split?"],
                "sales": ["How are reservations currently managed?"],
                "operations": ["How is inventory tracked today?", "What's your table turnover rate?"],
                "technology": ["Do you use a POS or reservation system today?"],
            }
        elif "ecommerce" in industry.lower():
            return {
                "business": ["What's your average order value?", "What's your monthly order volume?"],
                "sales": ["What's your cart abandonment rate?"],
                "operations": ["How is inventory synced across channels?", "What's your return rate?"],
                "technology": ["What platform do you currently sell on?"],
            }
        elif "education" in industry.lower():
            return {
                "business": ["How many students do you currently serve?", "What's your primary revenue stream?"],
                "sales": ["How do you track admission enquiries today?"],
                "operations": ["How are fees and attendance tracked today?"],
                "technology": ["Do you use any student management software today?"],
            }
        else:
            return {
                "business": ["What is your primary revenue stream?"],
                "sales": ["How do you manage enquiries?"],
                "operations": ["Do you use any CRM today?"],
                "technology": ["What tech investment would have biggest impact?"],
            }

    def _get_software_opportunity(self, industry: str, turnover: str) -> dict:
        if "interior" in industry.lower() or "design" in industry.lower():
            return {
                "total_estimate": "₹15-25 lakhs",
                "items": [
                    {"name": "CRM & Lead Management", "budget": "₹3-5 lakhs"},
                    {"name": "Project Management Platform", "budget": "₹5-8 lakhs"},
                    {"name": "Client Portal", "budget": "₹3-5 lakhs"},
                    {"name": "Proposal Tool", "budget": "₹2-3 lakhs"},
                    {"name": "Analytics Dashboard", "budget": "₹2-4 lakhs"},
                ],
            }
        elif "travel" in industry.lower():
            return {
                "total_estimate": "₹10-20 lakhs",
                "items": [
                    {"name": "CRM System", "budget": "₹3-5 lakhs"},
                    {"name": "Customer Portal", "budget": "₹5-8 lakhs"},
                    {"name": "Mobile App", "budget": "₹5-8 lakhs"},
                ],
            }
        elif "technology" in industry.lower():
            return {
                "total_estimate": "₹10-20 lakhs",
                "items": [
                    {"name": "CRM & Sales Pipeline", "budget": "₹3-5 lakhs"},
                    {"name": "Customer Success Dashboard", "budget": "₹4-6 lakhs"},
                    {"name": "Support Automation", "budget": "₹3-5 lakhs"},
                ],
            }
        elif "healthcare" in industry.lower():
            return {
                "total_estimate": "₹10-18 lakhs",
                "items": [
                    {"name": "Appointment & Scheduling System", "budget": "₹3-5 lakhs"},
                    {"name": "Patient Portal", "budget": "₹4-7 lakhs"},
                    {"name": "Billing Automation", "budget": "₹3-5 lakhs"},
                ],
            }
        elif "finance" in industry.lower():
            return {
                "total_estimate": "₹12-20 lakhs",
                "items": [
                    {"name": "CRM & Client Lifecycle Platform", "budget": "₹4-6 lakhs"},
                    {"name": "Client Portal", "budget": "₹4-7 lakhs"},
                    {"name": "Compliance Automation", "budget": "₹3-5 lakhs"},
                ],
            }
        elif "marketing" in industry.lower():
            return {
                "total_estimate": "₹8-15 lakhs",
                "items": [
                    {"name": "Client Reporting Dashboard", "budget": "₹3-5 lakhs"},
                    {"name": "Lead Attribution Platform", "budget": "₹3-5 lakhs"},
                    {"name": "Project Management Tool", "budget": "₹2-4 lakhs"},
                ],
            }
        elif "restaurant" in industry.lower():
            return {
                "total_estimate": "₹8-15 lakhs",
                "items": [
                    {"name": "Reservation & Table Management", "budget": "₹3-5 lakhs"},
                    {"name": "Unified Order Management", "budget": "₹3-5 lakhs"},
                    {"name": "Loyalty & CRM Platform", "budget": "₹2-4 lakhs"},
                ],
            }
        elif "ecommerce" in industry.lower():
            return {
                "total_estimate": "₹10-18 lakhs",
                "items": [
                    {"name": "Cart Recovery Automation", "budget": "₹2-4 lakhs"},
                    {"name": "Inventory Sync Platform", "budget": "₹4-6 lakhs"},
                    {"name": "Customer Analytics Dashboard", "budget": "₹3-5 lakhs"},
                ],
            }
        elif "education" in industry.lower():
            return {
                "total_estimate": "₹8-15 lakhs",
                "items": [
                    {"name": "Admissions CRM", "budget": "₹3-5 lakhs"},
                    {"name": "Fee Management System", "budget": "₹3-5 lakhs"},
                    {"name": "Student/Parent Portal", "budget": "₹2-4 lakhs"},
                ],
            }
        else:
            return {"total_estimate": "To be assessed", "items": []}

    def _get_positioning(self, industry: str, company: str) -> str:
        if "interior" in industry.lower() or "design" in industry.lower():
            return f"We help interior design firms grow by improving how they manage projects, convert leads, and deliver client experiences. We build custom digital platforms that automate workflows, improve client satisfaction, and give management better visibility into project profitability."
        elif "travel" in industry.lower():
            return f"We help travel companies grow by improving how they acquire, convert, and retain customers. We build custom digital platforms that automate workflows, improve customer experience, and give management better visibility into business performance."
        elif "technology" in industry.lower():
            return f"We help technology companies grow by improving how they acquire, onboard, and retain customers. We build custom platforms that automate support, surface churn risk early, and give leadership better visibility into the sales pipeline."
        elif "healthcare" in industry.lower():
            return f"We help healthcare providers grow by reducing no-shows, centralizing patient records, and speeding up billing. We build custom digital platforms that free up staff time and improve the patient experience."
        elif "finance" in industry.lower():
            return f"We help financial services firms grow by streamlining client onboarding, compliance, and portfolio tracking. We build custom platforms that improve client experience and give management clearer visibility into the business."
        elif "marketing" in industry.lower():
            return f"We help marketing agencies grow by giving them the systems to prove ROI, streamline reporting, and manage client workload without adding headcount."
        elif "restaurant" in industry.lower():
            return f"We help restaurants grow by reducing no-shows, unifying orders across channels, and building repeat customer relationships through better systems."
        elif "ecommerce" in industry.lower():
            return f"We help ecommerce businesses grow by recovering lost sales, syncing inventory across channels, and turning one-time buyers into repeat customers."
        elif "education" in industry.lower():
            return f"We help education businesses grow by converting more enquiries into admissions, automating fee collection, and keeping students and parents informed."
        else:
            return f"We help businesses grow by improving how they acquire, convert, and retain customers. We build custom digital platforms that automate workflows, improve customer experience, and give management better visibility into business performance."

    def _get_meeting_strategy(self, industry: str, company: str) -> str:
        if "interior" in industry.lower() or "design" in industry.lower():
            return f"Focus on project management tools, CRM implementation, client portal, and analytics dashboard. Show how technology gives competitive edge over firms like Livspace and HomeLane."
        elif "travel" in industry.lower():
            return f"Focus on CRM, customer portal, marketing automation, and analytics. Show how technology improves efficiency and customer experience."
        elif "technology" in industry.lower():
            return f"Focus on CRM/sales pipeline visibility, customer success tooling, and support automation. Show how better systems reduce churn and speed up the sales cycle."
        elif "healthcare" in industry.lower():
            return f"Focus on appointment scheduling, patient portal, and billing automation. Show how reducing no-shows and admin overhead frees up staff time."
        elif "finance" in industry.lower():
            return f"Focus on CRM, client portal, and compliance automation. Show how faster onboarding and clearer client visibility drives more business."
        elif "marketing" in industry.lower():
            return f"Focus on client reporting automation, lead attribution, and resource management. Show how proving ROI helps retain and grow client accounts."
        elif "restaurant" in industry.lower():
            return f"Focus on reservation management, unified order handling, and loyalty tracking. Show how reducing no-shows and increasing repeat visits improves margins."
        elif "ecommerce" in industry.lower():
            return f"Focus on cart recovery, inventory sync, and customer analytics. Show how recovering lost sales and improving retention directly grows revenue."
        elif "education" in industry.lower():
            return f"Focus on admissions CRM, fee automation, and communication tools. Show how converting more enquiries and reducing admin work drives growth."
        else:
            return f"Focus on CRM, workflow automation, and analytics. Show how technology improves efficiency and customer experience."

    def _get_talking_points(self, industry: str) -> list:
        if "interior" in industry.lower() or "design" in industry.lower():
            return [
                "Project management tools reduce delays and improve client satisfaction",
                "CRM captures and converts more leads from website and referrals",
                "Client portal for design approvals and progress tracking",
                "Analytics dashboard tracks project profitability",
            ]
        elif "travel" in industry.lower():
            return [
                "CRM increases enquiry-to-conversion rate",
                "Automation reduces manual workflow overhead",
                "Digital platforms improve customer experience",
                "Analytics understand marketing ROI",
            ]
        elif "technology" in industry.lower():
            return [
                "CRM gives full visibility into the sales pipeline",
                "Customer success dashboard flags churn risk before it happens",
                "Support automation reduces ticket load on your team",
            ]
        elif "healthcare" in industry.lower():
            return [
                "Automated scheduling reduces no-shows",
                "Patient portal centralizes records and follow-ups",
                "Billing automation speeds up cash flow",
            ]
        elif "finance" in industry.lower():
            return [
                "CRM streamlines client onboarding and renewals",
                "Client portal improves the client experience",
                "Compliance automation reduces manual paperwork",
            ]
        elif "marketing" in industry.lower():
            return [
                "Automated reporting saves hours every month",
                "Lead attribution proves campaign ROI to clients",
                "Resource management balances team workload",
            ]
        elif "restaurant" in industry.lower():
            return [
                "Reservation system reduces no-shows and boosts table turnover",
                "Unified order management simplifies multi-channel operations",
                "Loyalty tracking increases repeat visits",
            ]
        elif "ecommerce" in industry.lower():
            return [
                "Cart recovery automation wins back lost sales",
                "Inventory sync prevents overselling across channels",
                "Customer analytics identify your best repeat buyers",
            ]
        elif "education" in industry.lower():
            return [
                "Admissions CRM captures every enquiry",
                "Fee automation reduces manual follow-up",
                "Student portal keeps parents informed and engaged",
            ]
        else:
            return [
                "CRM increases enquiry-to-conversion rate",
                "Automation reduces manual workflow overhead",
                "Analytics improve business visibility",
            ]

    def _parse_turnover_lakhs(self, turnover: str) -> float:
        if not turnover:
            return 0
        turnover = turnover.upper().replace(" ", "")
        # Handle range formats like "₹5CR-₹10CR" — take first value
        if "-" in turnover:
            turnover = turnover.split("-")[0]
        try:
            if "CR" in turnover:
                num = float(turnover.replace("CR", "").replace("₹", "").replace(",", ""))
                return num * 100
            elif "L" in turnover or "LAKH" in turnover:
                num = float(turnover.replace("L", "").replace("LAKH", "").replace("LAKHS", "").replace("₹", "").replace(",", ""))
                return num
            else:
                num = float(turnover.replace("₹", "").replace(",", ""))
                return num / 100000 if num > 100000 else num
        except (ValueError, TypeError):
            return 0

    def _is_b2b_industry(self, industry: str) -> bool:
        b2b_keywords = ["interior", "design", "construction", "manufacturing",
                        "consulting", "architecture", "real estate", "industrial",
                        "engineering", "b2b", "enterprise"]
        return any(kw in industry.lower() for kw in b2b_keywords)

    def _is_b2c_industry(self, industry: str) -> bool:
        b2c_keywords = ["ecommerce", "retail", "restaurant", "travel", "hospitality",
                        "fitness", "beauty", "fashion", "food", "consumer", "b2c"]
        return any(kw in industry.lower() for kw in b2c_keywords)

    def _build_company_context(self, ocr: dict, website: dict) -> str:
        parts = []
        company = ocr.get("company_name", "")
        if company:
            parts.append(f"Company: {company}")
        industry = website.get("industry", "").replace("_", " ")
        if industry:
            parts.append(f"Industry: {industry}")
        location = website.get("location", "")
        if location:
            parts.append(f"Location: {location}")
        turnover = ocr.get("turnover", "")
        if turnover:
            parts.append(f"Annual Turnover: {turnover}")
        model = ocr.get("business_model", "")
        if model:
            parts.append(f"Business Model: {model}")
        about = website.get("about_us", "")
        if about:
            parts.append(f"About: {about[:500]}")
        services = website.get("services", [])
        if services:
            parts.append(f"Services: {', '.join(services[:8])}")
        team = website.get("team", [])
        if team:
            parts.append(f"Team size: ~{len(team)} members listed")
        return "\n".join(parts)

    def _llm_generate_pain_points(self, context: str) -> list:
        prompt = f"""Given this company profile:
{context}

Generate 3-5 specific pain points this company likely faces. Focus on operational, sales, and technology challenges.
Return ONLY a JSON array like: [{{"title": "...", "description": "..."}}]
No other text. Valid JSON only."""
        response = self.ollama.generate(prompt, model="lead-terminal")
        return self._parse_json_array(response, [
            {"title": "Lead Generation", "description": "Dependence on paid ads and referrals."},
            {"title": "Manual Customer Management", "description": "Multiple communication channels."},
        ])

    def _llm_generate_growth_opps(self, context: str) -> list:
        prompt = f"""Given this company profile:
{context}

Generate 3-5 specific growth opportunities through digital solutions (CRM, portals, automation, analytics).
Return ONLY a JSON array like: [{{"title": "...", "description": "..."}}]
No other text. Valid JSON only."""
        response = self.ollama.generate(prompt, model="lead-terminal")
        return self._parse_json_array(response, [
            {"title": "CRM System", "description": "Manage leads and customer data."},
            {"title": "Analytics Dashboard", "description": "Business insights and reporting."},
        ])

    def _llm_generate_competitors(self, context: str) -> list:
        prompt = f"""Given this company profile:
{context}

List 5 real competitors or competing companies in the same industry in India.
Return ONLY a JSON array of strings like: ["Company A", "Company B", ...]
No other text. Valid JSON only."""
        response = self.ollama.generate(prompt, model="lead-terminal")
        result = self._parse_json_array(response, [])
        if isinstance(result, list) and result:
            return [c if isinstance(c, str) else str(c) for c in result[:5]]
        return []

    def _llm_generate_positioning(self, context: str) -> str:
        prompt = f"""Given this company profile:
{context}

Write one concise positioning statement (2-3 sentences) for a digital agency pitching to this company.
Focus on how technology can solve their specific challenges. Be direct and specific.
Return ONLY the positioning statement text, no labels or formatting."""
        response = self.ollama.generate(prompt, model="lead-terminal")
        return response.strip() if response else self._get_positioning("", context.split("\n")[0].replace("Company: ", ""))

    def _llm_generate_meeting_strategy(self, context: str) -> str:
        prompt = f"""Given this company profile:
{context}

Write a concise meeting strategy (3-5 bullet points) for a sales meeting with this company.
Include: goal, key topics to discuss, likely objections, and next steps.
Return ONLY the strategy text, no labels."""
        response = self.ollama.generate(prompt, model="lead-terminal")
        return response.strip() if response else self._get_meeting_strategy("", context.split("\n")[0].replace("Company: ", ""))

    def _llm_generate_talking_points(self, context: str) -> list:
        prompt = f"""Given this company profile:
{context}

Generate 4 key talking points for a sales meeting. Each should be one sentence.
Return ONLY a JSON array of strings like: ["Point 1", "Point 2", ...]
No other text. Valid JSON only."""
        response = self.ollama.generate(prompt, model="lead-terminal")
        result = self._parse_json_array(response, [])
        if isinstance(result, list) and result:
            return [str(p) for p in result[:4]]
        return self._get_talking_points("")

    def _llm_generate_discovery_questions(self, context: str) -> dict:
        prompt = f"""Given this company profile:
{context}

Generate 8 discovery questions (2 per category) for a sales meeting.
Return ONLY a JSON object like: {{"business": ["Q1", "Q2"], "sales": ["Q1", "Q2"], "operations": ["Q1", "Q2"], "technology": ["Q1", "Q2"]}}
No other text. Valid JSON only."""
        response = self.ollama.generate(prompt, model="lead-terminal")
        return self._parse_json_object(response, self._get_industry_questions(""))

    def _llm_generate_software_opp(self, context: str) -> dict:
        prompt = f"""Given this company profile:
{context}

Estimate the software project opportunity. Consider what digital solutions they need.
Return ONLY a JSON object like: {{"total_estimate": "₹X-Y lakhs", "items": [{{"name": "Project Name", "budget": "₹X lakhs"}}]}}
No other text. Valid JSON only."""
        response = self.ollama.generate(prompt, model="lead-terminal")
        return self._parse_json_object(response, {"total_estimate": "To be assessed", "items": []})

    def _parse_json_array(self, text: str, fallback: list) -> list:
        if not text:
            return fallback
        text = text.strip()
        if "```json" in text:
            text = text.split("```json")[1].split("```")[0].strip()
        elif "```" in text:
            text = text.split("```")[1].split("```")[0].strip()
        try:
            result = json.loads(text)
            if isinstance(result, list):
                return result
        except (json.JSONDecodeError, ValueError):
            pass
        for line in text.split("\n"):
            line = line.strip()
            if line.startswith("["):
                try:
                    result = json.loads(line)
                    if isinstance(result, list):
                        return result
                except (json.JSONDecodeError, ValueError):
                    continue
        return fallback

    def _parse_json_object(self, text: str, fallback: dict) -> dict:
        if not text:
            return fallback
        text = text.strip()
        if "```json" in text:
            text = text.split("```json")[1].split("```")[0].strip()
        elif "```" in text:
            text = text.split("```")[1].split("```")[0].strip()
        try:
            result = json.loads(text)
            if isinstance(result, dict):
                return result
        except (json.JSONDecodeError, ValueError):
            pass
        for line in text.split("\n"):
            line = line.strip()
            if line.startswith("{"):
                try:
                    result = json.loads(line)
                    if isinstance(result, dict):
                        return result
                except (json.JSONDecodeError, ValueError):
                    continue
        return fallback

    def _recommend_verticals(self, ocr_data: dict, website_data: dict) -> dict:
        industry = website_data.get("industry", "")
        location = website_data.get("location", "")
        turnover_str = ocr_data.get("turnover", "")
        business_model = ocr_data.get("business_model", "")
        company = ocr_data.get("company_name", "")

        turnover_lakhs = self._parse_turnover_lakhs(turnover_str)
        is_b2b = self._is_b2b_industry(industry)
        is_b2c = self._is_b2c_industry(industry)

        devshop = {"recommended": True, "reason": "", "budget": ""}
        cold = {"recommended": False, "reason": "", "affordable": False}
        hot = {"recommended": False, "reason": "", "affordable": False}
        reasons = []
        score = 0

        if turnover_lakhs >= 100:
            score += 4
            reasons.append(f"Strong turnover ({turnover_str}) — can afford all verticals")
            cold["affordable"] = True
            hot["affordable"] = True
        elif turnover_lakhs >= 50:
            score += 2
            reasons.append(f"Moderate turnover ({turnover_str}) — can likely afford lead gen")
            cold["affordable"] = True
            hot["affordable"] = True
        elif turnover_lakhs >= 30:
            score += 1
            reasons.append(f"Lower turnover ({turnover_str}) — limited lead gen budget")
        else:
            reasons.append(f"Turnover unclear or low ({turnover_str}) — DevShop focus")

        if is_b2b:
            score += 2
            reasons.append("B2B company — Cold email well-suited")
            cold["recommended"] = cold["affordable"]
            cold["reason"] = "B2B target audience reachable via email"
        elif is_b2c:
            score += 2
            reasons.append("B2C company — Hot social campaigns well-suited")
            hot["recommended"] = hot["affordable"]
            hot["reason"] = "B2C audience on Meta/LinkedIn"
        else:
            reasons.append("Industry unclear — assess B2B/B2C fit in meeting")

        tier1_cities = ["mumbai", "delhi", "bangalore", "bengaluru", "pune",
                        "hyderabad", "chennai", "kolkata", "gurgaon", "noida"]
        if any(city in location.lower() for city in tier1_cities):
            score += 1
            reasons.append(f"Tier-1 city ({location}) — higher ticket potential")

        if "interior" in industry.lower() or "design" in industry.lower():
            score += 1
            reasons.append("Interior design — Construction Management software opportunity")
            devshop["budget"] = "₹15-25 lakhs"

        if is_b2b and cold["affordable"] and cold["recommended"]:
            cold["reason"] = "B2B + affordable — recommend Cold email lead gen"
        elif is_b2b and cold["affordable"]:
            cold["recommended"] = True
            cold["reason"] = "B2B — Cold email recommended"
        elif is_b2c and hot["affordable"] and hot["recommended"]:
            hot["reason"] = "B2C + affordable — recommend Hot social campaigns"
        elif is_b2c and hot["affordable"]:
            hot["recommended"] = True
            hot["reason"] = "B2C — Hot social recommended"

        if score >= 6:
            confidence = "High"
        elif score >= 4:
            confidence = "Medium"
        else:
            confidence = "Low"

        primary = "DevShop"
        secondary = []
        if cold["recommended"]:
            secondary.append("Cold")
        if hot["recommended"]:
            secondary.append("Hot")
        if cold["recommended"] and hot["recommended"]:
            primary = "Cold"
            secondary = ["Hot", "DevShop"]
        elif cold["recommended"]:
            primary = "Cold"
            secondary = ["DevShop"]
        elif hot["recommended"]:
            primary = "Hot"
            secondary = ["DevShop"]

        return {
            "primary_vertical": primary,
            "secondary_verticals": secondary,
            "confidence": confidence,
            "confidence_score": score,
            "reasons": reasons,
            "devshop": devshop,
            "cold": cold,
            "hot": hot,
        }

    def recompute_recommendation(self, lead_data: dict, outcome: str = "") -> dict:
        """Re-run vertical recommendation for an already-ingested lead,
        optionally factoring in a recorded meeting outcome (won/lost/no_show).
        This is opt-in and manually triggered — it does not run automatically
        at ingestion or on stage changes."""
        l = lead_data.get("lead", {})
        cp = lead_data.get("company_profile", {})
        ocr_data = {
            "turnover": l.get("turnover", ""),
            "business_model": l.get("business_model", ""),
            "company_name": l.get("company", ""),
        }
        website_data = {
            "industry": cp.get("industry", ""),
            "location": cp.get("location", ""),
        }
        recommendation = self._recommend_verticals(ocr_data, website_data)

        adjustment = self.OUTCOME_SCORE_ADJUSTMENT.get(outcome, 0)
        if adjustment:
            score = max(0, recommendation["confidence_score"] + adjustment)
            recommendation["confidence_score"] = score
            recommendation["confidence"] = "High" if score >= 6 else "Medium" if score >= 4 else "Low"
            recommendation["reasons"].append(f"Meeting outcome '{outcome}' adjusted confidence score by {adjustment:+d}")

        return recommendation


if __name__ == "__main__":
    builder = DatasetBuilder()
    builder.build()
