"""
SmartScraper Engine - Main orchestrator that ties everything together.
Coordinates crawling, extraction, and export into a unified workflow.
"""

import time
import logging
from datetime import datetime
from typing import List, Optional
from urllib.parse import urlparse

from rich.console import Console
from rich.progress import Progress, SpinnerColumn, BarColumn, TextColumn, TimeElapsedColumn
from rich.table import Table
from rich.panel import Panel
from rich.text import Text
from rich import box

from .config import ScraperConfig
from .models import ProductData, ScrapeResult
from .crawler import SiteCrawler
from .extractor import ProductExtractor
from .exporter import DataExporter
from .intelligence import classify_page

logger = logging.getLogger(__name__)
console = Console()


class SmartScraper:
    """
    Main scraping engine.

    Usage:
        scraper = SmartScraper()
        result = scraper.scrape("https://example.com/products")
        scraper.export(result)
    """

    def __init__(self, config: ScraperConfig = None):
        self.config = config or ScraperConfig()
        self.crawler = SiteCrawler(self.config)
        self.extractor = ProductExtractor(self.config)
        self.exporter = DataExporter(self.config.output_dir)

    def scrape(self, url: str, mode: str = "auto") -> ScrapeResult:
        """
        Scrape products from a URL.

        Args:
            url: The URL to scrape (product page or listing/category page)
            mode: Scraping mode
                - "single": Treat URL as a single product page
                - "crawl": Crawl the site to discover products
                - "auto": Automatically detect and choose the best mode

        Returns:
            ScrapeResult with all extracted products
        """
        parsed = urlparse(url)
        domain = parsed.netloc

        result = ScrapeResult(target_url=url, domain=domain)
        start_time = time.time()

        self._print_banner()
        console.print(f"\n[bold cyan]🎯 Target:[/] {url}")
        console.print(f"[bold cyan]🌐 Domain:[/] {domain}")
        console.print(f"[bold cyan]📋 Mode:[/]   {mode}\n")

        try:
            if mode == "single":
                self._scrape_single(url, result)
            elif mode == "crawl":
                self._scrape_crawl(url, result)
            elif mode == "auto":
                self._scrape_auto(url, result)
            else:
                console.print(f"[red]Unknown mode: {mode}. Using 'auto'.[/]")
                self._scrape_auto(url, result)

        except KeyboardInterrupt:
            console.print("\n[yellow]⚠ Scraping interrupted by user.[/]")
        except Exception as e:
            logger.error(f"Scraping failed: {e}", exc_info=True)
            result.errors.append(str(e))
            console.print(f"\n[red]❌ Error: {e}[/]")

        # Finalize result
        result.finished_at = datetime.now().isoformat()
        result.duration_seconds = round(time.time() - start_time, 2)
        result.total_products_found = len(result.products)

        self._print_summary(result)

        return result

    def _scrape_single(self, url: str, result: ScrapeResult):
        """Scrape a single product page."""
        console.print("[cyan]📄 Fetching single product page...[/]\n")

        html = self.crawler.fetch_page(url)
        if not html:
            result.errors.append(f"Failed to fetch: {url}")
            console.print(f"[red]❌ Failed to fetch the page.[/]")
            return

        result.total_pages_crawled = 1

        product = self.extractor.extract(html, url)
        result.products.append(product)
        result.extraction_methods_used.append(product.extraction_method or "heuristic")

        self._print_product_card(product)

    def _scrape_crawl(self, url: str, result: ScrapeResult):
        """Crawl site and extract all discovered products."""
        console.print("[cyan]🕷️  Crawling site to discover products...[/]\n")

        # Phase 1: Crawl
        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TextColumn("[cyan]{task.fields[products]}[/] products found"),
            TimeElapsedColumn(),
            console=console,
        ) as progress:
            task = progress.add_task(
                "[cyan]Crawling...", total=self.config.max_pages, products=0
            )

            def crawl_progress(crawled, products, current_url):
                progress.update(
                    task, completed=crawled,
                    products=products,
                    description=f"[cyan]Crawling ({crawled} pages)..."
                )

            crawl_result = self.crawler.crawl(url, progress_callback=crawl_progress)

        product_urls = crawl_result['product_urls']
        result.total_pages_crawled = crawl_result['total_crawled']
        result.errors.extend(crawl_result['errors'])

        console.print(f"\n[green]✓ Found {len(product_urls)} product pages[/]\n")

        if not product_urls:
            console.print("[yellow]⚠ No product pages discovered. Trying unsupervised DOM-clustering fallback...[/]\n")
            html = self.crawler.fetch_page(url)
            if html:
                from .intelligence import unsupervised_listing_extractor
                unsupervised_items = unsupervised_listing_extractor(html, url)
                if unsupervised_items:
                    console.print(f"[green]✓ Unsupervised DOM-clustering extracted {len(unsupervised_items)} items directly from the grid![/]\n")
                    for item in unsupervised_items:
                        # Map list item to product structure
                        p = ProductData(
                            url=item['url'],
                            name=item['name'],
                            price=item['price'],
                            currency=item['currency'],
                            thumbnail=item['image'],
                            extraction_method="DOM-clustering",
                            extraction_confidence=0.5
                        )
                        if item['image']:
                            p.images = [item['image']]
                        result.products.append(p)
                    result.extraction_methods_used.append("DOM-clustering")
                    return
            console.print("[yellow]⚠ No product pages discovered. Try 'single' mode or provide a direct product URL.[/]")
            return

        # Phase 2: Extract
        self._extract_products(product_urls, result)

    def _scrape_auto(self, url: str, result: ScrapeResult):
        """Auto-detect page type and scrape accordingly."""
        console.print("[cyan]🔍 Analyzing page type...[/]\n")

        html = self.crawler.fetch_page(url)
        if not html:
            result.errors.append(f"Failed to fetch: {url}")
            console.print(f"[red]❌ Failed to fetch the page.[/]")
            return

        page_type = classify_page(html, url)
        console.print(f"[green]✓ Detected page type: [bold]{page_type}[/][/]\n")

        if page_type == 'product':
            # Single product page
            result.total_pages_crawled = 1
            product = self.extractor.extract(html, url)
            result.products.append(product)
            result.extraction_methods_used.append(product.extraction_method or "heuristic")
            self._print_product_card(product)

        elif page_type == 'listing':
            # Listing/category page - crawl for products
            self._scrape_crawl(url, result)

        else:
            # Unknown page type - try as product first, then crawl
            console.print("[yellow]⚠ Page type unclear. Trying product extraction first...[/]\n")

            product = self.extractor.extract(html, url)

            if product.completeness_score() >= self.config.min_confidence:
                result.total_pages_crawled = 1
                result.products.append(product)
                result.extraction_methods_used.append(product.extraction_method or "heuristic")
                self._print_product_card(product)
            else:
                console.print("[yellow]  Low confidence as product page. Switching to crawl mode...[/]\n")
                self._scrape_crawl(url, result)

    def _extract_products(self, urls: List[str], result: ScrapeResult):
        """Extract product data from a list of URLs concurrently."""
        import concurrent.futures

        concurrency = self.config.concurrency if not self.config.use_browser else 1

        with Progress(
            SpinnerColumn(),
            TextColumn("[progress.description]{task.description}"),
            BarColumn(),
            TextColumn("[cyan]{task.completed}/{task.total}[/]"),
            TimeElapsedColumn(),
            console=console,
        ) as progress:
            task = progress.add_task("[cyan]Extracting products...", total=len(urls))

            def extract_one(url):
                try:
                    html = self.crawler.fetch_page(url)
                    if html:
                        product = self.extractor.extract(html, url)
                        return url, product, None
                    else:
                        return url, None, "Failed to fetch"
                except Exception as e:
                    return url, None, str(e)

            # Concurrent product details fetching & extraction
            with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as executor:
                futures = {executor.submit(extract_one, url): url for url in urls}
                for future in concurrent.futures.as_completed(futures):
                    url, product, error = future.result()
                    
                    if product:
                        if product.completeness_score() >= self.config.min_confidence:
                            result.products.append(product)
                            if product.extraction_method:
                                result.extraction_methods_used.append(product.extraction_method)
                        else:
                            result.warnings.append(
                                f"Low confidence extraction for {url} "
                                f"(score: {product.completeness_score():.2f})"
                            )
                    elif error:
                        result.errors.append(f"Error extracting {url}: {error}")
                        logger.error(f"Extraction error for {url}: {error}")

                    progress.advance(task)

        # Deduplicate extraction methods
        result.extraction_methods_used = list(set(result.extraction_methods_used))

    def export(self, result: ScrapeResult, formats: List[str] = None) -> List[str]:
        """Export scraping results."""
        if formats is None:
            formats = self.config.export_formats

        if not result.products:
            console.print("[yellow]⚠ No products to export.[/]")
            return []

        console.print(f"\n[cyan]💾 Exporting {len(result.products)} products...[/]")

        files = self.exporter.export(result, formats)

        for f in files:
            console.print(f"   [green]✓[/] {f}")

        return files

    def scrape_and_export(self, url: str, mode: str = "auto",
                          formats: List[str] = None) -> ScrapeResult:
        """Convenience method: scrape and export in one call."""
        result = self.scrape(url, mode)
        self.export(result, formats)
        return result

    def close(self):
        """Clean up resources."""
        self.crawler.close()

    # ══════════════════════════════════════════════════════════════════
    #  Display Methods
    # ══════════════════════════════════════════════════════════════════

    def _print_banner(self):
        """Print the SmartScraper banner."""
        banner = Text()
        banner.append("╔═══════════════════════════════════════════════════╗\n", style="bold cyan")
        banner.append("║         ", style="bold cyan")
        banner.append("🕷️  SMART SCRAPER  v1.0", style="bold white")
        banner.append("              ║\n", style="bold cyan")
        banner.append("║    ", style="bold cyan")
        banner.append("Intelligent Universal Product Extractor", style="dim white")
        banner.append("    ║\n", style="bold cyan")
        banner.append("╚═══════════════════════════════════════════════════╝", style="bold cyan")

        console.print(banner)

    def _print_product_card(self, product: ProductData):
        """Print a rich product card."""
        table = Table(
            title=f"🛍️  {product.name or 'Unknown Product'}",
            box=box.ROUNDED,
            title_style="bold white",
            border_style="cyan",
            show_lines=True,
            min_width=50,
        )
        table.add_column("Field", style="bold cyan", width=20)
        table.add_column("Value", style="white")

        fields = [
            ("Brand", product.brand),
            ("Price", f"{product.price} {product.currency}".strip()),
            ("Original Price", product.original_price),
            ("Discount", product.discount),
            ("Category", product.category),
            ("SKU", product.sku),
            ("Rating", f"{'⭐' * int(product.average_rating or 0)} {product.average_rating or 'N/A'}/5"),
            ("Reviews", str(product.review_count) if product.review_count else "N/A"),
            ("Availability", product.availability),
            ("Images", f"{len(product.images)} found"),
            ("Colors", ", ".join(product.colors) if product.colors else "N/A"),
            ("Sizes", ", ".join(product.sizes) if product.sizes else "N/A"),
            ("Specifications", f"{len(product.specifications)} items" if product.specifications else "N/A"),
            ("Confidence", f"{product.extraction_confidence:.0%}"),
            ("Method", product.extraction_method or "heuristic"),
        ]

        for field_name, value in fields:
            if value and value != "N/A" and value.strip():
                table.add_row(field_name, str(value))

        console.print(table)

        # Show description preview
        if product.short_description:
            desc = product.short_description[:300]
            console.print(Panel(desc, title="📝 Description", border_style="dim cyan"))

        # Show top features
        if product.features:
            console.print("\n[bold cyan]✨ Key Features:[/]")
            for feat in product.features[:5]:
                console.print(f"  [dim]•[/] {feat[:150]}")

    def _print_summary(self, result: ScrapeResult):
        """Print scraping session summary."""
        console.print("\n")

        table = Table(
            title="📊 Scraping Summary",
            box=box.DOUBLE_EDGE,
            title_style="bold white",
            border_style="green",
        )
        table.add_column("Metric", style="bold green")
        table.add_column("Value", style="white")

        table.add_row("Target URL", result.target_url)
        table.add_row("Domain", result.domain)
        table.add_row("Pages Crawled", str(result.total_pages_crawled))
        table.add_row("Products Found", str(result.total_products_found))
        table.add_row("Duration", f"{result.duration_seconds}s")
        table.add_row("Extraction Methods", ", ".join(result.extraction_methods_used) or "N/A")

        if result.errors:
            table.add_row("Errors", f"[red]{len(result.errors)}[/]")
        if result.warnings:
            table.add_row("Warnings", f"[yellow]{len(result.warnings)}[/]")

        console.print(table)

        # Show product highlights
        if result.products:
            console.print(f"\n[bold green]🛍️  Products Extracted:[/]")
            for i, product in enumerate(result.products[:10], 1):
                if isinstance(product, ProductData):
                    name = product.name or "Unknown"
                    price = product.price or "N/A"
                    confidence = f"{product.extraction_confidence:.0%}"
                    console.print(f"  {i}. [white]{name}[/] — [cyan]{price}[/] [dim](confidence: {confidence})[/]")

            if len(result.products) > 10:
                console.print(f"  [dim]... and {len(result.products) - 10} more products[/]")
