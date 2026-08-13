import requests
import json
import re
import time
import random
import urllib.parse
from pathlib import Path
from datetime import datetime
from bs4 import BeautifulSoup


class LinkedInScraper:
    def __init__(self, cookie: str = None):
        self.headers = {
            'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64; rv:102.0) Gecko/20100101 Firefox/102.0',
            'Content-type': 'application/json',
            'Csrf-Token': 'ajax:5739908118104050450'
        }
        self.cookie = cookie or self._load_cookie_from_file()
        self.cookies_dict = {
            "li_at": self.cookie,
            "JSESSIONID": "ajax:5739908118104050450"
        }

    def _load_cookie_from_file(self) -> str:
        cookie_file = Path(__file__).parent.parent / "linkedin cookies.xlsx"
        if not cookie_file.exists():
            return ""

        try:
            import openpyxl
            wb = openpyxl.load_workbook(str(cookie_file))
            ws = wb.active

            cookies = []
            for row in ws.iter_rows(values_only=True):
                if row[4] and str(row[4]).startswith("AQED"):
                    cookies.append(str(row[4]))

            for cookie in cookies:
                if self._test_cookie(cookie):
                    return cookie

            return cookies[0] if cookies else ""

        except Exception as e:
            print(f"Error loading cookie: {e}")
        return ""

    def _test_cookie(self, cookie: str) -> bool:
        try:
            test_headers = {
                'User-Agent': 'Mozilla/5.0',
                'Csrf-Token': 'ajax:5739908118104050450'
            }
            test_cookies = {
                'li_at': cookie,
                'JSESSIONID': 'ajax:5739908118104050450'
            }
            response = requests.get(
                'https://www.linkedin.com/voyager/api/me',
                headers=test_headers,
                cookies=test_cookies,
                timeout=10,
                allow_redirects=False
            )
            return response.status_code == 200
        except Exception:
            return False

    def validate_cookie(self) -> bool:
        if not self.cookie:
            return False
        return self._test_cookie(self.cookie)

    def set_cookie(self, cookie: str) -> bool:
        if self._test_cookie(cookie):
            self.cookie = cookie
            self.cookies_dict["li_at"] = cookie
            self._save_cookie_to_file(cookie)
            return True
        return False

    def _save_cookie_to_file(self, cookie: str):
        cookie_file = Path(__file__).parent.parent / "linkedin cookies.xlsx"
        try:
            import openpyxl
            if cookie_file.exists():
                wb = openpyxl.load_workbook(str(cookie_file))
                ws = wb.active
                for row in ws.iter_rows(values_only=True):
                    if row[4] and str(row[4]).startswith("AQED"):
                        ws.cell(row=row[0].row, column=5, value=cookie)
                        wb.save(str(cookie_file))
                        return
                ws.cell(row=ws.max_row + 1, column=5, value=cookie)
                wb.save(str(cookie_file))
        except Exception as e:
            print(f"Error saving cookie: {e}")

    def scrape_public_profile(self, profile_url: str) -> dict:
        result = {
            "linkedin_url": profile_url,
            "name": "",
            "headline": "",
            "designation": "",
            "current_company": "",
            "location": "",
            "about": "",
            "experience": [],
            "education": [],
            "skills": [],
        }

        try:
            from scrapling import Fetcher
            fetcher = Fetcher()

            page = fetcher.get(profile_url)

            page_text = str(page.body) if hasattr(page, 'body') else ""

            if "login" in page_text.lower() and "Sign" in page_text:
                print("  Auth wall detected on profile page")
                return result

            soup = BeautifulSoup(page_text, 'lxml')

            name_tag = soup.find('h1')
            if name_tag:
                result["name"] = name_tag.get_text(strip=True)

            headline_tag = soup.find('div', class_='text-body-medium')
            if headline_tag:
                result["headline"] = headline_tag.get_text(strip=True)
                parts = result["headline"].split(" at ")
                if len(parts) > 1:
                    result["designation"] = parts[0].strip()
                    result["current_company"] = parts[1].strip()
                else:
                    result["designation"] = result["headline"]

            location_tag = soup.find('span', class_='text-body-small')
            if location_tag:
                result["location"] = location_tag.get_text(strip=True)

            about_section = soup.find('section', id='about')
            if about_section:
                about_text = about_section.find('span', class_='inline-show-more-text')
                if about_text:
                    result["about"] = about_text.get_text(strip=True)

            experience_section = soup.find('section', id='experience')
            if experience_section:
                for item in experience_section.find_all('li'):
                    exp = {}
                    title = item.find('span', class_='visually-hidden')
                    if title:
                        exp["title"] = title.get_text(strip=True)
                    company = item.find('span', class_='t-14 t-normal')
                    if company:
                        exp["company"] = company.get_text(strip=True)
                    if exp:
                        result["experience"].append(exp)

            education_section = soup.find('section', id='education')
            if education_section:
                for item in education_section.find_all('li'):
                    edu = {}
                    school = item.find('span', class_='visually-hidden')
                    if school:
                        edu["school"] = school.get_text(strip=True)
                    degree = item.find('span', class_='t-14 t-normal')
                    if degree:
                        edu["degree"] = degree.get_text(strip=True)
                    if edu:
                        result["education"].append(edu)

            time.sleep(random.uniform(1, 2))
        except Exception as e:
            print(f"Error scraping profile: {e}")

        return result

    def scrape_company(self, company_name: str) -> dict:
        result = {
            "linkedin_url": "",
            "company_name": company_name,
            "about": "",
            "industry": "",
            "company_size": "",
            "location": "",
            "founded": "",
            "specialties": [],
            "employees_count": "",
            "website": "",
            "posts": []
        }

        try:
            company_slug = self._find_company_slug(company_name)
            if not company_slug:
                return result

            result["linkedin_url"] = f"https://www.linkedin.com/company/{company_slug}"

            if self.validate_cookie():
                company_data = self._get_company_details(company_slug)
                if company_data:
                    result["about"] = company_data.get("description", "")
                    result["industry"] = company_data.get("industry", "")
                    result["company_size"] = company_data.get("company_size", "")
                    result["founded"] = company_data.get("founded", "")
                    result["specialties"] = company_data.get("specialties", [])

            if not result["about"]:
                result = self._scrape_public_company(company_slug, result)

            time.sleep(random.uniform(1, 2))
        except Exception as e:
            print(f"Error scraping company: {e}")

        return result

    def _scrape_public_company(self, company_slug: str, result: dict) -> dict:
        try:
            from scrapling import Fetcher
            fetcher = Fetcher()

            company_url = f"https://www.linkedin.com/company/{company_slug}/about/"
            page = fetcher.get(company_url)

            page_text = str(page.body) if hasattr(page, 'body') else ""
            soup = BeautifulSoup(page_text, 'lxml')

            about_section = soup.find('section', class_='artdeco-card')
            if about_section:
                about_text = about_section.find('p')
                if about_text:
                    result["about"] = about_text.get_text(strip=True)

            for item in soup.find_all('li'):
                text = item.get_text(strip=True).lower()
                if "employees" in text:
                    result["employees_count"] = item.get_text(strip=True)
                elif "founded" in text or "established" in text:
                    result["founded"] = item.get_text(strip=True)
                elif "industry" in text:
                    result["industry"] = item.get_text(strip=True)

        except Exception as e:
            print(f"Error scraping public company: {e}")

        return result

    def _find_company_slug(self, company_name: str) -> str:
        if self.validate_cookie():
            try:
                encoded_name = urllib.parse.quote(company_name)
                api_url = f"https://www.linkedin.com/voyager/api/search/dash/clusters?decorationId=com.linkedin.voyager.dash.deco.search.SearchClusterCollection-165&origin=FACETED_SEARCH&q=all&query=(flagshipSearchIntent:SEARCH_SRP,queryParameters:(keywords:List({encoded_name}),resultType:List(COMPANIES)),includeFiltersInResponse:false)&count=5&start=0"

                response = requests.get(api_url, headers=self.headers, cookies=self.cookies_dict, timeout=20, allow_redirects=False)
                data = response.json()

                if "elements" in data:
                    for element in data["elements"][:3]:
                        if "items" in element:
                            for item in element["items"]:
                                try:
                                    company_data = item.get("itemUnion", {}).get("entityResult", {})
                                    company_name_found = company_data.get("title", {}).get("text", "")
                                    if company_name.lower() in company_name_found.lower():
                                        profile_link = company_data.get("navigationUrl", "").split("?")[0]
                                        slug = profile_link.split("/company/")[-1].split("/")[0]
                                        return slug
                                except Exception:
                                    continue

                time.sleep(random.uniform(0.5, 1.5))
            except Exception as e:
                print(f"Error finding company slug via API: {e}")

        return ""

    def _get_company_details(self, company_slug: str) -> dict:
        result = {
            "company_id": "",
            "description": "",
            "industry": "",
            "company_size": "",
            "location": "",
            "founded": "",
            "specialties": [],
        }

        try:
            company_encoded = urllib.parse.quote(company_slug)
            api_url = f"https://www.linkedin.com/voyager/api/voyagerOrganizationDashCompanies?decorationId=com.linkedin.voyager.dash.deco.organization.MiniCompany-10&q=universalName&universalName={company_encoded}"

            response = requests.get(api_url, headers=self.headers, cookies=self.cookies_dict, timeout=20, allow_redirects=False)
            data = response.json()

            if "elements" in data and data["elements"]:
                company = data["elements"][0]
                result["company_id"] = company.get("entityUrn", "").split(":")[-1]

                if "description" in company:
                    result["description"] = company["description"]
                if "industry" in company:
                    result["industry"] = company["industry"]
                if "location" in company:
                    result["location"] = company["location"]
                if "staffCount" in company:
                    result["company_size"] = str(company["staffCount"])
                if "foundedOn" in company:
                    result["founded"] = str(company["foundedOn"])
                if "specialties" in company:
                    result["specialties"] = company["specialties"]

            time.sleep(random.uniform(0.5, 1.5))
        except Exception as e:
            print(f"Error getting company details: {e}")

        return result
