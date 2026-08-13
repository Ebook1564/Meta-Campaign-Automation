import time
from ddgs import DDGS


class WebSearch:
    def __init__(self):
        self.ddgs = DDGS()
        self._last_query_time = 0
        self._min_interval = 1.0

    def _rate_limit(self):
        elapsed = time.time() - self._last_query_time
        if elapsed < self._min_interval:
            time.sleep(self._min_interval - elapsed)
        self._last_query_time = time.time()

    def search(self, query: str, max_results: int = 5) -> list:
        self._rate_limit()
        try:
            results = self.ddgs.text(query, max_results=max_results)
            return [
                {
                    "title": r.get("title", ""),
                    "url": r.get("href", ""),
                    "snippet": r.get("body", ""),
                }
                for r in results
            ]
        except Exception as e:
            print(f"Web search error: {e}")
            return []

    def search_news(self, query: str, max_results: int = 5) -> list:
        self._rate_limit()
        try:
            results = self.ddgs.news(query, max_results=max_results)
            return [
                {
                    "title": r.get("title", ""),
                    "url": r.get("url", ""),
                    "source": r.get("source", ""),
                    "date": r.get("date", ""),
                    "snippet": r.get("body", ""),
                }
                for r in results
            ]
        except Exception as e:
            print(f"News search error: {e}")
            return []

    def search_company(self, company_name: str, industry: str = "") -> list:
        query = f"{company_name}"
        if industry:
            query += f" {industry}"
        query += " company India"
        return self.search(query, max_results=5)

    def format_web_results(self, results: list) -> str:
        if not results:
            return "No web results found."
        lines = []
        for i, r in enumerate(results, 1):
            lines.append(f"[{i}] {r['title']}")
            lines.append(f"    {r['url']}")
            lines.append(f"    {r['snippet'][:200]}")
            lines.append("")
        return "\n".join(lines)
