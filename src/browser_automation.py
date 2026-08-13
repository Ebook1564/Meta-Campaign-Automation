import re
import time
import requests
from urllib.parse import quote_plus


class BrowserAutomation:
    def __init__(self):
        self.browser = None
        self.playwright = None
        self._started = False

    def start(self):
        if self._started:
            return
        try:
            from playwright.sync_api import sync_playwright
            self.playwright = sync_playwright().start()
            self.browser = self.playwright.chromium.launch(headless=True)
            self._started = True
        except Exception as e:
            print(f"Error starting browser: {e}")
            self._started = False

    def stop(self):
        try:
            if self.browser:
                self.browser.close()
            if self.playwright:
                self.playwright.stop()
        except Exception:
            pass
        finally:
            self.browser = None
            self.playwright = None
            self._started = False

    def is_started(self) -> bool:
        return self._started and self.browser is not None

    def search_linkedin_via_google(self, founder_name: str, company_name: str) -> list:
        results = []

        try:
            query = f'site:linkedin.com/in "{founder_name}" "{company_name}"'

            search_url = f"https://www.google.com/search?q={quote_plus(query)}&num=10"

            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
                'Accept-Language': 'en-US,en;q=0.5',
                'Accept-Encoding': 'gzip, deflate',
                'Connection': 'keep-alive',
            }

            response = requests.get(search_url, headers=headers, timeout=15, allow_redirects=True)
            content = response.text

            results = self._parse_serp_results(content, founder_name, company_name)
        except Exception as e:
            print(f"Error on search: {e}")

        return results

    def search_company_via_google(self, company_name: str) -> str:
        try:
            query = f'site:linkedin.com/company "{company_name}"'

            search_url = f"https://www.google.com/search?q={quote_plus(query)}&num=5"

            headers = {
                'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8',
                'Accept-Language': 'en-US,en;q=0.5',
            }

            response = requests.get(search_url, headers=headers, timeout=15, allow_redirects=True)
            content = response.text

            slug = self._extract_company_slug(content)
            return slug
        except Exception as e:
            print(f"Error on company search: {e}")

        return ""

    def _parse_serp_results(self, html_content: str, founder_name: str, company_name: str) -> list:
        results = []

        url_pattern = r'linkedin\.com/in/([a-zA-Z0-9_-]+(?:/[a-zA-Z0-9_-]+)*)'
        url_matches = list(set(re.findall(url_pattern, html_content)))

        for url_path in url_matches:
            full_url = f"https://www.linkedin.com/in/{url_path}"

            result = {
                "url": full_url,
                "name": founder_name.title(),
                "headline": f"at {company_name}",
                "company": company_name,
                "location": ""
            }
            results.append(result)

        return results

    def _extract_company_slug(self, html_content: str) -> str:
        pattern = r'linkedin\.com/company/([a-zA-Z0-9_-]+)'
        match = re.search(pattern, html_content)
        if match:
            return match.group(1)
        return ""
