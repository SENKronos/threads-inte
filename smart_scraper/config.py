"""
Configuration for SmartScraper
"""

import os
from dataclasses import dataclass, field
from typing import Optional


@dataclass
class ScraperConfig:
    """Master configuration for the scraping engine."""

    # ── Request Settings ──────────────────────────────────────────────
    request_timeout: int = 30
    max_retries: int = 3
    retry_delay: float = 2.0
    rate_limit_calls: int = 10          # max requests per period
    rate_limit_period: float = 60.0     # period in seconds
    concurrency: int = 5                # number of threads for parallel fetching/extraction

    # ── Crawling Settings ─────────────────────────────────────────────
    max_pages: int = 200                # max pages to crawl
    max_depth: int = 5                  # max crawl depth from start URL
    follow_pagination: bool = True
    respect_robots_txt: bool = True
    crawl_delay: float = 1.5           # seconds between requests

    # ── Browser Settings ──────────────────────────────────────────────
    use_browser: bool = False           # use Playwright for JS pages
    headless: bool = True
    browser_timeout: int = 60000        # ms
    wait_for_selector: Optional[str] = None
    scroll_page: bool = True            # scroll to load lazy content

    # ── Extraction Settings ───────────────────────────────────────────
    extract_images: bool = True
    extract_reviews: bool = True
    extract_specifications: bool = True
    extract_variants: bool = True       # colors, sizes, etc.
    max_review_pages: int = 5
    min_confidence: float = 0.3         # minimum confidence to keep a field
    analyze_sentiment: bool = True      # perform sentiment analysis on product reviews

    # ── Export Settings ───────────────────────────────────────────────
    output_dir: str = "scraped_data"
    export_formats: list = field(default_factory=lambda: ["json", "csv"])
    include_raw_html: bool = False

    # ── Proxy & Stealth ──────────────────────────────────────────────
    proxy: Optional[str] = None
    rotate_user_agents: bool = True

    def ensure_output_dir(self):
        """Create output directory if it doesn't exist."""
        os.makedirs(self.output_dir, exist_ok=True)


# ── Common CSS Selectors for Product Data ─────────────────────────────
# These are heuristic selectors used across many e-commerce sites

PRODUCT_NAME_SELECTORS = [
    'meta[property="og:title"]',
    'meta[name="twitter:title"]',
    '[data-testid*="product-name"]',
    '[data-testid*="product-title"]',
    '[itemprop="name"]',
    'h1[class*="product"]',
    'h1[class*="title"]',
    'h1[class*="name"]',
    '.product-name h1',
    '.product-title h1',
    '.pdp-title',
    '#product-name',
    '#productTitle',
    '.product-detail__name',
    'h1.product__title',
    'h1',
]

PRICE_SELECTORS = [
    'meta[property="product:price:amount"]',
    'meta[property="product:sale_price:amount"]',
    '[data-testid*="price"]',
    '[itemprop="price"]',
    '[data-price]',
    '.price-current',
    '.product-price',
    '.sale-price',
    '.current-price',
    '.price--current',
    '.price-value',
    '#priceblock_ourprice',
    '#priceblock_dealprice',
    '.a-price .a-offscreen',
    'span[class*="price"]',
    'div[class*="price"]',
    '.pdp-price',
    '[class*="ProductPrice"]',
    '[class*="product-price"]',
]

ORIGINAL_PRICE_SELECTORS = [
    '[data-testid*="original-price"]',
    '[itemprop="highPrice"]',
    '.price-original',
    '.original-price',
    '.was-price',
    '.list-price',
    '.price--was',
    '.price-compare',
    'span[class*="original"]',
    'span[class*="compare"]',
    'del',
    's',
]

DESCRIPTION_SELECTORS = [
    'meta[property="og:description"]',
    'meta[name="description"]',
    'meta[name="twitter:description"]',
    '[itemprop="description"]',
    '[data-testid*="description"]',
    '.product-description',
    '#product-description',
    '.product-detail__description',
    '.pdp-description',
    '#feature-bullets',
    '.product-info',
    'div[class*="description"]',
    'div[class*="Description"]',
    '.product__description',
]

IMAGE_SELECTORS = [
    '[itemprop="image"]',
    '[data-testid*="product-image"]',
    '.product-image img',
    '.product-gallery img',
    '.pdp-image img',
    '#main-image',
    '.gallery img',
    'img[class*="product"]',
    'img[class*="gallery"]',
    '.carousel img',
    'picture source',
    'picture img',
]

REVIEW_SELECTORS = [
    '[itemprop="review"]',
    '[data-testid*="review"]',
    '.review',
    '.customer-review',
    '.review-item',
    '.review-card',
    '#customer-reviews .review',
    '.reviews-list .review',
    'div[class*="review"]',
    'div[class*="Review"]',
]

RATING_SELECTORS = [
    '[itemprop="ratingValue"]',
    '[data-testid*="rating"]',
    '.rating',
    '.star-rating',
    '.product-rating',
    '.average-rating',
    'span[class*="rating"]',
    'div[class*="rating"]',
    '[class*="stars"]',
]

SPECIFICATION_SELECTORS = [
    '[itemprop="additionalProperty"]',
    '.product-specs',
    '.specifications',
    '.product-attributes',
    '.tech-specs',
    '#specifications',
    '#productDetails',
    'table[class*="spec"]',
    'table[class*="detail"]',
    'table[class*="attribute"]',
    '.detail-table',
    'dl[class*="spec"]',
    'dl[class*="detail"]',
]

CATEGORY_SELECTORS = [
    '[itemprop="category"]',
    '.breadcrumb',
    '.breadcrumbs',
    'nav[class*="breadcrumb"]',
    'ol[class*="breadcrumb"]',
    'ul[class*="breadcrumb"]',
    '#breadcrumb',
    '.product-category',
]

SKU_SELECTORS = [
    '[itemprop="sku"]',
    '[itemprop="productID"]',
    '[itemprop="mpn"]',
    '[data-testid*="sku"]',
    '.product-sku',
    '.sku',
    '#sku',
    'span[class*="sku"]',
]

BRAND_SELECTORS = [
    'meta[property="product:brand"]',
    '[data-brand]',
    '[itemprop="brand"]',
    '[data-testid*="brand"]',
    '.product-brand',
    '.brand',
    '.brand-name',
    'a[class*="brand"]',
    'span[class*="brand"]',
]

AVAILABILITY_SELECTORS = [
    'meta[property="product:availability"]',
    '[itemprop="availability"]',
    '[data-testid*="availability"]',
    '[data-testid*="stock"]',
    '.availability',
    '.stock-status',
    '.in-stock',
    '.out-of-stock',
    '#availability',
    'span[class*="stock"]',
    'div[class*="availability"]',
]

# ── Pagination Patterns ───────────────────────────────────────────────

PAGINATION_SELECTORS = [
    'a[class*="next"]',
    'a[rel="next"]',
    'li.next a',
    '.pagination a.next',
    '.pagination .next a',
    'a[aria-label="Next"]',
    'a[aria-label="Next page"]',
    'button[aria-label="Next"]',
    'a[class*="page-next"]',
    '.pager .next a',
    'nav[class*="pagination"] a:last-child',
]

PRODUCT_LINK_SELECTORS = [
    'a[href*="/product/"]',
    'a[href*="/products/"]',
    'a[href*="/item/"]',
    'a[href*="/p/"]',
    'a[href*="/dp/"]',
    'a[href*="/pd/"]',
    '.product-card a',
    '.product-tile a',
    '.product-item a',
    '.product-link',
    '.product a[href]',
    'article.product a',
    '.grid-item a',
    'a[class*="product-link"]',
    'a[class*="productLink"]',
    'a[data-testid*="product-link"]',
]
