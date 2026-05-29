"""
Intelligence Module - Pattern recognition for product data.
Detects prices, ratings, reviews, and categorizes content automatically.
"""

import re
import json
from html import unescape
from typing import Optional, Tuple, List, Dict, Any


# ── Price Patterns ────────────────────────────────────────────────────

CURRENCY_SYMBOLS = {
    '$': 'USD', '€': 'EUR', '£': 'GBP', '¥': 'JPY', '₹': 'INR',
    '₩': 'KRW', '₽': 'RUB', '₺': 'TRY', 'R$': 'BRL', 'A$': 'AUD',
    'C$': 'CAD', 'S$': 'SGD', 'HK$': 'HKD', 'NT$': 'TWD', '₱': 'PHP',
    '฿': 'THB', '₫': 'VND', 'RM': 'MYR', 'kr': 'SEK', 'zł': 'PLN',
    'Kč': 'CZK', 'Ft': 'HUF', 'lei': 'RON', 'лв': 'BGN', 'kn': 'HRK',
    'MMK': 'MMK', 'Ks': 'MMK',
}

PRICE_PATTERNS = [
    # $99.99, €99,99, £99.99
    re.compile(r'([\$€£¥₹₩₽₺₱₫฿])\s*(\d{1,3}(?:[,.\s]\d{3})*(?:[.,]\d{1,2})?)'),
    # 99.99 USD, 99,99 EUR
    re.compile(r'(\d{1,3}(?:[,.\s]\d{3})*(?:[.,]\d{1,2})?)\s*(USD|EUR|GBP|JPY|INR|KRW|AUD|CAD|SGD|BRL|THB|VND|MYR|MMK)'),
    # R$ 99,99 or A$ 99.99
    re.compile(r'(R\$|A\$|C\$|S\$|HK\$|NT\$)\s*(\d{1,3}(?:[,.\s]\d{3})*(?:[.,]\d{1,2})?)'),
    # 99,900 Ks or 99,900 MMK
    re.compile(r'(\d{1,3}(?:[,.\s]\d{3})*(?:[.,]\d{1,2})?)\s*(Ks|Kč|kr|zł|Ft|lei|лв|kn|RM)'),
]

CURRENCY_SYMBOLS.update({
    "\u0024": "USD",
    "\u20ac": "EUR",
    "\u00a3": "GBP",
    "\u00a5": "JPY",
    "\u20b9": "INR",
    "\u20a9": "KRW",
    "\u20bd": "RUB",
    "\u20ba": "TRY",
    "\u20b1": "PHP",
    "\u0e3f": "THB",
    "\u20ab": "VND",
    "\uffe5": "JPY",
    "円": "JPY",
    "元": "CNY",
    "RMB": "CNY",
    "руб": "RUB",
    "₽": "RUB",
    "Ks": "MMK",
    "US$": "USD",
    "R$": "BRL",
    "A$": "AUD",
    "C$": "CAD",
    "S$": "SGD",
    "HK$": "HKD",
    "NT$": "TWD",
})

COMMON_CURRENCY_CODES = {
    "USD", "EUR", "GBP", "JPY", "INR", "KRW", "AUD", "CAD", "SGD", "BRL",
    "THB", "VND", "MYR", "MMK", "PHP", "IDR", "CNY", "HKD", "TWD", "NZD",
    "CHF", "SEK", "NOK", "DKK", "PLN", "CZK", "HUF", "RON", "BGN", "TRY",
    "RUB", "RMB",
}

_CURRENCY_SYMBOL_RE = "|".join(
    sorted((re.escape(symbol) for symbol in CURRENCY_SYMBOLS.keys()), key=len, reverse=True)
)
_CURRENCY_CODE_RE = "|".join(sorted(COMMON_CURRENCY_CODES))
_AMOUNT_RE = r"(?:\d{1,3}(?:[,\.\s]\d{3})+|\d+)(?:[.,]\d{1,2})?"

PRICE_CANDIDATE_PATTERNS = [
    re.compile(rf"(?P<currency>{_CURRENCY_SYMBOL_RE})\s*(?P<amount>{_AMOUNT_RE})", re.IGNORECASE),
    re.compile(rf"(?<![A-Za-z0-9.])(?P<amount>{_AMOUNT_RE})\s*(?P<currency>{_CURRENCY_CODE_RE})\b", re.IGNORECASE),
    re.compile(rf"\b(?P<currency>{_CURRENCY_CODE_RE})\s*(?<![A-Za-z0-9.])(?P<amount>{_AMOUNT_RE})", re.IGNORECASE),
]

PRICE_POSITIVE_CONTEXT = {
    "price", "sale", "now", "current", "special", "discount", "subtotal",
    "regular", "our price", "only", "amount", "incl", "excl", "tax",
}

PRICE_NEGATIVE_CONTEXT = {
    "review", "reviews", "rating", "ratings", "star", "stars", "sku", "model",
    "part", "serial", "watt", "volt", "meter", "metre", "mm2", "kg", "grams",
    "shipping", "delivery", "views", "sold",
}


def normalize_currency(currency: str) -> str:
    """Normalize a currency symbol/code to a three-letter code when possible."""
    if not currency:
        return ""

    raw = unescape(str(currency)).strip()
    if not raw:
        return ""

    symbol_match = CURRENCY_SYMBOLS.get(raw)
    if symbol_match:
        return symbol_match

    compact = raw.replace(".", "").replace(" ", "").upper()
    aliases = {
        "BAHT": "THB",
        "THAI BAHT": "THB",
        "US$": "USD",
        "USD$": "USD",
        "EURO": "EUR",
        "EUROS": "EUR",
        "POUND": "GBP",
        "POUNDS": "GBP",
        "YEN": "JPY",
        "RMB": "CNY",
        "YUAN": "CNY",
        "ROUBLE": "RUB",
        "ROUBLES": "RUB",
    }
    if compact in aliases:
        return aliases[compact]
    if compact in COMMON_CURRENCY_CODES:
        return compact
    if len(compact) == 3 and compact.isalpha():
        return compact
    return raw


def detect_price(text: str) -> Optional[Tuple[str, str]]:
    """
    Detect price and currency from text.
    Returns (price_string, currency_code) or None.
    """
    candidates = detect_price_candidates(text, limit=1)
    if not candidates:
        return None
    best = candidates[0]
    return (best["amount"], best["currency"])


def detect_price_candidates(text: str, limit: int = 12) -> List[Dict[str, Any]]:
    """
    Return ranked price candidates with amount, currency, numeric value and context score.
    This is safer than taking the first number-like string on the page.
    """
    if not text:
        return []

    source = unescape(str(text))
    source = re.sub(r"\s+", " ", source)
    candidates = []
    seen = set()

    for pattern in PRICE_CANDIDATE_PATTERNS:
        for match in pattern.finditer(source):
            amount = match.group("amount")
            currency = normalize_currency(match.group("currency"))
            value = normalize_price(amount)
            if value is None or value <= 0:
                continue

            start, end = match.span()
            context = source[max(0, start - 70):min(len(source), end + 70)]
            context_lower = context.lower()
            raw = source[start:end].strip()

            score = 55
            score += 12 if currency else 0
            score += sum(8 for term in PRICE_POSITIVE_CONTEXT if term in context_lower)
            score -= sum(12 for term in PRICE_NEGATIVE_CONTEXT if term in context_lower)
            if value < 0.01:
                score -= 20
            if len(raw) > 40:
                score -= 10

            key = (round(value, 4), currency, raw.lower())
            if key in seen:
                continue
            seen.add(key)

            candidates.append({
                "amount": amount.strip(),
                "currency": currency,
                "value": value,
                "raw": raw,
                "context": context.strip(),
                "score": score,
            })

    candidates.sort(key=lambda item: (item["score"], -len(item["raw"])), reverse=True)
    return candidates[:limit]


def normalize_price(price_str: str) -> Optional[float]:
    """Normalize a price string to a float value."""
    if not price_str:
        return None

    cleaned = unescape(str(price_str))
    cleaned = cleaned.replace("\u00a0", " ")
    cleaned = re.sub(r'[^\d.,]', '', cleaned)

    if not cleaned:
        return None

    # Handle different decimal separators
    # If the last separator is a comma and there are ≤2 digits after it, it's decimal
    if ',' in cleaned and '.' in cleaned:
        if cleaned.rindex(',') > cleaned.rindex('.'):
            # European format: 1.234,56
            cleaned = cleaned.replace('.', '').replace(',', '.')
        else:
            # US format: 1,234.56
            cleaned = cleaned.replace(',', '')
    elif ',' in cleaned:
        parts = cleaned.split(',')
        if len(parts) > 1 and len(parts[-1]) <= 2:
            # 1234,56 -> decimal
            cleaned = cleaned.replace(',', '.')
        else:
            # 1,234 -> thousand separator
            cleaned = cleaned.replace(',', '')
    elif '.' in cleaned:
        parts = cleaned.split('.')
        if len(parts) > 1 and all(len(part) == 3 for part in parts[1:]):
            cleaned = cleaned.replace('.', '')

    try:
        return float(cleaned)
    except ValueError:
        return None


# ── Rating Patterns ───────────────────────────────────────────────────

RATING_PATTERNS = [
    # 4.5 out of 5, 4.5/5
    re.compile(r'(\d+\.?\d*)\s*(?:out\s+of|\/)\s*(\d+)'),
    # 4.5 stars
    re.compile(r'(\d+\.?\d*)\s*(?:stars?|★|⭐)'),
    # rating: 4.5
    re.compile(r'(?:rating|score)[:\s]*(\d+\.?\d*)'),
]


def detect_rating(text: str) -> Optional[float]:
    """Detect a rating value from text. Normalizes to 0-5 scale."""
    if not text:
        return None

    text = text.strip().lower()

    for pattern in RATING_PATTERNS:
        match = pattern.search(text)
        if match:
            groups = match.groups()
            rating = float(groups[0])
            max_rating = float(groups[1]) if len(groups) > 1 else 5.0

            # Normalize to 5-star scale
            if max_rating > 0:
                normalized = (rating / max_rating) * 5.0
                if 0 <= normalized <= 5:
                    return round(normalized, 1)

    # Restrict single number fallback to very strict cases (e.g., exact matches or explicit keywords)
    if text.isdigit() and 0 <= int(text) <= 5:
        # Only accept if the text is LITERALLY just the number (e.g., "5" inside a rating badge)
        return float(text)
        
    return None


def detect_review_count(text: str) -> Optional[int]:
    """Detect review count from text."""
    if not text:
        return None

    patterns = [
        re.compile(r'(\d+(?:,\d{3})*)\s*(?:reviews?|ratings?|evaluations?|opinions?)'),
        re.compile(r'(?:based\s+on|from)\s*(\d+(?:,\d{3})*)'),
        re.compile(r'\((\d+(?:,\d{3})*)\)'),
    ]

    text = text.strip().lower()

    for pattern in patterns:
        match = pattern.search(text)
        if match:
            count_str = match.group(1).replace(',', '')
            try:
                return int(count_str)
            except ValueError:
                continue

    return None


# ── Content Classification ────────────────────────────────────────────

PRODUCT_PAGE_INDICATORS = [
    'add to cart', 'add to bag', 'buy now', 'add to basket',
    'add-to-cart', 'addtocart', 'buy-now', 'purchase',
    'itemprop="product"', 'itemtype="http://schema.org/Product"',
    'og:type" content="product"', 'product:price',
]

LISTING_PAGE_INDICATORS = [
    'product-grid', 'product-list', 'search-results',
    'category-products', 'collection-products', 'shop-products',
    'product-card', 'product-tile', 'product-item',
]


def classify_page(html: str, url: str) -> str:
    """
    Classify a page as 'product', 'listing', 'category', or 'other'.
    """
    html_lower = html.lower()
    url_lower = url.lower()

    product_score = 0
    listing_score = 0

    # Check URL patterns
    product_url_patterns = [
        '/product/', '/products/', '/item/', '/p/', '/dp/',
        '/pd/', '/shop/', '-p-', '/detail/',
    ]
    listing_url_patterns = [
        '/category/', '/categories/', '/collection/', '/search',
        '/shop/', '/browse/', '/catalog/',
    ]

    for pattern in product_url_patterns:
        if pattern in url_lower:
            product_score += 2

    for pattern in listing_url_patterns:
        if pattern in url_lower:
            listing_score += 2

    # Check HTML content indicators
    for indicator in PRODUCT_PAGE_INDICATORS:
        if indicator in html_lower:
            product_score += 3

    for indicator in LISTING_PAGE_INDICATORS:
        if indicator in html_lower:
            listing_score += 2

    # Check for structured data
    if '"@type":"Product"' in html or '"@type": "Product"' in html:
        product_score += 5
    if '"@type":"ItemList"' in html or '"@type": "ItemList"' in html:
        listing_score += 5

    # Decision
    if product_score > listing_score and product_score >= 3:
        return 'product'
    elif listing_score > product_score and listing_score >= 3:
        return 'listing'
    elif product_score >= 3:
        return 'product'
    else:
        return 'other'


# ── JSON-LD / Schema.org Parser ───────────────────────────────────────

def extract_json_ld(html: str) -> list:
    """Extract all JSON-LD structured data from HTML."""
    results = []
    pattern = re.compile(
        r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>',
        re.DOTALL | re.IGNORECASE
    )

    for match in pattern.finditer(html):
        try:
            data = json.loads(match.group(1).strip())
            if isinstance(data, list):
                results.extend(data)
            else:
                results.append(data)
        except (json.JSONDecodeError, ValueError):
            continue

    return results


def extract_product_from_json_ld(json_ld_list: list) -> Optional[dict]:
    """
    Extract product data from JSON-LD structured data.
    Handles nested @graph structures and various schema.org formats.
    """
    def product_quality(data: dict) -> int:
        score = 0
        if data.get("name"):
            score += 3
        if data.get("offers"):
            score += 4
        if data.get("image"):
            score += 1
        if data.get("aggregateRating"):
            score += 1
        if data.get("sku") or data.get("gtin") or data.get("mpn"):
            score += 1
        return score

    def collect_products(data, products):
        if isinstance(data, dict):
            dtype = data.get('@type', '')
            if isinstance(dtype, list):
                dtype = ' '.join(dtype)

            if 'Product' in str(dtype):
                products.append(data)

            # Check @graph
            if '@graph' in data:
                for item in data['@graph']:
                    collect_products(item, products)

            # Some sites place Product objects under mainEntity/itemListElement.
            for key in ("mainEntity", "itemListElement", "about"):
                if key in data:
                    collect_products(data[key], products)

        elif isinstance(data, list):
            for item in data:
                collect_products(item, products)

    candidates = []
    for item in json_ld_list:
        collect_products(item, candidates)

    if not candidates:
        return None

    candidates.sort(key=product_quality, reverse=True)
    return candidates[0]


def parse_product_json_ld(product_ld: dict) -> dict:
    """Parse a Product JSON-LD object into a flat dictionary."""
    def text_value(value) -> str:
        if value is None:
            return ""
        if isinstance(value, dict):
            return str(value.get("name") or value.get("value") or value.get("url") or "")
        if isinstance(value, list):
            values = [text_value(item) for item in value]
            return next((item for item in values if item), "")
        return str(value)

    def as_list(value) -> list:
        if not value:
            return []
        return value if isinstance(value, list) else [value]

    result = {
        "name": text_value(product_ld.get("name")),
        "description": text_value(product_ld.get("description")),
        "brand": text_value(product_ld.get("brand")),
        "sku": text_value(product_ld.get("sku") or product_ld.get("mpn")),
        "product_id": text_value(product_ld.get("productID") or product_ld.get("identifier")),
        "barcode": text_value(
            product_ld.get("gtin13")
            or product_ld.get("gtin14")
            or product_ld.get("gtin12")
            or product_ld.get("gtin8")
            or product_ld.get("gtin")
        ),
        "category": text_value(product_ld.get("category")),
        "price": "",
        "currency": "",
        "availability": "",
        "images": [],
        "reviews": [],
        "specifications": {},
    }

    images = []
    for image in as_list(product_ld.get("image")):
        if isinstance(image, dict):
            image = image.get("url") or image.get("contentUrl")
        if image:
            images.append(str(image))
    result["images"] = images

    offers = product_ld.get("offers", {})
    offer_candidates = []
    for offer in as_list(offers):
        if isinstance(offer, dict) and "offers" in offer:
            offer_candidates.extend(as_list(offer.get("offers")))
        offer_candidates.append(offer)

    for offer in offer_candidates:
        if not isinstance(offer, dict):
            continue

        price_spec = offer.get("priceSpecification")
        price_spec = price_spec if isinstance(price_spec, dict) else {}
        price = (
            offer.get("price")
            or offer.get("lowPrice")
            or offer.get("highPrice")
            or price_spec.get("price")
        )
        currency = (
            offer.get("priceCurrency")
            or price_spec.get("priceCurrency")
        )
        if price and not result["price"]:
            result["price"] = str(price)
        if currency and not result["currency"]:
            result["currency"] = normalize_currency(str(currency))
        if offer.get("availability") and not result["availability"]:
            result["availability"] = str(offer.get("availability", "")).split("/")[-1]
        if result["price"] and result["currency"]:
            break

    agg_rating = product_ld.get("aggregateRating", {})
    if isinstance(agg_rating, dict):
        try:
            result["average_rating"] = float(agg_rating.get("ratingValue", 0))
        except (ValueError, TypeError):
            result["average_rating"] = None
        try:
            count = agg_rating.get("reviewCount", agg_rating.get("ratingCount", 0))
            result["review_count"] = int(str(count).replace(",", ""))
        except (ValueError, TypeError):
            result["review_count"] = 0

    for rev in as_list(product_ld.get("review"))[:20]:
        if not isinstance(rev, dict):
            continue
        review = {
            "author": text_value(rev.get("author")),
            "rating": None,
            "title": text_value(rev.get("name")),
            "body": text_value(rev.get("reviewBody")),
            "date": text_value(rev.get("datePublished")),
        }
        rating_obj = rev.get("reviewRating", {})
        if isinstance(rating_obj, dict):
            try:
                review["rating"] = float(rating_obj.get("ratingValue", 0))
            except (ValueError, TypeError):
                pass
        result["reviews"].append(review)

    for prop in as_list(product_ld.get("additionalProperty")):
        if isinstance(prop, dict):
            name = text_value(prop.get("name"))
            value = text_value(prop.get("value"))
            if name and value:
                result["specifications"][name] = value

    return result


# ── Open Graph Parser ─────────────────────────────────────────────────

def extract_open_graph(soup) -> dict:
    """Extract Open Graph metadata from a BeautifulSoup object."""
    og_data = {}

    for tag in soup.find_all('meta'):
        prop = tag.get('property', '') or tag.get('name', '')
        content = tag.get('content', '')

        if prop.startswith('og:'):
            key = prop[3:]  # remove 'og:' prefix
            og_data[key] = content
        elif prop.startswith('product:'):
            key = prop[8:]  # remove 'product:' prefix
            og_data[f'product_{key}'] = content
        elif prop == 'twitter:title':
            og_data.setdefault('title', content)
        elif prop == 'twitter:description':
            og_data.setdefault('description', content)
        elif prop == 'twitter:image':
            og_data.setdefault('image', content)

    return og_data


# ── Text Cleaning ─────────────────────────────────────────────────────

def clean_text(text: str) -> str:
    """Clean and normalize extracted text."""
    if not text:
        return ""

    # Remove excessive whitespace
    text = re.sub(r'\s+', ' ', text)
    # Remove leading/trailing whitespace
    text = text.strip()
    # Remove zero-width characters
    text = re.sub(r'[\u200b\u200c\u200d\ufeff]', '', text)

    return text


def extract_features_from_text(text: str) -> list:
    """Extract bullet-point features from description text."""
    features = []

    # Split by common bullet patterns
    lines = re.split(r'[•●◦▪▸►✓✔→\-–—]\s*|\n\s*\d+\.\s*|\n\s*-\s*', text)

    for line in lines:
        cleaned = clean_text(line)
        # Keep lines that look like features (not too short, not too long)
        if 10 < len(cleaned) < 500 and not cleaned.endswith(':'):
            features.append(cleaned)

    return features


# ── Discount Calculator ───────────────────────────────────────────────

def calculate_discount(price: str, original_price: str) -> str:
    """Calculate discount percentage between two prices."""
    p = normalize_price(price)
    op = normalize_price(original_price)

    if p is not None and op is not None and op > 0 and p < op:
        discount = ((op - p) / op) * 100
        return f"{discount:.0f}%"

    return ""


# ── Sentiment Analyzer (Multilingual Valence Lexicon) ────────────────────

POSITIVE_WORDS = {
    # English
    'great', 'good', 'love', 'excellent', 'perfect', 'amazing', 'awesome', 'best',
    'fantastic', 'wonderful', 'happy', 'satisfied', 'comfortable', 'nice', 'fast',
    'beautiful', 'outstanding', 'superb', 'glad', 'highly', 'recommend', 'perfectly',
    'impressed', 'quality', 'durable', 'sturdy', 'worth', 'value', 'easy', 'simple',
    'well made', 'premium', 'super', 'cool', 'brilliant', 'genius', 'reliable',
    'smooth', 'solid', 'genuine', 'authentic', 'trustworthy', 'safe', 'secure',
}

NEGATIVE_WORDS = {
    # English
    'bad', 'poor', 'hate', 'terrible', 'worst', 'awful', 'horrible', 'disappointed',
    'useless', 'broken', 'waste', 'cheap', 'expensive', 'slow', 'fail', 'defect',
    'defective', 'fake', 'scam', 'refund', 'returned', 'garbage', 'trash',
    'disappointment', 'sad', 'angry', 'never', 'unhappy', 'annoying',
    'difficult', 'pain', 'frustrating', 'avoid', 'poorly', 'flimsy', 'fragile',
}

# Thai sentiment keywords (substring-matched since Thai has no word boundaries)
POSITIVE_THAI = [
    'ดี', 'ชอบ', 'ยอดเยี่ยม', 'คุ้ม', 'เร็ว', 'แท้', 'สะดวก', 'ปลอดภัย',
    'มั่นใจ', 'แนะนำ', 'ประทับใจ', 'หนา', 'เหนียว', 'ทนทาน', 'สวย', 'เยี่ยม',
    'คุณภาพ', 'มาตรฐาน', 'ไว้ใจ', 'พอใจ', 'เต็ม', 'ครบ', 'แข็งแรง',
    'สุดยอด', 'เจ๋ง', 'เก่ง', 'เลิศ', 'ถูก', 'คุ้มค่า', 'ประหยัด',
]

NEGATIVE_THAI = [
    'แย่', 'เสีย', 'ช้า', 'ปลอม', 'บาง', 'หลอก', 'แพง', 'ผิดหวัง',
    'ไม่ดี', 'ไม่ชอบ', 'ไม่แนะนำ', 'ไม่คุ้ม', 'พัง', 'ห่วย', 'กลิ่น',
    'เปื่อย', 'หัก', 'ร้าว', 'ซีด', 'ไม่ตรง', 'ไม่ได้', 'ไม่ครบ',
]


def analyze_sentiment_score(text: str) -> Tuple[str, float]:
    """
    Multilingual heuristic sentiment analyzer.
    Supports English (word boundary matching) and Thai (substring matching).
    Returns Tuple of (Sentiment Label, Sentiment Score from -1.0 to 1.0).
    """
    if not text:
        return "Neutral", 0.0

    text_lower = text.lower()

    # English word boundary matching
    words = re.findall(r'\b[a-z]+\b', text_lower)
    pos_count = sum(1 for word in words if word in POSITIVE_WORDS)
    neg_count = sum(1 for word in words if word in NEGATIVE_WORDS)

    # Thai substring matching (no word boundaries in Thai script)
    for term in POSITIVE_THAI:
        if term in text:
            pos_count += 1
    for term in NEGATIVE_THAI:
        if term in text:
            neg_count += 1

    total = pos_count + neg_count
    if total == 0:
        return "Neutral", 0.0

    score = (pos_count - neg_count) / total

    if score > 0.15:
        return "Positive", round(score, 2)
    elif score < -0.15:
        return "Negative", round(score, 2)
    else:
        return "Neutral", round(score, 2)


# ── Unsupervised DOM-Clustering Extractor ────────────────────────────────

def unsupervised_listing_extractor(html: str, base_url: str) -> list:
    """
    Advanced unsupervised DOM-clustering algorithm.
    Detects repeating visual components (product grids/lists) by structural density,
    matching and extracting products without any predefined CSS selectors.
    """
    from bs4 import BeautifulSoup
    from urllib.parse import urljoin

    soup = BeautifulSoup(html, 'lxml')
    products = []

    # Step 1: Candidate Containers (div, li, article, section)
    # Find tags with high repetition of structured children (a, img, price patterns)
    candidates = []
    
    # We look for parents containing structural children
    for parent in soup.find_all(['div', 'ul', 'ol', 'section', 'tbody']):
        children = parent.find_all(['div', 'li', 'article', 'tr'], recursive=False)
        if len(children) < 3:
            continue

        # Count structural features inside children
        valid_children = 0
        extracted_items = []

        for child in children:
            # Check links, images, price text inside child
            links = child.find_all('a', href=True)
            imgs = child.find_all('img')
            text = child.get_text(" ")
            price_match = detect_price(text)

            if links and (imgs or price_match):
                item_data = {
                    'url': '',
                    'name': '',
                    'price': '',
                    'currency': '',
                    'image': ''
                }

                # Link & Name
                for a in links:
                    href = a['href']
                    title = a.get('title') or clean_text(a.get_text())
                    if href and len(href) > 2:
                        item_data['url'] = urljoin(base_url, href)
                    if title and len(title) > 3 and not item_data['name']:
                        item_data['name'] = title

                # If no name, check img alt
                if not item_data['name'] and imgs:
                    for img in imgs:
                        alt = img.get('alt')
                        if alt:
                            item_data['name'] = clean_text(alt)
                            break

                # Image
                if imgs:
                    img_src = imgs[0].get('src') or imgs[0].get('data-src') or imgs[0].get('data-lazy-src')
                    if img_src:
                        item_data['image'] = urljoin(base_url, img_src)

                # Price
                if price_match:
                    item_data['price'] = price_match[0]
                    item_data['currency'] = price_match[1]
                else:
                    # Search text of child for a price pattern
                    sub_match = detect_price(text)
                    if sub_match:
                        item_data['price'] = sub_match[0]
                        item_data['currency'] = sub_match[1]

                if item_data['url'] and (item_data['name'] or item_data['price']):
                    valid_children += 1
                    extracted_items.append(item_data)

        if len(extracted_items) >= 3:
            # Candidate score based on consistency of extracted features
            score = valid_children / len(children)
            candidates.append((score, extracted_items))

    if not candidates:
        return []

    # Sort candidates by structure consistency score
    candidates.sort(key=lambda x: x[0], reverse=True)
    best_candidate = candidates[0][1]

    # Deduplicate extracted product listings by URL
    seen_urls = set()
    for item in best_candidate:
        url = item['url']
        if url not in seen_urls and len(item['name']) > 2:
            seen_urls.add(url)
            products.append(item)

    return products
