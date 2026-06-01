"""
Market intelligence helpers for Threads Inte.

These functions work only with public extracted product data. They do not fetch
extra pages; they turn collected evidence into compact analyst signals.
"""

from collections import Counter, defaultdict
from statistics import median
from urllib.parse import urlparse


def build_market_intel(products: list, region: dict | None = None) -> dict:
    """Build price, seller, source, and regional comparison signals."""
    priced = [
        product for product in products
        if isinstance(product.get("price_value"), (int, float)) and product.get("price_value") > 0
    ]
    prices = sorted(float(product["price_value"]) for product in priced)
    median_price = median(prices) if prices else None
    currency_counts = Counter(str(product.get("currency") or "unknown").upper() for product in priced)
    domain_rows = defaultdict(lambda: {
        "domain": "",
        "products": 0,
        "priced": 0,
        "min_price": None,
        "max_price": None,
        "avg_trust": 0.0,
        "_trust_total": 0.0,
    })
    seller_rows = defaultdict(lambda: {
        "seller": "",
        "domain": "",
        "products": 0,
        "avg_trust": 0.0,
        "_trust_total": 0.0,
    })

    best_deal = None
    strongest = None
    for product in products:
        custom = product.get("custom_fields", {})
        trust = float(custom.get("trust_score", 0) or 0)
        price = product.get("price_value")
        domain = product.get("source_domain") or _domain(product.get("url", ""))
        row = domain_rows[domain or "unknown"]
        row["domain"] = domain or "unknown"
        row["products"] += 1
        row["_trust_total"] += trust
        if isinstance(price, (int, float)) and price > 0:
            row["priced"] += 1
            row["min_price"] = price if row["min_price"] is None else min(row["min_price"], price)
            row["max_price"] = price if row["max_price"] is None else max(row["max_price"], price)

        seller = (product.get("seller_name") or "").strip()
        if seller:
            seller_key = f"{domain}|{seller}".lower()
            seller_row = seller_rows[seller_key]
            seller_row["seller"] = seller
            seller_row["domain"] = domain or "unknown"
            seller_row["products"] += 1
            seller_row["_trust_total"] += trust

        if trust > float((strongest or {}).get("trust_score", -1)):
            strongest = _product_ref(product)
        if isinstance(price, (int, float)) and price > 0 and trust >= 0.50:
            deal_score = _deal_score(price, trust, median_price)
            if deal_score > float((best_deal or {}).get("deal_score", -1)):
                best_deal = _product_ref(product)
                best_deal["deal_score"] = round(deal_score, 3)

    source_comparison = []
    for row in domain_rows.values():
        count = max(1, row["products"])
        row["avg_trust"] = round(row.pop("_trust_total") / count, 3)
        source_comparison.append(row)
    source_comparison.sort(key=lambda item: (item["avg_trust"], item["priced"]), reverse=True)

    seller_comparison = []
    for row in seller_rows.values():
        count = max(1, row["products"])
        row["avg_trust"] = round(row.pop("_trust_total") / count, 3)
        seller_comparison.append(row)
    seller_comparison.sort(key=lambda item: (item["avg_trust"], item["products"]), reverse=True)

    return {
        "summary": {
            "region": (region or {}).get("label") or (region or {}).get("code") or "Worldwide",
            "priced_products": len(priced),
            "median_price": round(median_price, 2) if median_price is not None else None,
            "currency_counts": dict(currency_counts.most_common(6)),
            "source_count": len(source_comparison),
            "seller_count": len(seller_comparison),
        },
        "best_deal": best_deal,
        "strongest_evidence": strongest,
        "source_comparison": source_comparison[:12],
        "seller_comparison": seller_comparison[:12],
        "price_bands": _price_bands(prices),
        "recommendations": _recommendations(products, priced, median_price),
    }


def attach_deal_scores(products: list) -> list:
    """Annotate product dicts with deal score and price position."""
    prices = [
        float(product["price_value"]) for product in products
        if isinstance(product.get("price_value"), (int, float)) and product["price_value"] > 0
    ]
    median_price = median(prices) if prices else None
    for product in products:
        custom = product.setdefault("custom_fields", {})
        trust = float(custom.get("trust_score", 0) or 0)
        price = product.get("price_value")
        if isinstance(price, (int, float)) and price > 0:
            custom["deal_score"] = round(_deal_score(float(price), trust, median_price), 3)
            if median_price:
                custom["price_index"] = round(float(price) / median_price, 3)
                custom["price_position"] = (
                    "below_market" if float(price) < median_price * 0.90
                    else "above_market" if float(price) > median_price * 1.15
                    else "market_range"
                )
        else:
            custom["deal_score"] = 0.0
    return products


def _deal_score(price: float, trust: float, median_price: float | None) -> float:
    if not median_price or median_price <= 0:
        return trust * 0.65
    value_factor = max(0.0, min(1.0, median_price / max(price, 0.01)))
    return (trust * 0.62) + (value_factor * 0.38)


def _price_bands(prices: list) -> dict:
    if not prices:
        return {"low": None, "mid": None, "high": None}
    one_third = max(1, len(prices) // 3)
    low = prices[:one_third]
    mid = prices[one_third:one_third * 2] or prices
    high = prices[one_third * 2:] or prices[-one_third:]
    return {
        "low": {"min": round(min(low), 2), "max": round(max(low), 2), "count": len(low)},
        "mid": {"min": round(min(mid), 2), "max": round(max(mid), 2), "count": len(mid)},
        "high": {"min": round(min(high), 2), "max": round(max(high), 2), "count": len(high)},
    }


def _recommendations(products: list, priced: list, median_price: float | None) -> list:
    notes = []
    if not products:
        return ["No verified products were extracted. Review blocked and rejected sources."]
    if len(priced) < max(2, len(products) // 3):
        notes.append("Price evidence is thin; verify sources manually before publishing.")
    if median_price:
        low_count = sum(1 for product in priced if product.get("price_value") < median_price * 0.70)
        if low_count:
            notes.append("Some prices are far below the market median; inspect risk flags before trusting them.")
    trusted = sum(1 for product in products if product.get("custom_fields", {}).get("trust_score", 0) >= 0.70)
    if trusted:
        notes.append(f"{trusted} product(s) have stronger evidence and are suitable for first review.")
    else:
        notes.append("No high-trust winner yet; increase source depth or use strict mode.")
    return notes[:4]


def _product_ref(product: dict) -> dict:
    custom = product.get("custom_fields", {})
    return {
        "name": product.get("name", ""),
        "domain": product.get("source_domain") or _domain(product.get("url", "")),
        "url": product.get("url", ""),
        "price": product.get("price", ""),
        "price_value": product.get("price_value"),
        "currency": product.get("currency", ""),
        "trust_score": custom.get("trust_score", 0),
        "match_score": product.get("match_score", 0),
        "deal_score": custom.get("deal_score", 0),
    }


def _domain(url: str) -> str:
    try:
        return urlparse(url).netloc.lower().removeprefix("www.")
    except Exception:
        return ""
