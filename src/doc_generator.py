from docx import Document
from docx.shared import Pt, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH
from pathlib import Path
from datetime import datetime


class DocGenerator:
    def __init__(self, template_path: str = None):
        self.template_path = template_path

    def generate(self, data: dict, founder_linkedin: dict, company_linkedin: dict, website_data: dict, output_path: str):
        if self.template_path and Path(self.template_path).exists():
            doc = Document(self.template_path)
            for para in doc.paragraphs:
                para._element.getparent().remove(para._element)
        else:
            doc = Document()

        self._add_contact_info(doc, data)
        self._add_executive_brief(doc, data, website_data)
        self._add_founder_profile(doc, data, founder_linkedin, website_data)
        self._add_company_background(doc, data, company_linkedin, website_data)
        self._add_what_they_offer(doc, website_data)
        self._add_target_customers(doc, website_data)
        self._add_business_model(doc, data)
        self._add_industry_pain_points(doc, data, website_data)
        self._add_growth_opportunities(doc, data, website_data)
        self._add_competitor_context(doc, data, website_data)
        self._add_discovery_questions(doc, data, website_data)
        self._add_software_opportunity(doc, data, website_data)
        self._add_positioning(doc, data, website_data)
        self._add_overall_assessment(doc, data, website_data)
        self._add_meeting_strategy(doc, data, website_data)

        doc.save(output_path)

    def _add_contact_info(self, doc: Document, data: dict):
        doc.add_heading("Contact Information (From WhatsApp)", level=1)

        fields = [
            ("Founder Name", data.get("name", "")),
            ("Phone", data.get("number", "")),
            ("Email", data.get("email", "")),
            ("Company Name", data.get("company_name", "")),
            ("Website", data.get("website", "")),
            ("Business Model", data.get("business_model", "")),
            ("Turnover", data.get("turnover", "")),
            ("Lead Generation Methods", data.get("methods", "")),
            ("Meeting Time", data.get("meeting_time", "")),
        ]

        for label, value in fields:
            if value:
                p = doc.add_paragraph()
                p.add_run(f"{label}: ").bold = True
                p.add_run(value)

        doc.add_paragraph("")

    def _add_executive_brief(self, doc: Document, data: dict, website: dict):
        doc.add_heading("Executive Brief", level=1)

        company_name = data.get("company_name", "Unknown Company")
        website_url = data.get("website", "")
        industry = website.get("industry", "").replace("_", " ").title()
        description = website.get("description", "")
        services = website.get("services", [])

        p = doc.add_paragraph()
        p.add_run(f"{company_name}").bold = True
        if website_url:
            p.add_run(f" — {website_url}")

        if industry:
            p = doc.add_paragraph()
            p.add_run("Industry: ").bold = True
            p.add_run(industry)

        if description:
            doc.add_paragraph(description[:500])

        if services:
            doc.add_paragraph("")
            p = doc.add_paragraph()
            p.add_run("Core Services:").bold = True
            for s in services[:6]:
                doc.add_paragraph(s, style="List Paragraph")

        doc.add_paragraph("")

    def _add_founder_profile(self, doc: Document, data: dict, founder_linkedin: dict, website: dict):
        doc.add_heading("Founder Profile", level=1)

        name = data.get("name", "")
        designation = ""
        linkedin_url = ""
        about = ""

        if founder_linkedin:
            name = founder_linkedin.get("name", "") or name
            designation = founder_linkedin.get("designation", "")
            linkedin_url = founder_linkedin.get("linkedin_url", "")
            about = founder_linkedin.get("about", "")

        if not name and website:
            team = website.get("team", [])
            if team:
                founder = team[0]
                name = founder.get("name", "")
                designation = founder.get("designation", "")
                social = founder.get("social", {})
                if not linkedin_url:
                    linkedin_url = social.get("linkedin", "")

        if name:
            p = doc.add_paragraph()
            p.add_run("Name: ").bold = True
            p.add_run(name)

        if designation:
            p = doc.add_paragraph()
            p.add_run("Designation: ").bold = True
            p.add_run(designation)

        p = doc.add_paragraph()
        p.add_run("Company: ").bold = True
        p.add_run(data.get("company_name", ""))

        if linkedin_url:
            p = doc.add_paragraph()
            p.add_run("LinkedIn: ").bold = True
            p.add_run(linkedin_url)

        if about:
            doc.add_paragraph("")
            doc.add_paragraph("About:", style="Body Text")
            doc.add_paragraph(about[:500], style="Body Text")

        doc.add_paragraph("")

    def _add_company_background(self, doc: Document, data: dict, company_linkedin: dict, website: dict):
        doc.add_heading("Company Background", level=1)

        about = website.get("about_us", "") or company_linkedin.get("about", "")
        if about:
            doc.add_paragraph(about[:800], style="Body Text")

        location = website.get("location", "") or company_linkedin.get("location", "")
        company_size = website.get("company_size", "") or company_linkedin.get("company_size", "")
        founded = website.get("founded", "") or company_linkedin.get("founded", "")
        industry = website.get("industry", "").replace("_", " ").title()

        details = []
        if location:
            details.append(f"Location: {location}")
        if company_size:
            details.append(f"Company Size: {company_size}")
        if founded:
            details.append(f"Founded: {founded}")
        if industry:
            details.append(f"Industry: {industry}")

        if details:
            doc.add_paragraph("")
            p = doc.add_paragraph()
            p.add_run("Key Details:").bold = True
            for d in details:
                doc.add_paragraph(d, style="List Paragraph")

        doc.add_paragraph("")

    def _add_what_they_offer(self, doc: Document, website: dict):
        doc.add_heading("What They Offer", level=1)

        services = website.get("services", [])
        if services:
            doc.add_paragraph("Based on their website, the business provides:", style="Body Text")
            for service in services[:8]:
                doc.add_paragraph(service, style="List Paragraph")

        about = website.get("about_us", "")
        if about:
            doc.add_paragraph("")
            p = doc.add_paragraph()
            p.add_run("About:").bold = True
            doc.add_paragraph(about[:600], style="Body Text")

        testimonials = website.get("testimonials", [])
        if testimonials:
            doc.add_paragraph("")
            p = doc.add_paragraph()
            p.add_run("Client Testimonials:").bold = True
            for testimonial in testimonials[:3]:
                doc.add_paragraph(f'"{testimonial[:200]}"', style="List Paragraph")

        doc.add_paragraph("")

    def _add_target_customers(self, doc: Document, website: dict):
        doc.add_heading("Target Customers", level=1)

        customers = website.get("target_customers", [])
        if customers:
            doc.add_paragraph("Their likely customer segments include:", style="Body Text")
            for customer in customers[:7]:
                doc.add_paragraph(customer, style="List Paragraph")
        else:
            doc.add_paragraph("Customer segments to be identified during the meeting.", style="Body Text")

        doc.add_paragraph("")

    def _add_business_model(self, doc: Document, data: dict):
        doc.add_heading("Business Model", level=1)

        business_model = data.get("business_model", "")
        turnover = data.get("turnover", "")
        methods = data.get("methods", "")

        if business_model:
            p = doc.add_paragraph()
            p.add_run("Business Type: ").bold = True
            p.add_run(business_model)

        if turnover:
            p = doc.add_paragraph()
            p.add_run("Turnover Range: ").bold = True
            p.add_run(turnover)

        if methods:
            p = doc.add_paragraph()
            p.add_run("Lead Generation: ").bold = True
            p.add_run(methods)

        doc.add_paragraph("")

    def _add_industry_pain_points(self, doc: Document, data: dict, website: dict):
        doc.add_heading("Biggest Business Pain Points", level=1)

        industry = website.get("industry", "")
        company_name = data.get("company_name", "the company")

        if "interior" in industry.lower() or "design" in industry.lower():
            pain_points = [
                {
                    "title": "Project Delay & Cost Overruns",
                    "description": f"{company_name} likely faces challenges with project timelines and budget management — common in interior design where material procurement, client changes, and contractor coordination cause delays.",
                },
                {
                    "title": "Client Communication Overhead",
                    "description": "Interior designers spend significant time on design presentations, revision cycles, and status updates. Multiple WhatsApp/email threads per project create confusion.",
                },
                {
                    "title": "Lead Conversion Leakage",
                    "description": "Enquiries from website, referrals, and social media often fall through the cracks without a systematic follow-up process.",
                },
                {
                    "title": "Vendor & Material Management",
                    "description": "Coordinating with multiple vendors for furniture, fixtures, and materials without a centralized system leads to procurement delays.",
                },
                {
                    "title": "Cash Flow & Payment Tracking",
                    "description": "Milestone-based payments across multiple projects make it hard to track receivables and manage cash flow.",
                },
            ]
        elif "travel" in industry.lower():
            pain_points = [
                {
                    "title": "Lead Generation",
                    "description": "Dependence on paid ads and referrals",
                    "subpoints": ["Facebook Ads", "Instagram", "Google Ads", "Referrals", "Organic search"],
                },
                {
                    "title": "High Competition",
                    "description": "Competing with MakeMyTrip, Thomas Cook, SOTC, Yatra, Cleartrip, and local travel agencies",
                },
                {
                    "title": "Manual Customer Management",
                    "description": "Enquiries arrive through WhatsApp, Facebook, Instagram, Phone calls",
                },
                {
                    "title": "Quote & Itinerary Preparation",
                    "description": "Custom itineraries, hotel options, pricing revisions, multiple customer interactions",
                },
            ]
        else:
            pain_points = [
                {"title": "Lead Generation", "description": "Dependence on paid ads and referrals"},
                {"title": "High Competition", "description": "Competing with established players in the market"},
                {"title": "Manual Customer Management", "description": "Multiple communication channels without centralization"},
                {"title": "Customer Follow-up", "description": "Tracking enquiries and conversions manually"},
                {"title": "Operational Efficiency", "description": "Manual processes consuming team bandwidth"},
            ]

        for point in pain_points:
            p = doc.add_paragraph()
            p.add_run(point["title"]).bold = True
            doc.add_paragraph(point["description"], style="Body Text")
            if point.get("subpoints"):
                for sub in point["subpoints"]:
                    doc.add_paragraph(sub, style="List Paragraph")
            doc.add_paragraph("")

    def _add_growth_opportunities(self, doc: Document, data: dict, website: dict):
        doc.add_heading("Growth Opportunities", level=1)

        industry = website.get("industry", "")
        company_name = data.get("company_name", "the company")

        if "interior" in industry.lower() or "design" in industry.lower():
            opportunities = [
                {
                    "title": "Project Management Platform",
                    "description": "Centralized system to track project stages, timelines, material orders, and contractor assignments. Reduces delays and improves client confidence.",
                },
                {
                    "title": "CRM & Lead Management",
                    "description": "Track all enquiries from website, referrals, and social media. Automate follow-ups and convert more leads into projects.",
                },
                {
                    "title": "Client Portal & Design Approvals",
                    "description": "Let clients view 3D renders, approve designs, track project progress, and make payments — all in one place.",
                },
                {
                    "title": "Proposal & Quotation Automation",
                    "description": "Generate professional proposals with cost breakdowns in minutes instead of hours. Reduce turnaround time for new enquiries.",
                },
                {
                    "title": "Vendor Management System",
                    "description": "Centralize vendor contacts, track orders, compare prices, and manage procurement efficiently.",
                },
                {
                    "title": "Business Analytics Dashboard",
                    "description": "Track project profitability, lead conversion rates, team utilization, and revenue by project type.",
                },
            ]
        elif "travel" in industry.lower():
            opportunities = [
                {
                    "title": "Travel CRM",
                    "description": "Manage leads, follow-ups, quotations, itineraries, payments, customer history",
                },
                {
                    "title": "Customer Portal",
                    "description": "View itineraries, download vouchers, make payments, upload documents, track booking status",
                },
                {
                    "title": "Mobile App",
                    "description": "Browse packages, book trips, receive travel updates, access support, store travel documents",
                },
                {
                    "title": "Marketing Automation",
                    "description": "Follow-up messages, abandoned enquiry reminders, festival campaigns, birthday offers, referral campaigns",
                },
                {
                    "title": "Business Analytics Dashboard",
                    "description": "Lead sources, conversion rates, revenue by destination, seasonal demand, customer lifetime value",
                },
            ]
        else:
            opportunities = [
                {"title": "CRM System", "description": "Manage leads, follow-ups, customer data"},
                {"title": "Customer Portal", "description": "Self-service options for customers"},
                {"title": "Mobile App", "description": "Mobile presence and accessibility"},
                {"title": "Marketing Automation", "description": "Automated campaigns and follow-ups"},
                {"title": "Analytics Dashboard", "description": "Business insights and reporting"},
            ]

        for opp in opportunities:
            p = doc.add_paragraph()
            p.add_run(opp["title"]).bold = True
            doc.add_paragraph(opp["description"], style="Body Text")
            if opp.get("subpoints"):
                for sub in opp["subpoints"]:
                    doc.add_paragraph(sub, style="List Paragraph")
            doc.add_paragraph("")

    def _add_competitor_context(self, doc: Document, data: dict, website: dict):
        doc.add_heading("Competitor Context", level=1)

        industry = website.get("industry", "")
        company_name = data.get("company_name", "the company")

        if "interior" in industry.lower() or "design" in industry.lower():
            doc.add_paragraph(f"{company_name} operates in the interior design and contracting space. Key competitors include:", style="Body Text")
            competitors = [
                "Livspace — End-to-end interior design platform with technology-driven project management",
                "HomeLane — Tech-enabled home interior solutions with fixed pricing",
                "Bonito Designs — Premium interior design firm with strong digital presence",
                "DesignCafe — Modern interior design with modular solutions",
                "Local contractors — Fragmented market with price competition",
            ]
            for c in competitors:
                doc.add_paragraph(c, style="List Paragraph")

            doc.add_paragraph("")
            p = doc.add_paragraph()
            p.add_run("Competitive Advantage: ").bold = True
            p.add_run(f"{company_name} differentiates through turnkey execution capabilities. Technology adoption (CRM, project management, client portal) would strengthen their competitive position significantly.")
        elif "travel" in industry.lower():
            doc.add_paragraph("Key competitors in the travel industry:", style="Body Text")
            competitors = [
                "MakeMyTrip — Market leader with extensive inventory",
                "Thomas Cook — Established brand with offline presence",
                "SOTC — Strong corporate travel segment",
                "Yatra — Competitive pricing and offers",
                "Cleartrip — Tech-forward approach",
                "Local travel agencies — Price competition",
            ]
            for c in competitors:
                doc.add_paragraph(c, style="List Paragraph")
        else:
            doc.add_paragraph("Competitor analysis to be conducted based on specific market positioning.", style="Body Text")

        doc.add_paragraph("")

    def _add_discovery_questions(self, doc: Document, data: dict, website: dict):
        doc.add_heading("Discovery Questions", level=1)

        industry = website.get("industry", "")
        company_name = data.get("company_name", "the company")

        if "interior" in industry.lower() or "design" in industry.lower():
            doc.add_heading("Business", level=3)
            doc.add_paragraph("How many projects do you typically handle simultaneously?", style="List Paragraph")
            doc.add_paragraph("What is your average project value and timeline?", style="List Paragraph")
            doc.add_paragraph("What percentage of your business comes from repeat clients or referrals?", style="List Paragraph")

            doc.add_heading("Sales & Enquiries", level=3)
            doc.add_paragraph("How do you currently track and manage incoming enquiries?", style="List Paragraph")
            doc.add_paragraph("What is your lead-to-conversion rate today?", style="List Paragraph")
            doc.add_paragraph("How do you handle design presentations and client approvals?", style="List Paragraph")

            doc.add_heading("Operations", level=3)
            doc.add_paragraph("How do you currently manage project timelines and contractor coordination?", style="List Paragraph")
            doc.add_paragraph("Do you use any software for project management today?", style="List Paragraph")
            doc.add_paragraph("How do you track material orders and vendor payments?", style="List Paragraph")

            doc.add_heading("Technology", level=3)
            doc.add_paragraph("What tools are you currently using to run the business?", style="List Paragraph")
            doc.add_paragraph("If you could automate one process, what would it be?", style="List Paragraph")
            doc.add_paragraph("How do you share project updates with clients today?", style="List Paragraph")
        elif "travel" in industry.lower():
            doc.add_heading("Business", level=3)
            doc.add_paragraph("What is your primary revenue stream today?", style="List Paragraph")
            doc.add_paragraph("What percentage of your business comes from repeat customers?", style="List Paragraph")

            doc.add_heading("Sales", level=3)
            doc.add_paragraph("How do you currently manage enquiries?", style="List Paragraph")
            doc.add_paragraph("How long does it typically take to prepare a quotation?", style="List Paragraph")

            doc.add_heading("Operations", level=3)
            doc.add_paragraph("Do you use any CRM or management system today?", style="List Paragraph")
            doc.add_paragraph("Which process consumes the most manual effort?", style="List Paragraph")

            doc.add_heading("Growth", level=3)
            doc.add_paragraph("Is your focus on increasing customer volume or expanding offerings?", style="List Paragraph")
            doc.add_paragraph("What technology investment would have the biggest impact on your business over the next 12 months?", style="List Paragraph")
        else:
            doc.add_heading("Business", level=3)
            doc.add_paragraph("What is your primary revenue stream today?", style="List Paragraph")
            doc.add_paragraph("What percentage of your business comes from repeat customers?", style="List Paragraph")

            doc.add_heading("Sales", level=3)
            doc.add_paragraph("How do you currently manage enquiries?", style="List Paragraph")
            doc.add_paragraph("How long does it typically take to prepare a quotation?", style="List Paragraph")

            doc.add_heading("Operations", level=3)
            doc.add_paragraph("Do you use any CRM or management system today?", style="List Paragraph")
            doc.add_paragraph("Which process consumes the most manual effort?", style="List Paragraph")

            doc.add_heading("Growth", level=3)
            doc.add_paragraph("Is your focus on increasing customer volume or expanding offerings?", style="List Paragraph")
            doc.add_paragraph("What technology investment would have the biggest impact on your business over the next 12 months?", style="List Paragraph")

        doc.add_paragraph("")

    def _add_software_opportunity(self, doc: Document, data: dict, website: dict):
        doc.add_heading("Estimated Software Opportunity", level=1)

        industry = website.get("industry", "")
        turnover = data.get("turnover", "")

        if "interior" in industry.lower() or "design" in industry.lower():
            doc.add_paragraph("For an interior design and contracting company, the key software opportunities are:", style="Body Text")

            opportunities = [
                ("CRM & Lead Management System", "₹3-5 lakhs", "Track enquiries, automate follow-ups, manage pipeline"),
                ("Project Management Platform", "₹5-8 lakhs", "Track timelines, materials, contractors, milestones"),
                ("Client Portal", "₹3-5 lakhs", "Design approvals, progress tracking, payments"),
                ("Proposal & Quotation Tool", "₹2-3 lakhs", "Generate cost breakdowns, track conversions"),
                ("Business Analytics Dashboard", "₹2-4 lakhs", "Revenue tracking, project profitability, team utilization"),
            ]

            for name, budget, scope in opportunities:
                p = doc.add_paragraph()
                p.add_run(f"{name}").bold = True
                p.add_run(f" — {budget} ({scope})")

            doc.add_paragraph("")
            p = doc.add_paragraph()
            p.add_run("Total estimated opportunity: ₹15-25 lakhs ").bold = True
            p.add_run("for a comprehensive digital transformation package.")
        elif "travel" in industry.lower():
            doc.add_paragraph("For a travel company, the key software opportunities are:", style="Body Text")
            doc.add_paragraph("CRM System — Manage leads, follow-ups, quotations", style="List Paragraph")
            doc.add_paragraph("Customer Portal — Self-service booking and itinerary management", style="List Paragraph")
            doc.add_paragraph("Mobile App — Mobile presence for customers", style="List Paragraph")
            doc.add_paragraph("Marketing Automation — Automated campaigns and follow-ups", style="List Paragraph")
        else:
            doc.add_paragraph("Software opportunity to be assessed based on specific business requirements.", style="Body Text")

        doc.add_paragraph("")

    def _add_positioning(self, doc: Document, data: dict, website: dict):
        doc.add_heading("How to Position", level=1)

        company_name = data.get("company_name", "the company")
        industry = website.get("industry", "")

        if "interior" in industry.lower() or "design" in industry.lower():
            positioning = f"""When meeting {company_name}, avoid saying "We build websites and mobile apps." Instead, position your value like this:

"We help interior design firms grow by improving how they manage projects, convert leads, and deliver client experiences. As project volumes increase, managing timelines, vendor coordination, and client communications manually becomes difficult. We build custom digital platforms that automate these workflows, improve client satisfaction, and give management better visibility into project profitability."

Key talking points:
• "Your clients expect real-time project updates — we can build a client portal that shows progress, approvals, and payments."
• "Every enquiry that falls through cracks is lost revenue — a CRM designed for interior firms would fix that."
• "Material procurement delays kill project timelines — we can build a vendor management system that tracks orders and payments."
• "You're competing with tech-enabled firms like Livspace and HomeLane — technology adoption is no longer optional." """
        elif "travel" in industry.lower():
            positioning = f"""When meeting {company_name}, avoid saying "We build websites and mobile apps." Instead, position your value like this:

"We help businesses grow by improving how they acquire, convert, and retain customers. As enquiry volumes increase, managing leads, follow-ups, and operations manually becomes difficult. We build custom digital platforms that automate these workflows, improve customer experience, and give management better visibility into business performance." """
        else:
            positioning = f"""When meeting {company_name}, avoid saying "We build websites and mobile apps." Instead, position your value like this:

"We help businesses grow by improving how they acquire, convert, and retain customers. We build custom digital platforms that automate workflows, improve customer experience, and give management better visibility into business performance." """

        doc.add_paragraph(positioning, style="Body Text")
        doc.add_paragraph("")

    def _add_overall_assessment(self, doc: Document, data: dict, website: dict):
        doc.add_heading("Overall Assessment", level=1)

        company_name = data.get("company_name", "the company")
        industry = website.get("industry", "")
        turnover = data.get("turnover", "")
        services = website.get("services", [])

        if "interior" in industry.lower() or "design" in industry.lower():
            assessment = f"""{company_name} is a {industry.replace('_', ' ')} company with established operations. Based on the website analysis:

• They offer comprehensive interior design services across residential, commercial, and industrial segments
• They have an online presence with contact information and service listings
• Their lead generation includes website enquiries and referrals
• They are likely at a stage where manual processes are becoming bottlenecks

The biggest opportunity is to help them digitize their project management and client communication workflows. Interior design firms typically see 20-30% efficiency gains when they adopt project management and CRM tools.

Recommended approach: Start with a focused CRM + Project Management solution, then expand to client portal and analytics as they see value."""
        elif "travel" in industry.lower():
            assessment = f"""{company_name} is a travel company with established operations. They are likely at a stage where manual processes are becoming bottlenecks.

The biggest opportunity is to help them digitize their booking and customer management workflows. Travel companies typically see significant efficiency gains when they adopt CRM and booking management tools.

Recommended approach: Start with a focused CRM solution, then expand to customer portal and marketing automation."""
        else:
            assessment = f"""{company_name} is a company with established operations. The biggest opportunity is to help them digitize their core workflows.

Recommended approach: Start with a focused solution that addresses their most pressing pain point, then expand as they see value."""

        doc.add_paragraph(assessment, style="Body Text")
        doc.add_paragraph("")

    def _add_meeting_strategy(self, doc: Document, data: dict, website: dict):
        doc.add_heading("Meeting Strategy", level=2)

        company_name = data.get("company_name", "the company")
        industry = website.get("industry", "")

        if "interior" in industry.lower() or "design" in industry.lower():
            doc.add_paragraph(f"Since {company_name} is an interior design and contracting firm, focus the conversation on:", style="Normal")

            talking_points = [
                "How project management tools can reduce delays and improve client satisfaction",
                "CRM implementation to capture and convert more leads from website and referrals",
                "Client portal for design approvals, progress tracking, and payments — a competitive advantage over firms like Livspace and HomeLane",
                "Vendor management system to streamline material procurement",
                "Analytics dashboard to track project profitability and team utilization",
            ]

            for point in talking_points:
                doc.add_paragraph(point, style="List Paragraph")

            doc.add_paragraph("")
            doc.add_paragraph("Key insight: Interior design firms are increasingly adopting technology. Showing {company_name} how digital tools can give them a competitive edge will resonate more than a generic software pitch.".format(company_name=company_name), style="Normal")
        elif "travel" in industry.lower():
            doc.add_paragraph(f"Since {company_name} is a growing travel company, the discussion should focus on building scalable processes and improving efficiency.", style="Normal")

            talking_points = [
                "Increasing enquiry-to-conversion with a CRM.",
                "Automating manual workflows and follow-ups.",
                "Building a premium customer experience through digital platforms.",
                "Using analytics to understand marketing ROI.",
                "Creating loyalty and referral programs to drive repeat business.",
            ]

            for point in talking_points:
                doc.add_paragraph(point, style="List Paragraph")
        else:
            doc.add_paragraph(f"Since {company_name} is a growing company, the discussion should focus on building scalable processes and improving efficiency.", style="Normal")

            talking_points = [
                "Increasing enquiry-to-conversion with a CRM.",
                "Automating manual workflows and follow-ups.",
                "Building a premium customer experience through digital platforms.",
                "Using analytics to understand marketing ROI.",
            ]

            for point in talking_points:
                doc.add_paragraph(point, style="List Paragraph")

        doc.add_paragraph("")
        doc.add_paragraph("Demonstrating how technology can help them grow faster without proportionally increasing administrative work is likely to resonate more than a generic software development pitch.", style="Normal")

    def generate_json(self, data: dict, founder_linkedin: dict, company_linkedin: dict, website_data: dict) -> dict:
        industry = website_data.get("industry", "")
        company_name = data.get("company_name", "")

        contact_info = {
            "fields": {
                "Founder Name": data.get("name", ""),
                "Phone": data.get("number", ""),
                "Email": data.get("email", ""),
                "Company Name": company_name,
                "Website": data.get("website", ""),
                "Business Model": data.get("business_model", ""),
                "Turnover": data.get("turnover", ""),
                "Lead Generation Methods": data.get("methods", ""),
                "Meeting Time": data.get("meeting_time", ""),
            }
        }

        executive_brief = {
            "text": f"{company_name} — {data.get('website', '')}",
            "industry": industry.replace("_", " ").title(),
            "description": website_data.get("description", "")[:500],
            "services": website_data.get("services", [])[:6],
        }

        founder_profile = {
            "name": founder_linkedin.get("name", data.get("name", "")) if founder_linkedin else data.get("name", ""),
            "designation": founder_linkedin.get("designation", "") if founder_linkedin else "",
            "linkedin_url": founder_linkedin.get("linkedin_url", "") if founder_linkedin else "",
            "about": founder_linkedin.get("about", "")[:500] if founder_linkedin else "",
        }

        company_background = {
            "about_us": (website_data.get("about_us", "") or company_linkedin.get("about", ""))[:800] if website_data else "",
            "location": (website_data.get("location", "") or company_linkedin.get("location", "")) if website_data else "",
            "company_size": (website_data.get("company_size", "") or company_linkedin.get("company_size", "")) if website_data else "",
            "founded": (website_data.get("founded", "") or company_linkedin.get("founded", "")) if website_data else "",
            "industry": industry.replace("_", " ").title(),
        }

        what_they_offer = {
            "services": website_data.get("services", [])[:8] if website_data else [],
            "about_us": (website_data.get("about_us", "") or "")[:600] if website_data else "",
            "testimonials": (website_data.get("testimonials", []) or [])[:3] if website_data else [],
        }

        target_customers = {
            "items": website_data.get("target_customers", [])[:7] if website_data else [],
        }

        business_model = {
            "business_type": data.get("business_model", ""),
            "turnover_range": data.get("turnover", ""),
            "lead_generation": data.get("methods", ""),
        }

        if "interior" in industry.lower() or "design" in industry.lower():
            pain_points = [
                {"title": "Project Delay & Cost Overruns", "description": f"{company_name} likely faces challenges with project timelines and budget management — common in interior design where material procurement, client changes, and contractor coordination cause delays."},
                {"title": "Client Communication Overhead", "description": "Interior designers spend significant time on design presentations, revision cycles, and status updates. Multiple WhatsApp/email threads per project create confusion."},
                {"title": "Lead Conversion Leakage", "description": "Enquiries from website, referrals, and social media often fall through the cracks without a systematic follow-up process."},
                {"title": "Vendor & Material Management", "description": "Coordinating with multiple vendors for furniture, fixtures, and materials without a centralized system leads to procurement delays."},
                {"title": "Cash Flow & Payment Tracking", "description": "Milestone-based payments across multiple projects make it hard to track receivables and manage cash flow."},
            ]
        elif "travel" in industry.lower():
            pain_points = [
                {"title": "Lead Generation", "description": "Dependence on paid ads and referrals"},
                {"title": "High Competition", "description": "Competing with MakeMyTrip, Thomas Cook, SOTC, Yatra, Cleartrip, and local travel agencies"},
                {"title": "Manual Customer Management", "description": "Enquiries arrive through WhatsApp, Facebook, Instagram, Phone calls"},
                {"title": "Quote & Itinerary Preparation", "description": "Custom itineraries, hotel options, pricing revisions, multiple customer interactions"},
            ]
        else:
            pain_points = [
                {"title": "Lead Generation", "description": "Dependence on paid ads and referrals"},
                {"title": "High Competition", "description": "Competing with established players in the market"},
                {"title": "Manual Customer Management", "description": "Multiple communication channels without centralization"},
                {"title": "Customer Follow-up", "description": "Tracking enquiries and conversions manually"},
                {"title": "Operational Efficiency", "description": "Manual processes consuming team bandwidth"},
            ]

        if "interior" in industry.lower() or "design" in industry.lower():
            growth_opportunities = [
                {"title": "Project Management Platform", "description": "Centralized system to track project stages, timelines, material orders, and contractor assignments."},
                {"title": "CRM & Lead Management", "description": "Track all enquiries from website, referrals, and social media. Automate follow-ups."},
                {"title": "Client Portal & Design Approvals", "description": "Let clients view 3D renders, approve designs, track project progress, and make payments."},
                {"title": "Proposal & Quotation Automation", "description": "Generate professional proposals with cost breakdowns in minutes."},
                {"title": "Vendor Management System", "description": "Centralize vendor contacts, track orders, compare prices."},
                {"title": "Business Analytics Dashboard", "description": "Track project profitability, lead conversion rates, team utilization."},
            ]
        elif "travel" in industry.lower():
            growth_opportunities = [
                {"title": "Travel CRM", "description": "Manage leads, follow-ups, quotations, itineraries, payments."},
                {"title": "Customer Portal", "description": "View itineraries, download vouchers, make payments."},
                {"title": "Mobile App", "description": "Browse packages, book trips, receive travel updates."},
                {"title": "Marketing Automation", "description": "Follow-up messages, abandoned enquiry reminders, festival campaigns."},
                {"title": "Business Analytics Dashboard", "description": "Lead sources, conversion rates, revenue by destination."},
            ]
        else:
            growth_opportunities = [
                {"title": "CRM System", "description": "Manage leads, follow-ups, customer data"},
                {"title": "Customer Portal", "description": "Self-service options for customers"},
                {"title": "Mobile App", "description": "Mobile presence and accessibility"},
                {"title": "Marketing Automation", "description": "Automated campaigns and follow-ups"},
                {"title": "Analytics Dashboard", "description": "Business insights and reporting"},
            ]

        if "interior" in industry.lower() or "design" in industry.lower():
            competitor_context = [
                "Livspace — End-to-end interior design platform with technology-driven project management",
                "HomeLane — Tech-enabled home interior solutions with fixed pricing",
                "Bonito Designs — Premium interior design firm with strong digital presence",
                "DesignCafe — Modern interior design with modular solutions",
                "Local contractors — Fragmented market with price competition",
            ]
        elif "travel" in industry.lower():
            competitor_context = [
                "MakeMyTrip — Market leader with extensive inventory",
                "Thomas Cook — Established brand with offline presence",
                "SOTC — Strong corporate travel segment",
                "Yatra — Competitive pricing and offers",
                "Cleartrip — Tech-forward approach",
                "Local travel agencies — Price competition",
            ]
        else:
            competitor_context = []

        if "interior" in industry.lower() or "design" in industry.lower():
            discovery_questions = {
                "Business": [
                    "How many projects do you typically handle simultaneously?",
                    "What is your average project value and timeline?",
                    "What percentage of your business comes from repeat clients or referrals?",
                ],
                "Sales": [
                    "How do you currently track and manage incoming enquiries?",
                    "What is your lead-to-conversion rate today?",
                    "How do you handle design presentations and client approvals?",
                ],
                "Operations": [
                    "How do you currently manage project timelines and contractor coordination?",
                    "Do you use any software for project management today?",
                    "How do you track material orders and vendor payments?",
                ],
                "Technology": [
                    "What tools are you currently using to run the business?",
                    "If you could automate one process, what would it be?",
                    "How do you share project updates with clients today?",
                ],
            }
        elif "travel" in industry.lower():
            discovery_questions = {
                "Business": [
                    "What is your primary revenue stream today?",
                    "What percentage of your business comes from repeat customers?",
                ],
                "Sales": [
                    "How do you currently manage enquiries?",
                    "How long does it typically take to prepare a quotation?",
                ],
                "Operations": [
                    "Do you use any CRM or management system today?",
                    "Which process consumes the most manual effort?",
                ],
                "Growth": [
                    "Is your focus on increasing customer volume or expanding offerings?",
                    "What technology investment would have the biggest impact?",
                ],
            }
        else:
            discovery_questions = {
                "Business": [
                    "What is your primary revenue stream today?",
                    "What percentage of your business comes from repeat customers?",
                ],
                "Sales": [
                    "How do you currently manage enquiries?",
                    "How long does it typically take to prepare a quotation?",
                ],
                "Operations": [
                    "Do you use any CRM or management system today?",
                    "Which process consumes the most manual effort?",
                ],
                "Growth": [
                    "Is your focus on increasing customer volume or expanding offerings?",
                    "What technology investment would have the biggest impact?",
                ],
            }

        if "interior" in industry.lower() or "design" in industry.lower():
            software_opportunity = {
                "items": [
                    {"name": "CRM & Lead Management System", "budget": "₹3-5 lakhs", "scope": "Track enquiries, automate follow-ups, manage pipeline"},
                    {"name": "Project Management Platform", "budget": "₹5-8 lakhs", "scope": "Track timelines, materials, contractors, milestones"},
                    {"name": "Client Portal", "budget": "₹3-5 lakhs", "scope": "Design approvals, progress tracking, payments"},
                    {"name": "Proposal & Quotation Tool", "budget": "₹2-3 lakhs", "scope": "Generate cost breakdowns, track conversions"},
                    {"name": "Business Analytics Dashboard", "budget": "₹2-4 lakhs", "scope": "Revenue tracking, project profitability, team utilization"},
                ],
                "total_estimate": "₹15-25 lakhs",
            }
        elif "travel" in industry.lower():
            software_opportunity = {
                "items": [
                    {"name": "CRM System", "budget": "₹3-5 lakhs", "scope": "Manage leads, follow-ups, quotations"},
                    {"name": "Customer Portal", "budget": "₹3-5 lakhs", "scope": "Self-service booking and itinerary management"},
                    {"name": "Mobile App", "budget": "₹5-8 lakhs", "scope": "Mobile presence for customers"},
                    {"name": "Marketing Automation", "budget": "₹2-3 lakhs", "scope": "Automated campaigns and follow-ups"},
                ],
                "total_estimate": "₹13-21 lakhs",
            }
        else:
            software_opportunity = {
                "items": [],
                "total_estimate": "To be assessed",
            }

        if "interior" in industry.lower() or "design" in industry.lower():
            positioning = f"""When meeting {company_name}, avoid saying "We build websites and mobile apps." Instead, position your value like this:

"We help interior design firms grow by improving how they manage projects, convert leads, and deliver client experiences. As project volumes increase, managing timelines, vendor coordination, and client communications manually becomes difficult. We build custom digital platforms that automate these workflows, improve client satisfaction, and give management better visibility into project profitability."

Key talking points:
• "Your clients expect real-time project updates — we can build a client portal that shows progress, approvals, and payments."
• "Every enquiry that falls through cracks is lost revenue — a CRM designed for interior firms would fix that."
• "Material procurement delays kill project timelines — we can build a vendor management system that tracks orders and payments."
• "You're competing with tech-enabled firms like Livspace and HomeLane — technology adoption is no longer optional." """
        elif "travel" in industry.lower():
            positioning = f"""When meeting {company_name}, avoid saying "We build websites and mobile apps." Instead, position your value like this:

"We help businesses grow by improving how they acquire, convert, and retain customers. As enquiry volumes increase, managing leads, follow-ups, and operations manually becomes difficult. We build custom digital platforms that automate these workflows, improve customer experience, and give management better visibility into business performance." """
        else:
            positioning = f"""When meeting {company_name}, avoid saying "We build websites and mobile apps." Instead, position your value like this:

"We help businesses grow by improving how they acquire, convert, and retain customers. We build custom digital platforms that automate workflows, improve customer experience, and give management better visibility into business performance." """

        if "interior" in industry.lower() or "design" in industry.lower():
            overall_assessment = f"""{company_name} is an interior design and contracting company with established operations. Based on the website analysis:

• They offer comprehensive interior design services across residential, commercial, and industrial segments
• They have an online presence with contact information and service listings
• Their lead generation includes website enquiries and referrals
• They are likely at a stage where manual processes are becoming bottlenecks

The biggest opportunity is to help them digitize their project management and client communication workflows. Interior design firms typically see 20-30% efficiency gains when they adopt project management and CRM tools.

Recommended approach: Start with a focused CRM + Project Management solution, then expand to client portal and analytics as they see value."""
        elif "travel" in industry.lower():
            overall_assessment = f"""{company_name} is a travel company with established operations. They are likely at a stage where manual processes are becoming bottlenecks.

The biggest opportunity is to help them digitize their booking and customer management workflows. Travel companies typically see significant efficiency gains when they adopt CRM and booking management tools.

Recommended approach: Start with a focused CRM solution, then expand to customer portal and marketing automation."""
        else:
            overall_assessment = f"""{company_name} is a company with established operations. The biggest opportunity is to help them digitize their core workflows.

Recommended approach: Start with a focused solution that addresses their most pressing pain point, then expand as they see value."""

        if "interior" in industry.lower() or "design" in industry.lower():
            meeting_strategy = {
                "talking_points": [
                    "How project management tools can reduce delays and improve client satisfaction",
                    "CRM implementation to capture and convert more leads from website and referrals",
                    "Client portal for design approvals, progress tracking, and payments",
                    "Vendor management system to streamline material procurement",
                    "Analytics dashboard to track project profitability and team utilization",
                ],
                "key_insight": f"Interior design firms are increasingly adopting technology. Showing {company_name} how digital tools can give them a competitive edge will resonate more than a generic software pitch.",
            }
        elif "travel" in industry.lower():
            meeting_strategy = {
                "talking_points": [
                    "Increasing enquiry-to-conversion with a CRM",
                    "Automating manual workflows and follow-ups",
                    "Building a premium customer experience through digital platforms",
                    "Using analytics to understand marketing ROI",
                    "Creating loyalty and referral programs to drive repeat business",
                ],
                "key_insight": "Demonstrating how technology can help them grow faster without proportionally increasing administrative work is likely to resonate more than a generic software development pitch.",
            }
        else:
            meeting_strategy = {
                "talking_points": [
                    "Increasing enquiry-to-conversion with a CRM",
                    "Automating manual workflows and follow-ups",
                    "Building a premium customer experience through digital platforms",
                    "Using analytics to understand marketing ROI",
                ],
                "key_insight": "Demonstrating how technology can help them grow faster without proportionally increasing administrative work is likely to resonate more than a generic software development pitch.",
            }

        return {
            "lead_snapshot": {
                "name": data.get("name", ""),
                "company": company_name,
                "phone": data.get("number", ""),
                "email": data.get("email", ""),
                "turnover": data.get("turnover", ""),
                "industry": industry,
                "website": data.get("website", ""),
            },
            "sections": {
                "contact_info": contact_info,
                "executive_brief": executive_brief,
                "founder_profile": founder_profile,
                "company_background": company_background,
                "what_they_offer": what_they_offer,
                "target_customers": target_customers,
                "business_model": business_model,
                "pain_points": {"items": pain_points},
                "growth_opportunities": {"items": growth_opportunities},
                "competitor_context": {"items": competitor_context},
                "discovery_questions": {"categories": discovery_questions},
                "software_opportunity": software_opportunity,
                "positioning": {"text": positioning},
                "overall_assessment": {"text": overall_assessment},
                "meeting_strategy": meeting_strategy,
            },
        }
