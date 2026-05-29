"""
Data Exporter - Export scraped data to various formats.
Supports JSON, CSV, and Excel output.
"""

import os
import json
import csv
import logging
from datetime import datetime
from typing import List

from .models import ProductData, ScrapeResult

logger = logging.getLogger(__name__)


class DataExporter:
    """Export scraped product data to multiple formats."""

    def __init__(self, output_dir: str = "scraped_data"):
        self.output_dir = output_dir
        os.makedirs(output_dir, exist_ok=True)

    def export(self, result: ScrapeResult, formats: List[str] = None) -> List[str]:
        """
        Export scrape results to specified formats.
        Returns list of created file paths.
        """
        if formats is None:
            formats = ["json", "csv"]

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        domain = result.domain.replace('.', '_').replace(':', '_')
        base_name = f"{domain}_{timestamp}"

        created_files = []

        for fmt in formats:
            fmt = fmt.lower().strip()
            try:
                if fmt == "json":
                    path = self._export_json(result, base_name)
                    created_files.append(path)
                elif fmt == "csv":
                    path = self._export_csv(result, base_name)
                    created_files.append(path)
                elif fmt in ("xlsx", "excel"):
                    path = self._export_excel(result, base_name)
                    created_files.append(path)
                else:
                    logger.warning(f"Unknown export format: {fmt}")

            except Exception as e:
                logger.error(f"Failed to export as {fmt}: {e}")

        return created_files

    def _export_json(self, result: ScrapeResult, base_name: str) -> str:
        """Export to JSON format."""
        filepath = os.path.join(self.output_dir, f"{base_name}.json")

        data = result.to_dict()

        with open(filepath, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2, ensure_ascii=False, default=str)

        logger.info(f"Exported JSON: {filepath}")
        return filepath

    def _export_csv(self, result: ScrapeResult, base_name: str) -> str:
        """Export to CSV format (flattened)."""
        filepath = os.path.join(self.output_dir, f"{base_name}.csv")

        if not result.products:
            logger.warning("No products to export")
            return filepath

        # Flatten product data for CSV
        rows = []
        for product in result.products:
            if isinstance(product, ProductData):
                pdict = product.to_dict()
            else:
                pdict = product

            row = self._flatten_dict(pdict)
            rows.append(row)

        # Collect all unique keys
        all_keys = set()
        for row in rows:
            all_keys.update(row.keys())

        # Sort keys for consistent column order
        priority_keys = [
            'name', 'brand', 'price', 'original_price', 'currency', 'discount',
            'category', 'subcategory', 'sku', 'product_id',
            'average_rating', 'review_count', 'availability',
            'short_description', 'long_description',
            'url', 'source_domain', 'scraped_at',
        ]

        ordered_keys = [k for k in priority_keys if k in all_keys]
        remaining = sorted(all_keys - set(ordered_keys))
        ordered_keys.extend(remaining)

        with open(filepath, 'w', encoding='utf-8-sig', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=ordered_keys, extrasaction='ignore')
            writer.writeheader()
            for row in rows:
                writer.writerow(row)

        logger.info(f"Exported CSV: {filepath}")
        return filepath

    def _export_excel(self, result: ScrapeResult, base_name: str) -> str:
        """Export to Excel format with multiple sheets."""
        filepath = os.path.join(self.output_dir, f"{base_name}.xlsx")

        try:
            import pandas as pd

            # Main products sheet
            products_data = []
            reviews_data = []
            specs_data = []

            for product in result.products:
                if isinstance(product, ProductData):
                    pdict = product.to_dict()
                else:
                    pdict = product

                # Separate reviews and specs
                reviews = pdict.pop('reviews', [])
                specifications = pdict.pop('specifications', {})

                # Add reviews with product reference
                for review in reviews:
                    review_row = {'product_name': pdict.get('name', ''), 'product_url': pdict.get('url', '')}
                    if isinstance(review, dict):
                        review_row.update(review)
                    reviews_data.append(review_row)

                # Add specs
                if specifications:
                    for key, value in specifications.items():
                        specs_data.append({
                            'product_name': pdict.get('name', ''),
                            'product_url': pdict.get('url', ''),
                            'specification': key,
                            'value': value,
                        })

                # Flatten for main sheet
                flat = self._flatten_dict(pdict)
                products_data.append(flat)

            with pd.ExcelWriter(filepath, engine='openpyxl') as writer:
                # Products sheet
                if products_data:
                    df_products = pd.DataFrame(products_data)
                    df_products.to_excel(writer, sheet_name='Products', index=False)

                # Reviews sheet
                if reviews_data:
                    df_reviews = pd.DataFrame(reviews_data)
                    df_reviews.to_excel(writer, sheet_name='Reviews', index=False)

                # Specifications sheet
                if specs_data:
                    df_specs = pd.DataFrame(specs_data)
                    df_specs.to_excel(writer, sheet_name='Specifications', index=False)

                # Summary sheet
                summary = {
                    'Metric': [
                        'Target URL', 'Domain', 'Total Products',
                        'Total Pages Crawled', 'Started At', 'Finished At',
                        'Duration (seconds)', 'Extraction Methods',
                    ],
                    'Value': [
                        result.target_url, result.domain, result.total_products_found,
                        result.total_pages_crawled, result.started_at, result.finished_at,
                        result.duration_seconds, ', '.join(result.extraction_methods_used),
                    ],
                }
                df_summary = pd.DataFrame(summary)
                df_summary.to_excel(writer, sheet_name='Summary', index=False)

            logger.info(f"Exported Excel: {filepath}")

        except ImportError:
            logger.error("pandas/openpyxl required for Excel export. Install with: pip install pandas openpyxl")
            raise

        return filepath

    @staticmethod
    def _flatten_dict(d: dict, parent_key: str = '', sep: str = '_') -> dict:
        """Flatten nested dictionary for CSV export."""
        items = []
        for k, v in d.items():
            new_key = f"{parent_key}{sep}{k}" if parent_key else k
            if isinstance(v, dict):
                items.extend(DataExporter._flatten_dict(v, new_key, sep).items())
            elif isinstance(v, list):
                if v and isinstance(v[0], dict):
                    # For list of dicts, just count them
                    items.append((f"{new_key}_count", len(v)))
                else:
                    # Join simple lists
                    items.append((new_key, ' | '.join(str(x) for x in v)))
            else:
                items.append((new_key, v))
        return dict(items)


def export_single_product(product: ProductData, output_dir: str = "scraped_data") -> str:
    """Quick export of a single product to JSON."""
    os.makedirs(output_dir, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    name = product.name[:50].replace(' ', '_').replace('/', '_') if product.name else 'product'
    name = ''.join(c for c in name if c.isalnum() or c in ('_', '-'))
    filepath = os.path.join(output_dir, f"{name}_{timestamp}.json")

    with open(filepath, 'w', encoding='utf-8') as f:
        json.dump(product.to_dict(), f, indent=2, ensure_ascii=False, default=str)

    return filepath
