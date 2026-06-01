"""
Risk intelligence for public product data.

The scoring here is defensive brand/product protection logic: it highlights
counterfeit-like, grey-market, seller, and review anomalies for human review.
"""

from collections import Counter
from difflib import SequenceMatcher
from statistics import median


def attach_risk_scores(products: list) -> list:
    """Annotate products with risk score, level, and concise reasons."""
    prices = [
        float(product["price_value"]) for product in products
        if isinstance(product.get("price_value"), (int, float)) and product["price_value"] > 0
    ]
    median_price = median(prices) if prices else None
    review_texts = _review_text_counter(products)

    for product in products:
        custom = product.setdefault("custom_fields", {})
        trust = float(custom.get("trust_score", 0) or 0)
        match = float(product.get("match_score", 0) or 0)
        price = product.get("price_value")
        warnings = product.get("accuracy_warnings") or []
        score = 0.0
        reasons = []

        if trust < 0.45:
            score += 0.22
            reasons.append("low trust evidence")
        if match < 0.45:
            score += 0.18
            reasons.append("weak model match")
        if warnings:
            score += min(0.20, len(warnings) * 0.04)
            reasons.append("accuracy warnings present")
        if median_price and isinstance(price, (int, float)) and price > 0:
            if price < median_price * 0.55:
                score += 0.28
                reasons.append("price far below market median")
            elif price > median_price * 2.0:
                score += 0.14
                reasons.append("price far above market median")
        if product.get("seller_name") and not product.get("seller_rating"):
            score += 0.08
            reasons.append("seller rating missing")
        if not product.get("brand"):
            score += 0.08
            reasons.append("brand missing")
        if not product.get("specifications"):
            score += 0.08
            reasons.append("specifications missing")

        duplicate_reviews = _duplicate_review_count(product, review_texts)
        if duplicate_reviews:
            score += min(0.22, duplicate_reviews * 0.06)
            reasons.append("similar review text repeated")

        if _suspicious_seller_text(product):
            score += 0.10
            reasons.append("seller/source wording needs review")

        score = round(max(0.0, min(1.0, score)), 3)
        custom["risk_score"] = score
        custom["risk_level"] = _risk_level(score)
        custom["risk_reasons"] = reasons[:8] or ["no major risk flags"]
    return products


def build_risk_intel(products: list) -> dict:
    """Build aggregate risk intelligence for the dashboard/report."""
    levels = Counter(product.get("custom_fields", {}).get("risk_level", "unknown") for product in products)
    risky = sorted(
        products,
        key=lambda product: product.get("custom_fields", {}).get("risk_score", 0),
        reverse=True,
    )
    reason_counts = Counter()
    for product in products:
        reason_counts.update(product.get("custom_fields", {}).get("risk_reasons", []))

    return {
        "summary": {
            "risk_levels": dict(levels),
            "high_risk_count": levels.get("high", 0) + levels.get("critical", 0),
            "review_count": sum(1 for p in products if p.get("custom_fields", {}).get("risk_score", 0) >= 0.35),
            "top_reasons": dict(reason_counts.most_common(8)),
        },
        "highest_risk": [_risk_ref(product) for product in risky[:8]],
        "recommendations": _risk_recommendations(levels, reason_counts),
    }


def _risk_level(score: float) -> str:
    if score >= 0.75:
        return "critical"
    if score >= 0.55:
        return "high"
    if score >= 0.35:
        return "medium"
    return "low"


def _risk_ref(product: dict) -> dict:
    custom = product.get("custom_fields", {})
    return {
        "name": product.get("name", ""),
        "domain": product.get("source_domain", ""),
        "url": product.get("url", ""),
        "price": product.get("price", ""),
        "risk_score": custom.get("risk_score", 0),
        "risk_level": custom.get("risk_level", "unknown"),
        "risk_reasons": custom.get("risk_reasons", []),
        "trust_score": custom.get("trust_score", 0),
    }


def _risk_recommendations(levels: Counter, reason_counts: Counter) -> list:
    notes = []
    if levels.get("critical") or levels.get("high"):
        notes.append("Inspect high-risk products manually before sharing or exporting as final evidence.")
    if reason_counts.get("price far below market median"):
        notes.append("Validate very low prices against seller reputation and official channel pricing.")
    if reason_counts.get("similar review text repeated"):
        notes.append("Repeated review text suggests review manipulation or copied content.")
    if not notes:
        notes.append("No severe risk pattern detected; still verify source pages for business decisions.")
    return notes[:4]


def _review_text_counter(products: list) -> Counter:
    counter = Counter()
    for product in products:
        for review in product.get("reviews") or []:
            body = review.get("body", "") if isinstance(review, dict) else getattr(review, "body", "")
            normalized = " ".join(str(body or "").lower().split())
            if len(normalized) >= 30:
                counter[normalized] += 1
    return counter


def _duplicate_review_count(product: dict, review_texts: Counter) -> int:
    count = 0
    own_texts = []
    for review in product.get("reviews") or []:
        body = review.get("body", "") if isinstance(review, dict) else getattr(review, "body", "")
        normalized = " ".join(str(body or "").lower().split())
        if len(normalized) >= 30:
            own_texts.append(normalized)
            if review_texts[normalized] > 1:
                count += 1
    for index, text in enumerate(own_texts):
        for other in own_texts[index + 1:]:
            if text != other and SequenceMatcher(None, text, other).ratio() >= 0.92:
                count += 1
    return count


def _suspicious_seller_text(product: dict) -> bool:
    text = " ".join(str(value or "").lower() for value in [
        product.get("seller_name"),
        product.get("source_domain"),
        product.get("availability"),
        product.get("shipping_info"),
    ])
    return any(token in text for token in (
        "replica", "copy", "clone", "oem style", "unauthorized", "no warranty", "grey import"
    ))
