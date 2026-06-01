"""
Respectful public fetch/session-health module.

This module does not bypass WAFs, CAPTCHA, credential gates, or private content.
It fetches public pages, classifies block/JS-only conditions, and exposes
diagnostics so Threads Inte can send sources to manual review.
"""

import logging
import random
import time
from typing import Dict, Optional, Tuple
from urllib.parse import urlparse

import requests
from fake_useragent import UserAgent

logger = logging.getLogger(__name__)


PROTECTION_SIGNATURES = {
    "cloudflare": ("cf-ray", "cloudflare", "checking your browser", "turnstile", "cf-chl"),
    "akamai": ("akamai", "reference #", "akamai bot manager", "_abck"),
    "datadome": ("datadome", "geo.captcha-delivery.com", "captcha-delivery"),
    "captcha": ("captcha", "recaptcha", "hcaptcha", "verify you are human"),
    "js_required": ("enable javascript", "please enable js", "requires javascript", "javascript is disabled"),
}

BROWSER_PROFILES = [
    {
        "name": "Chrome Windows",
        "headers": {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
            "Accept-Encoding": "gzip, deflate, br",
            "Upgrade-Insecure-Requests": "1",
            "Cache-Control": "max-age=0",
        },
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
        },
    },
    {
        "name": "Chrome Mac",
        "headers": {
            "User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,image/apng,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
            "Accept-Encoding": "gzip, deflate, br",
            "Upgrade-Insecure-Requests": "1",
        },
    },
    {
        "name": "Edge Windows",
        "headers": {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/125.0.0.0 Safari/537.36 Edg/125.0.0.0",
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,image/apng,*/*;q=0.8",
            "Accept-Language": "en-US,en;q=0.9",
            "Accept-Encoding": "gzip, deflate, br",
            "Upgrade-Insecure-Requests": "1",
        },
    },
]


class StealthSession:
    """
    Public-page fetch session with bounded retries and manual-review diagnostics.

    The class name is preserved for API compatibility with the existing app.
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
        self.last_fetch_report = {}

        if proxy:
            self.session.proxies = {"http": proxy, "https": proxy}

        self.session.headers.update(self._profile["headers"])
        logger.info(f"[StealthSession] Using profile: {self._profile['name']}")

    def _human_delay(self, domain: str):
        now = time.time()
        last = self._last_request_time.get(domain, 0)
        elapsed = now - last
        base_delay = random.uniform(self.min_delay, self.max_delay)
        if elapsed < base_delay:
            time.sleep(base_delay - elapsed)
        self._last_request_time[domain] = time.time()

    def _rotate_profile(self):
        self._request_count += 1
        if self._request_count % random.randint(10, 18) == 0:
            self._profile = random.choice(BROWSER_PROFILES)
            self.session.headers.update(self._profile["headers"])

    def _build_referer(self, url: str) -> Optional[str]:
        parsed = urlparse(url)
        return random.choice([f"https://{parsed.netloc}/", None])

    def fetch(self, url: str, max_retries: int = 3, timeout: int = 20) -> Optional[Tuple[str, int]]:
        parsed = urlparse(url)
        domain = parsed.netloc
        self.last_fetch_report = {
            "url": url,
            "domain": domain,
            "status_code": None,
            "ok": False,
            "blocked": False,
            "protection": "",
            "block_reason": "",
            "recommended_action": "",
            "attempts": 0,
            "retry_result": "not_started",
        }

        self._human_delay(domain)
        self._rotate_profile()
        referer = self._build_referer(url)
        if referer:
            self.session.headers["Referer"] = referer
        else:
            self.session.headers.pop("Referer", None)

        for attempt in range(max_retries):
            self.last_fetch_report["attempts"] = attempt + 1
            try:
                try:
                    self.session.headers["User-Agent"] = self._ua.random
                except Exception:
                    pass

                response = self.session.get(url, timeout=timeout, allow_redirects=True)
                self.last_fetch_report["status_code"] = response.status_code
                response.encoding = response.apparent_encoding or "utf-8"
                barrier = classify_fetch_barrier(response.text, response.status_code, response.url)
                self.last_fetch_report.update(barrier)

                if response.status_code == 200 and not barrier.get("blocked"):
                    self.last_fetch_report["ok"] = True
                    self.last_fetch_report["retry_result"] = "fetched"
                    return response.text, response.status_code

                if barrier.get("blocked"):
                    logger.warning("[StealthSession] Manual review required for %s: %s", url, barrier.get("block_reason"))
                    self.last_fetch_report["retry_result"] = "manual_review"
                    return None

                logger.warning(f"[StealthSession] HTTP {response.status_code} on {url}")
                if attempt < max_retries - 1:
                    time.sleep(random.uniform(1.5, 4.0))

            except requests.exceptions.Timeout:
                logger.warning(f"[StealthSession] Timeout on {url} (attempt {attempt + 1})")
                self.last_fetch_report.update({
                    "block_reason": "timeout",
                    "recommended_action": "Open the source manually or retry later.",
                    "retry_result": "timeout",
                })
                time.sleep(random.uniform(1.0, 3.0))
            except requests.exceptions.ConnectionError:
                logger.warning(f"[StealthSession] Connection error on {url} (attempt {attempt + 1})")
                self.last_fetch_report.update({
                    "block_reason": "connection_error",
                    "recommended_action": "Check whether the domain is reachable, moved, or blocking automated clients.",
                    "retry_result": "connection_error",
                })
                time.sleep(random.uniform(1.5, 4.0))
            except Exception as e:
                logger.error(f"[StealthSession] Error fetching {url}: {e}")
                self.last_fetch_report.update({
                    "block_reason": str(e),
                    "recommended_action": "Review the URL manually.",
                    "retry_result": "error",
                })
                break

        return None

    def close(self):
        self.session.close()


def classify_fetch_barrier(html: str, status_code: int = 0, url: str = "") -> dict:
    """Classify public fetch barriers without trying to defeat them."""
    text = (html or "")[:120000].lower()
    url_lower = (url or "").lower()
    detected = []
    for protection, signatures in PROTECTION_SIGNATURES.items():
        if any(signature in text or signature in url_lower for signature in signatures):
            detected.append(protection)

    status_block = status_code in (401, 403, 407, 409, 423, 429, 451, 503)
    blocked = bool(detected) or status_block
    if not blocked:
        return {"blocked": False, "protection": "", "block_reason": "", "recommended_action": ""}

    protection = detected[0] if detected else _status_protection(status_code)
    return {
        "blocked": True,
        "protection": protection,
        "block_reason": _barrier_reason(protection, status_code),
        "recommended_action": _recommended_action(protection),
    }


def _status_protection(status_code: int) -> str:
    if status_code == 429:
        return "rate_limit"
    if status_code in (401, 407):
        return "auth_required"
    if status_code == 451:
        return "legal_or_region_block"
    if status_code == 503:
        return "temporary_protection"
    return "http_block"


def _barrier_reason(protection: str, status_code: int) -> str:
    if protection == "js_required":
        return "Page appears to require browser-rendered JavaScript."
    if protection in ("cloudflare", "akamai", "datadome", "captcha"):
        return f"{protection} protection or human verification detected."
    if protection == "rate_limit":
        return "Rate limit response detected."
    if protection == "auth_required":
        return "Authentication or credentialed access is required."
    if protection == "legal_or_region_block":
        return "The source returned a legal or regional block."
    if status_code:
        return f"HTTP {status_code} prevented extraction."
    return "Source requires manual review."


def _recommended_action(protection: str) -> str:
    if protection == "js_required":
        return "Use local power mode for public JS rendering, or inspect the page manually."
    if protection in ("cloudflare", "akamai", "datadome", "captcha"):
        return "Do not bypass. Open the source manually or choose another public source."
    if protection == "rate_limit":
        return "Retry later with lower depth or fewer sources."
    if protection == "auth_required":
        return "Use only public pages; do not provide credentials to this workflow."
    return "Open manually, verify evidence, or replace this source."
