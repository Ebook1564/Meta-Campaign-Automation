class PeopleSearch:
    def __init__(self, browser=None):
        self.browser = browser

    def search_linkedin_profile(self, founder_name: str, company_name: str) -> dict:
        result = {
            "linkedin_url": "",
            "founder_name": founder_name,
            "company_name": company_name,
            "confidence": 0.0,
            "serp_data": {},
        }

        if not self.browser or not self.browser.is_started():
            return result

        try:
            print("  Searching Google for LinkedIn profile...")
            serp_results = self.browser.search_linkedin_via_google(founder_name, company_name)

            if serp_results:
                best = self._find_best_match(serp_results, founder_name, company_name)
                if best:
                    result["linkedin_url"] = best["url"]
                    result["confidence"] = best["confidence"]
                    result["serp_data"] = {
                        "name": best.get("name", ""),
                        "headline": best.get("headline", ""),
                        "company": best.get("company", ""),
                        "location": best.get("location", ""),
                    }
        except Exception as e:
            print(f"Error searching people: {e}")

        return result

    def _find_best_match(self, serp_results: list, founder_name: str, company_name: str) -> dict:
        founder_parts = founder_name.lower().split()
        company_parts = company_name.lower().split()

        best_match = None
        best_score = 0

        for item in serp_results:
            score = 0
            url = item.get("url", "").lower()
            name = item.get("name", "").lower()
            headline = item.get("headline", "").lower()

            for part in founder_parts:
                if part in url:
                    score += 0.3
                if part in name:
                    score += 0.2

            for part in company_parts:
                if part.replace(" ", "") in url:
                    score += 0.3
                if part in headline:
                    score += 0.2

            if "/in/" in url:
                score += 0.1

            if score > best_score:
                best_score = score
                best_match = {
                    "url": item["url"],
                    "confidence": min(score, 1.0),
                    "name": item.get("name", ""),
                    "headline": item.get("headline", ""),
                    "company": item.get("company", ""),
                    "location": item.get("location", ""),
                }

        return best_match
