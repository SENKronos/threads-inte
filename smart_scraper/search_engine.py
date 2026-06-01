"""
Search Engine — Internet-wide product discovery without any API keys.
Uses DuckDuckGo HTML search + direct site search to find product pages.
"""

import re
import logging
import time
import random
from typing import List, Dict, Optional
from urllib.parse import quote_plus, urljoin, urlparse

from bs4 import BeautifulSoup
from .anti_bot import StealthSession

try:
    from .source_intelligence import KNOWN_ECOMMERCE_DOMAINS
except Exception:
    KNOWN_ECOMMERCE_DOMAINS = set()

logger = logging.getLogger(__name__)


# ── Known E-Commerce Domain Patterns ─────────────────────────────────────

ECOMMERCE_DOMAINS = {
    # Global
    "amazon.com", "amazon.co.uk", "amazon.de", "amazon.co.jp",
    "ebay.com", "ebay.co.uk",
    "aliexpress.com", "alibaba.com",
    "walmart.com", "target.com", "bestbuy.com",
    "etsy.com", "wish.com",
    # Southeast Asia
    "shopee.co.th", "shopee.sg", "shopee.com.my", "shopee.vn",
    "lazada.co.th", "lazada.sg", "lazada.com.my", "lazada.vn",
    # Thai retailers
    "thaiwatsadu.com", "homepro.co.th", "dohome.co.th",
    "pro1globalhomecenter.com", "megahome.co.th",
    "jd.co.th", "central.co.th", "powerbuy.co.th",
    "ofm.co.th", "siamgloballhouse.com",
    # Others
    "newegg.com", "bhphotovideo.com", "overstock.com",
    "wayfair.com", "homedepot.com", "lowes.com",
}
ECOMMERCE_DOMAINS = ECOMMERCE_DOMAINS | KNOWN_ECOMMERCE_DOMAINS

# Keywords that indicate a product page (in URL path)
PRODUCT_PATH_SIGNALS = [
    "/product/", "/products/", "/item/", "/dp/",
    "/pd/", "/p/", "/ip/", "/detail/",
    "/buy/", "/shop/", "/goods/",
]


class ProductSearchEngine:
    """
    Discovers product pages across the internet for a given product name.
    Uses DuckDuckGo HTML search (zero API, zero cost) with stealth requests.
    """

    def __init__(self, proxy: str = None):
        self.stealth = StealthSession(proxy=proxy, min_delay=2.0, max_delay=5.0)

    def search(self, product_name: str, max_results: int = 15) -> List[Dict]:
        """
        Search the internet for a product and return discovered URLs.
        
        Returns a list of dicts:
            [{"url": "...", "title": "...", "snippet": "...", "domain": "...", "is_ecommerce": bool}, ...]
        """
        logger.info(f"[SearchEngine] Searching for: {product_name}")
        results = []

        # Strategy 1: DuckDuckGo HTML search
        ddg_results = self._search_duckduckgo(product_name, max_results)
        results.extend(ddg_results)

        # Strategy 2: Google search
        google_results = self._search_google(product_name, max_results)
        results.extend(google_results)

        # Strategy 3: Bing search
        bing_results = self._search_bing(product_name, max_results)
        results.extend(bing_results)

        # Strategy 4: Yahoo search
        yahoo_results = self._search_yahoo(product_name, max_results)
        results.extend(yahoo_results)

        # Deduplicate by URL
        seen_urls = set()
        unique_results = []
        for r in results:
            url_key = r["url"].rstrip("/").lower()
            if url_key not in seen_urls:
                seen_urls.add(url_key)
                unique_results.append(r)

        # Sort: e-commerce domains first, then by relevance
        unique_results.sort(key=lambda x: (not x.get("is_ecommerce", False), 0))

        logger.info(f"[SearchEngine] Found {len(unique_results)} unique results across all engines")
        return unique_results[:max_results]

    def _search_duckduckgo(self, query: str, max_results: int) -> List[Dict]:
        """Search DuckDuckGo HTML version (no API needed)."""
        results = []
        try:
            url = f"https://html.duckduckgo.com/html/?q={quote_plus(query)}"
            response = self.stealth.fetch(url, max_retries=2, timeout=15)

            if not response:
                logger.warning("[SearchEngine] DuckDuckGo search failed")
                return results

            html, status = response
            soup = BeautifulSoup(html, "lxml")

            for result_div in soup.select(".result"):
                link_tag = result_div.select_one("a.result__a")
                snippet_tag = result_div.select_one(".result__snippet")

                if not link_tag:
                    continue

                href = link_tag.get("href", "")
                title = link_tag.get_text(strip=True)
                snippet = snippet_tag.get_text(strip=True) if snippet_tag else ""

                # DuckDuckGo wraps URLs in redirects, extract the real URL
                real_url = self._extract_ddg_url(href)
                if not real_url:
                    continue

                parsed = urlparse(real_url)
                domain = parsed.netloc.lower().removeprefix("www.")
                is_ecom = self._is_ecommerce(domain, real_url)

                results.append({
                    "url": real_url,
                    "title": title,
                    "snippet": snippet,
                    "domain": domain,
                    "is_ecommerce": is_ecom,
                    "source": "DuckDuckGo",
                })

                if len(results) >= max_results:
                    break

        except Exception as e:
            logger.error(f"[SearchEngine] DuckDuckGo error: {e}")

        return results

    def _search_google(self, query: str, max_results: int) -> List[Dict]:
        """Search Google HTML (no API needed)."""
        results = []
        try:
            url = f"https://www.google.com/search?q={quote_plus(query)}&num={max_results}"
            response = self.stealth.fetch(url, max_retries=2, timeout=15)

            if not response:
                logger.warning("[SearchEngine] Google search failed")
                return results

            html, status = response
            soup = BeautifulSoup(html, "lxml")

            # Google search result containers
            for g in soup.select("div.g, div[data-hveid]"):
                link_tag = g.select_one("a[href^='http']")
                if not link_tag:
                    continue

                href = link_tag.get("href", "")
                if not href.startswith("http"):
                    continue

                # Skip Google's own pages
                parsed = urlparse(href)
                if "google" in parsed.netloc:
                    continue

                title_tag = g.select_one("h3")
                snippet_tag = g.select_one("div[data-sncf], span.st, div.VwiC3b")

                title = title_tag.get_text(strip=True) if title_tag else ""
                snippet = snippet_tag.get_text(strip=True) if snippet_tag else ""

                domain = parsed.netloc.lower().removeprefix("www.")
                is_ecom = self._is_ecommerce(domain, href)

                results.append({
                    "url": href,
                    "title": title,
                    "snippet": snippet,
                    "domain": domain,
                    "is_ecommerce": is_ecom,
                    "source": "Google",
                })

                if len(results) >= max_results:
                    break

        except Exception as e:
            logger.error(f"[SearchEngine] Google error: {e}")

        return results

    def _search_bing(self, query: str, max_results: int) -> List[Dict]:
        """Search Bing HTML (no API needed)."""
        results = []
        try:
            url = f"https://www.bing.com/search?q={quote_plus(query)}"
            response = self.stealth.fetch(url, max_retries=2, timeout=15)

            if not response:
                return results

            html, status = response
            soup = BeautifulSoup(html, "lxml")

            for li in soup.select("li.b_algo"):
                link_tag = li.select_one("h2 a")
                if not link_tag:
                    continue

                href = link_tag.get("href", "")
                title = link_tag.get_text(strip=True)
                
                snippet_tag = li.select_one(".b_caption p")
                snippet = snippet_tag.get_text(strip=True) if snippet_tag else ""

                if not href.startswith("http"):
                    continue

                parsed = urlparse(href)
                domain = parsed.netloc.lower().removeprefix("www.")
                is_ecom = self._is_ecommerce(domain, href)

                results.append({
                    "url": href,
                    "title": title,
                    "snippet": snippet,
                    "domain": domain,
                    "is_ecommerce": is_ecom,
                    "source": "Bing",
                })

                if len(results) >= max_results:
                    break
        except Exception as e:
            logger.error(f"[SearchEngine] Bing error: {e}")
        return results

    def _search_yahoo(self, query: str, max_results: int) -> List[Dict]:
        """Search Yahoo HTML (no API needed)."""
        results = []
        try:
            url = f"https://search.yahoo.com/search?p={quote_plus(query)}"
            response = self.stealth.fetch(url, max_retries=2, timeout=15)

            if not response:
                return results

            html, status = response
            soup = BeautifulSoup(html, "lxml")

            for div in soup.select("div.algo"):
                link_tag = div.select_one("h3 a")
                if not link_tag:
                    continue

                href = link_tag.get("href", "")
                title = link_tag.get_text(strip=True)
                
                snippet_tag = div.select_one(".compTitle ~ div")
                snippet = snippet_tag.get_text(strip=True) if snippet_tag else ""

                if not href.startswith("http"):
                    continue

                # Yahoo redirects sometimes, decode if needed
                if "yahoo.com/rv" in href:
                    parsed_href = urlparse(href)
                    if "RU=" in parsed_href.query:
                        from urllib.parse import unquote, parse_qs
                        params = parse_qs(parsed_href.query)
                        if "RU" in params:
                            href = unquote(params["RU"][0])

                parsed = urlparse(href)
                domain = parsed.netloc.lower().removeprefix("www.")
                is_ecom = self._is_ecommerce(domain, href)

                results.append({
                    "url": href,
                    "title": title,
                    "snippet": snippet,
                    "domain": domain,
                    "is_ecommerce": is_ecom,
                    "source": "Yahoo",
                })

                if len(results) >= max_results:
                    break
        except Exception as e:
            logger.error(f"[SearchEngine] Yahoo error: {e}")
        return results

    def _extract_ddg_url(self, href: str) -> Optional[str]:
        """Extract the real URL from a DuckDuckGo redirect wrapper."""
        if not href:
            return None

        # DuckDuckGo uses //duckduckgo.com/l/?uddg=<encoded_url>
        if "uddg=" in href:
            from urllib.parse import unquote, parse_qs, urlparse as _urlparse
            parsed = _urlparse(href)
            params = parse_qs(parsed.query)
            if "uddg" in params:
                return unquote(params["uddg"][0])

        # Direct link
        if href.startswith("http"):
            return href

        return None

    def _is_ecommerce(self, domain: str, url: str) -> bool:
        """Check if a URL is likely an e-commerce product page."""
        # Check against known domains
        for ecom_domain in ECOMMERCE_DOMAINS:
            if ecom_domain in domain:
                return True

        # Check URL path patterns
        path = urlparse(url).path.lower()
        for signal in PRODUCT_PATH_SIGNALS:
            if signal in path:
                return True

        return False

    def close(self):
        """Clean up resources."""
        self.stealth.close()
