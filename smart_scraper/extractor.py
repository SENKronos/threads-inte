"""
Product Data Extractor - The brain of SmartScraper.
Uses multiple strategies to extract product data from any website.

Extraction strategies (in priority order):
1. JSON-LD / Schema.org structured data
2. Open Graph meta tags
3. Microdata attributes (itemprop)
4. Heuristic CSS selector matching
5. Pattern-based text analysis
"""

import re
from typing import Optional
from urllib.parse import urljoin
from bs4 import BeautifulSoup, Tag

from .models import ProductData, ProductReview, ProductVariant
from .intelligence import (
    extract_json_ld, extract_product_from_json_ld, parse_product_json_ld,
    extract_open_graph, detect_price, detect_price_candidates, detect_rating,
    detect_review_count, clean_text, extract_features_from_text,
    calculate_discount, normalize_price, normalize_currency, analyze_sentiment_score,
)
from .config import (
    PRODUCT_NAME_SELECTORS, PRICE_SELECTORS, ORIGINAL_PRICE_SELECTORS,
    DESCRIPTION_SELECTORS, IMAGE_SELECTORS, REVIEW_SELECTORS,
    RATING_SELECTORS, SPECIFICATION_SELECTORS, CATEGORY_SELECTORS,
    SKU_SELECTORS, BRAND_SELECTORS, AVAILABILITY_SELECTORS,
)


class ProductExtractor:
    """
    Intelligent product data extractor.
    Combines multiple extraction strategies for maximum data coverage.
    """

    def __init__(self, config=None):
        from .config import ScraperConfig
        self.config = config or ScraperConfig()

    def extract(self, html: str, url: str) -> ProductData:
        """
        Main extraction method. Tries all strategies and merges results.
        """
        soup = BeautifulSoup(html, 'lxml')
        product = ProductData(url=url)

        # Store page-level metadata
        product.page_title = self._get_page_title(soup)
        product.meta_description = self._get_meta_description(soup)

        # Strategy 1: JSON-LD (highest quality structured data)
        json_ld_data = self._extract_from_json_ld(html, product)

        # Strategy 2: Open Graph
        self._extract_from_open_graph(soup, product)

        # Strategy 3: Microdata (itemprop attributes)
        self._extract_from_microdata(soup, url, product)

        # Strategy 4: RDFa and microformats
        self._extract_from_rdfa_microformats(soup, url, product)

        # Strategy 5: Heuristic CSS selectors
        self._extract_from_selectors(soup, url, product)

        # Strategy 6: Pattern-based analysis
        self._extract_from_patterns(soup, product)

        # ── Post-processing ──
        self._post_process(product)

        product.quality_score = self._calculate_quality_score(product)
        product.extraction_confidence = product.quality_score

        return product

    # ══════════════════════════════════════════════════════════════════
    #  Strategy 1: JSON-LD / Schema.org
    # ══════════════════════════════════════════════════════════════════

    def _extract_from_json_ld(self, html: str, product: ProductData) -> Optional[dict]:
        """Extract from JSON-LD structured data."""
        json_ld_list = extract_json_ld(html)
        if not json_ld_list:
            return None

        product_ld = extract_product_from_json_ld(json_ld_list)
        if not product_ld:
            return None

        parsed = parse_product_json_ld(product_ld)
        product.raw_json_ld = product_ld
        product.extraction_method = "json-ld"

        # Map parsed data to product
        self._merge_if_empty(product, 'name', parsed.get('name'))
        self._merge_if_empty(product, 'brand', parsed.get('brand'))
        self._merge_if_empty(product, 'sku', parsed.get('sku'))
        self._merge_if_empty(product, 'product_id', parsed.get('product_id'))
        self._merge_if_empty(product, 'barcode', parsed.get('barcode'))
        self._merge_if_empty(product, 'long_description', parsed.get('description'))
        self._merge_if_empty(product, 'category', parsed.get('category'))
        self._merge_if_empty(product, 'price', parsed.get('price'))
        self._merge_if_empty(product, 'currency', parsed.get('currency'))
        self._merge_if_empty(product, 'availability', parsed.get('availability'))

        if parsed.get('average_rating') and not product.average_rating:
            product.average_rating = parsed['average_rating']
        if parsed.get('review_count') and not product.review_count:
            product.review_count = parsed['review_count']

        if parsed.get('images') and not product.images:
            product.images = parsed['images']

        if parsed.get('reviews') and not product.reviews:
            product.reviews = [
                ProductReview(**r) if isinstance(r, dict) else r
                for r in parsed['reviews']
            ]

        if parsed.get('specifications') and not product.specifications:
            product.specifications = parsed['specifications']

        return parsed

    # ══════════════════════════════════════════════════════════════════
    #  Strategy 2: Open Graph
    # ══════════════════════════════════════════════════════════════════

    def _extract_from_open_graph(self, soup: BeautifulSoup, product: ProductData):
        """Extract from Open Graph meta tags."""
        og = extract_open_graph(soup)
        if not og:
            return

        self._merge_if_empty(product, 'name', og.get('title'))
        self._merge_if_empty(product, 'short_description', og.get('description'))
        self._merge_if_empty(product, 'price', og.get('product_price:amount', og.get('product_amount')))
        self._merge_if_empty(product, 'currency', og.get('product_price:currency', og.get('product_currency')))

        if og.get('image') and not product.images:
            product.images = [og['image']]

        if og.get('product_availability'):
            self._merge_if_empty(product, 'availability', og['product_availability'])

    # ══════════════════════════════════════════════════════════════════
    #  Strategy 3: Microdata (itemprop)
    # ══════════════════════════════════════════════════════════════════

    def _extract_from_microdata(self, soup: BeautifulSoup, url: str, product: ProductData):
        """Extract from itemprop microdata attributes."""

        # Name
        name_el = soup.find(attrs={'itemprop': 'name'})
        if name_el:
            self._merge_if_empty(product, 'name', self._text_or_attr(name_el))

        # Price
        price_el = soup.find(attrs={'itemprop': 'price'})
        if price_el:
            price_val = self._text_or_attr(price_el)
            self._merge_if_empty(product, 'price', price_val)
            detected = detect_price(price_val)
            if detected and not product.currency:
                product.currency = detected[1]

        currency_el = soup.find(attrs={'itemprop': 'priceCurrency'})
        if currency_el:
            curr = normalize_currency(self._text_or_attr(currency_el))
            self._merge_if_empty(product, 'currency', curr)

        # Description
        desc_el = soup.find(attrs={'itemprop': 'description'})
        if desc_el:
            self._merge_if_empty(product, 'long_description', self._text_or_attr(desc_el))

        # Brand
        brand_el = soup.find(attrs={'itemprop': 'brand'})
        if brand_el:
            brand_name = brand_el.find(attrs={'itemprop': 'name'})
            if brand_name:
                self._merge_if_empty(product, 'brand', self._text_or_attr(brand_name))
            else:
                self._merge_if_empty(product, 'brand', self._text_or_attr(brand_el))

        # SKU
        sku_el = soup.find(attrs={'itemprop': 'sku'})
        if sku_el:
            self._merge_if_empty(product, 'sku', self._text_or_attr(sku_el))

        # Image
        img_el = soup.find(attrs={'itemprop': 'image'})
        if img_el and not product.images:
            img_url = img_el.get('src') or img_el.get('href') or img_el.get('content')
            if img_url:
                product.images.append(urljoin(url, img_url))

        # Rating
        rating_el = soup.find(attrs={'itemprop': 'ratingValue'})
        if rating_el and not product.average_rating:
            try:
                product.average_rating = float(rating_el.get('content') or rating_el.get_text())
            except (ValueError, TypeError):
                pass

        # Review count
        review_count_el = soup.find(attrs={'itemprop': 'reviewCount'})
        if review_count_el and not product.review_count:
            try:
                product.review_count = int(
                    (review_count_el.get('content') or review_count_el.get_text()).replace(',', '')
                )
            except (ValueError, TypeError):
                pass

        # Availability
        avail_el = soup.find(attrs={'itemprop': 'availability'})
        if avail_el:
            avail = avail_el.get('href') or self._text_or_attr(avail_el)
            if avail:
                self._merge_if_empty(product, 'availability', avail.split('/')[-1])

    def _extract_from_rdfa_microformats(self, soup: BeautifulSoup, url: str, product: ProductData):
        """Extract public product hints from RDFa and h-product microformats."""
        source = "rdfa/microformat"
        rdfa_name = soup.select_one('[property~="schema:name"], [property~="og:title"], [property~="gr:name"]')
        rdfa_price = soup.select_one('[property~="schema:price"], [property~="product:price:amount"], [property~="gr:hasCurrencyValue"]')
        rdfa_currency = soup.select_one('[property~="schema:priceCurrency"], [property~="product:price:currency"], [property~="gr:hasCurrency"]')
        rdfa_image = soup.select_one('[property~="schema:image"], [property~="og:image"]')
        h_product = soup.select_one(".h-product, .hproduct")

        if rdfa_name:
            self._merge_with_source(product, "name", self._text_or_attr(rdfa_name), source)
        if rdfa_price:
            price_text = self._text_or_attr(rdfa_price)
            detected = detect_price(price_text)
            if detected:
                product.price = product.price or detected[0]
                product.currency = product.currency or detected[1]
            else:
                self._merge_with_source(product, "price", price_text, source)
        if rdfa_currency:
            self._merge_with_source(product, "currency", normalize_currency(self._text_or_attr(rdfa_currency)), source)
        if rdfa_image and not product.images:
            image = rdfa_image.get("content") or rdfa_image.get("src") or rdfa_image.get("href")
            if image:
                product.images.append(urljoin(url, image))
                product.field_sources.setdefault("images", source)

        if h_product:
            self._merge_with_source(product, "name", self._microformat_text(h_product, [".p-name", ".fn"]), "h-product")
            self._merge_with_source(product, "brand", self._microformat_text(h_product, [".p-brand", ".brand"]), "h-product")
            self._merge_with_source(product, "price", self._microformat_text(h_product, [".p-price", ".price"]), "h-product")
            self._merge_with_source(product, "category", self._microformat_text(h_product, [".p-category", ".category"]), "h-product")
            if not product.images:
                image_el = h_product.select_one(".u-photo, .photo, img")
                if image_el:
                    image = image_el.get("src") or image_el.get("data-src") or image_el.get("content")
                    if image:
                        product.images.append(urljoin(url, image))
                        product.field_sources.setdefault("images", "h-product")

    # ══════════════════════════════════════════════════════════════════
    #  Strategy 4: Heuristic CSS Selectors
    # ══════════════════════════════════════════════════════════════════

    def _extract_from_selectors(self, soup: BeautifulSoup, url: str, product: ProductData):
        """Extract using common CSS selectors."""

        # Product Name
        if not product.name:
            product.name = self._try_selectors(soup, PRODUCT_NAME_SELECTORS)

        # Price
        if not product.price:
            price_text = self._try_selectors(soup, PRICE_SELECTORS)
            if price_text:
                detected = detect_price(price_text)
                if detected:
                    product.price, detected_currency = detected
                    if detected_currency and not product.currency:
                        product.currency = detected_currency
                else:
                    product.price = price_text

        # Original Price
        if not product.original_price:
            original_text = self._try_selectors(soup, ORIGINAL_PRICE_SELECTORS)
            if original_text:
                detected = detect_price(original_text)
                product.original_price = detected[0] if detected else original_text

        # Description
        if not product.long_description:
            product.long_description = self._try_selectors(soup, DESCRIPTION_SELECTORS, get_html=True)

        if not product.short_description and product.long_description:
            # Use first 200 chars as short description
            plain = clean_text(BeautifulSoup(product.long_description, 'lxml').get_text())
            product.short_description = plain[:200] + ('...' if len(plain) > 200 else '')

        # Images
        if not product.images:
            product.images = self._extract_images(soup, url)

        # Brand
        if not product.brand:
            product.brand = self._try_selectors(soup, BRAND_SELECTORS)

        # SKU
        if not product.sku:
            product.sku = self._try_selectors(soup, SKU_SELECTORS)

        # Category / Breadcrumbs
        if not product.breadcrumbs:
            product.breadcrumbs = self._extract_breadcrumbs(soup)
            if product.breadcrumbs and not product.category:
                # Use last breadcrumb as category (excluding product name)
                cats = [b for b in product.breadcrumbs if b.lower() != product.name.lower()]
                if cats:
                    product.category = cats[-1]

        # Rating
        if not product.average_rating:
            rating_text = self._try_selectors(soup, RATING_SELECTORS)
            if rating_text:
                product.average_rating = detect_rating(rating_text)

        # Availability
        if not product.availability:
            product.availability = self._try_selectors(soup, AVAILABILITY_SELECTORS)

        # Specifications
        if not product.specifications and self.config.extract_specifications:
            product.specifications = self._extract_specs(soup)

        # Reviews
        if not product.reviews and self.config.extract_reviews:
            product.reviews = self._extract_reviews_from_html(soup)

        # Variants
        if not product.variants and self.config.extract_variants:
            self._extract_variants(soup, product)

    # ══════════════════════════════════════════════════════════════════
    #  Strategy 5: Pattern-based Analysis
    # ══════════════════════════════════════════════════════════════════

    def _extract_from_patterns(self, soup: BeautifulSoup, product: ProductData):
        """Last resort: extract data using text pattern analysis."""

        text_soup = BeautifulSoup(str(soup), 'lxml')
        for tag in text_soup(['script', 'style', 'noscript', 'svg']):
            tag.decompose()
        body_text = text_soup.get_text(" ")

        # Try to find price from body text if still missing
        if not product.price:
            price_candidates = detect_price_candidates(body_text[:12000], limit=3)
            if price_candidates:
                best_price = price_candidates[0]
                product.price = best_price["amount"]
                product.price_value = best_price["value"]
                if best_price["currency"]:
                    product.currency = best_price["currency"]

        if not product.average_rating:
            rating = detect_rating(body_text[:12000])
            if rating is not None:
                product.average_rating = rating

        if not product.review_count:
            review_count = detect_review_count(body_text[:12000])
            if review_count is not None:
                product.review_count = review_count

        # Extract features from description
        if product.long_description and not product.features:
            desc_text = product.long_description
            if '<' in desc_text:
                desc_text = BeautifulSoup(desc_text, 'lxml').get_text()
            product.features = extract_features_from_text(desc_text)

    # ══════════════════════════════════════════════════════════════════
    #  Helper Methods
    # ══════════════════════════════════════════════════════════════════

    @staticmethod
    def _text_or_attr(el: Tag) -> str:
        """Read structured text from visible text or common metadata attributes."""
        if not el:
            return ""
        for attr in ("content", "value", "title", "alt", "aria-label", "data-value"):
            value = el.get(attr)
            if value:
                return clean_text(str(value))
        return clean_text(el.get_text(" "))

    def _try_selectors(self, soup: BeautifulSoup, selectors: list, get_html: bool = False) -> str:
        """Try a list of CSS selectors, return first match."""
        for selector in selectors:
            try:
                el = soup.select_one(selector)
                if el:
                    if get_html:
                        return str(el)
                    text = self._text_or_attr(el)
                    if text and len(text) > 1:
                        return text
            except Exception:
                continue
        return ""

    def _extract_images(self, soup: BeautifulSoup, base_url: str) -> list:
        """Extract product images."""
        images = []
        seen = set()

        for selector in IMAGE_SELECTORS:
            try:
                elements = soup.select(selector)
                for el in elements:
                    urls_to_check = []

                    if el.name == 'source':
                        srcset = el.get('srcset', '')
                        if srcset:
                            # Parse srcset
                            for src in srcset.split(','):
                                parts = src.strip().split()
                                if parts:
                                    urls_to_check.append(parts[0])
                    elif el.name == 'img':
                        for attr in ['src', 'data-src', 'data-lazy-src', 'data-original']:
                            val = el.get(attr)
                            if val:
                                urls_to_check.append(val)
                        srcset = el.get('srcset', '')
                        if srcset:
                            for src in srcset.split(','):
                                parts = src.strip().split()
                                if parts:
                                    urls_to_check.append(parts[0])
                    else:
                        # Could be a div with background image or nested img
                        nested_img = el.find('img')
                        if nested_img:
                            for attr in ['src', 'data-src']:
                                val = nested_img.get(attr)
                                if val:
                                    urls_to_check.append(val)

                    for img_url in urls_to_check:
                        if img_url and not img_url.startswith('data:'):
                            full_url = urljoin(base_url, img_url)
                            if full_url not in seen:
                                seen.add(full_url)
                                images.append(full_url)

            except Exception:
                continue

        return images[:20]  # limit to 20 images

    def _extract_breadcrumbs(self, soup: BeautifulSoup) -> list:
        """Extract breadcrumb navigation."""
        breadcrumbs = []

        for selector in CATEGORY_SELECTORS:
            try:
                el = soup.select_one(selector)
                if el:
                    # Try to find links within breadcrumb
                    links = el.find_all('a')
                    if links:
                        breadcrumbs = [clean_text(a.get_text()) for a in links if clean_text(a.get_text())]
                    else:
                        # Try span or li elements
                        items = el.find_all(['span', 'li'])
                        if items:
                            breadcrumbs = [clean_text(i.get_text()) for i in items if clean_text(i.get_text())]

                    if breadcrumbs:
                        # Remove common separators and 'Home'
                        breadcrumbs = [
                            b for b in breadcrumbs
                            if b not in ('>', '/', '»', '→', '|', '-', 'Home', 'home')
                            and len(b) > 1
                        ]
                        break

            except Exception:
                continue

        return breadcrumbs

    def _extract_specs(self, soup: BeautifulSoup) -> dict:
        """Extract product specifications."""
        specs = {}

        for selector in SPECIFICATION_SELECTORS:
            try:
                el = soup.select_one(selector)
                if not el:
                    continue

                # Try table format
                if el.name == 'table' or el.find('table'):
                    table = el if el.name == 'table' else el.find('table')
                    rows = table.find_all('tr')
                    for row in rows:
                        cells = row.find_all(['th', 'td'])
                        if len(cells) >= 2:
                            key = clean_text(cells[0].get_text())
                            value = clean_text(cells[1].get_text())
                            if key and value:
                                specs[key] = value

                # Try definition list format
                elif el.name == 'dl' or el.find('dl'):
                    dl = el if el.name == 'dl' else el.find('dl')
                    dts = dl.find_all('dt')
                    dds = dl.find_all('dd')
                    for dt, dd in zip(dts, dds):
                        key = clean_text(dt.get_text())
                        value = clean_text(dd.get_text())
                        if key and value:
                            specs[key] = value

                # Try key-value pair divs
                else:
                    items = el.find_all(['div', 'li', 'p'])
                    for item in items:
                        text = clean_text(item.get_text())
                        if ':' in text:
                            parts = text.split(':', 1)
                            if len(parts) == 2:
                                key = parts[0].strip()
                                value = parts[1].strip()
                                if key and value and len(key) < 100:
                                    specs[key] = value

                if specs:
                    break

            except Exception:
                continue

        return specs

    def _extract_reviews_from_html(self, soup: BeautifulSoup) -> list:
        """Extract reviews from HTML using CSS selectors."""
        reviews = []

        for selector in REVIEW_SELECTORS:
            try:
                elements = soup.select(selector)
                if not elements:
                    continue

                for el in elements[:50]:  # limit
                    review = ProductReview()

                    # Author
                    author_el = el.select_one(
                        '[itemprop="author"], .review-author, .reviewer-name, '
                        '.author, [class*="author"], [class*="Author"]'
                    )
                    if author_el:
                        review.author = clean_text(author_el.get_text())

                    # Rating
                    rating_el = el.select_one(
                        '[itemprop="ratingValue"], .review-rating, .star-rating, '
                        '[class*="rating"], [class*="stars"]'
                    )
                    if rating_el:
                        rating_text = rating_el.get('content') or rating_el.get('title') or rating_el.get_text()
                        review.rating = detect_rating(str(rating_text))

                    # Title
                    title_el = el.select_one(
                        '.review-title, .review-heading, [class*="title"], h3, h4'
                    )
                    if title_el:
                        review.title = clean_text(title_el.get_text())

                    # Body
                    body_el = el.select_one(
                        '[itemprop="reviewBody"], .review-text, .review-body, '
                        '.review-content, [class*="body"], [class*="content"], p'
                    )
                    if body_el:
                        review.body = clean_text(body_el.get_text())

                    # Date
                    date_el = el.select_one(
                        '[itemprop="datePublished"], .review-date, [class*="date"], time'
                    )
                    if date_el:
                        review.date = date_el.get('datetime') or date_el.get('content') or clean_text(date_el.get_text())

                    # Only add if we got meaningful data
                    if review.body or review.title:
                        reviews.append(review)

                if reviews:
                    break

            except Exception:
                continue

        return reviews

    def _extract_variants(self, soup: BeautifulSoup, product: ProductData):
        """Extract product variants (colors, sizes, etc.)."""

        # Color variants
        color_selectors = [
            '[data-testid*="color"]', '[class*="color-swatch"]',
            '[class*="colorSwatch"]', '.color-option', '.color-selector',
            '[class*="color"] button', '[class*="color"] a',
            'select[name*="color"] option', 'select[id*="color"] option',
        ]

        for selector in color_selectors:
            try:
                elements = soup.select(selector)
                for el in elements:
                    color = (
                        el.get('data-color') or el.get('title') or
                        el.get('aria-label') or el.get('data-value') or
                        clean_text(el.get_text())
                    )
                    if color and color not in product.colors and len(color) < 50:
                        product.colors.append(color)

                if product.colors:
                    break
            except Exception:
                continue

        # Size variants
        size_selectors = [
            '[data-testid*="size"]', '[class*="size-selector"]',
            '[class*="sizeSelector"]', '.size-option', '.size-button',
            'select[name*="size"] option', 'select[id*="size"] option',
            '[class*="size"] button', '[class*="size"] a',
        ]

        for selector in size_selectors:
            try:
                elements = soup.select(selector)
                for el in elements:
                    size = (
                        el.get('data-size') or el.get('title') or
                        el.get('aria-label') or el.get('data-value') or
                        el.get('value') or clean_text(el.get_text())
                    )
                    if size and size not in product.sizes and len(size) < 20:
                        # Filter out non-size values
                        if size.lower() not in ('select', 'choose', 'pick', 'select size', 'choose size'):
                            product.sizes.append(size)

                if product.sizes:
                    break
            except Exception:
                continue

        # Build variant objects
        for color in product.colors:
            product.variants.append(ProductVariant(variant_type="Color", value=color))
        for size in product.sizes:
            product.variants.append(ProductVariant(variant_type="Size", value=size))

    def _post_process(self, product: ProductData):
        """Post-process extracted data."""

        if not hasattr(product, "accuracy_warnings") or product.accuracy_warnings is None:
            product.accuracy_warnings = []

        # Clean all string fields
        for field_name in ['name', 'brand', 'price', 'original_price', 'currency',
                           'short_description', 'category', 'sku', 'availability']:
            value = getattr(product, field_name, '')
            if value:
                setattr(product, field_name, clean_text(str(value)))

        if product.currency:
            product.currency = normalize_currency(product.currency)

        if product.price:
            detected = detect_price(product.price)
            if detected:
                product.price = detected[0]
                if detected[1] and not product.currency:
                    product.currency = detected[1]
            product.price_value = normalize_price(product.price)

        if product.original_price:
            detected_original = detect_price(product.original_price)
            if detected_original:
                product.original_price = detected_original[0]
                if detected_original[1] and not product.currency:
                    product.currency = detected_original[1]
            product.original_price_value = normalize_price(product.original_price)

        # Calculate discount
        if product.price and product.original_price and not product.discount:
            product.discount = calculate_discount(product.price, product.original_price)

        # Set thumbnail
        if product.images and not product.thumbnail:
            product.thumbnail = product.images[0]

        # Extract domain
        if product.url:
            from urllib.parse import urlparse
            parsed = urlparse(product.url)
            product.source_domain = parsed.netloc

        # Clean price strings
        if product.price:
            product.price = product.price.strip()
        if product.original_price:
            product.original_price = product.original_price.strip()

        if product.availability:
            product.availability = self._normalize_availability(product.availability)

        # Deduplicate images
        if product.images:
            seen = set()
            unique = []
            for img in product.images:
                if img not in seen:
                    seen.add(img)
                    unique.append(img)
            product.images = unique

        # Perform review sentiment analysis
        if product.reviews and self.config.analyze_sentiment:
            for review in product.reviews:
                if isinstance(review, ProductReview):
                    content = f"{review.title} {review.body}".strip()
                    label, score = analyze_sentiment_score(content)
                    review.sentiment = label
                    review.sentiment_score = score

        self._validate_product(product)

    @staticmethod
    def _normalize_availability(value: str) -> str:
        """Normalize noisy availability strings into stable labels."""
        text = clean_text(str(value))
        lower = text.lower()
        if any(term in lower for term in ("instock", "in stock", "available", "ready to ship")):
            return "In Stock"
        if any(term in lower for term in ("outofstock", "out of stock", "sold out", "unavailable")):
            return "Out of Stock"
        if any(term in lower for term in ("preorder", "pre-order", "backorder", "back order")):
            return "Preorder"
        return text.split("/")[-1] if "/" in text else text

    def _validate_product(self, product: ProductData):
        """Attach warnings for weak, contradictory, or suspicious fields."""
        warnings = product.accuracy_warnings

        if not product.name:
            warnings.append("Missing product name")
        elif len(product.name) < 3:
            warnings.append("Product name is very short")

        if not product.price:
            warnings.append("Missing price")
        elif product.price_value is None:
            warnings.append("Price could not be normalized")
        elif product.price_value <= 0:
            warnings.append("Price is not positive")

        if product.average_rating is not None and not (0 <= float(product.average_rating) <= 5):
            warnings.append("Rating is outside the 0-5 range")

        if product.original_price_value and product.price_value:
            if product.original_price_value < product.price_value:
                warnings.append("Original price is lower than current price")

        if not product.images:
            warnings.append("Missing product image")

    def _calculate_quality_score(self, product: ProductData) -> float:
        """Blend completeness, structured evidence and validation penalties."""
        score = product.completeness_score()

        if product.raw_json_ld:
            score += 0.08
        if product.extraction_method == "json-ld":
            score += 0.05
        if product.price_value is not None and product.currency:
            score += 0.05
        if product.name and product.page_title and product.name.lower() in product.page_title.lower():
            score += 0.03

        return round(max(0.0, min(1.0, score)), 3)

    def _get_page_title(self, soup: BeautifulSoup) -> str:
        """Get page title."""
        title = soup.find('title')
        return clean_text(title.get_text()) if title else ""

    def _get_meta_description(self, soup: BeautifulSoup) -> str:
        """Get meta description."""
        meta = soup.find('meta', attrs={'name': 'description'})
        return meta.get('content', '') if meta else ""

    @staticmethod
    def _microformat_text(root: Tag, selectors: list) -> str:
        for selector in selectors:
            el = root.select_one(selector)
            if el:
                for attr in ("content", "value", "title", "alt"):
                    value = el.get(attr)
                    if value:
                        return clean_text(str(value))
                text = clean_text(el.get_text(" "))
                if text:
                    return text
        return ""

    @staticmethod
    def _merge_with_source(product: ProductData, field: str, value, source: str):
        if value and not getattr(product, field, None):
            setattr(product, field, str(value).strip())
            product.field_sources.setdefault(field, source)

    @staticmethod
    def _merge_if_empty(product: ProductData, field: str, value):
        """Set field only if currently empty."""
        if value and not getattr(product, field, None):
            setattr(product, field, str(value).strip())
