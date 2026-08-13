import requests
from bs4 import BeautifulSoup
import time
import random
import re
import json


class WebResearcher:
    def __init__(self):
        self.headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.5",
            "Accept-Encoding": "gzip, deflate, br",
            "Connection": "keep-alive",
        }

    def research_company(self, company_name: str, website: str = None) -> dict:
        result = {
            "company_name": company_name,
            "website": website or "",
            "industry": "",
            "description": "",
            "services": [],
            "target_customers": [],
            "business_model": "",
            "location": "",
            "founded": "",
            "company_size": "",
            "linkedin_url": "",
            "linkedin_data": {},
            "pain_points": [],
            "growth_opportunities": [],
        }

        if website:
            website_data = self._scrape_website(website)
            result.update(website_data)

        linkedin_data = self._search_linkedin(company_name)
        result["linkedin_data"] = linkedin_data
        if linkedin_data.get("linkedin_url"):
            result["linkedin_url"] = linkedin_data["linkedin_url"]
        if linkedin_data.get("industry"):
            result["industry"] = linkedin_data["industry"]
        if linkedin_data.get("description"):
            result["description"] = linkedin_data["description"]
        if linkedin_data.get("company_size"):
            result["company_size"] = linkedin_data["company_size"]
        if linkedin_data.get("location"):
            result["location"] = linkedin_data["location"]
        if linkedin_data.get("founded"):
            result["founded"] = linkedin_data["founded"]

        if not result["industry"]:
            result["industry"] = self._detect_industry(result.get("description", ""), result.get("services", []))

        result["pain_points"] = self._identify_pain_points(result.get("industry", ""))
        result["growth_opportunities"] = self._identify_growth_opportunities(result.get("industry", ""))

        return result

    def _scrape_website(self, url: str) -> dict:
        result = {
            "description": "",
            "services": [],
            "target_customers": [],
            "location": "",
            "industry": "",
        }

        try:
            if not url.startswith("http"):
                url = "https://" + url

            response = requests.get(url, headers=self.headers, timeout=10)
            soup = BeautifulSoup(response.text, "html.parser")

            meta_desc = soup.find("meta", {"name": "description"})
            if meta_desc:
                result["description"] = meta_desc.get("content", "")

            if not result["description"]:
                og_desc = soup.find("meta", {"property": "og:description"})
                if og_desc:
                    result["description"] = og_desc.get("content", "")

            title_tag = soup.find("title")
            if title_tag:
                result["description"] = result["description"] or title_tag.get_text(strip=True)

            result["services"] = self._extract_services(soup)
            result["target_customers"] = self._extract_target_customers(soup)
            result["location"] = self._extract_location(soup)
            result["industry"] = self._extract_industry_from_website(soup)

            time.sleep(random.uniform(1, 2))
        except Exception as e:
            print(f"Error scraping website: {e}")

        return result

    def _extract_services(self, soup: BeautifulSoup) -> list:
        services = []
        service_keywords = ["service", "offer", "solution", "product", "feature", "package", "tour", "travel"]

        for tag in soup.find_all(["h1", "h2", "h3", "h4", "li", "p", "div"]):
            text = tag.get_text(strip=True)
            if any(keyword in text.lower() for keyword in service_keywords):
                if 10 < len(text) < 200:
                    services.append(text)

        return services[:15]

    def _extract_target_customers(self, soup: BeautifulSoup) -> list:
        customers = []
        customer_keywords = ["customer", "client", "audience", "target", "market", "traveler", "tourist", "family", "couple"]

        for tag in soup.find_all(["h1", "h2", "h3", "h4", "li", "p", "div"]):
            text = tag.get_text(strip=True)
            if any(keyword in text.lower() for keyword in customer_keywords):
                if 5 < len(text) < 200:
                    customers.append(text)

        return customers[:15]

    def _extract_location(self, soup: BeautifulSoup) -> str:
        locations = []
        indian_cities = ["chennai", "mumbai", "delhi", "bangalore", "pune", "hyderabad", "kolkata", "jaipur", "goa", "cochin"]
        
        for tag in soup.find_all(["address", "p", "span", "div", "footer"]):
            text = tag.get_text(strip=True).lower()
            for city in indian_cities:
                if city in text:
                    locations.append(tag.get_text(strip=True))
                    break
        
        if locations:
            return locations[0][:150]
        return ""

    def _extract_industry_from_website(self, soup: BeautifulSoup) -> str:
        industry_keywords = {
            "travel": ["travel", "tour", "holiday", "vacation", "flight", "hotel", "resort", "booking"],
            "ecommerce": ["shop", "store", "buy", "product", "cart", "order", "delivery"],
            "technology": ["software", "tech", "digital", "app", "platform", "saas", "cloud"],
            "education": ["learn", "course", "training", "education", "school", "university"],
            "healthcare": ["health", "medical", "doctor", "hospital", "clinic", "patient"],
            "finance": ["bank", "finance", "investment", "insurance", "loan", "credit"],
        }

        page_text = soup.get_text().lower()
        for industry, keywords in industry_keywords.items():
            if any(keyword in page_text for keyword in keywords):
                return industry

        return ""

    def _search_linkedin(self, company_name: str) -> dict:
        result = {
            "linkedin_url": "",
            "description": "",
            "industry": "",
            "company_size": "",
            "location": "",
            "founded": "",
            "employees": [],
        }

        try:
            search_url = f"https://www.google.com/search?q=site:linkedin.com/company+{company_name.replace(' ', '+')}"
            response = requests.get(search_url, headers=self.headers, timeout=10)
            soup = BeautifulSoup(response.text, "html.parser")

            linkedin_link = None
            for link in soup.find_all("a", href=True):
                href = link["href"]
                if "linkedin.com/company" in href:
                    if "/url?q=" in href:
                        match = re.search(r'/url\?q=(https?://[^&]+)', href)
                        if match:
                            linkedin_link = match.group(1)
                            break
                    else:
                        linkedin_link = href
                        break

            if linkedin_link:
                result["linkedin_url"] = linkedin_link
                company_data = self._scrape_linkedin_company(linkedin_link)
                result.update(company_data)

            time.sleep(random.uniform(1, 3))
        except Exception as e:
            print(f"Error searching LinkedIn: {e}")

        return result

    def _scrape_linkedin_company(self, url: str) -> dict:
        result = {
            "description": "",
            "industry": "",
            "company_size": "",
            "location": "",
            "founded": "",
        }

        try:
            response = requests.get(url, headers=self.headers, timeout=10)
            soup = BeautifulSoup(response.text, "html.parser")

            desc_tag = soup.find("meta", {"name": "description"})
            if desc_tag:
                result["description"] = desc_tag.get("content", "")

            og_desc = soup.find("meta", {"property": "og:description"})
            if og_desc:
                result["description"] = result["description"] or og_desc.get("content", "")

            for item in soup.find_all(["li", "span", "div", "dd", "dt"]):
                text = item.get_text(strip=True)
                if "Industry" in text and len(text) < 100:
                    result["industry"] = text.replace("Industry", "").strip()
                elif "Company size" in text and len(text) < 100:
                    result["company_size"] = text.replace("Company size", "").strip()
                elif "Headquarters" in text and len(text) < 100:
                    result["location"] = text.replace("Headquarters", "").strip()
                elif "Founded" in text and len(text) < 100:
                    result["founded"] = text.replace("Founded", "").strip()
                elif "Specialties" in text and len(text) < 200:
                    if not result["description"]:
                        result["description"] = text

            time.sleep(random.uniform(1, 3))
        except Exception as e:
            print(f"Error scraping LinkedIn: {e}")

        return result

    def _detect_industry(self, description: str, services: list) -> str:
        all_text = (description + " " + " ".join(services)).lower()
        
        industry_keywords = {
            "travel": ["travel", "tour", "holiday", "vacation", "flight", "hotel", "resort", "booking", "trip", "destination"],
            "event management": ["event", "wedding", "conference", "celebration", "party", "ceremony"],
            "ecommerce": ["shop", "store", "buy", "product", "cart", "order", "delivery", "ecommerce"],
            "technology": ["software", "tech", "digital", "app", "platform", "saas", "cloud", "development"],
            "education": ["learn", "course", "training", "education", "school", "university", "academy"],
            "healthcare": ["health", "medical", "doctor", "hospital", "clinic", "patient", "wellness"],
            "finance": ["bank", "finance", "investment", "insurance", "loan", "credit", "wealth"],
            "real estate": ["property", "real estate", "house", "apartment", "rent", "lease"],
            "food & beverage": ["restaurant", "food", "cafe", "catering", "delivery", "dining"],
        }

        for industry, keywords in industry_keywords.items():
            if any(keyword in all_text for keyword in keywords):
                return industry

        return ""

    def _identify_pain_points(self, industry: str) -> list:
        pain_points_by_industry = {
            "travel": [
                "Lead Generation - Dependence on Facebook Ads, Instagram, Google Ads, Referrals",
                "High Competition - Competing with MakeMyTrip, Thomas Cook, SOTC, Yatra, Cleartrip",
                "Manual Customer Management - Enquiries through WhatsApp, Facebook, Instagram, Phone",
                "Quote & Itinerary Preparation - Custom itineraries, pricing revisions, multiple interactions",
                "Repeat Business - Maintaining ongoing engagement for repeat customers",
                "Online Reputation - Reviews, social media content, testimonials",
            ],
            "event management": [
                "Lead Generation - Dependence on referrals and social media",
                "High Competition - Competing with established event planners",
                "Client Management - Multiple stakeholders, custom requirements",
                "Vendor Coordination - Managing multiple vendors for events",
                "Booking Management - Calendar conflicts, availability tracking",
                "Portfolio Showcase - Need to display past work effectively",
            ],
            "ecommerce": [
                "Customer Acquisition - High cost of digital advertising",
                "Cart Abandonment - Users leaving without completing purchase",
                "Inventory Management - Stock tracking and supply chain",
                "Customer Retention - Building loyalty and repeat purchases",
                "Competing with Amazon, Flipkart - Price wars and marketplaces",
                "Logistics & Delivery - Last-mile delivery challenges",
            ],
            "technology": [
                "Lead Generation - Finding qualified enterprise clients",
                "Sales Cycle - Long sales cycles for B2B software",
                "Product Differentiation - Standing out in crowded market",
                "Customer Onboarding - Complex product requires training",
                "Churn Reduction - Keeping subscribers engaged",
                "Scalability - Growing without proportionally increasing costs",
            ],
            "education": [
                "Student Enrollment - Attracting quality students",
                "Course Completion - Keeping students engaged throughout",
                "Faculty Management - Recruiting and retaining quality instructors",
                "Online Delivery - Transitioning to digital learning",
                "Certification & Accreditation - Meeting industry standards",
                "Marketing ROI - Measuring effectiveness of campaigns",
            ],
            "default": [
                "Lead Generation - Dependence on paid ads and referrals",
                "High Competition - Competing with established players",
                "Manual Customer Management - Multiple communication channels",
                "Customer Follow-up - Tracking enquiries and conversions",
                "Online Presence - Building brand recognition",
                "Operational Efficiency - Manual processes consuming time",
            ],
        }

        industry_lower = industry.lower()
        for key in pain_points_by_industry:
            if key in industry_lower:
                return pain_points_by_industry[key]

        return pain_points_by_industry["default"]

    def _identify_growth_opportunities(self, industry: str) -> list:
        opportunities_by_industry = {
            "travel": [
                "Travel CRM - Manage leads, follow-ups, quotations, itineraries, payments",
                "Customer Portal - View itineraries, download vouchers, make payments",
                "Mobile App - Browse packages, book trips, receive updates",
                "Marketing Automation - Follow-up messages, festival campaigns, referral campaigns",
                "Agent/Partner Portal - Package pricing, booking requests, commission tracking",
                "Business Analytics Dashboard - Lead sources, conversion rates, revenue by destination",
            ],
            "event management": [
                "Event CRM - Manage enquiries, follow-ups, quotations, bookings",
                "Client Portal - View proposals, share feedback, make payments",
                "Vendor Management System - Track vendors, contracts, payments",
                "Calendar & Scheduling - Avoid conflicts, manage availability",
                "Portfolio Website - Showcase past events with photos/videos",
                "Marketing Automation - Targeted campaigns for different event types",
            ],
            "ecommerce": [
                "E-commerce Platform - Product catalog, cart, checkout, payments",
                "Inventory Management - Stock tracking, automated reorder",
                "Customer Portal - Order tracking, returns, wishlist",
                "Mobile App - Shopping on the go, push notifications",
                "Marketing Automation - Abandoned cart recovery, personalized offers",
                "Analytics Dashboard - Sales trends, customer behavior, inventory insights",
            ],
            "technology": [
                "SaaS Platform - Subscription management, billing, usage tracking",
                "Customer Portal - Self-service support, documentation, tutorials",
                "Partner Portal - Integration management, co-marketing",
                "Marketing Automation - Lead nurturing, drip campaigns",
                "Analytics Dashboard - Usage metrics, churn prediction",
                "Support Ticketing System - Customer issue tracking and resolution",
            ],
            "education": [
                "Learning Management System - Course delivery, assignments, grading",
                "Student Portal - Course access, progress tracking, certificates",
                "Mobile App - Learn on the go, push notifications",
                "Marketing Automation - Enrollment campaigns, re-engagement",
                "Admin Dashboard - Enrollment analytics, faculty management",
                "Virtual Classroom - Live classes, recording, interactive sessions",
            ],
            "default": [
                "CRM System - Manage leads, follow-ups, customer data",
                "Customer Portal - Self-service options for customers",
                "Mobile App - Mobile presence and accessibility",
                "Marketing Automation - Automated campaigns and follow-ups",
                "Analytics Dashboard - Business insights and reporting",
                "Operational Tools - Streamline internal processes",
            ],
        }

        industry_lower = industry.lower()
        for key in opportunities_by_industry:
            if key in industry_lower:
                return opportunities_by_industry[key]

        return opportunities_by_industry["default"]
