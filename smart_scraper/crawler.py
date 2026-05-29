"""
Site Crawler - Discovers and navigates product pages across a website.
Supports both static (requests) and dynamic (Playwright) page loading.
"""

import time
import random
import logging
from typing import Set, List, Optional, Tuple
from urllib.parse import urljoin, urlparse, parse_qs, urlencode, urlunparse
from collections import deque

import requests
from bs4 import BeautifulSoup
from fake_useragent import UserAgent

from .config import (
    ScraperConfig, PRODUCT_LINK_SELECTORS, PAGINATION_SELECTORS,
)
from .intelligence import classify_page, clean_text

logger = logging.getLogger(__name__)


class PageFetcher:
    """Handles HTTP requests with advanced anti-bot bypass and stealth request headers."""

    def __init__(self, config: ScraperConfig):
        self.config = config
        from .anti_bot import StealthSession
        self.stealth = StealthSession(
            proxy=config.proxy,
            min_delay=max(config.crawl_delay - 0.5, 0.5),
            max_delay=config.crawl_delay + 1.5
        )

    def fetch(self, url: str) -> Optional[Tuple[str, int]]:
        """
        Fetch a URL using the advanced stealth request mechanism.
        Returns (html_content, status_code) or None on failure.
        """
        return self.stealth.fetch(
            url,
            max_retries=self.config.max_retries,
            timeout=self.config.request_timeout
        )

    def close(self):
        """Close the stealth session."""
        self.stealth.close()


class BrowserFetcher:
    """Handles page loading using Playwright for JS-rendered pages."""

    def __init__(self, config: ScraperConfig):
        self.config = config
        self.browser = None
        self.context = None
        self._playwright = None

    def _ensure_browser(self):
        """Initialize browser if not already running."""
        if self.browser:
            return

        try:
            from playwright.sync_api import sync_playwright
            self._playwright = sync_playwright().start()
            self.browser = self._playwright.chromium.launch(
                headless=self.config.headless,
            )
            self.context = self.browser.new_context(
                viewport={'width': 1920, 'height': 1080},
                user_agent='Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            )
        except ImportError:
            logger.error("Playwright not installed. Run: pip install playwright && playwright install chromium")
            raise
        except Exception as e:
            logger.error(f"Failed to launch browser: {e}")
            raise

    def fetch(self, url: str) -> Optional[Tuple[str, int]]:
        """Fetch a page using browser automation."""
        self._ensure_browser()

        try:
            page = self.context.new_page()

            response = page.goto(url, timeout=self.config.browser_timeout, wait_until='domcontentloaded')

            # Wait for dynamic content
            if self.config.wait_for_selector:
                try:
                    page.wait_for_selector(self.config.wait_for_selector, timeout=10000)
                except Exception:
                    pass

            # Wait for network idle
            try:
                page.wait_for_load_state('networkidle', timeout=15000)
            except Exception:
                pass

            # Scroll to load lazy content
            if self.config.scroll_page:
                self._scroll_page(page)

            html = page.content()
            status = response.status if response else 200

            page.close()

            return (html, status)

        except Exception as e:
            logger.error(f"Browser fetch error for {url}: {e}")
            return None

    def _scroll_page(self, page):
        """Scroll page to trigger lazy loading."""
        try:
            page.evaluate("""
                async () => {
                    const delay = ms => new Promise(resolve => setTimeout(resolve, ms));
                    const height = document.body.scrollHeight;
                    const step = window.innerHeight;
                    for (let pos = 0; pos < height; pos += step) {
                        window.scrollTo(0, pos);
                        await delay(300);
                    }
                    window.scrollTo(0, 0);
                }
            """)
            time.sleep(1)
        except Exception:
            pass

    def close(self):
        """Close browser."""
        if self.context:
            self.context.close()
        if self.browser:
            self.browser.close()
        if self._playwright:
            self._playwright.stop()


class SiteCrawler:
    """
    Crawls a website to discover product pages.
    Uses BFS with depth limiting and domain restriction.
    """

    def __init__(self, config: ScraperConfig):
        self.config = config
        self.fetcher = PageFetcher(config)
        self.browser_fetcher = None
        if config.use_browser:
            self.browser_fetcher = BrowserFetcher(config)

        self.visited: Set[str] = set()
        self.product_urls: List[str] = []
        self.listing_urls: List[str] = []
        self.errors: List[str] = []

    def _get_fetcher(self):
        """Get the appropriate fetcher."""
        if self.config.use_browser and self.browser_fetcher:
            return self.browser_fetcher
        return self.fetcher

    def crawl(self, start_url: str, progress_callback=None) -> dict:
        """
        Crawl a website starting from the given URL.
        Uses a thread pool to crawl pages concurrently for maximum performance.
        """
        import concurrent.futures
        parsed_start = urlparse(start_url)
        base_domain = parsed_start.netloc

        # Queue of URLs to check: list of (url, depth)
        queue = deque([(start_url, 0)])
        self.visited = set()
        self.product_urls = []
        self.listing_urls = []
        
        concurrency = self.config.concurrency if not self.config.use_browser else 1

        # We fetch pages in batches
        with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as executor:
            while queue and len(self.visited) < self.config.max_pages:
                # Determine how many pages we can grab in this batch
                batch = []
                while queue and len(batch) < concurrency:
                    u, d = queue.popleft()
                    u_norm = self._normalize_url(u)
                    
                    if u_norm not in self.visited and d <= self.config.max_depth and not self._is_static_resource(u_norm):
                        batch.append((u_norm, d))
                        self.visited.add(u_norm)

                if not batch:
                    continue

                # Submit batch to executor
                future_to_item = {}
                for u, d in batch:
                    if progress_callback:
                        progress_callback(len(self.visited), len(self.product_urls), u)
                    
                    fetcher = self._get_fetcher()
                    future = executor.submit(fetcher.fetch, u)
                    future_to_item[future] = (u, d)

                # Process results as they complete
                for future in concurrent.futures.as_completed(future_to_item):
                    u, d = future_to_item[future]
                    try:
                        result = future.result()
                        if not result:
                            self.errors.append(f"Failed to fetch: {u}")
                            continue

                        html, status = result
                        page_type = classify_page(html, u)

                        if page_type == 'product':
                            self.product_urls.append(u)
                            logger.info(f"[PRODUCT] {u}")
                        elif page_type == 'listing':
                            self.listing_urls.append(u)
                            logger.info(f"[LISTING] {u}")

                            # Extract product links from listing pages
                            soup = BeautifulSoup(html, 'lxml')
                            product_links = self._find_product_links(soup, u, base_domain)
                            for link in product_links:
                                if link not in self.visited and len(self.visited) < self.config.max_pages:
                                    queue.append((link, d + 1))

                            # Find pagination links
                            if self.config.follow_pagination:
                                next_page = self._find_next_page(soup, u)
                                if next_page and next_page not in self.visited:
                                    queue.append((next_page, d))

                        # Find additional links to crawl
                        if d < self.config.max_depth:
                            soup = BeautifulSoup(html, 'lxml') if page_type != 'listing' else soup
                            links = self._find_crawlable_links(soup, u, base_domain)
                            for link in links:
                                if link not in self.visited:
                                    queue.append((link, d + 1))

                    except Exception as e:
                        self.errors.append(f"Error fetching {u}: {e}")
                        logger.error(f"Error in crawler thread: {e}")

        return {
            'product_urls': self.product_urls,
            'listing_urls': self.listing_urls,
            'total_crawled': len(self.visited),
            'errors': self.errors,
        }

    def fetch_page(self, url: str) -> Optional[str]:
        """Fetch a single page and return HTML."""
        fetcher = self._get_fetcher()
        result = fetcher.fetch(url)
        return result[0] if result else None

    def _find_product_links(self, soup: BeautifulSoup, base_url: str, domain: str) -> List[str]:
        """Find product links on a listing/category page."""
        links = set()

        for selector in PRODUCT_LINK_SELECTORS:
            try:
                elements = soup.select(selector)
                for el in elements:
                    href = el.get('href')
                    if href:
                        full_url = urljoin(base_url, href)
                        parsed = urlparse(full_url)
                        if parsed.netloc == domain and not self._is_static_resource(full_url):
                            links.add(self._normalize_url(full_url))
            except Exception:
                continue

        # Also find links that might be product links based on URL patterns
        for a in soup.find_all('a', href=True):
            href = a['href']
            full_url = urljoin(base_url, href)
            parsed = urlparse(full_url)

            if parsed.netloc != domain:
                continue

            path = parsed.path.lower()
            product_patterns = ['/product/', '/products/', '/item/', '/p/', '/dp/', '/pd/']

            for pattern in product_patterns:
                if pattern in path:
                    links.add(self._normalize_url(full_url))
                    break

        return list(links)

    def _find_next_page(self, soup: BeautifulSoup, current_url: str) -> Optional[str]:
        """Find the next page link for pagination."""
        for selector in PAGINATION_SELECTORS:
            try:
                el = soup.select_one(selector)
                if el:
                    href = el.get('href')
                    if href:
                        return urljoin(current_url, href)
            except Exception:
                continue

        # Try URL-based pagination
        parsed = urlparse(current_url)
        params = parse_qs(parsed.query)

        # Check for page parameter
        for page_param in ['page', 'p', 'pg', 'start', 'offset']:
            if page_param in params:
                try:
                    current_page = int(params[page_param][0])
                    params[page_param] = [str(current_page + 1)]
                    new_query = urlencode(params, doseq=True)
                    return urlunparse(parsed._replace(query=new_query))
                except (ValueError, IndexError):
                    continue

        return None

    def _find_crawlable_links(self, soup: BeautifulSoup, base_url: str, domain: str) -> List[str]:
        """Find links worth crawling (categories, listings)."""
        links = set()
        crawl_patterns = [
            '/category/', '/categories/', '/collection/', '/collections/',
            '/shop/', '/browse/', '/catalog/', '/department/',
        ]

        for a in soup.find_all('a', href=True):
            href = a['href']
            full_url = urljoin(base_url, href)
            parsed = urlparse(full_url)

            if parsed.netloc != domain:
                continue

            path = parsed.path.lower()

            for pattern in crawl_patterns:
                if pattern in path:
                    links.add(self._normalize_url(full_url))
                    break

        return list(links)[:50]  # limit discovery links

    @staticmethod
    def _normalize_url(url: str) -> str:
        """Normalize URL for deduplication."""
        parsed = urlparse(url)
        # Remove fragment and trailing slash
        path = parsed.path.rstrip('/')
        # Remove common tracking params
        params = parse_qs(parsed.query)
        tracking_params = {'utm_source', 'utm_medium', 'utm_campaign', 'utm_content',
                          'utm_term', 'ref', 'source', 'fbclid', 'gclid'}
        clean_params = {k: v for k, v in params.items() if k.lower() not in tracking_params}
        query = urlencode(clean_params, doseq=True)

        return urlunparse((parsed.scheme, parsed.netloc, path, '', query, ''))

    @staticmethod
    def _is_static_resource(url: str) -> bool:
        """Check if URL points to a static resource (not a page)."""
        static_extensions = {
            '.jpg', '.jpeg', '.png', '.gif', '.svg', '.webp', '.ico',
            '.css', '.js', '.woff', '.woff2', '.ttf', '.eot',
            '.pdf', '.zip', '.rar', '.mp4', '.mp3', '.avi',
            '.xml', '.json', '.rss', '.atom',
        }
        path = urlparse(url).path.lower()
        return any(path.endswith(ext) for ext in static_extensions)

    def close(self):
        """Clean up resources."""
        self.fetcher.close()
        if self.browser_fetcher:
            self.browser_fetcher.close()
