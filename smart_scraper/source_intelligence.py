"""
Source intelligence for respectful product discovery.

This module expands search coverage without trying to bypass platform defenses.
It adds targeted marketplace/search URLs, relevance scoring, and source metadata
so the UI can explain why a source is worth checking.
"""

from urllib.parse import quote_plus, urlparse


REGION_PRESETS = {
    "GLOBAL": {
        "label": "Worldwide",
        "countries": [],
        "currencies": [],
        "languages": ["en"],
        "cc_tlds": [],
    },
    "MM": {
        "label": "Myanmar",
        "countries": ["Myanmar", "Burma"],
        "currencies": ["MMK", "Ks"],
        "languages": ["my", "en"],
        "cc_tlds": [".mm"],
    },
    "JP": {
        "label": "Japan",
        "countries": ["Japan"],
        "currencies": ["JPY", "¥"],
        "languages": ["ja", "en"],
        "cc_tlds": [".jp", ".co.jp"],
    },
    "CN": {
        "label": "China",
        "countries": ["China"],
        "currencies": ["CNY", "RMB", "¥"],
        "languages": ["zh", "en"],
        "cc_tlds": [".cn", ".com.cn"],
    },
    "RU": {
        "label": "Russia",
        "countries": ["Russia"],
        "currencies": ["RUB", "₽"],
        "languages": ["ru", "en"],
        "cc_tlds": [".ru"],
    },
    "TH": {
        "label": "Thailand",
        "countries": ["Thailand"],
        "currencies": ["THB", "฿"],
        "languages": ["th", "en"],
        "cc_tlds": [".th", ".co.th"],
    },
    "SEA": {
        "label": "Southeast Asia",
        "countries": ["Thailand", "Myanmar", "Vietnam", "Malaysia", "Singapore", "Indonesia", "Philippines"],
        "currencies": ["THB", "MMK", "VND", "MYR", "SGD", "IDR", "PHP"],
        "languages": ["en", "th", "my", "vi", "ms", "id", "tl"],
        "cc_tlds": [".th", ".mm", ".vn", ".my", ".sg", ".id", ".ph"],
    },
    "EU": {
        "label": "Europe",
        "countries": ["Germany", "France", "Italy", "Spain", "Netherlands", "Poland", "United Kingdom"],
        "currencies": ["EUR", "GBP", "PLN"],
        "languages": ["en", "de", "fr", "it", "es", "nl", "pl"],
        "cc_tlds": [".de", ".fr", ".it", ".es", ".nl", ".pl", ".co.uk"],
    },
    "AMERICAS": {
        "label": "Americas",
        "countries": ["United States", "Canada", "Mexico", "Brazil", "Argentina", "Chile"],
        "currencies": ["USD", "CAD", "MXN", "BRL", "ARS", "CLP"],
        "languages": ["en", "es", "pt", "fr"],
        "cc_tlds": [".com", ".ca", ".com.mx", ".com.br", ".com.ar", ".cl"],
    },
    "MEA": {
        "label": "Middle East & Africa",
        "countries": ["United Arab Emirates", "Saudi Arabia", "Egypt", "South Africa", "Nigeria", "Kenya"],
        "currencies": ["AED", "SAR", "EGP", "ZAR", "NGN", "KES"],
        "languages": ["en", "ar", "fr"],
        "cc_tlds": [".ae", ".sa", ".eg", ".za", ".ng", ".ke"],
    },
}


MARKETPLACE_PROFILES = [
    {
        "name": "Shopee Thailand",
        "domain": "shopee.co.th",
        "search_url": "https://shopee.co.th/search?keyword={query}",
        "tier": "marketplace",
        "region": "TH",
        "priority": 100,
    },
    {
        "name": "Lazada Thailand",
        "domain": "lazada.co.th",
        "search_url": "https://www.lazada.co.th/catalog/?q={query}",
        "tier": "marketplace",
        "region": "TH",
        "priority": 98,
    },
    {
        "name": "HomePro",
        "domain": "homepro.co.th",
        "search_url": "https://www.homepro.co.th/search?q={query}",
        "tier": "retailer",
        "region": "TH",
        "priority": 88,
    },
    {
        "name": "Thai Watsadu",
        "domain": "thaiwatsadu.com",
        "search_url": "https://www.thaiwatsadu.com/en/search?keyword={query}",
        "tier": "retailer",
        "region": "TH",
        "priority": 86,
    },
    {
        "name": "Dohome",
        "domain": "dohome.co.th",
        "search_url": "https://www.dohome.co.th/en/catalogsearch/result/?q={query}",
        "tier": "retailer",
        "region": "TH",
        "priority": 84,
    },
    {
        "name": "MegaHome",
        "domain": "megahome.co.th",
        "search_url": "https://www.megahome.co.th/search?q={query}",
        "tier": "retailer",
        "region": "TH",
        "priority": 80,
    },
    {
        "name": "AliExpress",
        "domain": "aliexpress.com",
        "search_url": "https://www.aliexpress.com/wholesale?SearchText={query}",
        "tier": "marketplace",
        "region": "GLOBAL",
        "priority": 76,
    },
    {
        "name": "Amazon",
        "domain": "amazon.com",
        "search_url": "https://www.amazon.com/s?k={query}",
        "tier": "marketplace",
        "region": "GLOBAL",
        "priority": 72,
    },
    {
        "name": "eBay",
        "domain": "ebay.com",
        "search_url": "https://www.ebay.com/sch/i.html?_nkw={query}",
        "tier": "marketplace",
        "region": "GLOBAL",
        "priority": 70,
    },
    {
        "name": "Rakuten Japan",
        "domain": "rakuten.co.jp",
        "search_url": "https://search.rakuten.co.jp/search/mall/{query}/",
        "tier": "marketplace",
        "region": "JP",
        "priority": 96,
    },
    {
        "name": "Yahoo Shopping Japan",
        "domain": "shopping.yahoo.co.jp",
        "search_url": "https://shopping.yahoo.co.jp/search?p={query}",
        "tier": "marketplace",
        "region": "JP",
        "priority": 92,
    },
    {
        "name": "Amazon Japan",
        "domain": "amazon.co.jp",
        "search_url": "https://www.amazon.co.jp/s?k={query}",
        "tier": "marketplace",
        "region": "JP",
        "priority": 88,
    },
    {
        "name": "JD China",
        "domain": "jd.com",
        "search_url": "https://search.jd.com/Search?keyword={query}",
        "tier": "marketplace",
        "region": "CN",
        "priority": 96,
    },
    {
        "name": "Taobao",
        "domain": "taobao.com",
        "search_url": "https://s.taobao.com/search?q={query}",
        "tier": "marketplace",
        "region": "CN",
        "priority": 94,
    },
    {
        "name": "Tmall",
        "domain": "tmall.com",
        "search_url": "https://list.tmall.com/search_product.htm?q={query}",
        "tier": "marketplace",
        "region": "CN",
        "priority": 92,
    },
    {
        "name": "1688",
        "domain": "1688.com",
        "search_url": "https://s.1688.com/selloffer/offer_search.htm?keywords={query}",
        "tier": "wholesale",
        "region": "CN",
        "priority": 90,
    },
    {
        "name": "Ozon Russia",
        "domain": "ozon.ru",
        "search_url": "https://www.ozon.ru/search/?text={query}",
        "tier": "marketplace",
        "region": "RU",
        "priority": 96,
    },
    {
        "name": "Wildberries Russia",
        "domain": "wildberries.ru",
        "search_url": "https://www.wildberries.ru/catalog/0/search.aspx?search={query}",
        "tier": "marketplace",
        "region": "RU",
        "priority": 94,
    },
    {
        "name": "Yandex Market",
        "domain": "market.yandex.ru",
        "search_url": "https://market.yandex.ru/search?text={query}",
        "tier": "marketplace",
        "region": "RU",
        "priority": 90,
    },
    {
        "name": "Shop Myanmar",
        "domain": "shop.com.mm",
        "search_url": "https://www.shop.com.mm/catalog/?q={query}",
        "tier": "marketplace",
        "region": "MM",
        "priority": 88,
    },
    {
        "name": "OneKyat Myanmar",
        "domain": "onekyat.com",
        "search_url": "https://www.onekyat.com/en/search?keyword={query}",
        "tier": "classified",
        "region": "MM",
        "priority": 78,
    },
    {
        "name": "Mercado Libre Mexico",
        "domain": "mercadolibre.com.mx",
        "search_url": "https://listado.mercadolibre.com.mx/{query}",
        "tier": "marketplace",
        "region": "AMERICAS",
        "priority": 86,
    },
    {
        "name": "Mercado Livre Brazil",
        "domain": "mercadolivre.com.br",
        "search_url": "https://lista.mercadolivre.com.br/{query}",
        "tier": "marketplace",
        "region": "AMERICAS",
        "priority": 84,
    },
    {
        "name": "Walmart US",
        "domain": "walmart.com",
        "search_url": "https://www.walmart.com/search?q={query}",
        "tier": "retailer",
        "region": "AMERICAS",
        "priority": 82,
    },
    {
        "name": "Best Buy US",
        "domain": "bestbuy.com",
        "search_url": "https://www.bestbuy.com/site/searchpage.jsp?st={query}",
        "tier": "retailer",
        "region": "AMERICAS",
        "priority": 80,
    },
    {
        "name": "Flipkart India",
        "domain": "flipkart.com",
        "search_url": "https://www.flipkart.com/search?q={query}",
        "tier": "marketplace",
        "region": "GLOBAL",
        "priority": 82,
    },
    {
        "name": "IndiaMART",
        "domain": "indiamart.com",
        "search_url": "https://dir.indiamart.com/search.mp?ss={query}",
        "tier": "wholesale",
        "region": "GLOBAL",
        "priority": 78,
    },
    {
        "name": "Tokopedia Indonesia",
        "domain": "tokopedia.com",
        "search_url": "https://www.tokopedia.com/search?st=product&q={query}",
        "tier": "marketplace",
        "region": "SEA",
        "priority": 86,
    },
    {
        "name": "Bukalapak Indonesia",
        "domain": "bukalapak.com",
        "search_url": "https://www.bukalapak.com/products?search%5Bkeywords%5D={query}",
        "tier": "marketplace",
        "region": "SEA",
        "priority": 80,
    },
    {
        "name": "Tiki Vietnam",
        "domain": "tiki.vn",
        "search_url": "https://tiki.vn/search?q={query}",
        "tier": "marketplace",
        "region": "SEA",
        "priority": 80,
    },
    {
        "name": "Shopee Singapore",
        "domain": "shopee.sg",
        "search_url": "https://shopee.sg/search?keyword={query}",
        "tier": "marketplace",
        "region": "SEA",
        "priority": 84,
    },
    {
        "name": "Lazada Singapore",
        "domain": "lazada.sg",
        "search_url": "https://www.lazada.sg/catalog/?q={query}",
        "tier": "marketplace",
        "region": "SEA",
        "priority": 82,
    },
    {
        "name": "Allegro Poland",
        "domain": "allegro.pl",
        "search_url": "https://allegro.pl/listing?string={query}",
        "tier": "marketplace",
        "region": "EU",
        "priority": 86,
    },
    {
        "name": "Cdiscount France",
        "domain": "cdiscount.com",
        "search_url": "https://www.cdiscount.com/search/10/{query}.html",
        "tier": "marketplace",
        "region": "EU",
        "priority": 82,
    },
    {
        "name": "Kaufland Germany",
        "domain": "kaufland.de",
        "search_url": "https://www.kaufland.de/s/?search_value={query}",
        "tier": "marketplace",
        "region": "EU",
        "priority": 82,
    },
    {
        "name": "Bol Netherlands",
        "domain": "bol.com",
        "search_url": "https://www.bol.com/nl/nl/s/?searchtext={query}",
        "tier": "marketplace",
        "region": "EU",
        "priority": 80,
    },
    {
        "name": "Noon UAE",
        "domain": "noon.com",
        "search_url": "https://www.noon.com/uae-en/search?q={query}",
        "tier": "marketplace",
        "region": "MEA",
        "priority": 84,
    },
    {
        "name": "Jumia",
        "domain": "jumia.com",
        "search_url": "https://www.jumia.com/catalog/?q={query}",
        "tier": "marketplace",
        "region": "MEA",
        "priority": 80,
    },
    {
        "name": "Takealot South Africa",
        "domain": "takealot.com",
        "search_url": "https://www.takealot.com/all?search={query}",
        "tier": "marketplace",
        "region": "MEA",
        "priority": 78,
    },
    {
        "name": "PriceCheck South Africa",
        "domain": "pricecheck.co.za",
        "search_url": "https://www.pricecheck.co.za/search?search={query}",
        "tier": "comparison",
        "region": "MEA",
        "priority": 76,
    },
]

DOMAIN_PRIORITY = {profile["domain"]: profile["priority"] for profile in MARKETPLACE_PROFILES}
DOMAIN_TIER = {profile["domain"]: profile["tier"] for profile in MARKETPLACE_PROFILES}


def get_region(region_code: str = "GLOBAL", custom_country: str = "", custom_currency: str = "") -> dict:
    """Resolve a region preset plus optional custom country/currency hints."""
    code = (region_code or "GLOBAL").upper()
    region = dict(REGION_PRESETS.get(code, REGION_PRESETS["GLOBAL"]))
    region["code"] = code
    region["custom_country"] = (custom_country or "").strip()
    region["custom_currency"] = (custom_currency or "").strip().upper()

    if region["custom_country"]:
        region["countries"] = [region["custom_country"]] + [
            country for country in region.get("countries", []) if country.lower() != region["custom_country"].lower()
        ]
        region["label"] = region["custom_country"]
    if region["custom_currency"]:
        region["currencies"] = [region["custom_currency"]] + [
            currency for currency in region.get("currencies", []) if currency.upper() != region["custom_currency"]
        ]
    return region


def normalize_domain(url_or_domain: str) -> str:
    """Return a lowercase domain without www."""
    if not url_or_domain:
        return ""
    value = str(url_or_domain).strip()
    if "://" in value:
        value = urlparse(value).netloc
    return value.lower().lstrip("www.")


def source_tokens(text: str) -> set:
    """Small tokenizer tuned for product codes and model names."""
    import re

    if not text:
        return set()
    tokens = set()
    for token in re.findall(r"[a-zA-Z0-9]+(?:[._/-][a-zA-Z0-9]+)*|[a-zA-Z0-9]+", text.lower()):
        token = token.strip("._/-")
        if len(token) >= 2:
            tokens.add(token)
        for part in re.split(r"[._/-]+", token):
            if "." in token and re.fullmatch(r"\d+mm2", part):
                continue
            if len(part) >= 2:
                tokens.add(part)
    for size in re.findall(r"(\d+(?:[.,]\d+)?)\s*(?:sq\.?\s*mm|mm2|mm²)", text.lower()):
        value = size.replace(",", ".")
        tokens.add(f"{value}mm2")
    for length in re.findall(r"(\d+(?:[.,]\d+)?)\s*(?:meters?|metres?|meter|metre|m)\b", text.lower()):
        value = length.replace(",", ".")
        tokens.add(f"{value}m")
        tokens.add(f"{value}meter")
    for core, size in re.findall(r"(\d+)\s*c?\s*x\s*(\d+(?:[.,]\d+)?)", text.lower()):
        value = size.replace(",", ".")
        tokens.add(f"{core}x{value}")
        tokens.add(f"{core}cx{value}")
    for value in re.findall(r"\biec\s*0*([0-9]{1,3})\b", text.lower()):
        tokens.add(f"iec{value.zfill(2)}")
    return tokens


def build_marketplace_sources(
    query: str,
    limit: int = 18,
    region_code: str = "GLOBAL",
    custom_country: str = "",
    custom_currency: str = "",
) -> list:
    """Build direct marketplace search sources for the user's product query."""
    encoded = quote_plus(query.strip())
    sources = []
    region = get_region(region_code, custom_country, custom_currency)
    region_profiles = [
        profile for profile in MARKETPLACE_PROFILES
        if profile["region"] in ("GLOBAL", region["code"])
        or (region["code"] in ("SEA", "EU", "AMERICAS", "MEA") and profile["region"] in region.get("countries", []))
    ]
    if region["code"] == "SEA":
        region_profiles = [profile for profile in MARKETPLACE_PROFILES if profile["region"] in ("GLOBAL", "SEA", "TH", "MM")]
    elif region["code"] == "GLOBAL":
        region_profiles = MARKETPLACE_PROFILES

    region_profiles = sorted(
        region_profiles,
        key=lambda profile: (profile["region"] != region["code"], -profile["priority"], profile["name"]),
    )
    for profile in region_profiles[:limit]:
        sources.append({
            "url": profile["search_url"].format(query=encoded),
            "title": f"{profile['name']} targeted search",
            "snippet": f"Search {profile['name']} for this exact product query.",
            "domain": profile["domain"],
            "is_ecommerce": True,
            "source": "Targeted",
            "source_type": "marketplace_search",
            "source_tier": profile["tier"],
            "region": profile["region"],
            "relevance_score": round(profile["priority"] / 100, 3),
            "target_reason": "Direct marketplace search page",
        })

    sources.extend(build_regional_discovery_sources(query, region, limit=max(4, limit // 3)))
    return sources


def build_regional_queries(query: str, region_code: str = "GLOBAL", custom_country: str = "", custom_currency: str = "") -> list:
    """Build search-query variants for broad country/currency-aware discovery."""
    region = get_region(region_code, custom_country, custom_currency)
    base = query.strip()
    variants = [
        base,
        f'"{base}"',
        f'"{base}" price',
        f"{base} buy online",
    ]
    for country in region.get("countries", [])[:4]:
        variants.append(f"{base} {country}")
    for currency in region.get("currencies", [])[:3]:
        variants.append(f"{base} price {currency}")
    for tld in region.get("cc_tlds", [])[:4]:
        if tld != ".com":
            variants.append(f"{base} site:{tld}")

    seen = []
    for variant in variants:
        if variant and variant not in seen:
            seen.append(variant)
    return seen[:7]


def build_regional_discovery_sources(query: str, region: dict, limit: int = 6) -> list:
    """Create search-engine discovery URLs for regions without known marketplaces."""
    sources = []
    for variant in build_regional_queries(
        query,
        region.get("code", "GLOBAL"),
        region.get("custom_country", ""),
        region.get("custom_currency", ""),
    )[1:limit + 1]:
        encoded = quote_plus(variant)
        sources.append({
            "url": f"https://duckduckgo.com/html/?q={encoded}",
            "title": f"{region.get('label', 'Global')} web discovery: {variant}",
            "snippet": "Regional search-discovery page. Use this to find non-famous local stores and catalogs.",
            "domain": "duckduckgo.com",
            "is_ecommerce": False,
            "source": "Regional Discovery",
            "source_type": "regional_search",
            "source_tier": "discovery",
            "region": region.get("code", "GLOBAL"),
            "currency_hint": ", ".join(region.get("currencies", [])[:3]),
            "relevance_score": 0.62,
            "target_reason": "Country/currency/TLD search expansion",
            "scrape_ready": False,
        })
    return sources


def rank_sources(query: str, results: list, max_results: int) -> list:
    """Deduplicate and rank source candidates using query relevance and domain quality."""
    query_tokens = source_tokens(query)
    ranked = []
    seen = set()

    for result in results:
        url = result.get("url", "")
        if not url:
            continue
        key = url.rstrip("/").lower()
        if key in seen:
            continue
        seen.add(key)

        domain = normalize_domain(result.get("domain") or url)
        title = result.get("title", "")
        snippet = result.get("snippet", "")
        haystack_tokens = source_tokens(f"{title} {snippet} {url}")
        overlap = len(query_tokens & haystack_tokens)
        coverage = overlap / len(query_tokens) if query_tokens else 0
        domain_score = DOMAIN_PRIORITY.get(domain, 50) / 100
        ecom_score = 0.18 if result.get("is_ecommerce") else 0
        direct_score = 0.22 if result.get("source_type") == "marketplace_search" else 0
        relevance = min(1.0, (coverage * 0.52) + (domain_score * 0.28) + ecom_score + direct_score)

        enriched = dict(result)
        enriched["domain"] = domain
        enriched["source_tier"] = result.get("source_tier") or DOMAIN_TIER.get(domain, "web")
        enriched["relevance_score"] = round(relevance, 3)
        enriched["target_reason"] = result.get("target_reason") or (
            "Known commerce source" if result.get("is_ecommerce") else "Search result match"
        )
        ranked.append(enriched)

    ranked.sort(
        key=lambda item: (
            item.get("source_type") != "marketplace_search",
            item.get("scrape_ready") is False,
            -item.get("relevance_score", 0),
            not item.get("is_ecommerce", False),
            item.get("domain", ""),
        )
    )
    targeted = [item for item in ranked if item.get("source_type") == "marketplace_search"]
    organic = [item for item in ranked if item.get("source_type") != "marketplace_search"]
    target_quota = min(len(targeted), max(3, int(max_results * 0.55)))
    mixed = targeted[:target_quota] + organic[: max_results - target_quota]

    if len(mixed) < max_results:
        used = {item.get("url") for item in mixed}
        for item in [*targeted[target_quota:], *organic[max_results - target_quota:]]:
            if item.get("url") in used:
                continue
            mixed.append(item)
            used.add(item.get("url"))
            if len(mixed) >= max_results:
                break
    return mixed[:max_results]
