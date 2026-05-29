"""
Anti-Bot Bypass Engine — Advanced stealth request module.
Mimics real browser behavior to avoid detection and blocking.
"""

import time
import random
import logging
import hashlib
from typing import Optional, Tuple, Dict
from urllib.parse import urlparse

import requests
from fake_useragent import UserAgent

logger = logging.getLogger(__name__)


# ── Realistic Browser Fingerprints ────────────────────────────────────────

BROWSER_PROFILES = [
    {
        "name": "Chrome Windows",
        "headers": {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
            "Accept-Encoding": "gzip, deflate, br",
            "Sec-Ch-Ua": '"Google Chrome";v="125", "Chromium";v="125", "Not.A/Brand";v="24"',
            "Sec-Ch-Ua-Mobile": "?0",
            "Sec-Ch-Ua-Platform": '"Windows"',
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "none",
            "Sec-Fetch-User": "?1",
            "Upgrade-Insecure-Requests": "1",
            "Cache-Control": "max-age=0",
        }
    },
    {
        "name": "Firefox Windows",
        "headers": {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64; rv:126.0) Gecko/20100101 Firefox/126.0",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.5",
            "Accept-Encoding": "gzip, deflate, br",
            "Connection": "keep-alive",
            "Upgrade-Insecure-Requests": "1",
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "none",
            "Sec-Fetch-User": "?1",
        }
    },
    {
        "name": "Chrome Mac",
        "headers": {
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
            "Accept-Encoding": "gzip, deflate, br",
            "Sec-Ch-Ua": '"Google Chrome";v="125", "Chromium";v="125", "Not.A/Brand";v="24"',
            "Sec-Ch-Ua-Mobile": "?0",
            "Sec-Ch-Ua-Platform": '"macOS"',
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "none",
            "Sec-Fetch-User": "?1",
            "Upgrade-Insecure-Requests": "1",
        }
    },
    {
        "name": "Edge Windows",
        "headers": {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36 Edg/125.0.0.0",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,image/apng,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
            "Accept-Encoding": "gzip, deflate, br",
            "Sec-Ch-Ua": '"Microsoft Edge";v="125", "Chromium";v="125", "Not.A/Brand";v="24"',
            "Sec-Ch-Ua-Mobile": "?0",
            "Sec-Ch-Ua-Platform": '"Windows"',
            "Sec-Fetch-Dest": "document",
            "Sec-Fetch-Mode": "navigate",
            "Sec-Fetch-Site": "none",
            "Sec-Fetch-User": "?1",
            "Upgrade-Insecure-Requests": "1",
        }
    },
]


class StealthSession:
    """
    A stealth HTTP session that mimics real browser behavior.
    Features:
      - Rotating browser fingerprints
      - Realistic referer chains
      - Cookie jar persistence
      - Human-like request timing
      - Exponential backoff retries
      - Per-domain rate limiting
    """

    def __init__(self, proxy: str = None, min_delay: float = 1.0, max_delay: float = 4.0):
        self.session = requests.Session()
        self.proxy = proxy
        self.min_delay = min_delay
        self.max_delay = max_delay
        self._last_request_time: Dict[str, float] = {}
        self._request_count = 0
        self._profile = random.choice(BROWSER_PROFILES)
        self._ua = UserAgent(fallback=self._profile["headers"]["User-Agent"])

        # Configure proxy
        if proxy:
            self.session.proxies = {"http": proxy, "https": proxy}

        # Set initial headers from selected browser profile
        self.session.headers.update(self._profile["headers"])
        logger.info(f"[StealthSession] Using profile: {self._profile['name']}")

    def _human_delay(self, domain: str):
        """Simulate human-like browsing delays per domain."""
        now = time.time()
        last = self._last_request_time.get(domain, 0)
        elapsed = now - last

        # Base delay + random jitter to look human
        base_delay = random.uniform(self.min_delay, self.max_delay)

        # Occasionally add a longer "reading" pause (like a real user)
        if random.random() < 0.15:
            base_delay += random.uniform(2.0, 5.0)

        if elapsed < base_delay:
            sleep_for = base_delay - elapsed
            time.sleep(sleep_for)

        self._last_request_time[domain] = time.time()

    def _rotate_fingerprint(self):
        """Rotate browser fingerprint every N requests."""
        self._request_count += 1
        if self._request_count % random.randint(8, 15) == 0:
            self._profile = random.choice(BROWSER_PROFILES)
            self.session.headers.update(self._profile["headers"])
            logger.debug(f"[StealthSession] Rotated to profile: {self._profile['name']}")

    def _build_referer(self, url: str) -> Optional[str]:
        """Build a realistic referer header (e.g., Google search or same domain)."""
        parsed = urlparse(url)
        referers = [
            f"https://www.google.com/search?q={parsed.netloc}",
            f"https://www.google.com/",
            f"https://{parsed.netloc}/",
            None,  # Sometimes no referer
        ]
        return random.choice(referers)

    def fetch(self, url: str, max_retries: int = 3, timeout: int = 20) -> Optional[Tuple[str, int]]:
        """
        Fetch a URL with full stealth bypass.
        Returns (html_content, status_code) or None on failure.
        """
        parsed = urlparse(url)
        domain = parsed.netloc

        self._human_delay(domain)
        self._rotate_fingerprint()

        # Set referer
        referer = self._build_referer(url)
        if referer:
            self.session.headers["Referer"] = referer
        elif "Referer" in self.session.headers:
            del self.session.headers["Referer"]

        for attempt in range(max_retries):
            try:
                # Rotate user agent on each retry
                try:
                    self.session.headers["User-Agent"] = self._ua.random
                except Exception:
                    pass

                response = self.session.get(
                    url,
                    timeout=timeout,
                    allow_redirects=True,
                )

                if response.status_code == 200:
                    # Try to get encoding right
                    response.encoding = response.apparent_encoding or 'utf-8'
                    return response.text, response.status_code

                elif response.status_code == 403:
                    logger.warning(f"[StealthSession] 403 Forbidden on {url}, retrying with new fingerprint...")
                    self._profile = random.choice(BROWSER_PROFILES)
                    self.session.headers.update(self._profile["headers"])
                    time.sleep(random.uniform(3, 7))

                elif response.status_code == 429:
                    wait = (2 ** attempt) * random.uniform(3, 6)
                    logger.warning(f"[StealthSession] Rate limited (429), backing off {wait:.1f}s...")
                    time.sleep(wait)

                elif response.status_code in (301, 302, 307, 308):
                    # Follow redirect
                    continue

                else:
                    logger.warning(f"[StealthSession] HTTP {response.status_code} on {url}")
                    if attempt < max_retries - 1:
                        time.sleep(random.uniform(2, 5))

            except requests.exceptions.Timeout:
                logger.warning(f"[StealthSession] Timeout on {url} (attempt {attempt + 1})")
                time.sleep(random.uniform(2, 4))

            except requests.exceptions.ConnectionError:
                logger.warning(f"[StealthSession] Connection error on {url} (attempt {attempt + 1})")
                time.sleep(random.uniform(3, 6))

            except Exception as e:
                logger.error(f"[StealthSession] Error fetching {url}: {e}")
                break

        return None

    def close(self):
        """Close the session."""
        self.session.close()
