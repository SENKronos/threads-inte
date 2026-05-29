"""
Data models for scraped product information.
"""

from dataclasses import dataclass, field
from typing import Optional
from datetime import datetime


@dataclass
class ProductReview:
    """Single product review."""
    author: str = ""
    rating: Optional[float] = None
    title: str = ""
    body: str = ""
    date: str = ""
    verified_purchase: bool = False
    helpful_count: int = 0
    sentiment: str = "Neutral"          # e.g., "Positive", "Neutral", "Negative"
    sentiment_score: float = 0.0        # Value between -1.0 and 1.0

    def to_dict(self) -> dict:
        return {
            "author": self.author,
            "rating": self.rating,
            "title": self.title,
            "body": self.body,
            "date": self.date,
            "verified_purchase": self.verified_purchase,
            "helpful_count": self.helpful_count,
            "sentiment": self.sentiment,
            "sentiment_score": self.sentiment_score,
        }


@dataclass
class ProductVariant:
    """Product variant (color, size, etc.)."""
    variant_type: str = ""       # e.g., "Color", "Size"
    value: str = ""              # e.g., "Red", "XL"
    price: Optional[str] = None
    available: bool = True
    sku: str = ""
    image_url: str = ""

    def to_dict(self) -> dict:
        return {
            "variant_type": self.variant_type,
            "value": self.value,
            "price": self.price,
            "available": self.available,
            "sku": self.sku,
            "image_url": self.image_url,
        }


@dataclass
class ProductData:
    """Complete product data extracted from a page."""

    # ── Identifiers ──
    url: str = ""
    sku: str = ""
    product_id: str = ""
    barcode: str = ""

    # ── Core Info ──
    name: str = ""
    brand: str = ""
    category: str = ""
    subcategory: str = ""
    breadcrumbs: list = field(default_factory=list)

    # ── Pricing ──
    price: str = ""
    price_value: Optional[float] = None
    original_price: str = ""
    original_price_value: Optional[float] = None
    currency: str = ""
    discount: str = ""
    price_per_unit: str = ""

    # ── Description ──
    short_description: str = ""
    long_description: str = ""
    features: list = field(default_factory=list)
    key_highlights: list = field(default_factory=list)

    # ── Media ──
    images: list = field(default_factory=list)
    thumbnail: str = ""
    video_urls: list = field(default_factory=list)

    # ── Ratings & Reviews ──
    average_rating: Optional[float] = None
    review_count: int = 0
    rating_distribution: dict = field(default_factory=dict)
    reviews: list = field(default_factory=list)

    # ── Specifications ──
    specifications: dict = field(default_factory=dict)

    # ── Variants ──
    variants: list = field(default_factory=list)
    colors: list = field(default_factory=list)
    sizes: list = field(default_factory=list)

    # ── Availability ──
    availability: str = ""
    stock_quantity: Optional[int] = None
    shipping_info: str = ""
    delivery_estimate: str = ""

    # ── Seller Info ──
    seller_name: str = ""
    seller_rating: Optional[float] = None
    seller_url: str = ""

    # ── Metadata ──
    scraped_at: str = field(default_factory=lambda: datetime.now().isoformat())
    source_domain: str = ""
    page_title: str = ""
    meta_description: str = ""
    extraction_confidence: float = 0.0
    quality_score: float = 0.0
    match_score: float = 0.0
    extraction_method: str = ""
    accuracy_warnings: list = field(default_factory=list)
    field_sources: dict = field(default_factory=dict)

    # ── SEO & Marketing ──
    tags: list = field(default_factory=list)
    keywords: list = field(default_factory=list)

    # ── Additional Data ──
    raw_json_ld: dict = field(default_factory=dict)
    custom_fields: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        """Convert to dictionary, handling nested objects."""
        data = {}
        for key, value in self.__dict__.items():
            if key == "reviews":
                data[key] = [r.to_dict() if isinstance(r, ProductReview) else r for r in value]
            elif key == "variants":
                data[key] = [v.to_dict() if isinstance(v, ProductVariant) else v for v in value]
            else:
                data[key] = value
        return data

    def completeness_score(self) -> float:
        """Calculate weighted product data completeness (0.0 to 1.0)."""
        weights = {
            "name": 0.22,
            "price": 0.18,
            "price_value": 0.07,
            "currency": 0.06,
            "images": 0.10,
            "brand": 0.08,
            "category": 0.06,
            "availability": 0.06,
            "short_description": 0.06,
            "specifications": 0.06,
            "average_rating": 0.03,
            "review_count": 0.02,
        }
        score = 0.0
        for field_name, weight in weights.items():
            value = getattr(self, field_name, None)
            if value:
                score += weight

        if self.raw_json_ld:
            score += 0.04
        if self.accuracy_warnings:
            score -= min(0.18, len(self.accuracy_warnings) * 0.035)

        return round(max(0.0, min(1.0, score)), 3)

    def summary(self) -> str:
        """Quick summary of the product."""
        parts = []
        if self.brand:
            parts.append(f"Brand: {self.brand}")
        if self.name:
            parts.append(f"Name: {self.name}")
        if self.price:
            parts.append(f"Price: {self.price}")
        if self.average_rating:
            parts.append(f"Rating: {self.average_rating}/5")
        if self.review_count:
            parts.append(f"Reviews: {self.review_count}")
        return " | ".join(parts) if parts else "No data extracted"


@dataclass
class ScrapeResult:
    """Result of a scraping session."""
    target_url: str
    domain: str
    total_pages_crawled: int = 0
    total_products_found: int = 0
    products: list = field(default_factory=list)
    errors: list = field(default_factory=list)
    warnings: list = field(default_factory=list)
    started_at: str = field(default_factory=lambda: datetime.now().isoformat())
    finished_at: str = ""
    duration_seconds: float = 0.0
    extraction_methods_used: list = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "target_url": self.target_url,
            "domain": self.domain,
            "total_pages_crawled": self.total_pages_crawled,
            "total_products_found": self.total_products_found,
            "products": [p.to_dict() if isinstance(p, ProductData) else p for p in self.products],
            "errors": self.errors,
            "warnings": self.warnings,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "duration_seconds": self.duration_seconds,
            "extraction_methods_used": self.extraction_methods_used,
        }
