import re
import hashlib
from urllib.parse import urljoin, urlparse
from typing import Optional


class WebCrawler:
    SKIP_PATTERNS = [
        '/blog', '/news', '/article', '/post',
        '/login', '/signup', '/sign-up', '/register',
        '/cart', '/checkout', '/payment',
        '/privacy', '/terms', '/policy', '/legal',
        '/faq', '/help', '/support',
        '/sitemap', '/robots',
        '.pdf', '.jpg', '.jpeg', '.png', '.gif', '.svg',
        '.css', '.js', '.xml', '.json',
        'mailto:', 'tel:', 'javascript:',
        '#', '?', '&',
    ]

    PAGE_PATTERNS = {
        'about': [
            '/about', '/about-us', '/about-me', '/company',
            '/our-story', '/who-we-are', '/overview', '/profile',
        ],
        'services': [
            '/service', '/services', '/solution', '/solutions',
            '/offering', '/offerings', '/what-we-do', '/capabilities',
        ],
        'contact': [
            '/contact', '/contact-us', '/contact-me', '/get-in-touch',
            '/reach-us', '/enquiry', '/inquiry',
        ],
        'team': [
            '/team', '/our-team', '/the-team', '/meet-the-team',
            '/founders', '/founder', '/leadership', '/people',
            '/about/team', '/about/leadership', '/about/people',
        ],
        'products': [
            '/product', '/products', '/pricing', '/plans',
            '/packages', '/shop', '/store',
        ],
        'testimonials': [
            '/testimonial', '/testimonials', '/review', '/reviews',
            '/client', '/clients', '/feedback',
        ],
        'case_studies': [
            '/case-study', '/case-studies', '/portfolio', '/work',
            '/projects', '/gallery',
        ],
    }

    def __init__(self, base_url: str, max_pages: int = 30):
        self.base_url = base_url.rstrip('/')
        self.max_pages = max_pages
        self.domain = urlparse(base_url).netloc
        self.visited = set()
        self.discovered = []

    def discover_urls(self) -> list:
        urls = self._try_sitemap()
        if not urls:
            urls = self._crawl_nav_links()

        filtered = []
        for url in urls:
            if len(filtered) >= self.max_pages:
                break
            if self._should_skip(url):
                continue
            normalized = self._normalize_url(url)
            if normalized and normalized not in [self._normalize_url(u) for u in filtered]:
                filtered.append(normalized)

        return filtered[:self.max_pages]

    def _try_sitemap(self) -> list:
        urls = []
        sitemap_urls = [
            f"{self.base_url}/sitemap.xml",
            f"{self.base_url}/sitemap_index.xml",
        ]

        for sitemap_url in sitemap_urls:
            try:
                from scrapling import Fetcher
                page = Fetcher().get(sitemap_url)
                if page and page.status == 200:
                    content = str(page.html_content) if hasattr(page, 'html_content') else str(page)
                    loc_matches = re.findall(r'<loc>(.*?)</loc>', content)
                    for loc in loc_matches:
                        if self._is_same_domain(loc):
                            urls.append(loc)
                    if urls:
                        return urls
            except Exception:
                continue

        return urls

    def _crawl_nav_links(self) -> list:
        urls = [self.base_url]
        try:
            from scrapling import Fetcher
            page = Fetcher().get(self.base_url)
            if not page:
                return urls

            nav_selectors = [
                'nav a[href]',
                'header a[href]',
                'footer a[href]',
                '.nav a[href]',
                '.navbar a[href]',
                '.menu a[href]',
                '#menu a[href]',
                '.navigation a[href]',
            ]

            for selector in nav_selectors:
                try:
                    links = page.css(selector)
                    for link in links:
                        href = link.attrib.get('href', '') if hasattr(link, 'attrib') else ''
                        if href and self._is_same_domain(href):
                            urls.append(href)
                except Exception:
                    continue

            all_links = page.css('a[href]')
            for link in all_links:
                try:
                    href = link.attrib.get('href', '') if hasattr(link, 'attrib') else ''
                    if href and self._is_same_domain(href):
                        text = link.text if hasattr(link, 'text') else str(link)
                        text = text.lower().strip()
                        if any(keyword in text for keyword in ['about', 'service', 'contact', 'team', 'product', 'testimonial']):
                            normalized = self._normalize_url(href)
                            if normalized and normalized not in urls:
                                urls.append(normalized)
                except Exception:
                    continue

        except Exception:
            pass

        return urls

    def _should_skip(self, url: str) -> bool:
        url_lower = url.lower()
        return any(pattern in url_lower for pattern in self.SKIP_PATTERNS)

    def _is_same_domain(self, url: str) -> bool:
        try:
            parsed = urlparse(url)
            if not parsed.netloc:
                return True
            return parsed.netloc == self.domain or parsed.netloc.endswith(f'.{self.domain}')
        except Exception:
            return False

    def _normalize_url(self, url: str) -> str:
        try:
            url = urljoin(self.base_url + '/', url)
            parsed = urlparse(url)
            normalized = f"{parsed.scheme}://{parsed.netloc}{parsed.path.rstrip('/')}"
            if normalized == self.base_url:
                return self.base_url + '/'
            return normalized
        except Exception:
            return ''

    def classify_page(self, url: str) -> str:
        url_lower = url.lower()
        for page_type, patterns in self.PAGE_PATTERNS.items():
            if any(pattern in url_lower for pattern in patterns):
                return page_type
        return 'general'

    def extract_page_hash(self, soup) -> str:
        try:
            for tag in soup.css('script, style, nav, header, footer'):
                tag.decompose()
            text = soup.get_text(separator=' ', strip=True)
            text = re.sub(r'\s+', ' ', text)
            return hashlib.sha256(text.encode()).hexdigest()[:16]
        except Exception:
            return ''

    def extract_founder_social(self, soup) -> dict:
        social = {}
        social_domains = {
            'linkedin.com': 'linkedin',
            'twitter.com': 'twitter',
            'x.com': 'twitter',
            'instagram.com': 'instagram',
            'facebook.com': 'facebook',
        }

        try:
            for link in soup.css('a[href]'):
                href = link.attrib.get('href', '') if hasattr(link, 'attrib') else ''
                if not href:
                    continue

                text = (link.text or '').lower().strip()
                parent_text = ''
                try:
                    parent = link.parent
                    if parent:
                        parent_text = (parent.text or '').lower().strip()
                except Exception:
                    pass

                combined = text + ' ' + parent_text
                is_personal = any(w in combined for w in [
                    'founder', 'ceo', 'director', 'owner', 'managing',
                    'co-founder', 'md', 'chairman', 'profile',
                ])

                for domain, platform in social_domains.items():
                    if domain in href and is_personal:
                        if platform not in social:
                            social[platform] = href
                        break
        except Exception:
            pass

        return social
