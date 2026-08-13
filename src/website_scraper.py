import re
import json
import hashlib
from pathlib import Path
from datetime import datetime
from urllib.parse import urlparse
from concurrent.futures import ThreadPoolExecutor

from web_crawler import WebCrawler


class WebsiteScraper:
    def __init__(self):
        self.fetcher = None

    def _get_fetcher(self):
        if self.fetcher is None:
            try:
                from scrapling import Fetcher
                self.fetcher = Fetcher
            except ImportError:
                pass
        return self.fetcher

    def crawl_site(self, url: str, max_pages: int = 30, cache_dir: str = None) -> dict:
        if not url.startswith("http"):
            url = "https://" + url

        cached = self._load_cache(url, cache_dir) if cache_dir else None

        crawler = WebCrawler(url, max_pages=max_pages)
        urls = crawler.discover_urls()

        if not urls:
            urls = [url]

        all_services = []
        all_customers = []
        all_social = []
        all_testimonials = []
        all_team = []
        contact_info = {"email": "", "phone": "", "address": ""}
        about_us = ""
        location = ""
        industry = ""
        title = ""
        description = ""
        founded = ""
        company_size = ""
        page_data = {}
        pages_crawled = 0

        fetcher = self._get_fetcher()

        pages = {}
        if fetcher:
            def _fetch(page_url):
                try:
                    return page_url, fetcher().get(page_url)
                except Exception as e:
                    print(f"  Warning: Error fetching {page_url}: {e}")
                    return page_url, None

            with ThreadPoolExecutor(max_workers=min(5, len(urls) or 1)) as executor:
                for page_url, page in executor.map(_fetch, urls):
                    pages[page_url] = page

        for page_url in urls:
            try:
                page = pages.get(page_url)
                if not page:
                    continue

                pages_crawled += 1
                page_type = crawler.classify_page(page_url)
                page_content = self._extract_page_content(page, page_type)

                page_data[page_url] = {
                    "type": page_type,
                    "hash": crawler.extract_page_hash(page),
                    "content": page_content,
                }

                if not title:
                    title = page_content.get("title", "")

                if not description:
                    description = page_content.get("description", "")

                if page_type == "about":
                    about_us = page_content.get("about", about_us)
                    founded = page_content.get("founded", founded)
                    company_size = page_content.get("company_size", company_size)
                    founder_social = crawler.extract_founder_social(page)
                    if founder_social:
                        all_social.append(founder_social)

                elif page_type == "services":
                    all_services.extend(page_content.get("services", []))

                elif page_type == "contact":
                    ci = page_content.get("contact_info", {})
                    if ci.get("email") and not contact_info["email"]:
                        contact_info["email"] = ci["email"]
                    if ci.get("phone") and not contact_info["phone"]:
                        contact_info["phone"] = ci["phone"]
                    if ci.get("address") and not contact_info["address"]:
                        contact_info["address"] = ci["address"]
                    if page_content.get("location"):
                        location = page_content["location"]

                elif page_type == "team":
                    all_team.extend(page_content.get("team", []))

                elif page_type == "testimonials":
                    all_testimonials.extend(page_content.get("testimonials", []))

                elif page_type == "general":
                    all_services.extend(page_content.get("services", []))
                    all_customers.extend(page_content.get("customers", []))

                page_social = self._extract_social_links(page)
                all_social.extend(page_social)

            except Exception as e:
                print(f"  Warning: Error crawling {page_url}: {e}")
                continue

        social_links = list(set([
            s for s in all_social
            if isinstance(s, str) and ('facebook.com' in s or 'twitter.com' in s or
                                        'instagram.com' in s or 'linkedin.com' in s or
                                        'youtube.com' in s or 'x.com' in s)
        ]))

        founder_socials = {}
        for item in all_social:
            if isinstance(item, dict):
                for platform, link in item.items():
                    if platform not in founder_socials:
                        founder_socials[platform] = link

        all_services = list(dict.fromkeys(all_services))[:15]
        all_customers = list(dict.fromkeys(all_customers))[:10]
        all_testimonials = list(dict.fromkeys(all_testimonials))[:5]
        all_team = [t for t in all_team if t.get("name")][:5]

        industry = self._detect_industry(page_data)

        result = {
            "url": url,
            "title": title,
            "description": description,
            "services": all_services,
            "target_customers": all_customers,
            "location": location,
            "industry": industry,
            "about_us": about_us,
            "contact_info": contact_info,
            "social_links": social_links,
            "team": all_team,
            "testimonials": all_testimonials,
            "founded": founded,
            "company_size": company_size,
            "founder_social": founder_socials,
            "pages_crawled": pages_crawled,
            "crawl_timestamp": datetime.now().isoformat(),
        }

        if cache_dir:
            self._save_cache(url, result, page_data, cache_dir)

        return result

    def _extract_page_content(self, page, page_type: str) -> dict:
        content = {}

        try:
            title_elem = page.css("title")
            if title_elem:
                content["title"] = title_elem[0].text if hasattr(title_elem[0], 'text') else str(title_elem[0])

            desc_elem = page.css('meta[name="description"]')
            if desc_elem:
                content["description"] = desc_elem[0].attrib.get("content", "")
            else:
                og_desc = page.css('meta[property="og:description"]')
                if og_desc:
                    content["description"] = og_desc[0].attrib.get("content", "")
        except Exception:
            pass

        if page_type == "about":
            content.update(self._extract_about(page))
        elif page_type == "services":
            content["services"] = self._extract_services(page)
        elif page_type == "contact":
            content["contact_info"] = self._extract_contact(page)
            content["location"] = self._extract_location(page)
        elif page_type == "team":
            content["team"] = self._extract_team(page)
        elif page_type == "testimonials":
            content["testimonials"] = self._extract_testimonials(page)
        elif page_type == "general":
            content["services"] = self._extract_services(page)
            content["customers"] = self._extract_target_customers(page)

        return content

    def _extract_about(self, page) -> dict:
        result = {"about": "", "founded": "", "company_size": ""}

        try:
            paragraphs = []
            for p in page.css("p"):
                text = p.text if hasattr(p, 'text') else str(p)
                text = text.strip() if text else ""
                if 50 < len(text) < 1000:
                    paragraphs.append(text)
            result["about"] = " ".join(paragraphs[:3])[:1500]
        except Exception:
            pass

        try:
            page_text = str(page.text) if hasattr(page, 'text') else ""
            founded_match = re.search(r'(?:founded|established|since|started)\s*(?:in\s*)?(\d{4})', page_text, re.IGNORECASE)
            if founded_match:
                result["founded"] = founded_match.group(1)

            size_match = re.search(r'(\d+[\s-]+\d+)\s*(?:employees|team|members|people|staff)', page_text, re.IGNORECASE)
            if size_match:
                result["company_size"] = size_match.group(1)
        except Exception:
            pass

        return result

    def _extract_services(self, page) -> list:
        services = []
        service_keywords = [
            "service", "offer", "solution", "product", "feature",
            "package", "design", "development", "consulting",
            "interior", "commercial", "residential", "industrial",
            "renovation", "contractor", "turnkey", "planning",
        ]

        exclude_words = [
            "about us", "about", "contact", "contact us", "home", "gallery",
            "videos", "careers", "blog", "faq", "login", "sign up", "register",
            "privacy", "terms", "cookie", "sitemap", "search", "menu",
            "complete", "services", "book your", "get started", "learn more",
            "view all", "read more", "see all", "click here", "submit",
            "download", "subscribe", "follow us", "share", "print",
            "back", "next", "previous", "close", "open", "call now",
            "whatsapp", "enquire", "enquiry", "free consultation",
            "design spaces", "modern & elegant", "transform your",
            "talk to", "inspire", "elegance", "excellence",
            "what we", "why choose", "our process",
            "how it works", "build your career", "why join",
            "growth opportunities", "creative environment", "professional development",
            "interior designer", "trends in", "workspaces", "work zones",
            "acoustic", "noise control", "innovative design",
            "hybrid", "flexible", "activity-based",
        ]

        try:
            for tag in page.css("h1, h2, h3, h4"):
                text = tag.text if hasattr(tag, 'text') else str(tag)
                text = text.strip() if text else ""
                if len(text) < 8 or len(text) > 150:
                    continue
                lower = text.lower()
                if any(ex in lower for ex in exclude_words):
                    continue
                if any(kw in lower for kw in service_keywords) or len(services) < 4:
                    services.append(text)
        except Exception:
            pass

        try:
            for li in page.css("li"):
                text = li.text if hasattr(li, 'text') else str(li)
                text = text.strip() if text else ""
                if len(text) < 10 or len(text) > 200:
                    continue
                lower = text.lower()
                if any(ex in lower for ex in exclude_words):
                    continue
                if any(kw in lower for kw in service_keywords):
                    if text not in services:
                        services.append(text)
        except Exception:
            pass

        return services[:10]

    def _extract_target_customers(self, page) -> list:
        customers = []
        customer_keywords = [
            "customer", "client", "audience", "target", "market",
            "traveler", "tourist", "family", "couple", "business",
            "enterprise", "startup", "agency", "freelancer",
            "homeowner", "builder", "architect", "corporate",
            "residential", "commercial", "industrial",
        ]

        exclude_patterns = [
            "sales target", "communication skills", "convincing ability",
            "experience preferred", "qualification", "requirement",
            "what our clients say", "testimonial", "review",
            "read more", "view all", "click here",
            "good communication", "self motivation", "team player",
            "job description", "responsibility", "salary",
        ]

        try:
            for tag in page.css("h1, h2, h3, h4, li, p"):
                text = tag.text if hasattr(tag, 'text') else str(tag)
                text = text.strip() if text else ""
                lower = text.lower()
                if any(ex in lower for ex in exclude_patterns):
                    continue
                if any(kw in lower for kw in customer_keywords):
                    if 10 < len(text) < 200:
                        customers.append(text)
        except Exception:
            pass

        return customers[:10]

    def _extract_location(self, page) -> str:
        locations = []
        indian_cities = [
            "chennai", "mumbai", "delhi", "bangalore", "bengaluru",
            "pune", "hyderabad", "kolkata", "jaipur", "goa", "cochin",
            "noida", "gurugram", "gurgaon", "ahmedabad", "lucknow",
        ]

        try:
            for tag in page.css("address, footer, .location, .address"):
                text = tag.text if hasattr(tag, 'text') else str(tag)
                text = text.strip().lower() if text else ""
                for city in indian_cities:
                    if city in text:
                        locations.append(text)
                        break
        except Exception:
            pass

        return locations[0][:150] if locations else ""

    def _extract_contact(self, page) -> dict:
        contact = {"email": "", "phone": "", "address": ""}

        try:
            for link in page.css("a[href^='mailto:']"):
                href = link.attrib.get("href", "") if hasattr(link, 'attrib') else ""
                email = href.replace("mailto:", "").split("?")[0].strip()
                if email and "@" in email:
                    contact["email"] = email
                    break

            for link in page.css("a[href^='tel:']"):
                href = link.attrib.get("href", "") if hasattr(link, 'attrib') else ""
                phone = href.replace("tel:", "").strip()
                if phone:
                    contact["phone"] = phone
                    break

            page_text = str(page.text) if hasattr(page, 'text') else ""

            if not contact["email"]:
                email_match = re.search(r'[\w.+-]+@[\w-]+\.[\w.]+', page_text)
                if email_match:
                    contact["email"] = email_match.group(0)

            if not contact["phone"]:
                phone_match = re.search(r'[\+]?[(]?[0-9]{3}[)]?[-\s\.]?[0-9]{3}[-\s\.]?[0-9]{4,6}', page_text)
                if phone_match:
                    contact["phone"] = phone_match.group(0)

            for tag in page.css("address, .address, .location"):
                text = tag.text if hasattr(tag, 'text') else str(tag)
                text = text.strip() if text else ""
                if 10 < len(text) < 300:
                    contact["address"] = text
                    break
        except Exception:
            pass

        return contact

    def _extract_team(self, page) -> list:
        team = []

        try:
            cards = page.css(".team-member, .team-card, .person, .employee, .staff, .founder, .leader")
            if not cards:
                cards = page.css("[class*='team'], [class*='member'], [class*='person']")

            for card in cards[:10]:
                member = {"name": "", "designation": "", "social": {}}

                name_tag = card.css("h2, h3, h4, .name, .title")
                if name_tag:
                    member["name"] = (name_tag[0].text or '').strip() if hasattr(name_tag[0], 'text') else ''

                desig_tag = card.css("p, .role, .position, .designation, .job-title")
                if desig_tag:
                    member["designation"] = (desig_tag[0].text or '').strip() if hasattr(desig_tag[0], 'text') else ''

                if member["name"]:
                    team.append(member)
        except Exception:
            pass

        if not team:
            try:
                for h in page.css("h2, h3, h4"):
                    text = (h.text or '').strip() if hasattr(h, 'text') else ''
                    if text and 2 < len(text) < 50:
                        if not any(skip in text.lower() for skip in ['service', 'about', 'contact', 'home', 'faq']):
                            next_elem = h.css("~ p, ~ span, ~ div")
                            designation = ""
                            if next_elem:
                                designation = (next_elem[0].text or '').strip() if hasattr(next_elem[0], 'text') else ''

                            if designation and 2 < len(designation) < 80:
                                team.append({"name": text, "designation": designation, "social": {}})
            except Exception:
                pass

        return team[:5]

    def _extract_testimonials(self, page) -> list:
        testimonials = []

        try:
            for tag in page.css("blockquote, .testimonial, .review, .quote, [class*='testimonial'], [class*='review']"):
                text = tag.text if hasattr(tag, 'text') else str(tag)
                text = text.strip() if text else ""
                if 20 < len(text) < 500:
                    text = re.sub(r'\s+', ' ', text)
                    testimonials.append(text)
        except Exception:
            pass

        return testimonials[:5]

    def _extract_social_links(self, page) -> list:
        social_links = []
        social_domains = [
            "facebook.com", "twitter.com", "x.com",
            "instagram.com", "linkedin.com", "youtube.com",
        ]

        try:
            for link in page.css("a[href]"):
                href = link.attrib.get("href", "") if hasattr(link, 'attrib') else ""
                for domain in social_domains:
                    if domain in href:
                        social_links.append(href)
                        break
        except Exception:
            pass

        return list(set(social_links))

    def _detect_industry(self, page_data: dict) -> str:
        all_text = ""
        for url, data in page_data.items():
            content = data.get("content", {})
            all_text += " ".join(str(v) for v in content.values()).lower()

        industry_keywords = {
            "interior_design": {
                "keywords": ["interior", "interiors", "renovation", "furniture", "space planning", "turnkey", "contractor"],
                "weight": 3,
            },
            "travel": {
                "keywords": ["travel", "tour", "holiday", "vacation", "flight", "hotel", "resort", "booking", "itinerary"],
                "weight": 3,
            },
            "ecommerce": {
                "keywords": ["shop online", "add to cart", "checkout", "ecommerce", "e-commerce"],
                "weight": 3,
            },
            "technology": {
                "keywords": ["software", "saas", "cloud platform", "api", "dashboard"],
                "weight": 3,
            },
            "education": {
                "keywords": ["course", "training program", "certification", "curriculum", "enrollment"],
                "weight": 3,
            },
            "healthcare": {
                "keywords": ["hospital", "clinic", "patient", "medical", "diagnosis", "treatment"],
                "weight": 3,
            },
            "finance": {
                "keywords": ["banking", "investment", "insurance", "mutual fund", "financial planning"],
                "weight": 3,
            },
            "marketing": {
                "keywords": ["advertising agency", "brand strategy", "social media marketing", "seo services"],
                "weight": 3,
            },
            "restaurant": {
                "keywords": ["restaurant", "menu", "dining", "cuisine", "chef", "food delivery"],
                "weight": 3,
            },
        }

        scores = {}
        for industry, config in industry_keywords.items():
            score = 0
            for keyword in config["keywords"]:
                count = all_text.count(keyword)
                score += count * config["weight"]
            scores[industry] = score

        if scores:
            best = max(scores, key=scores.get)
            if scores[best] > 0:
                return best

        return ""

    def _load_cache(self, url: str, cache_dir: str) -> dict:
        cache_path = Path(cache_dir) / "website_crawl_cache.json"
        if cache_path.exists():
            try:
                with open(cache_path, 'r', encoding='utf-8') as f:
                    cache = json.load(f)
                if cache.get("url") == url:
                    return cache
            except Exception:
                pass
        return None

    def _save_cache(self, url: str, result: dict, page_data: dict, cache_dir: str):
        cache_path = Path(cache_dir) / "website_crawl_cache.json"
        cache_path.parent.mkdir(parents=True, exist_ok=True)

        page_hashes = {}
        for page_url, data in page_data.items():
            page_hashes[page_url] = data.get("hash", "")

        cache = {
            "url": url,
            "crawled_at": datetime.now().isoformat(),
            "page_hashes": page_hashes,
            "website_data": result,
        }

        with open(cache_path, 'w', encoding='utf-8') as f:
            json.dump(cache, f, indent=2, ensure_ascii=False)

    def scrape_website(self, url: str) -> dict:
        return self.crawl_site(url, max_pages=1)
