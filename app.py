"""
SmartScraper Beast Mode — Flask GUI Server
==========================================
Premium web-based GUI for the intelligent universal product scraper.
Features real-time progress, product search across the internet,
and beautiful data visualization.
"""

import sys
import os
import json
import csv
import shutil
import time
import logging
import threading
import re
import hashlib
import statistics
import subprocess
import socket
import ipaddress
import html
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from difflib import SequenceMatcher
from datetime import datetime
from queue import Queue
from urllib.parse import urlparse, urlunparse, parse_qsl, urlencode

# Fix encoding for Windows
if sys.platform == 'win32':
    os.environ.setdefault('PYTHONIOENCODING', 'utf-8')
    try:
        sys.stdout.reconfigure(encoding='utf-8')
        sys.stderr.reconfigure(encoding='utf-8')
    except Exception:
        pass

from flask import Flask, render_template, request, jsonify, Response, send_file
from smart_scraper.config import ScraperConfig
from smart_scraper.models import ProductData, ScrapeResult
from smart_scraper.search_engine import ProductSearchEngine
from smart_scraper.anti_bot import StealthSession, classify_fetch_barrier
from smart_scraper.extractor import ProductExtractor
from smart_scraper.exporter import DataExporter
from smart_scraper.market_intel import attach_deal_scores, build_market_intel
from smart_scraper.threat_intel import attach_risk_scores, build_risk_intel
from smart_scraper.intelligence import (
    classify_page,
    analyze_sentiment_score,
    unsupervised_listing_extractor,
    normalize_price,
)
from smart_scraper.source_intelligence import (
    build_marketplace_sources,
    build_regional_queries,
    catalog_stats,
    get_region,
    rank_sources,
)

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", os.urandom(24))

# ── Logging ───────────────────────────────────────────────────────────────
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

# ── Global State ──────────────────────────────────────────────────────────
# Stores real-time progress events for SSE streaming
progress_queues = {}
scrape_results = {}
osint_progress_queues = {}
osint_results = {}
maigret_runner_cache = None
sherlock_runner_cache = None
search_cache = {}
rate_windows = defaultdict(list)

MAIGRET_EXE = os.path.abspath("maigret_standalone.exe")
MAIGRET_SOURCE = os.path.abspath(os.path.join("maigret-0.6.1", "maigret-0.6.1"))
SHERLOCK_SOURCE = os.path.abspath(os.path.join("sherlock-0.16.0", "sherlock-0.16.0"))
SHERLOCK_DATA = os.path.join(SHERLOCK_SOURCE, "sherlock_project", "resources", "data.json")
OSINT_REPORT_ROOT = os.path.abspath(os.path.join("scratch", "osint_reports"))
MAX_SCRAPE_URLS = 60
MAX_STORED_JOBS = 40
SEARCH_CACHE_TTL_SECONDS = 900
RATE_LIMITS = {
    "search": (36, 60),
    "scrape": (14, 60),
    "osint": (8, 60),
    "export": (45, 60),
    "progress": (180, 60),
    "default": (120, 60),
}
HOSTED_SPACE_ID = os.environ.get("SPACE_ID") or os.environ.get("HF_SPACE_ID")
PUBLIC_DEMO_MODE = os.environ.get("THREADS_INTE_PUBLIC_DEMO", "").strip().lower() in {
    "1", "true", "yes", "on"
}
HOSTED_PUBLIC_MODE = bool(HOSTED_SPACE_ID) or PUBLIC_DEMO_MODE
ALLOW_EXTERNAL_FETCH = (not HOSTED_PUBLIC_MODE) or os.environ.get(
    "THREADS_INTE_ALLOW_EXTERNAL_FETCH", ""
).strip().lower() in {"1", "true", "yes", "on"}
TRACKING_PARAMS = {
    "fbclid", "gclid", "dclid", "msclkid", "yclid", "mc_cid", "mc_eid",
    "igshid", "ref", "ref_src", "spm", "scm", "campaign", "campaignid",
}
ACCURACY_LAYERS = [
    "public-url validation",
    "regional source ranking",
    "query-token match scoring",
    "structured-data extraction",
    "RDFa and microformat extraction",
    "listing-card fallback",
    "price normalization",
    "field-level confidence scoring",
    "cross-source duplicate grouping",
    "robust price outlier detection",
    "source-health scoring",
    "market benchmark scoring",
    "counterfeit and seller-risk review",
    "blocked-source manual review queue",
    "evidence coverage grading",
]
RUNTIME_MODES = {"public", "local_power"}
VERIFICATION_PROFILES = {
    "strict": {
        "label": "Strict",
        "min_match": 0.50,
        "min_critical": 0.54,
        "min_evidence": 3,
        "review_match": 0.66,
        "review_critical": 0.60,
        "allow_raw": False,
    },
    "balanced": {
        "label": "Balanced",
        "min_match": 0.24,
        "min_critical": 0.24,
        "min_evidence": 2,
        "review_match": 0.54,
        "review_critical": 0.45,
        "allow_raw": False,
    },
    "explore": {
        "label": "Explore",
        "min_match": 0.0,
        "min_critical": 0.0,
        "min_evidence": 1,
        "review_match": 0.40,
        "review_critical": 0.30,
        "allow_raw": True,
    },
}
CAPABILITY_CATALOG = [
    {"group": "Acquisition", "name": "Regional marketplace routing", "status": "active"},
    {"group": "Acquisition", "name": "Country and currency query expansion", "status": "active"},
    {"group": "Acquisition", "name": "Known marketplace source packs", "status": "active"},
    {"group": "Acquisition", "name": "Local-store discovery links", "status": "active"},
    {"group": "Acquisition", "name": "Public URL validation", "status": "active"},
    {"group": "Acquisition", "name": "Search cache", "status": "active"},
    {"group": "Acquisition", "name": "Source dedupe", "status": "active"},
    {"group": "Acquisition", "name": "Source relevance scoring", "status": "active"},
    {"group": "Extraction", "name": "Structured product parsing", "status": "active"},
    {"group": "Extraction", "name": "RDFa and microformat parsing", "status": "active"},
    {"group": "Extraction", "name": "Listing-card extraction", "status": "active"},
    {"group": "Extraction", "name": "Technical spec capture", "status": "active"},
    {"group": "Extraction", "name": "Review and rating capture", "status": "active"},
    {"group": "Extraction", "name": "Image sanitization", "status": "active"},
    {"group": "Extraction", "name": "Field-source evidence map", "status": "active"},
    {"group": "Verification", "name": "Product query match scoring", "status": "active"},
    {"group": "Verification", "name": "Strict publish threshold", "status": "active"},
    {"group": "Verification", "name": "Trust score fusion", "status": "active"},
    {"group": "Verification", "name": "Data completeness grading", "status": "active"},
    {"group": "Verification", "name": "Confidence reason trails", "status": "active"},
    {"group": "Verification", "name": "Field-level confidence matrix", "status": "active"},
    {"group": "Verification", "name": "Cross-source duplicate grouping", "status": "active"},
    {"group": "Verification", "name": "Display dedupe collapse", "status": "active"},
    {"group": "Verification", "name": "Price consensus banding", "status": "active"},
    {"group": "Verification", "name": "Price outlier detection", "status": "active"},
    {"group": "Verification", "name": "Currency consistency checks", "status": "active"},
    {"group": "Verification", "name": "Source health leaderboard", "status": "active"},
    {"group": "Market Intel", "name": "Price benchmarking and deal scoring", "status": "active"},
    {"group": "Market Intel", "name": "Seller and source comparison", "status": "active"},
    {"group": "Market Intel", "name": "Region and currency summary", "status": "active"},
    {"group": "Risk Intel", "name": "Counterfeit-like price anomaly scoring", "status": "active"},
    {"group": "Risk Intel", "name": "Suspicious seller and review-fraud signals", "status": "active"},
    {"group": "Risk Intel", "name": "Grey-market review flags", "status": "active"},
    {"group": "Manual Review", "name": "Cloudflare/Akamai/DataDome detection", "status": "active"},
    {"group": "Manual Review", "name": "CAPTCHA and JS-only page diagnostics", "status": "active"},
    {"group": "Manual Review", "name": "Blocked-source priority queue", "status": "active"},
    {"group": "Runtime", "name": "Public Hugging Face mode", "status": "active"},
    {"group": "Runtime", "name": "Optional local power rendering gate", "status": "local"},
    {"group": "OSINT", "name": "Maigret public profile scan", "status": "active"},
    {"group": "OSINT", "name": "Sherlock public profile scan", "status": "active"},
    {"group": "OSINT", "name": "Engine overlap confidence boost", "status": "active"},
    {"group": "OSINT", "name": "Passive candidate source map", "status": "active"},
    {"group": "OSINT", "name": "Identity graph rendering", "status": "active"},
    {"group": "Operations", "name": "HTML analyst report export", "status": "active"},
    {"group": "Operations", "name": "In-memory resource guardrails", "status": "active"},
]


@app.before_request
def _enforce_api_rate_limits():
    if not request.path.startswith("/api/"):
        return None

    bucket = _rate_bucket_for_path(request.path)
    limit, window = RATE_LIMITS.get(bucket, RATE_LIMITS["default"])
    now = time.time()
    client = (request.headers.get("X-Forwarded-For") or request.remote_addr or "unknown").split(",")[0].strip()
    key = f"{client}:{bucket}"
    hits = [stamp for stamp in rate_windows[key] if now - stamp < window]
    if len(hits) >= limit:
        rate_windows[key] = hits
        return jsonify({
            "error": "Too many requests. Let the current run breathe for a moment.",
            "retry_after_seconds": max(1, int(window - (now - hits[0]))),
        }), 429
    hits.append(now)
    rate_windows[key] = hits
    if len(rate_windows) > 1200:
        _trim_rate_windows(now)
    return None


@app.route("/")
def index():
    """Serve the main GUI."""
    return render_template("index.html")


@app.route("/healthz")
def healthz():
    """Lightweight health check for public hosts."""
    return jsonify({
        "ok": True,
        "service": "threads-inte",
        "time": datetime.now().isoformat(),
        "maigret_source": os.path.exists(os.path.join(MAIGRET_SOURCE, "maigret", "maigret.py")),
        "sherlock_source": os.path.exists(os.path.join(SHERLOCK_SOURCE, "sherlock_project", "sherlock.py")),
    })


@app.route("/api/capabilities")
def api_capabilities():
    """Expose active analyst modules to the GUI."""
    groups = Counter(item["group"] for item in CAPABILITY_CATALOG)
    return jsonify({
        "count": len(CAPABILITY_CATALOG),
        "groups": dict(groups),
        "capabilities": CAPABILITY_CATALOG,
        "accuracy_layers": ACCURACY_LAYERS,
        "runtime": {
            "hosted_public_mode": HOSTED_PUBLIC_MODE,
            "public_demo_mode": PUBLIC_DEMO_MODE,
            "external_fetch_enabled": ALLOW_EXTERNAL_FETCH,
            "space_id": HOSTED_SPACE_ID or "",
        },
        "policy": "Public-source intelligence only. No CAPTCHA bypass, proxy evasion, exploit automation, credential access, or private-data extraction.",
    })


@app.route("/api/search", methods=["POST"])
def api_search():
    """Search the internet for product URLs."""
    data = request.get_json(silent=True) or {}
    product_name = data.get("product_name", "").strip()
    region_code = data.get("region", "GLOBAL")
    custom_country = data.get("custom_country", "")
    custom_currency = data.get("custom_currency", "")
    try:
        max_results = min(60, max(1, int(data.get("max_results", 15))))
    except (TypeError, ValueError):
        max_results = 15

    if not product_name:
        return jsonify({"error": "Product name is required"}), 400

    try:
        cache_key = _search_cache_key(product_name, region_code, custom_country, custom_currency, max_results)
        cached = _cache_get(search_cache, cache_key, SEARCH_CACHE_TTL_SECONDS)
        if cached:
            response = dict(cached)
            response["cached"] = True
            return jsonify(response)

        region_meta = get_region(region_code, custom_country, custom_currency)
        smart_pool_limit = 360 if (region_code or "GLOBAL").upper() == "GLOBAL" else max(90, max_results * 5)
        search_variant_limit = 3 if (region_code or "GLOBAL").upper() == "GLOBAL" else 5

        discovered = []
        query_variants = build_regional_queries(product_name, region_code, custom_country, custom_currency)
        if ALLOW_EXTERNAL_FETCH:
            engine = ProductSearchEngine()
            try:
                for query_variant in query_variants[:search_variant_limit]:
                    discovered.extend(engine.search(query_variant, max_results=max(6, max_results // 3)))
            finally:
                engine.close()
        else:
            logger.info("Hosted public mode: using catalog and discovery URLs without outbound search fetches.")
        targeted = build_marketplace_sources(
            product_name,
            limit=smart_pool_limit,
            region_code=region_code,
            custom_country=custom_country,
            custom_currency=custom_currency,
        )
        source_pool = targeted + discovered
        results = rank_sources(
            product_name,
            source_pool,
            max_results=max_results,
            region_code=region_code,
            custom_country=custom_country,
            custom_currency=custom_currency,
        )
        payload = {
            "results": results,
            "count": len(results),
            "region": region_meta,
            "query_variants": query_variants,
            "cached": False,
            "capability_count": len(CAPABILITY_CATALOG),
            "catalog": catalog_stats(),
            "source_pool_count": len(source_pool),
            "selection_policy": "strict_country" if (region_code or "GLOBAL").upper() != "GLOBAL" else "worldwide_catalog",
            "external_fetch_enabled": ALLOW_EXTERNAL_FETCH,
        }
        _cache_set(search_cache, cache_key, payload)
        return jsonify(payload)
    except Exception as e:
        logger.error(f"Search error: {e}")
        return jsonify({"error": str(e)}), 500


@app.route("/api/scrape", methods=["POST"])
def api_scrape():
    """Start scraping selected URLs. Returns a job ID for progress tracking."""
    data = request.get_json(silent=True) or {}
    urls = _normalize_scrape_sources(data.get("urls", []))
    product_name = data.get("product_name", "Unknown Product")
    region_meta = {
        "region": data.get("region", "GLOBAL"),
        "custom_country": data.get("custom_country", ""),
        "custom_currency": data.get("custom_currency", ""),
        "verification_mode": _normalize_verification_mode(data.get("verification_mode", "balanced")),
        "runtime_mode": _normalize_runtime_mode(data.get("runtime_mode", "public")),
        "manual_review": True,
    }

    if not urls:
        return jsonify({"error": "No valid public HTTP/HTTPS URLs provided"}), 400

    if not ALLOW_EXTERNAL_FETCH:
        job_id = f"job_{int(time.time() * 1000)}"
        progress_queues[job_id] = Queue()
        thread = threading.Thread(
            target=_run_public_demo_triage_job,
            args=(job_id, urls, product_name, region_meta),
            daemon=True,
        )
        thread.start()
        return jsonify({
            "job_id": job_id,
            "total_urls": len(urls),
            "runtime_mode": "public_demo",
            "message": "Public demo mode queued source triage and manual-review evidence.",
        })

    job_id = f"job_{int(time.time() * 1000)}"
    progress_queues[job_id] = Queue()

    # Run scraping in background thread
    thread = threading.Thread(
        target=_run_scrape_job,
        args=(job_id, urls, product_name, region_meta),
        daemon=True,
    )
    thread.start()

    return jsonify({"job_id": job_id, "total_urls": len(urls)})


@app.route("/api/progress/<job_id>")
def api_progress(job_id):
    """Server-Sent Events stream for real-time progress."""
    def generate():
        q = progress_queues.get(job_id)
        if not q:
            yield f"data: {json.dumps({'type': 'error', 'message': 'Job not found'})}\n\n"
            return

        while True:
            try:
                event = q.get(timeout=60)
                yield f"data: {json.dumps(event)}\n\n"
                if event.get("type") == "complete" or event.get("type") == "error":
                    break
            except Exception:
                yield f"data: {json.dumps({'type': 'heartbeat'})}\n\n"

    return Response(generate(), mimetype="text/event-stream")


@app.route("/api/results/<job_id>")
def api_results(job_id):
    """Get final scrape results for a job."""
    result = scrape_results.get(job_id)
    if not result:
        return jsonify({"error": "Results not found"}), 404
    return jsonify(result)


@app.route("/api/export/<job_id>", methods=["POST"])
def api_export(job_id):
    """Export results to file."""
    data = request.get_json(silent=True) or {}
    fmt = data.get("format", "json")

    result_data = scrape_results.get(job_id)
    if not result_data:
        return jsonify({"error": "No results to export"}), 404

    try:
        config = ScraperConfig(output_dir="scraped_data")
        config.ensure_output_dir()
        full_export = _export_full_result(result_data, fmt, config.output_dir)
        if full_export:
            return jsonify({"file": full_export, "format": fmt, "full_intel": True})

        exporter = DataExporter(config.output_dir)

        # Rebuild ScrapeResult from stored data
        products = []
        for p_data in result_data.get("products", []):
            product = ProductData()
            for key, value in p_data.items():
                if hasattr(product, key) and key not in ("reviews", "variants"):
                    setattr(product, key, value)
            products.append(product)

        result = ScrapeResult(
            target_url=result_data.get("product_name", ""),
            domain="aggregated",
            total_products_found=len(products),
            products=products,
        )
        result.finished_at = datetime.now().isoformat()

        files = exporter.export(result, [fmt])
        if files:
            return jsonify({"file": files[0], "format": fmt})
        return jsonify({"error": "Export failed"}), 500

    except Exception as e:
        logger.error(f"Export error: {e}")
        return jsonify({"error": str(e)}), 500


@app.route("/api/report/product/<job_id>")
def api_product_report(job_id):
    """Download a standalone HTML product intelligence report."""
    result_data = scrape_results.get(job_id)
    if not result_data:
        return jsonify({"error": "No results to report"}), 404

    report_html = _build_product_report_html(result_data)
    filename = f"threads-inte-product-report-{job_id}.html"
    return Response(
        report_html,
        mimetype="text/html",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@app.route("/api/clear", methods=["POST"])
def api_clear():
    """Drop completed job state for a client-side workspace reset."""
    data = request.get_json(silent=True) or {}
    cleared = {"product_jobs": 0, "osint_jobs": 0, "report_dirs": 0}

    for job_id in data.get("job_ids", []):
        if job_id in scrape_results:
            scrape_results.pop(job_id, None)
            cleared["product_jobs"] += 1
        progress_queues.pop(job_id, None)

    for job_id in data.get("osint_job_ids", []):
        result = osint_results.pop(job_id, None)
        if result:
            cleared["osint_jobs"] += 1
            report_dir = os.path.abspath(result.get("report_dir", ""))
            root = os.path.abspath(OSINT_REPORT_ROOT)
            if report_dir and os.path.exists(report_dir) and os.path.commonpath([root, report_dir]) == root:
                try:
                    shutil.rmtree(report_dir)
                    cleared["report_dirs"] += 1
                except Exception as e:
                    logger.warning(f"Could not remove report dir {report_dir}: {e}")
        osint_progress_queues.pop(job_id, None)

    return jsonify({"ok": True, "cleared": cleared})


def _export_full_result(result_data: dict, fmt: str, output_dir: str) -> str:
    """Export the full result payload including market/risk/manual-review intelligence."""
    fmt = (fmt or "json").lower().strip()
    if fmt == "report":
        return ""
    safe_name = re.sub(r"[^a-zA-Z0-9_-]+", "-", result_data.get("product_name", "threads-inte")).strip("-")[:60] or "threads-inte"
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    base = os.path.join(output_dir, f"{safe_name}-{timestamp}")

    if fmt == "json":
        path = f"{base}.json"
        with open(path, "w", encoding="utf-8") as f:
            json.dump(result_data, f, indent=2, ensure_ascii=False, default=str)
        return path

    products = result_data.get("products", [])
    rows = [_flatten_export_row(product) for product in products]
    if fmt == "csv":
        path = f"{base}.csv"
        keys = _export_columns(rows)
        with open(path, "w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=keys, extrasaction="ignore")
            writer.writeheader()
            writer.writerows(rows)
        return path

    if fmt in ("xlsx", "excel"):
        try:
            import pandas as pd
        except Exception:
            return ""
        path = f"{base}.xlsx"
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            pd.DataFrame(rows).to_excel(writer, sheet_name="Products", index=False)
            pd.DataFrame(result_data.get("manual_review_queue", [])).to_excel(writer, sheet_name="Manual Review", index=False)
            pd.DataFrame(result_data.get("market_intel", {}).get("source_comparison", [])).to_excel(writer, sheet_name="Sources", index=False)
            pd.DataFrame(result_data.get("risk_intel", {}).get("highest_risk", [])).to_excel(writer, sheet_name="Risk", index=False)
        return path

    return ""


def _flatten_export_row(product: dict) -> dict:
    custom = product.get("custom_fields", {})
    return {
        "name": product.get("name", ""),
        "brand": product.get("brand", ""),
        "price": product.get("price", ""),
        "price_value": product.get("price_value"),
        "currency": product.get("currency", ""),
        "domain": product.get("source_domain", ""),
        "url": product.get("url", ""),
        "trust_score": custom.get("trust_score"),
        "match_score": product.get("match_score"),
        "data_grade": custom.get("data_grade"),
        "verification_status": custom.get("verification_status"),
        "deal_score": custom.get("deal_score"),
        "price_position": custom.get("price_position"),
        "risk_score": custom.get("risk_score"),
        "risk_level": custom.get("risk_level"),
        "risk_reasons": " | ".join(custom.get("risk_reasons", [])),
        "field_confidence": json.dumps(custom.get("field_confidence", {}), ensure_ascii=False),
        "evidence_trail": json.dumps(custom.get("evidence_trail", []), ensure_ascii=False),
        "warnings": " | ".join(product.get("accuracy_warnings", [])),
    }


def _export_columns(rows: list) -> list:
    preferred = [
        "name", "brand", "price", "price_value", "currency", "domain", "url",
        "trust_score", "match_score", "data_grade", "verification_status",
        "deal_score", "price_position", "risk_score", "risk_level",
        "risk_reasons", "field_confidence", "evidence_trail", "warnings",
    ]
    keys = set()
    for row in rows:
        keys.update(row.keys())
    return [key for key in preferred if key in keys] + sorted(keys - set(preferred))


@app.route("/api/osint/start", methods=["POST"])
def api_osint_start():
    """Start an authorized username OSINT investigation."""
    data = request.get_json(silent=True) or {}
    usernames = _normalize_osint_usernames(data.get("usernames", ""))
    if not usernames:
        return jsonify({"error": "Enter one to three public usernames or handles."}), 400

    if not data.get("authorized", False):
        return jsonify({"error": "Confirm that this is authorized public OSINT research."}), 400

    if not ALLOW_EXTERNAL_FETCH:
        return jsonify({
            "error": "Public demo mode does not run live OSINT probes. Run Threads Inte locally for authorized public-profile scans.",
            "runtime_mode": "public_hosted_safe",
            "manual_review_queue": [
                {
                    "username": username,
                    "status": "manual_review",
                    "protection_type": "hosted_external_fetch_disabled",
                    "recommended_action": "Run local power mode for authorized Maigret/Sherlock checks.",
                }
                for username in usernames
            ],
        }), 403

    profile = _normalize_osint_profile(data.get("profile", "balanced"))
    tags = _sanitize_osint_tags(data.get("tags", ""))
    no_extracting = bool(data.get("no_extracting", False))
    engines = _normalize_osint_engines(data.get("engines"))
    runners = {}
    if "maigret" in engines:
        runner = _resolve_maigret_runner()
        if runner:
            runners["maigret"] = runner
    if "sherlock" in engines:
        runner = _resolve_sherlock_runner()
        if runner:
            runners["sherlock"] = runner

    if not runners:
        return jsonify({"error": "No OSINT runners found. Upload Maigret or Sherlock source files first."}), 500

    job_id = f"osint_{int(time.time() * 1000)}"
    osint_progress_queues[job_id] = Queue()
    thread = threading.Thread(
        target=_run_osint_job,
        args=(job_id, usernames, profile, tags, no_extracting, runners),
        daemon=True,
    )
    thread.start()
    return jsonify({
        "job_id": job_id,
        "usernames": usernames,
        "engines": sorted(runners.keys()),
        "runners": {name: runner.get("kind", "unknown") for name, runner in runners.items()},
    })


@app.route("/api/osint/progress/<job_id>")
def api_osint_progress(job_id):
    """Server-Sent Events stream for OSINT job progress."""
    def generate():
        q = osint_progress_queues.get(job_id)
        if not q:
            yield f"data: {json.dumps({'type': 'error', 'message': 'OSINT job not found'})}\n\n"
            return

        while True:
            try:
                event = q.get(timeout=60)
                yield f"data: {json.dumps(event)}\n\n"
                if event.get("type") in ("complete", "error"):
                    break
            except Exception:
                yield f"data: {json.dumps({'type': 'heartbeat'})}\n\n"

    return Response(generate(), mimetype="text/event-stream")


@app.route("/api/osint/results/<job_id>")
def api_osint_results(job_id):
    """Get final parsed OSINT results."""
    result = osint_results.get(job_id)
    if not result:
        return jsonify({"error": "OSINT results not found"}), 404
    return jsonify(result)


@app.route("/api/osint/report/<job_id>/<path:filename>")
def api_osint_report(job_id, filename):
    """Download a generated OSINT report for a job."""
    result = osint_results.get(job_id)
    if not result:
        return jsonify({"error": "OSINT job not found"}), 404

    report_dir = os.path.abspath(result.get("report_dir", ""))
    target = os.path.abspath(os.path.join(report_dir, filename))
    if os.path.commonpath([report_dir, target]) != report_dir or not os.path.exists(target):
        return jsonify({"error": "Report not found"}), 404
    return send_file(target, as_attachment=True)


STOPWORDS = {
    "the", "a", "an", "and", "or", "for", "with", "to", "of", "in", "on",
    "black", "white", "blue", "red", "green", "new", "sale", "official",
}
WEAK_PRODUCT_TOKENS = {
    "shop", "store", "buy", "price", "online", "catalog", "category", "product",
    "products", "search", "results", "shipping", "delivery", "free", "best",
    "seller", "market", "marketplace", "page", "home",
}
PRODUCT_UNIT_TOKENS = {
    "mm", "cm", "m", "meter", "metre", "meters", "metres", "kg", "g", "w",
    "v", "amp", "amps", "pcs", "piece", "pack", "set",
}


def _rate_bucket_for_path(path: str) -> str:
    if path.startswith("/api/search"):
        return "search"
    if path.startswith("/api/scrape"):
        return "scrape"
    if path.startswith("/api/osint/start"):
        return "osint"
    if "/progress/" in path:
        return "progress"
    if path.startswith("/api/export") or path.startswith("/api/report"):
        return "export"
    return "default"


def _trim_rate_windows(now: float):
    stale = []
    for key, hits in rate_windows.items():
        fresh = [stamp for stamp in hits if now - stamp < 120]
        if fresh:
            rate_windows[key] = fresh
        else:
            stale.append(key)
    for key in stale[:300]:
        rate_windows.pop(key, None)


def _search_cache_key(product_name: str, region_code: str, custom_country: str, custom_currency: str, max_results: int) -> str:
    key = json.dumps({
        "product": product_name.strip().lower(),
        "region": (region_code or "GLOBAL").upper(),
        "country": (custom_country or "").strip().lower(),
        "currency": (custom_currency or "").strip().upper(),
        "max": int(max_results),
    }, sort_keys=True)
    return hashlib.sha1(key.encode("utf-8")).hexdigest()


def _cache_get(store: dict, key: str, ttl_seconds: int):
    item = store.get(key)
    if not item:
        return None
    if time.time() - item.get("stored_at", 0) > ttl_seconds:
        store.pop(key, None)
        return None
    return item.get("payload")


def _cache_set(store: dict, key: str, payload: dict):
    store[key] = {"stored_at": time.time(), "payload": payload}
    while len(store) > 80:
        store.pop(next(iter(store)), None)


def _canonical_url_key(url: str) -> str:
    try:
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            return str(url or "").strip().lower()
        query = []
        for key, value in parse_qsl(parsed.query, keep_blank_values=False):
            key_lower = key.lower()
            if key_lower.startswith("utm_") or key_lower in TRACKING_PARAMS:
                continue
            query.append((key_lower, value))
        normalized = parsed._replace(
            scheme=parsed.scheme.lower(),
            netloc=parsed.netloc.lower().removeprefix("www."),
            path=(parsed.path or "/").rstrip("/") or "/",
            params="",
            query=urlencode(sorted(query), doseq=True),
            fragment="",
        )
        return urlunparse(normalized)
    except Exception:
        return str(url or "").strip().lower()


def _is_safe_public_asset_url(url: str) -> bool:
    try:
        parsed = urlparse(str(url or "").strip())
        return parsed.scheme in ("http", "https") and bool(parsed.netloc)
    except Exception:
        return False


def _normalize_product_dict_media(product: dict):
    candidates = []
    if product.get("thumbnail"):
        candidates.append(product.get("thumbnail"))
    candidates.extend(product.get("images") or [])

    images = []
    seen = set()
    for candidate in candidates:
        url = str(candidate or "").strip()
        if not _is_safe_public_asset_url(url):
            continue
        key = _canonical_url_key(url)
        if key in seen:
            continue
        seen.add(key)
        images.append(url)
        if len(images) >= 8:
            break
    product["images"] = images
    product["thumbnail"] = images[0] if images else ""


def _normalize_product_media(product: ProductData):
    data = product.to_dict()
    _normalize_product_dict_media(data)
    product.images = data.get("images", [])
    product.thumbnail = data.get("thumbnail", "")


def _safe_domain(url: str) -> str:
    try:
        return urlparse(url).netloc.lower().removeprefix("www.")
    except Exception:
        return ""


def _normalize_scrape_sources(raw_sources) -> list:
    """Keep scrape input bounded and limited to public HTTP(S) targets."""
    if not isinstance(raw_sources, list):
        raw_sources = [raw_sources]

    normalized = []
    seen = set()
    for item in raw_sources:
        source = {"url": str(item or "").strip()} if isinstance(item, str) else dict(item or {})
        url = str(source.get("url", "")).strip()
        key = _canonical_url_key(url)
        if not url or key in seen or source.get("scrape_ready") is False:
            continue
        if not _is_public_http_url(url):
            continue
        source["url"] = url
        source["canonical_url"] = key
        source["domain"] = source.get("domain") or _safe_domain(url)
        normalized.append(source)
        seen.add(key)
        if len(normalized) >= MAX_SCRAPE_URLS:
            break
    return normalized


def _is_public_http_url(url: str) -> bool:
    try:
        parsed = urlparse(url)
        if parsed.scheme not in ("http", "https") or not parsed.hostname:
            return False
        host = parsed.hostname.strip().lower().rstrip(".")
        if host in {"localhost", "0.0.0.0"} or host.endswith(".localhost"):
            return False
        try:
            ip = ipaddress.ip_address(host)
            return not _is_blocked_ip(ip)
        except ValueError:
            pass

        try:
            for family, _, _, _, sockaddr in socket.getaddrinfo(host, None):
                if family in (socket.AF_INET, socket.AF_INET6):
                    if _is_blocked_ip(ipaddress.ip_address(sockaddr[0])):
                        return False
        except Exception:
            return False
        return True
    except Exception:
        return False


def _is_blocked_ip(ip) -> bool:
    return any((
        ip.is_private,
        ip.is_loopback,
        ip.is_link_local,
        ip.is_multicast,
        ip.is_reserved,
        ip.is_unspecified,
    ))


def _trim_job_store(store: dict, limit: int = MAX_STORED_JOBS):
    while len(store) > limit:
        store.pop(next(iter(store)), None)


OSINT_USERNAME_RE = re.compile(r"^[A-Za-z0-9_.-]{2,64}$")
OSINT_PROFILE_SETTINGS = {
    "quick": {"top_sites": 80, "timeout": 9, "connections": 12, "sherlock_sites": 30},
    "balanced": {"top_sites": 250, "timeout": 14, "connections": 18, "sherlock_sites": 80},
    "deep": {"top_sites": 650, "timeout": 18, "connections": 24, "sherlock_sites": 180},
    "reconmax": {"top_sites": 1200, "timeout": 20, "connections": 28, "sherlock_sites": 360},
}
OSINT_ENGINE_ALIASES = {
    "maigret": "maigret",
    "sherlock": "sherlock",
}


def _normalize_osint_profile(profile: str) -> str:
    profile = str(profile or "balanced").strip().lower()
    return profile if profile in OSINT_PROFILE_SETTINGS else "balanced"


SHERLOCK_PRIORITY_SITES = [
    "GitHub", "GitLab", "BitBucket", "Gitea", "Gitee", "Twitter", "Instagram",
    "Reddit", "YouTube", "LinkedIn", "Telegram", "Medium", "Bluesky",
    "HackerNews", "HackerOne", "HackerRank", "HackerEarth", "BugCrowd",
    "Keybase", "Patreon", "Snapchat", "VK", "Steamid", "Pinterest", "Steam",
    "Flickr", "Vimeo", "SoundCloud", "Spotify", "Bandcamp", "DeviantART",
    "ArtStation", "Behance", "Dribbble", "Kaggle", "Docker Hub", "NPM",
    "PyPI", "Replit.com", "Codeberg", "BuyMeACoffee", "ProductHunt",
]
PUBLIC_OSINT_PROFILE_TEMPLATES = [
    ("GitHub", "https://github.com/{username}", "code"),
    ("GitLab", "https://gitlab.com/{username}", "code"),
    ("Bitbucket", "https://bitbucket.org/{username}", "code"),
    ("Codeberg", "https://codeberg.org/{username}", "code"),
    ("Gitee", "https://gitee.com/{username}", "code"),
    ("SourceHut", "https://sr.ht/~{username}/", "code"),
    ("NPM", "https://www.npmjs.com/~{username}", "package"),
    ("PyPI", "https://pypi.org/user/{username}/", "package"),
    ("RubyGems", "https://rubygems.org/profiles/{username}", "package"),
    ("Docker Hub", "https://hub.docker.com/u/{username}", "package"),
    ("Packagist", "https://packagist.org/users/{username}/", "package"),
    ("Kaggle", "https://www.kaggle.com/{username}", "data"),
    ("Hugging Face", "https://huggingface.co/{username}", "ai"),
    ("Replicate", "https://replicate.com/{username}", "ai"),
    ("Replit", "https://replit.com/@{username}", "code"),
    ("Stack Overflow", "https://stackoverflow.com/users/{username}", "forum"),
    ("Hacker News", "https://news.ycombinator.com/user?id={username}", "forum"),
    ("Lobsters", "https://lobste.rs/u/{username}", "forum"),
    ("Reddit", "https://www.reddit.com/user/{username}/", "social"),
    ("Lemmy", "https://lemmy.world/u/{username}", "social"),
    ("Twitter/X", "https://x.com/{username}", "social"),
    ("Bluesky", "https://bsky.app/profile/{username}.bsky.social", "social"),
    ("Mastodon Social", "https://mastodon.social/@{username}", "social"),
    ("Threads", "https://www.threads.net/@{username}", "social"),
    ("Instagram", "https://www.instagram.com/{username}/", "social"),
    ("TikTok", "https://www.tiktok.com/@{username}", "social"),
    ("Facebook", "https://www.facebook.com/{username}", "social"),
    ("VK", "https://vk.com/{username}", "social"),
    ("Telegram", "https://t.me/{username}", "messaging"),
    ("YouTube", "https://www.youtube.com/@{username}", "media"),
    ("Twitch", "https://www.twitch.tv/{username}", "media"),
    ("Kick", "https://kick.com/{username}", "media"),
    ("Vimeo", "https://vimeo.com/{username}", "media"),
    ("SoundCloud", "https://soundcloud.com/{username}", "media"),
    ("Spotify", "https://open.spotify.com/user/{username}", "media"),
    ("Bandcamp", "https://bandcamp.com/{username}", "media"),
    ("Medium", "https://medium.com/@{username}", "publishing"),
    ("Substack", "https://{username}.substack.com", "publishing"),
    ("Dev.to", "https://dev.to/{username}", "publishing"),
    ("Hashnode", "https://hashnode.com/@{username}", "publishing"),
    ("Buy Me A Coffee", "https://www.buymeacoffee.com/{username}", "creator"),
    ("Patreon", "https://www.patreon.com/{username}", "creator"),
    ("Ko-fi", "https://ko-fi.com/{username}", "creator"),
    ("Product Hunt", "https://www.producthunt.com/@{username}", "startup"),
    ("AngelList", "https://wellfound.com/u/{username}", "startup"),
    ("LinkedIn", "https://www.linkedin.com/in/{username}/", "professional"),
    ("Keybase", "https://keybase.io/{username}", "identity"),
    ("About.me", "https://about.me/{username}", "identity"),
    ("Linktree", "https://linktr.ee/{username}", "identity"),
    ("Carrd", "https://{username}.carrd.co", "identity"),
    ("Behance", "https://www.behance.net/{username}", "design"),
    ("Dribbble", "https://dribbble.com/{username}", "design"),
    ("ArtStation", "https://www.artstation.com/{username}", "design"),
    ("DeviantArt", "https://www.deviantart.com/{username}", "design"),
    ("Flickr", "https://www.flickr.com/people/{username}/", "media"),
    ("Pinterest", "https://www.pinterest.com/{username}/", "social"),
    ("Steam", "https://steamcommunity.com/id/{username}", "gaming"),
    ("Roblox", "https://www.roblox.com/users/profile?username={username}", "gaming"),
    ("Minecraft NameMC", "https://namemc.com/profile/{username}", "gaming"),
    ("Chess.com", "https://www.chess.com/member/{username}", "gaming"),
    ("Lichess", "https://lichess.org/@/{username}", "gaming"),
    ("TryHackMe", "https://tryhackme.com/p/{username}", "cyber"),
    ("Hack The Box", "https://app.hackthebox.com/profile/{username}", "cyber"),
    ("HackerOne", "https://hackerone.com/{username}", "cyber"),
    ("Bugcrowd", "https://bugcrowd.com/{username}", "cyber"),
    ("Intigriti", "https://app.intigriti.com/profile/{username}", "cyber"),
    ("OpenBugBounty", "https://www.openbugbounty.org/researchers/{username}/", "cyber"),
    ("CTFtime", "https://ctftime.org/team/{username}", "cyber"),
    ("LeetCode", "https://leetcode.com/{username}/", "code"),
    ("Codeforces", "https://codeforces.com/profile/{username}", "code"),
    ("HackerRank", "https://www.hackerrank.com/{username}", "code"),
    ("HackerEarth", "https://www.hackerearth.com/@{username}", "code"),
    ("Topcoder", "https://www.topcoder.com/members/{username}", "code"),
]


def _normalize_osint_usernames(raw) -> list:
    if isinstance(raw, list):
        parts = raw
    else:
        parts = re.split(r"[\s,;]+", str(raw or ""))
    usernames = []
    for part in parts:
        username = str(part).strip().lstrip("@")
        if username and OSINT_USERNAME_RE.match(username) and username not in usernames:
            usernames.append(username)
    return usernames[:3]


def _sanitize_osint_tags(raw: str) -> str:
    tags = []
    for tag in re.split(r"[\s,;]+", str(raw or "")):
        tag = tag.strip().lower()
        if re.match(r"^[a-z0-9_-]{2,32}$", tag):
            tags.append(tag)
    return ",".join(tags[:8])


def _normalize_osint_engines(raw) -> list:
    if not raw:
        return ["maigret", "sherlock"]
    if isinstance(raw, str):
        parts = re.split(r"[\s,;]+", raw)
    else:
        parts = raw
    engines = []
    for part in parts:
        key = str(part or "").strip().lower()
        if key in ("both", "fusion"):
            for engine in ("maigret", "sherlock"):
                if engine not in engines:
                    engines.append(engine)
            continue
        engine = OSINT_ENGINE_ALIASES.get(key)
        if engine and engine not in engines:
            engines.append(engine)
    return engines or ["maigret", "sherlock"]


def _resolve_maigret_runner() -> dict:
    """Choose an available Maigret runner."""
    global maigret_runner_cache
    if maigret_runner_cache:
        return dict(maigret_runner_cache)

    candidates = []
    if os.path.exists(MAIGRET_EXE):
        candidates.append({"kind": "standalone", "cmd": [MAIGRET_EXE]})
    if os.path.exists(os.path.join(MAIGRET_SOURCE, "maigret", "maigret.py")):
        candidates.append({"kind": "source", "cmd": [sys.executable, "-m", "maigret.maigret"], "cwd": MAIGRET_SOURCE})

    for runner in candidates:
        if _maigret_runner_responds(runner):
            maigret_runner_cache = dict(runner)
            return runner
    return {}


def _resolve_sherlock_runner() -> dict:
    """Choose an available Sherlock runner."""
    global sherlock_runner_cache
    if sherlock_runner_cache:
        return dict(sherlock_runner_cache)

    if os.path.exists(os.path.join(SHERLOCK_SOURCE, "sherlock_project", "sherlock.py")):
        runner = {"kind": "source", "cmd": [sys.executable, "-m", "sherlock_project"], "cwd": SHERLOCK_SOURCE}
        if _sherlock_runner_responds(runner):
            sherlock_runner_cache = dict(runner)
            return runner
    return {}


def _maigret_runner_responds(runner: dict) -> bool:
    try:
        creationflags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        check = subprocess.run(
            [*runner["cmd"], "--help"],
            cwd=runner.get("cwd") or os.getcwd(),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
            creationflags=creationflags,
        )
        return "Maigret" in (check.stdout or "")
    except Exception as e:
        logger.warning(f"Maigret runner {runner.get('kind')} unavailable: {e}")
        return False


def _sherlock_runner_responds(runner: dict) -> bool:
    try:
        creationflags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        check = subprocess.run(
            [*runner["cmd"], "--help"],
            cwd=runner.get("cwd") or os.getcwd(),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
            creationflags=creationflags,
        )
        return "Sherlock" in (check.stdout or "")
    except Exception as e:
        logger.warning(f"Sherlock runner {runner.get('kind')} unavailable: {e}")
        return False


def _build_maigret_command(usernames: list, profile: str, tags: str, no_extracting: bool, report_dir: str, runner: dict) -> list:
    settings = OSINT_PROFILE_SETTINGS.get(profile, OSINT_PROFILE_SETTINGS["balanced"])
    cmd = list(runner["cmd"])
    cmd.extend(usernames)
    cmd.extend([
        "--top-sites", str(settings["top_sites"]),
        "--timeout", str(settings["timeout"]),
        "--max-connections", str(settings["connections"]),
        "--json", "simple",
        "--html",
        "--graph",
        "--no-color",
        "--no-progressbar",
        "--no-autoupdate",
        "--folderoutput", report_dir,
    ])
    if tags:
        cmd.extend(["--tags", tags])
    if no_extracting:
        cmd.append("--no-extracting")
    return cmd


def _build_sherlock_command(usernames: list, profile: str, report_dir: str, runner: dict) -> list:
    settings = OSINT_PROFILE_SETTINGS.get(profile, OSINT_PROFILE_SETTINGS["balanced"])
    cmd = list(runner["cmd"])
    cmd.extend(usernames)
    cmd.extend([
        "--timeout", str(settings["timeout"]),
        "--csv",
        "--no-txt",
        "--no-color",
        "--local",
        "--folderoutput", report_dir,
    ])
    for site in _sherlock_sites_for_profile(profile):
        cmd.extend(["--site", site])
    return cmd


def _sherlock_sites_for_profile(profile: str) -> list:
    settings = OSINT_PROFILE_SETTINGS.get(profile, OSINT_PROFILE_SETTINGS["balanced"])
    target_count = settings.get("sherlock_sites", 48)
    available = _load_sherlock_site_names()
    selected = []
    lower_lookup = {name.lower(): name for name in available}
    for site in SHERLOCK_PRIORITY_SITES:
        match = lower_lookup.get(site.lower())
        if match and match not in selected:
            selected.append(match)
    for site in available:
        if site not in selected and not site.startswith("$"):
            selected.append(site)
        if len(selected) >= target_count:
            break
    return selected[:target_count]


def _load_sherlock_site_names() -> list:
    try:
        with open(SHERLOCK_DATA, "r", encoding="utf-8") as f:
            data = json.load(f)
        return [name for name in data.keys() if not str(name).startswith("$")]
    except Exception as e:
        logger.warning(f"Unable to load Sherlock site list: {e}")
        return []


def _run_osint_job(job_id: str, usernames: list, profile: str, tags: str, no_extracting: bool, runners: dict):
    q = osint_progress_queues[job_id]
    started = time.time()
    report_dir = os.path.join(OSINT_REPORT_ROOT, job_id)
    os.makedirs(report_dir, exist_ok=True)
    engine_names = sorted(runners.keys())

    q.put({
        "type": "start",
        "usernames": usernames,
        "profile": profile,
        "engines": engine_names,
        "runners": {name: runner.get("kind", "unknown") for name, runner in runners.items()},
        "message": "Starting authorized public username OSINT fusion scan",
    })

    try:
        engine_runs = []
        with ThreadPoolExecutor(max_workers=max(1, len(runners))) as executor:
            futures = []
            if "maigret" in runners:
                futures.append(executor.submit(
                    _run_maigret_engine,
                    job_id, usernames, profile, tags, no_extracting, report_dir, runners["maigret"], q,
                ))
            if "sherlock" in runners:
                futures.append(executor.submit(
                    _run_sherlock_engine,
                    job_id, usernames, profile, report_dir, runners["sherlock"], q,
                ))

            for future in as_completed(futures):
                engine_runs.append(future.result())

        parsed = _parse_fused_osint_reports(report_dir, usernames, engine_names)
        parsed.update({
            "job_id": job_id,
            "usernames": usernames,
            "profile": profile,
            "tags": tags,
            "engines": engine_names,
            "runners": {name: runner.get("kind", "unknown") for name, runner in runners.items()},
            "engine_runs": sorted(engine_runs, key=lambda item: item.get("engine", "")),
            "report_dir": report_dir,
            "duration_seconds": round(time.time() - started, 2),
            "policy": "Public username OSINT only. No CAPTCHA bypass, proxy, Tor, credentialed access, exploit, or private-data extraction controls are exposed by this integration.",
        })
        osint_results[job_id] = parsed
        _trim_job_store(osint_results)

        q.put({
            "type": "complete",
            "claimed": parsed["summary"]["claimed"],
            "reports": parsed.get("reports", []),
            "engines": engine_names,
            "duration_seconds": parsed["duration_seconds"],
        })
    except Exception as e:
        logger.error(f"OSINT job error: {e}")
        osint_results[job_id] = {
            "job_id": job_id,
            "usernames": usernames,
            "error": str(e),
            "report_dir": report_dir,
            "duration_seconds": round(time.time() - started, 2),
        }
        _trim_job_store(osint_results)
        q.put({"type": "error", "message": str(e)})


def _run_maigret_engine(job_id: str, usernames: list, profile: str, tags: str, no_extracting: bool, report_dir: str, runner: dict, q: Queue) -> dict:
    cmd = _build_maigret_command(usernames, profile, tags, no_extracting, report_dir, runner)
    return _run_osint_subprocess("maigret", cmd, runner.get("cwd") or os.getcwd(), q)


def _run_sherlock_engine(job_id: str, usernames: list, profile: str, report_dir: str, runner: dict, q: Queue) -> dict:
    cmd = _build_sherlock_command(usernames, profile, report_dir, runner)
    return _run_osint_subprocess("sherlock", cmd, runner.get("cwd") or os.getcwd(), q)


def _run_osint_subprocess(engine: str, cmd: list, cwd: str, q: Queue) -> dict:
    started = time.time()
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    q.put({"type": "engine_start", "engine": engine, "message": f"{engine.title()} engine started"})
    recent_lines = []

    try:
        creationflags = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        proc = subprocess.Popen(
            cmd,
            cwd=cwd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            env=env,
            creationflags=creationflags,
        )

        for line in proc.stdout:
            clean = _clean_osint_line(line)
            if not clean:
                continue
            recent_lines.append(clean)
            recent_lines = recent_lines[-80:]
            q.put({"type": "log", "engine": engine, "message": clean})

        return_code = proc.wait(timeout=10)
        q.put({
            "type": "engine_complete",
            "engine": engine,
            "message": f"{engine.title()} engine finished",
            "return_code": return_code,
        })
        return {
            "engine": engine,
            "return_code": return_code,
            "duration_seconds": round(time.time() - started, 2),
            "recent_log": recent_lines,
        }
    except Exception as e:
        logger.error(f"{engine} OSINT subprocess error: {e}")
        q.put({"type": "engine_error", "engine": engine, "message": str(e)})
        return {
            "engine": engine,
            "return_code": -1,
            "duration_seconds": round(time.time() - started, 2),
            "error": str(e),
            "recent_log": recent_lines,
        }


def _clean_osint_line(line: str) -> str:
    line = re.sub(r"\x1b\[[0-9;]*m", "", str(line or ""))
    return line.strip()


def _parse_fused_osint_reports(report_dir: str, usernames: list, engines: list) -> dict:
    engine_results = {}
    if "maigret" in engines:
        engine_results["maigret"] = _parse_maigret_reports(report_dir, usernames)
    if "sherlock" in engines:
        engine_results["sherlock"] = _parse_sherlock_reports(report_dir, usernames)

    identities = _merge_osint_identities(usernames, engine_results)
    reports = _list_osint_reports(report_dir)
    claimed = sum(item["claimed_count"] for item in identities)
    data_points = sum(item["data_point_count"] for item in identities)
    sites_scanned = sum(item["site_count"] for item in identities)
    countries = Counter()
    categories = Counter()
    engine_counts = Counter()
    for identity in identities:
        countries.update(identity["country_counts"])
        categories.update(identity["tag_counts"])
        engine_counts.update(identity.get("engine_counts", {}))
    candidate_count = sum(item.get("candidate_count", 0) for item in identities)
    confirmed_urls = sum(len(item.get("confirmed_urls", [])) for item in identities)

    return {
        "summary": {
            "claimed": claimed,
            "candidate_count": candidate_count,
            "confirmed_urls": confirmed_urls,
            "data_points": data_points,
            "sites_scanned": sites_scanned,
            "country_counts": dict(countries.most_common(10)),
            "tag_counts": dict(categories.most_common(14)),
            "engine_counts": dict(engine_counts),
            "source_map_size": len(PUBLIC_OSINT_PROFILE_TEMPLATES),
        },
        "identities": identities,
        "reports": reports,
        "engine_results": engine_results,
    }


def _parse_maigret_reports(report_dir: str, usernames: list) -> dict:
    identities = []
    for username in usernames:
        safe_name = username.replace("/", "_")
        json_path = os.path.join(report_dir, f"report_{safe_name}_simple.json")
        if os.path.exists(json_path):
            with open(json_path, "r", encoding="utf-8") as f:
                raw = json.load(f)
        else:
            raw = {}
        identities.append(_summarize_maigret_json(username, raw))
    return {"identities": identities, "reports": _list_osint_reports(report_dir)}


def _parse_sherlock_reports(report_dir: str, usernames: list) -> dict:
    identities = []
    for username in usernames:
        csv_path = os.path.join(report_dir, f"{username}.csv")
        findings = []
        row_count = 0
        if os.path.exists(csv_path):
            with open(csv_path, "r", encoding="utf-8", newline="") as f:
                for row in csv.DictReader(f):
                    row_count += 1
                    exists = str(row.get("exists", "")).lower()
                    if "claimed" not in exists:
                        continue
                    url = row.get("url_user") or ""
                    data_points = [
                        {"label": "http_status", "value": row.get("http_status", "")},
                        {"label": "response_time_s", "value": row.get("response_time_s", "")},
                    ]
                    data_points = [point for point in data_points if point["value"] not in ("", None)]
                    findings.append({
                        "site": row.get("name") or "Unknown site",
                        "url": url,
                        "rank": None,
                        "tags": ["sherlock", "social"],
                        "country_tags": [],
                        "data_points": data_points,
                        "data_point_count": len(data_points),
                        "confidence": _score_sherlock_finding(row),
                        "engine": "sherlock",
                        "engines": ["sherlock"],
                    })
        findings.sort(key=lambda item: (item["confidence"], item["data_point_count"]), reverse=True)
        identities.append({
            "username": username,
            "claimed_count": len(findings),
            "site_count": row_count or len(findings),
            "data_point_count": sum(item["data_point_count"] for item in findings),
            "country_counts": {},
            "tag_counts": {"sherlock": len(findings), "social": len(findings)} if findings else {},
            "engine_counts": {"sherlock": len(findings)} if findings else {},
            "findings": findings,
        })
    return {"identities": identities, "reports": _list_osint_reports(report_dir)}


def _merge_osint_identities(usernames: list, engine_results: dict) -> list:
    merged = []
    for username in usernames:
        accumulator = {}
        country_counts = Counter()
        tag_counts = Counter()
        engine_counts = Counter()
        scanned = 0

        for engine, result in engine_results.items():
            identity = next((item for item in result.get("identities", []) if item.get("username") == username), None)
            if not identity:
                continue
            scanned += identity.get("site_count", 0)
            country_counts.update(identity.get("country_counts", {}))
            tag_counts.update(identity.get("tag_counts", {}))
            for finding in identity.get("findings", []):
                finding = dict(finding)
                finding.setdefault("engine", engine)
                finding.setdefault("engines", [engine])
                key = _osint_finding_key(finding)
                existing = accumulator.get(key)
                if existing:
                    existing_engines = set(existing.get("engines", []))
                    existing_engines.update(finding.get("engines", [engine]))
                    existing["engines"] = sorted(existing_engines)
                    existing["engine"] = "+".join(existing["engines"])
                    existing["confidence"] = round(min(1.0, max(existing.get("confidence", 0), finding.get("confidence", 0)) + 0.05), 3)
                    existing["data_points"] = _dedupe_data_points(existing.get("data_points", []) + finding.get("data_points", []))
                    existing["data_point_count"] = len(existing["data_points"])
                    existing["tags"] = sorted({*existing.get("tags", []), *finding.get("tags", [])})[:12]
                else:
                    accumulator[key] = finding

        findings = sorted(
            accumulator.values(),
            key=lambda item: (item.get("confidence", 0), item.get("data_point_count", 0), -_rank_for_sort(item.get("rank"))),
            reverse=True,
        )
        for finding in findings:
            for engine in finding.get("engines", [finding.get("engine", "unknown")]):
                engine_counts[engine] += 1
            tag_counts.update(finding.get("tags", []))

        candidates = _build_public_osint_candidates(username, findings)
        candidate_tags = Counter(item.get("category", "candidate") for item in candidates)
        tag_counts.update(candidate_tags)

        merged.append({
            "username": username,
            "claimed_count": len(findings),
            "candidate_count": len(candidates),
            "site_count": scanned or len(findings),
            "data_point_count": sum(item.get("data_point_count", 0) for item in findings),
            "country_counts": dict(country_counts.most_common(8)),
            "tag_counts": dict(tag_counts.most_common(10)),
            "engine_counts": dict(engine_counts),
            "findings": findings,
            "candidate_profiles": candidates,
            "confirmed_urls": sorted({_canonical_url_key(item.get("url", "")) for item in findings if item.get("url")})[:200],
        })
    return merged


def _build_public_osint_candidates(username: str, findings: list) -> list:
    """Create a passive public profile map. These are leads, not confirmed hits."""
    confirmed = {
        _canonical_url_key(item.get("url", ""))
        for item in findings
        if item.get("url")
    }
    confirmed_domains = {
        _safe_domain(item.get("url", ""))
        for item in findings
        if item.get("url")
    }
    candidates = []
    for site, pattern, category in PUBLIC_OSINT_PROFILE_TEMPLATES:
        url = pattern.format(username=username)
        key = _canonical_url_key(url)
        domain = _safe_domain(url)
        if key in confirmed:
            continue
        priority = 0.34
        if domain in confirmed_domains:
            priority += 0.18
        if category in {"code", "cyber", "identity"}:
            priority += 0.05
        candidates.append({
            "site": site,
            "url": url,
            "category": category,
            "status": "candidate",
            "confidence": round(min(0.55, priority), 3),
            "reason": "Generated from a public username URL pattern. Open manually or run engines to confirm.",
        })
    candidates.sort(key=lambda item: (item["confidence"], item["category"], item["site"]), reverse=True)
    return candidates[:120]


def _osint_finding_key(finding: dict) -> str:
    url = str(finding.get("url") or "").strip().lower().rstrip("/")
    if url:
        return url
    return f"{finding.get('site', '').lower()}:{finding.get('engine', '').lower()}"


def _dedupe_data_points(points: list) -> list:
    seen = set()
    deduped = []
    for point in points:
        key = (str(point.get("label", "")), str(point.get("value", "")))
        if key in seen:
            continue
        seen.add(key)
        deduped.append(point)
    return deduped[:24]


def _list_osint_reports(report_dir: str) -> list:
    reports = []
    for name in os.listdir(report_dir) if os.path.exists(report_dir) else []:
        if name.lower().endswith((".json", ".html", ".csv", ".txt", ".md", ".pdf", ".png", ".svg", ".gexf", ".graphml", ".xlsx")):
            reports.append(name)
    return sorted(reports)


def _parse_osint_reports(report_dir: str, usernames: list) -> dict:
    reports = []
    identities = []

    for username in usernames:
        safe_name = username.replace("/", "_")
        json_path = os.path.join(report_dir, f"report_{safe_name}_simple.json")
        if os.path.exists(json_path):
            with open(json_path, "r", encoding="utf-8") as f:
                raw = json.load(f)
        else:
            raw = {}
        identity = _summarize_maigret_json(username, raw)
        identities.append(identity)

    for name in os.listdir(report_dir) if os.path.exists(report_dir) else []:
        if name.lower().endswith((".json", ".html", ".csv", ".txt", ".md", ".pdf", ".png", ".svg", ".gexf", ".graphml")):
            reports.append(name)

    claimed = sum(item["claimed_count"] for item in identities)
    data_points = sum(item["data_point_count"] for item in identities)
    sites_scanned = sum(item["site_count"] for item in identities)
    countries = Counter()
    categories = Counter()
    for identity in identities:
        countries.update(identity["country_counts"])
        categories.update(identity["tag_counts"])

    return {
        "summary": {
            "claimed": claimed,
            "data_points": data_points,
            "sites_scanned": sites_scanned,
            "country_counts": dict(countries.most_common(10)),
            "tag_counts": dict(categories.most_common(10)),
        },
        "identities": identities,
        "reports": reports,
    }


def _summarize_maigret_json(username: str, raw: dict) -> dict:
    findings = []
    countries = Counter()
    tags_counter = Counter()
    data_point_count = 0

    for site_name, item in (raw or {}).items():
        site = item.get("site", {}) if isinstance(item, dict) else {}
        status = item.get("status", {}) if isinstance(item, dict) else {}
        ids_data = status.get("ids") or status.get("ids_data") or item.get("ids_data") or {}
        url = (
            status.get("url")
            or item.get("url_user")
            or site.get("url")
            or site.get("urlMain")
            or site.get("url_main")
            or item.get("url_main")
            or ""
        )
        tags = site.get("tags") or status.get("tags") or []
        if isinstance(tags, str):
            tags = [tags]
        country_tags = [tag for tag in tags if len(str(tag)) == 2 and str(tag).isalpha()]
        countries.update(country_tags)
        tags_counter.update(tags)

        data_points = _flatten_osint_data_points(ids_data)
        data_point_count += len(data_points)
        rank = _coerce_int(item.get("rank") or site.get("rank") or site.get("alexaRank") or site.get("alexa_rank"))
        findings.append({
            "site": site_name,
            "url": url,
            "rank": rank,
            "tags": ["maigret", *tags][:10],
            "country_tags": country_tags[:5],
            "data_points": data_points[:20],
            "data_point_count": len(data_points),
            "confidence": _score_osint_finding(site, status, data_points, rank),
            "engine": "maigret",
            "engines": ["maigret"],
        })

    findings.sort(key=lambda item: (item["confidence"], item["data_point_count"], -_rank_for_sort(item.get("rank"))), reverse=True)
    return {
        "username": username,
        "claimed_count": len(findings),
        "site_count": len(raw or {}),
        "data_point_count": data_point_count,
        "country_counts": dict(countries.most_common(8)),
        "tag_counts": dict((tags_counter + Counter({"maigret": len(findings)})).most_common(8)),
        "engine_counts": {"maigret": len(findings)} if findings else {},
        "findings": findings,
    }


def _flatten_osint_data_points(value, prefix: str = "") -> list:
    points = []
    if isinstance(value, dict):
        for key, item in value.items():
            label = f"{prefix}.{key}" if prefix else str(key)
            points.extend(_flatten_osint_data_points(item, label))
    elif isinstance(value, list):
        for item in value[:8]:
            points.extend(_flatten_osint_data_points(item, prefix))
    elif value not in (None, "", []):
        points.append({"label": prefix or "value", "value": str(value)[:240]})
    return points


def _coerce_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _rank_for_sort(value) -> int:
    rank = _coerce_int(value)
    return rank if rank is not None else 999999


def _score_osint_finding(site: dict, status: dict, data_points: list, rank=None) -> float:
    score = 0.62
    if status.get("url"):
        score += 0.12
    if data_points:
        score += min(0.18, len(data_points) * 0.025)
    rank = _coerce_int(rank or site.get("rank") or site.get("alexaRank") or site.get("alexa_rank"))
    if rank is not None and rank <= 1000:
        score += 0.06
    elif rank is not None and rank <= 10000:
        score += 0.03
    return round(max(0.0, min(1.0, score)), 3)


def _score_sherlock_finding(row: dict) -> float:
    score = 0.68
    if row.get("url_user"):
        score += 0.08
    try:
        if int(row.get("http_status") or 0) == 200:
            score += 0.08
    except (TypeError, ValueError):
        pass
    try:
        response_time = float(row.get("response_time_s") or 0)
        if response_time and response_time < 5:
            score += 0.03
    except (TypeError, ValueError):
        pass
    return round(max(0.0, min(0.93, score)), 3)


def _tokenize_product_text(text: str) -> set:
    """Tokenize product/model text while keeping cable/model fragments useful."""
    if not text:
        return set()
    text = text.lower()
    tokens = re.findall(r"[a-z0-9]+(?:[._/-][a-z0-9]+)*|[a-z0-9]+", text)
    normalized = set()
    for token in tokens:
        token = token.strip("._/-")
        if len(token) < 2 or token in STOPWORDS:
            continue
        normalized.add(token)
        for part in re.split(r"[._/-]+", token):
            if "." in token and re.fullmatch(r"\d+mm2", part):
                continue
            if len(part) >= 2 and part not in STOPWORDS:
                normalized.add(part)
    for size in re.findall(r"(\d+(?:[.,]\d+)?)\s*(?:sq\.?\s*mm|mm2|mm²)", text):
        value = size.replace(",", ".")
        normalized.add(f"{value}mm2")
    for length in re.findall(r"(\d+(?:[.,]\d+)?)\s*(?:meters?|metres?|meter|metre|m)\b", text):
        value = length.replace(",", ".")
        normalized.add(f"{value}m")
        normalized.add(f"{value}meter")
    for core, size in re.findall(r"(\d+)\s*c?\s*x\s*(\d+(?:[.,]\d+)?)", text):
        value = size.replace(",", ".")
        normalized.add(f"{core}x{value}")
        normalized.add(f"{core}cx{value}")
    for value in re.findall(r"\biec\s*0*([0-9]{1,3})\b", text):
        normalized.add(f"iec{value.zfill(2)}")
    return normalized


def _measurement_values(text: str, kind: str) -> set:
    text = (text or "").lower()
    if kind == "length":
        pattern = r"(\d+(?:[.,]\d+)?)\s*(?:meters?|metres?|meter|metre|m)\b"
        suffix = "m"
    else:
        pattern = r"(\d+(?:[.,]\d+)?)\s*(?:sq\.?\s*mm|mm2|mm²)"
        suffix = "mm2"
    return {f"{match.replace(',', '.')}{suffix}" for match in re.findall(pattern, text)}


def _product_measurement_text(product: ProductData) -> str:
    return " ".join(str(value or "") for value in [
        product.name,
        product.page_title,
        product.sku,
        product.product_id,
        product.short_description,
        product.long_description,
    ])


def _critical_query_tokens(query: str) -> set:
    tokens = _tokenize_product_text(query)
    critical = {
        token for token in tokens
        if token not in WEAK_PRODUCT_TOKENS
        and token not in PRODUCT_UNIT_TOKENS
        and len(re.split(r"[._/-]+", token)) < 4
        and not re.search(r"\d+c?x\d.*mm2", token)
        and not re.search(r"\d+cx\d", token)
        and (any(ch.isdigit() for ch in token) or len(token) >= 4)
    }
    if len(critical) < 2:
        critical = {token for token in tokens if token not in WEAK_PRODUCT_TOKENS and token not in PRODUCT_UNIT_TOKENS}
    return critical


def _product_match_breakdown(query: str, product: ProductData) -> dict:
    """Return transparent match evidence instead of a single magic number."""
    if not query:
        return {
            "score": 0.0,
            "coverage": 0.0,
            "critical_coverage": 0.0,
            "sequence": 0.0,
            "matched_tokens": [],
            "missing_critical_tokens": [],
            "critical_tokens": [],
        }

    query_norm = " ".join(sorted(_tokenize_product_text(query))) or query.lower().strip()
    candidates = [
        product.name,
        product.page_title,
        product.sku,
        product.product_id,
        f"{product.brand} {product.name}".strip(),
    ]

    best_sequence = 0.0
    best_token_score = 0.0
    query_tokens = _tokenize_product_text(query)
    critical_tokens = _critical_query_tokens(query)
    best_candidate_tokens = set()
    best_critical_coverage = 0.0
    best_coverage = 0.0

    for candidate in candidates:
        if not candidate:
            continue
        candidate_tokens = _tokenize_product_text(candidate)
        candidate_norm = " ".join(sorted(candidate_tokens)) or candidate.lower().strip()
        best_sequence = max(best_sequence, SequenceMatcher(None, query_norm, candidate_norm).ratio())

        if query_tokens and candidate_tokens:
            overlap = len(query_tokens & candidate_tokens)
            jaccard = overlap / len(query_tokens | candidate_tokens)
            coverage = overlap / len(query_tokens)
            critical_coverage = (
                len(critical_tokens & candidate_tokens) / len(critical_tokens)
                if critical_tokens else coverage
            )
            token_score = (jaccard * 0.25) + (coverage * 0.35) + (critical_coverage * 0.40)
            if token_score > best_token_score:
                best_token_score = token_score
                best_candidate_tokens = candidate_tokens
                best_critical_coverage = critical_coverage
                best_coverage = coverage

    sku_bonus = 0.0
    if product.sku and product.sku.lower() in query.lower():
        sku_bonus = 0.15

    exact_bonus = 0.0
    query_compact = re.sub(r"[^a-z0-9]+", "", query.lower())
    candidate_compact = re.sub(r"[^a-z0-9]+", "", " ".join(str(c or "") for c in candidates).lower())
    if query_compact and query_compact in candidate_compact:
        exact_bonus = 0.18

    score = min(1.0, max(best_sequence * 0.92, best_token_score) + sku_bonus + exact_bonus)
    missing = sorted(critical_tokens - best_candidate_tokens)
    matched = sorted(query_tokens & best_candidate_tokens)
    return {
        "score": round(score, 3),
        "coverage": round(best_coverage, 3),
        "critical_coverage": round(best_critical_coverage, 3),
        "sequence": round(best_sequence, 3),
        "matched_tokens": matched[:24],
        "missing_critical_tokens": missing[:24],
        "critical_tokens": sorted(critical_tokens)[:24],
    }


def _score_product_match(query: str, product: ProductData) -> float:
    """Score how closely the extracted item appears to match the user's query."""
    return _product_match_breakdown(query, product)["score"]


def _normalize_verification_mode(mode: str) -> str:
    mode = str(mode or "balanced").strip().lower()
    return mode if mode in VERIFICATION_PROFILES else "balanced"


def _normalize_runtime_mode(mode: str) -> str:
    mode = str(mode or "public").strip().lower()
    return mode if mode in RUNTIME_MODES else "public"


def _verification_profile(mode: str) -> dict:
    return VERIFICATION_PROFILES[_normalize_verification_mode(mode)]


def _annotate_product_quality(product: ProductData, query: str, verification_mode: str = "balanced"):
    """Attach match and trust signals before returning data to the GUI."""
    profile = _verification_profile(verification_mode)
    mode = _normalize_verification_mode(verification_mode)
    _normalize_product_media(product)
    breakdown = _product_match_breakdown(query, product)
    product.match_score = breakdown["score"]

    reasons = []
    critical_coverage = breakdown.get("critical_coverage", 0)
    measurement_mismatch = False
    product_measurements = _product_measurement_text(product)
    query_lengths = _measurement_values(query, "length")
    product_lengths = _measurement_values(product_measurements, "length")
    query_sizes = _measurement_values(query, "size")
    product_sizes = _measurement_values(product_measurements, "size")
    if query_lengths and product_lengths and not (query_lengths & product_lengths):
        measurement_mismatch = True
        warning = f"Length differs from query: requested {', '.join(sorted(query_lengths))}, found {', '.join(sorted(product_lengths))}"
        if warning not in product.accuracy_warnings:
            product.accuracy_warnings.append(warning)
        reasons.append("length/pack-size mismatch")
    if query_sizes and product_sizes and not (query_sizes & product_sizes):
        measurement_mismatch = True
        warning = f"Size differs from query: requested {', '.join(sorted(query_sizes))}, found {', '.join(sorted(product_sizes))}"
        if warning not in product.accuracy_warnings:
            product.accuracy_warnings.append(warning)
        reasons.append("size/spec mismatch")

    if query and mode != "explore" and (
        product.match_score < profile["min_match"] or critical_coverage < profile["min_critical"]
    ):
        product.accuracy_warnings.append("Low match to requested product name")
        reasons.append("weak query/model-token match")
    elif query and (product.match_score < profile["review_match"] or critical_coverage < profile["review_critical"]):
        product.accuracy_warnings.append("Needs review: partial model-token match")
        reasons.append("partial query/model-token match")
    elif query:
        reasons.append("query/model tokens matched")

    if product.price_value:
        reasons.append("normalized price")
    if product.raw_json_ld:
        reasons.append("structured data found")
    if product.images:
        reasons.append("product image captured")
    if product.specifications:
        reasons.append("technical specs captured")
    if product.reviews or product.average_rating:
        reasons.append("review signals captured")
    if product.field_sources:
        reasons.append("field-source map available")
    if breakdown.get("missing_critical_tokens"):
        reasons.append(f"missing tokens: {', '.join(breakdown['missing_critical_tokens'][:5])}")

    completeness = product.completeness_score()
    data_quality = max(product.quality_score or 0, product.extraction_confidence or 0, completeness)
    trust_score = (data_quality * 0.42) + (product.match_score * 0.40) + (critical_coverage * 0.18)
    if query and mode != "explore" and (
        product.match_score < profile["min_match"] or critical_coverage < profile["min_critical"]
    ):
        trust_score -= 0.30
    elif query and (product.match_score < profile["review_match"] or critical_coverage < profile["review_critical"]):
        trust_score -= 0.14
    elif mode == "explore" and query and product.match_score < profile["review_match"]:
        trust_score -= 0.08
    if measurement_mismatch:
        trust_score -= 0.12
    trust_score = round(max(0.0, min(1.0, trust_score)), 3)

    evidence_count = len(reasons)
    if trust_score >= 0.84 and product.match_score >= 0.74 and critical_coverage >= 0.72 and evidence_count >= 4:
        grade = "A"
    elif trust_score >= 0.70 and product.match_score >= 0.62 and critical_coverage >= 0.55 and evidence_count >= 3:
        grade = "B"
    elif trust_score >= 0.52 and product.match_score >= 0.44:
        grade = "C"
    else:
        grade = "D"

    product.custom_fields["trust_score"] = trust_score
    product.custom_fields["data_grade"] = grade
    product.custom_fields["verification_mode"] = mode
    product.custom_fields["verification_label"] = profile["label"]
    product.custom_fields["match_breakdown"] = breakdown
    product.custom_fields["field_coverage"] = completeness
    product.custom_fields["evidence_count"] = evidence_count
    product.custom_fields["confidence_reasons"] = reasons[:8]
    product.custom_fields["accuracy_methods"] = ACCURACY_LAYERS[:]
    product.custom_fields["needs_review"] = grade in ("C", "D") or bool(product.accuracy_warnings)
    product.custom_fields["field_confidence"] = _field_confidence(product)
    product.custom_fields["evidence_trail"] = _evidence_trail(product, reasons)


def _field_confidence(product: ProductData) -> dict:
    """Score confidence per extracted field so the UI can show evidence quality."""
    structured = bool(product.raw_json_ld)
    selector_bonus = 0.10 if product.field_sources else 0.0

    def score(present, base, extra=0.0):
        if not present:
            return 0.0
        return round(max(0.0, min(1.0, base + extra + (0.10 if structured else 0.0) + selector_bonus)), 3)

    return {
        "name": score(product.name, 0.55, product.match_score * 0.25),
        "price": score(product.price or product.price_value, 0.52, 0.12 if product.price_value else 0.0),
        "currency": score(product.currency, 0.58),
        "image": score(product.thumbnail or product.images, 0.45, 0.10 if len(product.images or []) > 1 else 0.0),
        "seller": score(product.seller_name or product.seller_rating, 0.42, 0.12 if product.seller_rating else 0.0),
        "specs": score(product.specifications, 0.48, min(0.20, len(product.specifications or {}) * 0.02)),
        "reviews": score(product.reviews or product.average_rating or product.review_count, 0.44, 0.12 if product.review_count else 0.0),
        "availability": score(product.availability, 0.44),
    }


def _evidence_trail(product: ProductData, reasons: list) -> list:
    trail = []
    if product.raw_json_ld:
        trail.append({"type": "structured_data", "label": "JSON-LD/Product schema", "confidence": 0.90})
    if product.field_sources:
        trail.append({"type": "field_map", "label": "Field-source map available", "confidence": 0.78})
    if product.price_value:
        trail.append({"type": "price", "label": f"Normalized price {product.price_value}", "confidence": 0.74})
    if product.match_score:
        trail.append({"type": "match", "label": f"Model-token match {round(product.match_score * 100)}%", "confidence": product.match_score})
    for reason in reasons[:5]:
        trail.append({"type": "reason", "label": reason, "confidence": product.custom_fields.get("trust_score", 0)})
    for warning in (product.accuracy_warnings or [])[:4]:
        trail.append({"type": "warning", "label": warning, "confidence": 0.25})
    return trail[:12]


def _product_rejection_reasons(product: ProductData, query: str, verification_mode: str = "balanced") -> list:
    """Hard gate noisy extractions so wrong data does not look authoritative."""
    profile = _verification_profile(verification_mode)
    mode = _normalize_verification_mode(verification_mode)
    reasons = []
    custom = product.custom_fields or {}
    breakdown = custom.get("match_breakdown") or _product_match_breakdown(query, product)
    critical = breakdown.get("critical_tokens") or []
    missing = breakdown.get("missing_critical_tokens") or []
    match_score = float(product.match_score or 0)
    critical_coverage = float(breakdown.get("critical_coverage", 0) or 0)
    evidence_count = int(custom.get("evidence_count", 0) or 0)
    has_trade_signal = bool(product.price_value or product.sku or product.product_id or product.raw_json_ld)

    if mode == "explore":
        if product.price_value and product.price_value <= 0:
            reasons.append("invalid price value")
        if product.name and len(_tokenize_product_text(product.name)) <= 1 and not product.sku:
            reasons.append("name is too vague")
        return reasons

    if query and len(critical) >= 3 and critical_coverage < profile["min_critical"]:
        reasons.append(f"critical model tokens missing: {', '.join(missing[:6])}")
    if query and match_score < profile["min_match"]:
        reasons.append(f"query match below {profile['label'].lower()} threshold")
    if mode == "strict" and any(
        str(warning).startswith(("Length differs from query", "Size differs from query"))
        for warning in product.accuracy_warnings
    ):
        reasons.append("requested measurement differs from extracted product")
    if not has_trade_signal and evidence_count < profile["min_evidence"]:
        reasons.append("not enough product evidence")
    if product.price_value and product.price_value <= 0:
        reasons.append("invalid price value")
    if product.name and len(_tokenize_product_text(product.name)) <= 1 and not product.sku:
        reasons.append("name is too vague")
    return reasons


def _is_verified_product_candidate(product: ProductData, query: str, verification_mode: str = "balanced") -> bool:
    mode = _normalize_verification_mode(verification_mode)
    reasons = _product_rejection_reasons(product, query, mode)
    if reasons:
        product.custom_fields["verification_status"] = "rejected"
        product.custom_fields["rejection_reasons"] = reasons
        for reason in reasons:
            warning = f"Verification rejected: {reason}"
            if warning not in product.accuracy_warnings:
                product.accuracy_warnings.append(warning)
        return False
    product.custom_fields["verification_status"] = (
        "raw_lead" if mode == "explore"
        else "review" if product.custom_fields.get("needs_review")
        else "accepted"
    )
    if mode == "explore" and "Explore mode: review before trusting this extraction" not in product.accuracy_warnings:
        product.accuracy_warnings.append("Explore mode: review before trusting this extraction")
    return True


def _is_verified_product_dict(product: dict, query: str, verification_mode: str = "balanced") -> bool:
    data = ProductData()
    for key, value in product.items():
        if hasattr(data, key):
            setattr(data, key, value)
    if not data.custom_fields:
        data.custom_fields = product.get("custom_fields", {})
    data.match_score = product.get("match_score", 0)
    data.quality_score = product.get("quality_score", product.get("extraction_confidence", 0))
    data.extraction_confidence = product.get("extraction_confidence", data.quality_score)
    mode = _normalize_verification_mode(verification_mode)
    reasons = _product_rejection_reasons(data, query, mode)
    if reasons:
        product.setdefault("custom_fields", {})["verification_status"] = "rejected"
        product.setdefault("custom_fields", {})["rejection_reasons"] = reasons
        product.setdefault("accuracy_warnings", []).extend(
            warning for warning in (f"Verification rejected: {reason}" for reason in reasons)
            if warning not in product.get("accuracy_warnings", [])
        )
        return False
    custom = product.setdefault("custom_fields", {})
    custom["verification_status"] = (
        "raw_lead" if mode == "explore"
        else "review" if custom.get("needs_review")
        else "accepted"
    )
    return True


def _build_market_summary(products: list) -> dict:
    """Create aggregate signals for the result dashboard."""
    prices = [
        p.get("price_value")
        for p in products
        if isinstance(p.get("price_value"), (int, float)) and p.get("price_value") > 0
    ]
    qualities = [p.get("quality_score", p.get("extraction_confidence", 0)) for p in products]
    matches = [p.get("match_score", 0) for p in products]
    trust_scores = [p.get("custom_fields", {}).get("trust_score", 0) for p in products]
    field_coverages = [p.get("custom_fields", {}).get("field_coverage", 0) for p in products]
    grade_counts = Counter(p.get("custom_fields", {}).get("data_grade", "D") for p in products)
    currency_counts = Counter(str(p.get("currency") or "unknown").upper() for p in products if p.get("price") or p.get("price_value"))
    brand_counts = Counter(str(p.get("brand") or "Unknown").strip() or "Unknown" for p in products)
    availability_counts = Counter(str(p.get("availability") or "Unknown").strip() or "Unknown" for p in products)
    image_count = sum(1 for p in products if p.get("thumbnail") or p.get("images"))
    evidence_total = sum(int(p.get("custom_fields", {}).get("evidence_count", 0) or 0) for p in products)
    price_consensus = _build_price_consensus(prices)
    field_confidence = _aggregate_field_confidence(products)

    summary = {
        "price_min": min(prices) if prices else None,
        "price_max": max(prices) if prices else None,
        "price_avg": round(sum(prices) / len(prices), 2) if prices else None,
        "price_consensus": price_consensus,
        "avg_quality": round(sum(qualities) / len(qualities), 3) if qualities else 0,
        "avg_match": round(sum(matches) / len(matches), 3) if matches else 0,
        "avg_trust": round(sum(trust_scores) / len(trust_scores), 3) if trust_scores else 0,
        "avg_field_coverage": round(sum(field_coverages) / len(field_coverages), 3) if field_coverages else 0,
        "strong_results": sum(1 for score in trust_scores if score >= 0.7),
        "warning_count": sum(len(p.get("accuracy_warnings", [])) for p in products),
        "grade_counts": dict(grade_counts),
        "currency_counts": dict(currency_counts.most_common(8)),
        "brand_counts": dict(brand_counts.most_common(8)),
        "availability_counts": dict(availability_counts.most_common(8)),
        "image_count": image_count,
        "evidence_total": evidence_total,
        "field_confidence": field_confidence,
        "accuracy_layers": ACCURACY_LAYERS,
        "generated_at": datetime.now().isoformat(),
    }
    return summary


def _build_price_consensus(prices: list) -> dict:
    if not prices:
        return {"status": "no_price", "median": None, "spread": None, "sample_size": 0}
    sorted_prices = sorted(float(price) for price in prices)
    median = statistics.median(sorted_prices)
    spread = 0.0
    if len(sorted_prices) >= 2 and median:
        spread = (max(sorted_prices) - min(sorted_prices)) / median
    if len(sorted_prices) < 3:
        status = "thin"
    elif spread <= 0.22:
        status = "tight"
    elif spread <= 0.65:
        status = "mixed"
    else:
        status = "volatile"
    return {
        "status": status,
        "median": round(median, 2),
        "spread": round(spread, 3),
        "sample_size": len(sorted_prices),
    }


def _aggregate_field_confidence(products: list) -> dict:
    buckets = defaultdict(list)
    for product in products:
        for field, value in product.get("custom_fields", {}).get("field_confidence", {}).items():
            buckets[field].append(float(value or 0))
    return {
        field: round(sum(values) / len(values), 3)
        for field, values in sorted(buckets.items())
        if values
    }


def _stable_product_signature(product: dict) -> str:
    """Build a stable-ish signature for duplicate grouping."""
    fields = [
        product.get("brand", ""),
        product.get("name", ""),
        product.get("sku", ""),
        product.get("product_id", ""),
    ]
    text = " ".join(str(value).lower() for value in fields if value)
    tokens = sorted(_tokenize_product_text(text))
    if not tokens:
        tokens = sorted(_tokenize_product_text(product.get("page_title", "")))
    signature_text = " ".join(tokens[:18])
    return hashlib.sha1(signature_text.encode("utf-8")).hexdigest()[:12] if signature_text else ""


def _median_absolute_deviation(values: list, median: float) -> float:
    if not values:
        return 0.0
    deviations = [abs(value - median) for value in values]
    return statistics.median(deviations) if deviations else 0.0


def _annotate_market_signals(products: list) -> dict:
    """Add duplicate, outlier, rank and source-health signals to product dicts."""
    if not products:
        return {
            "best_product": None,
            "cheapest_trusted": None,
            "duplicate_groups": [],
            "source_health": [],
            "price_outliers": 0,
        }

    groups = defaultdict(list)
    source_health = defaultdict(lambda: {
        "domain": "",
        "products": 0,
        "trusted": 0,
        "warnings": 0,
        "avg_trust": 0.0,
        "avg_match": 0.0,
        "avg_quality": 0.0,
        "_trust_sum": 0.0,
        "_match_sum": 0.0,
        "_quality_sum": 0.0,
    })

    prices = [
        float(p.get("price_value"))
        for p in products
        if isinstance(p.get("price_value"), (int, float)) and p.get("price_value") > 0
    ]
    median_price = statistics.median(prices) if prices else None
    mad = _median_absolute_deviation(prices, median_price) if median_price is not None else 0.0

    for index, product in enumerate(products, start=1):
        custom = product.setdefault("custom_fields", {})
        warnings = product.setdefault("accuracy_warnings", [])
        trust = float(custom.get("trust_score", 0) or 0)
        match = float(product.get("match_score", 0) or 0)
        quality = float(product.get("quality_score", product.get("extraction_confidence", 0)) or 0)
        domain = product.get("source_domain") or _safe_domain(product.get("url", ""))
        product["source_domain"] = domain

        signature = _stable_product_signature(product)
        custom["signature"] = signature
        if signature:
            groups[signature].append(product)

        price = product.get("price_value")
        is_outlier = False
        if isinstance(price, (int, float)) and median_price is not None and len(prices) >= 4:
            if mad > 0:
                robust_z = abs(float(price) - median_price) / (1.4826 * mad)
                is_outlier = robust_z > 3.5
            elif median_price > 0:
                is_outlier = float(price) > median_price * 2.5 or float(price) < median_price * 0.4

        custom["price_outlier"] = bool(is_outlier)
        if is_outlier and "Price is an outlier versus other sources" not in warnings:
            warnings.append("Price is an outlier versus other sources")

        critical_coverage = float(custom.get("match_breakdown", {}).get("critical_coverage", 0) or 0)
        if trust >= 0.82 and match >= 0.72 and critical_coverage >= 0.70 and quality >= 0.64 and not is_outlier:
            custom["correctness_verdict"] = "verified"
        elif trust >= 0.60 and match >= 0.50 and critical_coverage >= 0.45:
            custom["correctness_verdict"] = "review"
        else:
            custom["correctness_verdict"] = "weak"

        health = source_health[domain or "unknown"]
        health["domain"] = domain or "unknown"
        health["products"] += 1
        health["trusted"] += 1 if trust >= 0.7 else 0
        health["warnings"] += len(warnings)
        health["_trust_sum"] += trust
        health["_match_sum"] += match
        health["_quality_sum"] += quality

        custom["rank"] = index

    duplicate_groups = []
    for signature, group in groups.items():
        if len(group) < 2:
            continue
        group_id = f"grp-{signature}"
        domains = sorted({p.get("source_domain") for p in group if p.get("source_domain")})
        names = [p.get("name") for p in group if p.get("name")]
        label = max(names, key=len) if names else "Duplicate product"
        duplicate_groups.append({
            "id": group_id,
            "signature": signature,
            "label": label,
            "count": len(group),
            "domains": domains,
        })
        for product in group:
            product.setdefault("custom_fields", {})["duplicate_group"] = group_id
            product.setdefault("custom_fields", {})["duplicate_count"] = len(group)

    health_rows = []
    for row in source_health.values():
        count = max(1, row["products"])
        row["avg_trust"] = round(row.pop("_trust_sum") / count, 3)
        row["avg_match"] = round(row.pop("_match_sum") / count, 3)
        row["avg_quality"] = round(row.pop("_quality_sum") / count, 3)
        health_rows.append(row)
    health_rows.sort(key=lambda item: (item["avg_trust"], item["trusted"]), reverse=True)

    trusted_products = [
        p for p in products
        if p.get("custom_fields", {}).get("trust_score", 0) >= 0.62
        and not p.get("custom_fields", {}).get("price_outlier")
    ]
    cheapest_pool = [
        p for p in trusted_products
        if isinstance(p.get("price_value"), (int, float)) and p.get("price_value") > 0
    ]

    best_product = max(products, key=lambda p: p.get("custom_fields", {}).get("trust_score", 0), default=None)
    cheapest_trusted = min(cheapest_pool, key=lambda p: p.get("price_value"), default=None)

    for rank, product in enumerate(
        sorted(products, key=lambda p: p.get("custom_fields", {}).get("trust_score", 0), reverse=True),
        start=1,
    ):
        product.setdefault("custom_fields", {})["trust_rank"] = rank

    return {
        "best_product": _product_reference(best_product),
        "cheapest_trusted": _product_reference(cheapest_trusted),
        "duplicate_groups": sorted(duplicate_groups, key=lambda item: item["count"], reverse=True),
        "source_health": health_rows,
        "price_outliers": sum(1 for p in products if p.get("custom_fields", {}).get("price_outlier")),
    }


def _product_reference(product: dict) -> dict:
    if not product:
        return None
    return {
        "name": product.get("name", ""),
        "domain": product.get("source_domain", ""),
        "url": product.get("url", ""),
        "price": product.get("price", ""),
        "price_value": product.get("price_value"),
        "currency": product.get("currency", ""),
        "trust_score": product.get("custom_fields", {}).get("trust_score", 0),
        "match_score": product.get("match_score", 0),
        "quality_score": product.get("quality_score", product.get("extraction_confidence", 0)),
    }


def _build_product_report_html(result_data: dict) -> str:
    summary = result_data.get("market_summary", {})
    products = result_data.get("products", [])
    market_intel = result_data.get("market_intel", {})
    risk_intel = result_data.get("risk_intel", {})
    manual_queue = result_data.get("manual_review_queue", [])
    market_summary = market_intel.get("summary", {})
    risk_summary = risk_intel.get("summary", {})

    def esc(value):
        return html.escape("" if value is None else str(value))

    def pct(value):
        try:
            return f"{round(float(value or 0) * 100)}%"
        except Exception:
            return "0%"

    def count_chips(values):
        if isinstance(values, dict):
            items = values.items()
        else:
            items = values or []
        chips = []
        for item in list(items)[:8]:
            if isinstance(item, tuple):
                key, value = item
                label = f"{key}: {value}"
            else:
                label = item
            chips.append(f"<span>{esc(label)}</span>")
        return "".join(chips) or "<span>None</span>"

    product_rows = []
    for product in products[:200]:
        custom = product.get("custom_fields", {})
        reasons = ", ".join(custom.get("confidence_reasons", [])[:6])
        warnings = ", ".join(product.get("accuracy_warnings", [])[:6])
        risk_reasons = ", ".join(custom.get("risk_reasons", [])[:5])
        product_rows.append(
            "<tr>"
            f"<td>{esc(product.get('source_domain') or _safe_domain(product.get('url', '')))}</td>"
            f"<td>{esc(product.get('name') or 'Unnamed product')}</td>"
            f"<td>{esc(product.get('brand') or '')}</td>"
            f"<td>{esc(product.get('price') or product.get('price_value') or '')} {esc(product.get('currency') or '')}</td>"
            f"<td>{pct(custom.get('trust_score', 0))}</td>"
            f"<td>{esc(custom.get('data_grade', 'D'))}</td>"
            f"<td>{esc(custom.get('price_position', ''))}</td>"
            f"<td>{pct(custom.get('deal_score', 0))}</td>"
            f"<td>{esc(custom.get('risk_level', 'unknown'))} / {pct(custom.get('risk_score', 0))}</td>"
            f"<td>{esc(reasons)}</td>"
            f"<td>{esc(warnings or risk_reasons)}</td>"
            "</tr>"
        )

    consensus = summary.get("price_consensus", {})
    generated = esc(summary.get("generated_at") or datetime.now().isoformat())
    title = esc(result_data.get("product_name") or "Threads Inte Product Report")
    best_deal = market_intel.get("best_deal") or {}
    strongest = market_intel.get("strongest_evidence") or {}

    source_rows = []
    for row in market_intel.get("source_comparison", [])[:20]:
        source_rows.append(
            "<tr>"
            f"<td>{esc(row.get('domain'))}</td>"
            f"<td>{esc(row.get('products', 0))}</td>"
            f"<td>{esc(row.get('priced', 0))}</td>"
            f"<td>{esc(row.get('min_price'))}</td>"
            f"<td>{esc(row.get('max_price'))}</td>"
            f"<td>{pct(row.get('avg_trust', 0))}</td>"
            "</tr>"
        )

    risk_rows = []
    for row in risk_intel.get("highest_risk", [])[:20]:
        risk_rows.append(
            "<tr>"
            f"<td>{esc(row.get('domain'))}</td>"
            f"<td>{esc(row.get('name') or 'Unnamed product')}</td>"
            f"<td>{esc(row.get('price'))}</td>"
            f"<td>{esc(row.get('risk_level'))}</td>"
            f"<td>{pct(row.get('risk_score', 0))}</td>"
            f"<td>{esc(', '.join(row.get('risk_reasons', [])[:5]))}</td>"
            "</tr>"
        )

    manual_rows = []
    for row in manual_queue[:40]:
        manual_rows.append(
            "<tr>"
            f"<td>{esc(row.get('domain'))}</td>"
            f"<td>{esc(row.get('status_code') or '')}</td>"
            f"<td>{esc(row.get('protection') or 'manual')}</td>"
            f"<td>{esc(row.get('reason'))}</td>"
            f"<td>{esc(row.get('recommended_action'))}</td>"
            f"<td>{esc(row.get('priority'))}</td>"
            "</tr>"
        )

    field_rows = []
    for field, value in (summary.get("field_confidence") or {}).items():
        field_rows.append(
            f"<div class=\"meter-row\"><span>{esc(field)}</span><div><i style=\"width:{round(float(value or 0) * 100)}%\"></i></div><strong>{pct(value)}</strong></div>"
        )

    price_bands = market_intel.get("price_bands") or {}
    price_band_cards = []
    for name in ("low", "mid", "high"):
        band = price_bands.get(name) or {}
        price_band_cards.append(
            f"<div class=\"card\"><div class=\"value\">{esc(name.title())}</div><div class=\"muted\">{esc(band.get('min'))} - {esc(band.get('max'))} ({esc(band.get('count', 0))})</div></div>"
        )

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Threads Inte Product Report</title>
<style>
body {{ margin: 0; background: #0b0c10; color: #eef2f7; font-family: Inter, Arial, sans-serif; }}
main {{ max-width: 1180px; margin: 0 auto; padding: 28px; }}
h1 {{ margin: 0 0 6px; font-size: 28px; }}
.muted {{ color: #9aa3b2; line-height: 1.5; }}
.grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); gap: 10px; margin: 22px 0; }}
.card {{ border: 1px solid #303541; border-radius: 8px; background: #12141a; padding: 14px; }}
.value {{ font-size: 22px; font-weight: 800; }}
h2 {{ margin: 28px 0 12px; font-size: 18px; }}
table {{ width: 100%; border-collapse: collapse; background: #12141a; border: 1px solid #303541; margin-bottom: 18px; }}
th, td {{ padding: 10px; border-bottom: 1px solid #242934; text-align: left; vertical-align: top; }}
th {{ color: #9aa3b2; font-size: 12px; text-transform: uppercase; }}
td {{ font-size: 13px; line-height: 1.45; }}
.chips {{ display: flex; flex-wrap: wrap; gap: 8px; }}
.chips span {{ border: 1px solid #303541; border-radius: 999px; padding: 5px 8px; color: #dbeafe; background: #0f172a; font-size: 12px; }}
.meter-list {{ display: grid; gap: 8px; }}
.meter-row {{ display: grid; grid-template-columns: 110px minmax(0, 1fr) 44px; gap: 8px; align-items: center; font-size: 13px; }}
.meter-row div {{ height: 8px; border-radius: 99px; background: #030712; overflow: hidden; }}
.meter-row i {{ display: block; height: 100%; background: linear-gradient(90deg, #2dd4bf, #f59e0b); }}
a {{ color: #93c5fd; }}
</style>
</head>
<body>
<main>
<p class="muted">Threads Inte analyst report</p>
<h1>{title}</h1>
<p class="muted">Generated {generated}. Public-source product intelligence with field confidence, source health, market benchmarking, risk signals, and manual-review diagnostics. Blocked or human-verification pages are recorded for review, not bypassed.</p>
<section class="grid">
<div class="card"><div class="value">{len(products)}</div><div class="muted">Displayed products</div></div>
<div class="card"><div class="value">{summary.get('raw_product_count', len(products))}</div><div class="muted">Raw extractions</div></div>
<div class="card"><div class="value">{summary.get('collapsed_duplicates', 0)}</div><div class="muted">Collapsed duplicates</div></div>
<div class="card"><div class="value">{pct(summary.get('avg_trust', 0))}</div><div class="muted">Average trust</div></div>
<div class="card"><div class="value">{esc(consensus.get('status', 'n/a'))}</div><div class="muted">Price consensus</div></div>
<div class="card"><div class="value">{len(manual_queue)}</div><div class="muted">Manual review items</div></div>
<div class="card"><div class="value">{esc(market_summary.get('median_price') or 'n/a')}</div><div class="muted">Market median</div></div>
<div class="card"><div class="value">{esc(risk_summary.get('high_risk_count', 0))}</div><div class="muted">High-risk products</div></div>
</section>
<section class="grid">
<div class="card"><div class="value">Best Deal</div><div class="muted">{esc(best_deal.get('name') or 'No priced deal yet')}<br>{esc(best_deal.get('price') or best_deal.get('price_value') or '')} {esc(best_deal.get('currency') or '')}</div></div>
<div class="card"><div class="value">Strongest Evidence</div><div class="muted">{esc(strongest.get('name') or 'No strong source yet')}<br>{pct(strongest.get('trust_score', 0))} trust</div></div>
<div class="card"><div class="value">Currencies</div><div class="chips">{count_chips(market_summary.get('currency_counts', {}))}</div></div>
</section>
<h2>Field Confidence</h2>
<div class="card meter-list">{''.join(field_rows) or '<p class="muted">No field confidence available.</p>'}</div>
<h2>Price Bands</h2>
<section class="grid">{''.join(price_band_cards)}</section>
<h2>Recommendations</h2>
<section class="grid">
<div class="card"><div class="chips">{count_chips(market_intel.get('recommendations', []))}</div></div>
<div class="card"><div class="chips">{count_chips(risk_intel.get('recommendations', []))}</div></div>
</section>
<h2>Source Comparison</h2>
<table>
<thead><tr><th>Domain</th><th>Products</th><th>Priced</th><th>Min</th><th>Max</th><th>Avg Trust</th></tr></thead>
<tbody>{''.join(source_rows) or '<tr><td colspan="6">No source comparison available.</td></tr>'}</tbody>
</table>
<h2>Risk Review</h2>
<table>
<thead><tr><th>Source</th><th>Product</th><th>Price</th><th>Level</th><th>Score</th><th>Reasons</th></tr></thead>
<tbody>{''.join(risk_rows) or '<tr><td colspan="6">No high-risk products detected.</td></tr>'}</tbody>
</table>
<h2>Manual Review Queue</h2>
<table>
<thead><tr><th>Source</th><th>HTTP</th><th>Protection</th><th>Reason</th><th>Action</th><th>Priority</th></tr></thead>
<tbody>{''.join(manual_rows) or '<tr><td colspan="6">No blocked or unverified sources queued.</td></tr>'}</tbody>
</table>
<h2>Products</h2>
<table>
<thead><tr><th>Source</th><th>Product</th><th>Brand</th><th>Price</th><th>Trust</th><th>Grade</th><th>Price Pos.</th><th>Deal</th><th>Risk</th><th>Evidence</th><th>Warnings/Risk Reasons</th></tr></thead>
<tbody>{''.join(product_rows) or '<tr><td colspan="11">No products extracted.</td></tr>'}</tbody>
</table>
</main>
</body>
</html>"""


def _dedupe_products_for_display(products: list) -> tuple:
    """Collapse repeated cards from the same source while keeping useful cross-source comparisons."""
    buckets = {}
    groups = defaultdict(list)
    collapsed = 0

    for product in products:
        product = dict(product)
        _normalize_product_dict_media(product)
        key = _display_product_key(product)
        groups[key].append(product)
        existing = buckets.get(key)
        if not existing:
            buckets[key] = product
            continue
        collapsed += 1
        winner, loser = _choose_better_product(existing, product)
        buckets[key] = _merge_product_records(winner, loser)

    deduped = list(buckets.values())
    dedupe_groups = []
    for key, group in groups.items():
        if len(group) < 2:
            continue
        domains = sorted({item.get("source_domain") or _safe_domain(item.get("url", "")) for item in group})
        dedupe_groups.append({
            "key": key[:16],
            "count": len(group),
            "domains": [domain for domain in domains if domain],
            "label": next((item.get("name") for item in group if item.get("name")), "Repeated product"),
        })

    return deduped, {
        "raw_count": len(products),
        "display_count": len(deduped),
        "collapsed": collapsed,
        "groups": sorted(dedupe_groups, key=lambda item: item["count"], reverse=True)[:12],
    }


def _display_product_key(product: dict) -> str:
    domain = product.get("source_domain") or _safe_domain(product.get("url", ""))
    signature = _stable_product_signature(product)
    price = product.get("price_value") or product.get("price") or ""
    currency = str(product.get("currency") or "").upper()
    canonical_url = _canonical_url_key(product.get("url", ""))
    if signature:
        return hashlib.sha1(f"{domain}|{signature}|{price}|{currency}".encode("utf-8")).hexdigest()
    return hashlib.sha1(canonical_url.encode("utf-8")).hexdigest()


def _choose_better_product(left: dict, right: dict) -> tuple:
    def score(item):
        custom = item.get("custom_fields", {})
        return (
            float(custom.get("trust_score", 0) or 0),
            float(item.get("match_score", 0) or 0),
            float(item.get("quality_score", item.get("extraction_confidence", 0)) or 0),
            int(custom.get("evidence_count", 0) or 0),
            len(item.get("images") or []),
        )

    if score(right) > score(left):
        return right, left
    return left, right


def _merge_product_records(winner: dict, loser: dict) -> dict:
    merged = dict(winner)
    custom = merged.setdefault("custom_fields", {})
    loser_custom = loser.get("custom_fields", {})
    duplicate_sources = custom.get("duplicate_sources", [])
    loser_source = {
        "domain": loser.get("source_domain") or _safe_domain(loser.get("url", "")),
        "url": loser.get("url", ""),
        "trust_score": loser_custom.get("trust_score", 0),
    }
    if loser_source not in duplicate_sources:
        duplicate_sources.append(loser_source)
    custom["duplicate_sources"] = duplicate_sources[:12]
    custom["display_collapsed_duplicates"] = len(duplicate_sources)
    custom["confidence_reasons"] = sorted({
        *custom.get("confidence_reasons", []),
        *loser_custom.get("confidence_reasons", []),
        "duplicate source collapsed",
    })[:10]

    warnings = sorted({*(merged.get("accuracy_warnings") or []), *(loser.get("accuracy_warnings") or [])})
    merged["accuracy_warnings"] = warnings[:12]

    images = []
    seen = set()
    for item in [merged, loser]:
        for image in [item.get("thumbnail"), *(item.get("images") or [])]:
            if not image or not _is_safe_public_asset_url(image):
                continue
            key = _canonical_url_key(image)
            if key in seen:
                continue
            seen.add(key)
            images.append(image)
            if len(images) >= 8:
                break
    merged["images"] = images
    merged["thumbnail"] = images[0] if images else ""
    return merged


def _extract_listing_products(
    html: str,
    url: str,
    product_name: str,
    limit: int = 5,
    verification_mode: str = "balanced",
) -> list:
    """Extract product-like cards from a listing/search page."""
    items = unsupervised_listing_extractor(html, url)
    products = []

    for item in items[: max(limit * 3, limit)]:
        product = ProductData(
            url=item.get("url") or url,
            name=item.get("name", ""),
            price=item.get("price", ""),
            currency=item.get("currency", ""),
            thumbnail=item.get("image", ""),
            extraction_method="listing-card",
        )
        if product.thumbnail:
            product.images = [product.thumbnail]
        product.price_value = normalize_price(product.price)
        product.quality_score = 0.42 + (0.08 if product.price_value else 0) + (0.08 if product.thumbnail else 0)
        product.extraction_confidence = product.quality_score
        if not product.name:
            continue
        _annotate_product_quality(product, product_name, verification_mode)
        if not _is_verified_product_candidate(product, product_name, verification_mode):
            continue
        product.custom_fields["listing_source"] = url
        product.custom_fields["listing_card"] = True
        products.append(product.to_dict())

    products.sort(
        key=lambda p: (
            p.get("custom_fields", {}).get("trust_score", 0),
            p.get("match_score", 0),
            p.get("price_value") or 0,
        ),
        reverse=True,
    )
    return products[:limit]


def _manual_review_item(url: str, domain: str, reason: str, diagnostics: dict = None, source=None, product: dict = None) -> dict:
    diagnostics = diagnostics or {}
    source = source if isinstance(source, dict) else {}
    return {
        "url": url,
        "domain": domain or _safe_domain(url),
        "reason": reason or "Manual review required",
        "protection": diagnostics.get("protection", ""),
        "status_code": diagnostics.get("status_code"),
        "retry_result": diagnostics.get("retry_result", ""),
        "recommended_action": diagnostics.get("recommended_action") or "Open manually, verify evidence, or replace this source.",
        "source_title": source.get("title", ""),
        "source_type": source.get("source_type", ""),
        "source_tier": source.get("source_tier", ""),
        "candidate_product": product,
    }


def _manual_review_result(url: str, domain: str, duration: float, reason: str, diagnostics: dict = None, source=None) -> dict:
    diagnostics = diagnostics or {}
    return {
        "status": "manual_review",
        "url": url,
        "domain": domain or _safe_domain(url),
        "error": reason or "Manual review required",
        "duration": duration,
        "http_status": diagnostics.get("status_code"),
        "manual_review": _manual_review_item(url, domain, reason, diagnostics, source),
    }


def _build_manual_review_queue(failures: list) -> list:
    queue = []
    seen = set()
    for item in failures:
        review = item.get("manual_review")
        if not review and item.get("status") in ("manual_review", "failed", "error"):
            review = _manual_review_item(
                url=item.get("url", ""),
                domain=item.get("domain", ""),
                reason=item.get("error", "") or item.get("status", "Manual review required"),
                diagnostics={
                    "status_code": item.get("http_status"),
                    "protection": item.get("protection", ""),
                    "retry_result": item.get("status", ""),
                },
            )
        if not review:
            continue
        key = _canonical_url_key(review.get("url", ""))
        if key in seen:
            continue
        seen.add(key)
        review["priority"] = _manual_review_priority(review)
        queue.append(review)
    queue.sort(key=lambda row: row.get("priority", 0), reverse=True)
    return queue[:40]


def _manual_review_priority(row: dict) -> int:
    score = 20
    if row.get("protection") in ("cloudflare", "akamai", "datadome", "captcha"):
        score += 40
    if row.get("protection") == "verification":
        score += 30
    if row.get("source_type") == "marketplace_search":
        score += 10
    if row.get("candidate_product"):
        score += 20
    return score


def _fetch_with_playwright_public_page(url: str):
    """Optional local-only rendering for public JS pages; never used on HF unless explicitly enabled."""
    try:
        from playwright.sync_api import sync_playwright
    except Exception as e:
        logger.warning(f"Playwright unavailable for local power mode: {e}")
        return None

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            response = page.goto(url, wait_until="domcontentloaded", timeout=20000)
            page.wait_for_timeout(1200)
            html_text = page.content()
            status = response.status if response else 200
            browser.close()
            return html_text, status
    except Exception as e:
        logger.warning(f"Local power render failed for {url}: {e}")
        return None


def _scrape_one_url(
    url_info,
    product_name: str,
    config: ScraperConfig,
    q: Queue,
    total: int,
    verification_mode: str = "balanced",
    runtime_mode: str = "public",
) -> dict:
    """Fetch and extract one source. Designed to run inside a worker thread."""
    url = url_info if isinstance(url_info, str) else url_info.get("url", "")
    domain = url_info.get("domain", "") if isinstance(url_info, dict) else _safe_domain(url)
    started = time.time()

    q.put({
        "type": "progress",
        "current": 0,
        "total": total,
        "url": url,
        "domain": domain,
        "status": "fetching",
    })

    stealth = StealthSession(min_delay=0.35, max_delay=1.2)
    extractor = ProductExtractor(config)

    try:
        result = stealth.fetch(url, max_retries=2, timeout=18)
        if not result:
            diagnostics = dict(getattr(stealth, "last_fetch_report", {}) or {})
            if (
                runtime_mode == "local_power"
                and diagnostics.get("protection") == "js_required"
                and os.environ.get("THREADS_INTE_LOCAL_POWER") == "1"
            ):
                rendered = _fetch_with_playwright_public_page(url)
                if rendered:
                    result = rendered
                else:
                    diagnostics["retry_result"] = "local_power_failed"
            if not result:
                return _manual_review_result(
                    url=url,
                    domain=domain,
                    duration=round(time.time() - started, 2),
                    reason=diagnostics.get("block_reason") or "Could not fetch page",
                    diagnostics=diagnostics,
                    source=url_info,
                )

        if isinstance(result, dict):
            return result

        if result:
            html, status_code = result
        else:
            return {
                "status": "failed",
                "url": url,
                "domain": domain,
                "error": "Could not fetch page (blocked or timeout)",
                "duration": round(time.time() - started, 2),
            }
        barrier = classify_fetch_barrier(html, status_code, url)
        if barrier.get("blocked"):
            return _manual_review_result(
                url=url,
                domain=domain,
                duration=round(time.time() - started, 2),
                reason=barrier.get("block_reason") or "Source requires manual review",
                diagnostics={
                    **dict(getattr(stealth, "last_fetch_report", {}) or {}),
                    **barrier,
                    "status_code": status_code,
                },
                source=url_info,
            )

        q.put({
            "type": "progress",
            "current": 0,
            "total": total,
            "url": url,
            "domain": domain,
            "status": "extracting",
        })

        source_type = url_info.get("source_type", "") if isinstance(url_info, dict) else ""
        page_type = classify_page(html, url)
        if source_type == "marketplace_search" or page_type == "listing":
            listing_products = _extract_listing_products(html, url, product_name, limit=5, verification_mode=verification_mode)
            if listing_products:
                for product_dict in listing_products:
                    product_dict.setdefault("custom_fields", {})["http_status"] = status_code
                    product_dict.setdefault("custom_fields", {})["fetch_seconds"] = round(time.time() - started, 2)
                    product_dict.setdefault("custom_fields", {})["source_title"] = url_info.get("title", "") if isinstance(url_info, dict) else ""
                    product_dict.setdefault("custom_fields", {})["search_source"] = url_info.get("source", "") if isinstance(url_info, dict) else ""
                return {
                    "status": "products",
                    "url": url,
                    "domain": domain,
                    "products": listing_products,
                    "duration": round(time.time() - started, 2),
                }
            return {
                "status": "manual_review",
                "url": url,
                "domain": domain,
                "http_status": status_code,
                "duration": round(time.time() - started, 2),
                "content_length": len(html or ""),
                "error": "listing page had no verified product cards",
                "manual_review": _manual_review_item(
                    url=url,
                    domain=domain,
                    reason="Listing/search page had no verified product cards.",
                    diagnostics={"status_code": status_code, "protection": "", "retry_result": "extracted_listing_empty"},
                    source=url_info,
                ),
            }

        product = extractor.extract(html, url)
        if not product or not product.name:
            listing_products = _extract_listing_products(html, url, product_name, limit=3, verification_mode=verification_mode)
            if listing_products:
                return {
                    "status": "products",
                    "url": url,
                    "domain": domain,
                    "products": listing_products,
                    "duration": round(time.time() - started, 2),
                }
            return {
                "status": "no_product",
                "url": url,
                "domain": domain,
                "http_status": status_code,
                "duration": round(time.time() - started, 2),
                "content_length": len(html or ""),
            }

        _annotate_product_quality(product, product_name, verification_mode)
        if not _is_verified_product_candidate(product, product_name, verification_mode):
            reason = "; ".join(product.custom_fields.get("rejection_reasons", [])) or "verification rejected"
            return {
                "status": "manual_review",
                "url": url,
                "domain": domain,
                "http_status": status_code,
                "duration": round(time.time() - started, 2),
                "content_length": len(html or ""),
                "error": reason,
                "manual_review": _manual_review_item(
                    url=url,
                    domain=domain,
                    reason=reason,
                    diagnostics={"status_code": status_code, "protection": "verification", "retry_result": "rejected"},
                    source=url_info,
                    product=product.to_dict(),
                ),
            }
        product.custom_fields["http_status"] = status_code
        product.custom_fields["fetch_seconds"] = round(time.time() - started, 2)
        product.custom_fields["content_length"] = len(html or "")
        product.custom_fields["source_title"] = url_info.get("title", "") if isinstance(url_info, dict) else ""
        product.custom_fields["search_source"] = url_info.get("source", "") if isinstance(url_info, dict) else ""

        return {
            "status": "product",
            "url": url,
            "domain": domain,
            "product": product.to_dict(),
            "duration": round(time.time() - started, 2),
        }

    except Exception as e:
        logger.error(f"Scrape error for {url}: {e}")
        return {
            "status": "error",
            "url": url,
            "domain": domain,
            "error": str(e),
            "duration": round(time.time() - started, 2),
        }
    finally:
        stealth.close()


def _run_scrape_job(job_id: str, urls: list, product_name: str, region_meta: dict = None):
    """Background scraping job with progress reporting."""
    q = progress_queues[job_id]
    config = ScraperConfig(min_confidence=0.15, analyze_sentiment=True)
    all_products = []
    failures = []
    region_meta = region_meta or {}
    verification_mode = _normalize_verification_mode(region_meta.get("verification_mode", "balanced"))
    verification_profile = _verification_profile(verification_mode)
    runtime_mode = _normalize_runtime_mode(region_meta.get("runtime_mode", "public"))
    region = get_region(
        region_meta.get("region", "GLOBAL"),
        region_meta.get("custom_country", ""),
        region_meta.get("custom_currency", ""),
    )

    total = len(urls)
    worker_count = min(6, max(1, total))
    q.put({
        "type": "start",
        "total": total,
        "product_name": product_name,
        "workers": worker_count,
        "region": region,
        "verification_mode": verification_mode,
        "runtime_mode": runtime_mode,
    })

    completed = 0
    with ThreadPoolExecutor(max_workers=worker_count) as executor:
        futures = [
            executor.submit(_scrape_one_url, url_info, product_name, config, q, total, verification_mode, runtime_mode)
            for url_info in urls
        ]

        for future in as_completed(futures):
            completed += 1
            item = future.result()
            status = item.get("status", "error")
            url = item.get("url", "")
            domain = item.get("domain", "")

            q.put({
                "type": "progress",
                "current": completed,
                "total": total,
                "url": url,
                "domain": domain,
                "status": status if status != "product" else "finished",
                "error": item.get("error", ""),
                "duration": item.get("duration"),
            })

            if status in ("product", "products"):
                product_dicts = item.get("products") or [item["product"]]
                all_products.extend(product_dicts)
                best_event_product = max(
                    product_dicts,
                    key=lambda p: p.get("custom_fields", {}).get("trust_score", 0),
                    default={},
                )
                custom = best_event_product.get("custom_fields", {})
                q.put({
                    "type": "product_found",
                    "current": completed,
                    "total": total,
                    "url": url,
                    "product": {
                        "name": best_event_product.get("name", ""),
                        "price": best_event_product.get("price", ""),
                        "currency": best_event_product.get("currency", ""),
                        "brand": best_event_product.get("brand", ""),
                        "availability": best_event_product.get("availability", ""),
                        "rating": best_event_product.get("average_rating"),
                        "review_count": best_event_product.get("review_count", 0),
                        "confidence": round(best_event_product.get("extraction_confidence", 0) * 100),
                        "quality": round(best_event_product.get("quality_score", 0) * 100),
                        "match": round(best_event_product.get("match_score", 0) * 100),
                        "trust": round(custom.get("trust_score", 0) * 100),
                        "count": len(product_dicts),
                        "warnings": best_event_product.get("accuracy_warnings", []),
                        "domain": best_event_product.get("source_domain", ""),
                        "image": best_event_product.get("thumbnail") or (
                            best_event_product.get("images", [""])[0] if best_event_product.get("images") else ""
                        ),
                    }
                })
            else:
                failures.append(item)

    raw_product_count = len(all_products)
    all_products = attach_deal_scores(attach_risk_scores(all_products))
    all_products, display_dedupe = _dedupe_products_for_display(all_products)
    all_products = attach_deal_scores(attach_risk_scores(all_products))
    all_products.sort(
        key=lambda p: (
            p.get("custom_fields", {}).get("trust_score", 0),
            p.get("match_score", 0),
            p.get("quality_score", p.get("extraction_confidence", 0)),
        ),
        reverse=True,
    )
    advanced_summary = _annotate_market_signals(all_products)
    market_summary = _build_market_summary(all_products)
    market_intel = build_market_intel(all_products, region)
    risk_intel = build_risk_intel(all_products)
    manual_review_queue = _build_manual_review_queue(failures)
    market_summary.update(advanced_summary)
    market_summary["manual_review_count"] = len(manual_review_queue)
    market_summary["market_intel_summary"] = market_intel.get("summary", {})
    market_summary["risk_intel_summary"] = risk_intel.get("summary", {})
    market_summary["worker_count"] = worker_count
    market_summary["failure_count"] = len(failures)
    market_summary["failure_reasons"] = dict(Counter(item.get("status", "error") for item in failures))
    market_summary["rejection_reasons"] = dict(Counter(
        item.get("error", "unverified/no product")
        for item in failures
        if item.get("status") in ("no_product", "failed", "error") and item.get("error")
    ).most_common(10))
    market_summary["region"] = region
    market_summary["verification_mode"] = verification_mode
    market_summary["verification_label"] = verification_profile["label"]
    market_summary["runtime_mode"] = runtime_mode
    market_summary["raw_product_count"] = raw_product_count
    market_summary["collapsed_duplicates"] = display_dedupe.get("collapsed", 0)
    market_summary["display_dedupe_groups"] = display_dedupe.get("groups", [])
    market_summary["capability_count"] = len(CAPABILITY_CATALOG)

    # Store results
    scrape_results[job_id] = {
        "product_name": product_name,
        "products": all_products,
        "total_found": len(all_products),
        "total_scraped": total,
        "market_summary": market_summary,
        "market_intel": market_intel,
        "risk_intel": risk_intel,
        "manual_review_queue": manual_review_queue,
        "region": region,
        "verification_mode": verification_mode,
        "runtime_mode": runtime_mode,
        "failures": failures,
        "timestamp": datetime.now().isoformat(),
    }
    _trim_job_store(scrape_results)

    q.put({
        "type": "complete",
        "total_found": len(all_products),
        "total_scraped": len(urls),
    })


def _run_public_demo_triage_job(job_id: str, urls: list, product_name: str, region_meta: dict = None):
    """Hosted-safe triage job that completes without third-party live fetches."""
    q = progress_queues[job_id]
    region_meta = region_meta or {}
    verification_mode = _normalize_verification_mode(region_meta.get("verification_mode", "balanced"))
    verification_profile = _verification_profile(verification_mode)
    region = get_region(
        region_meta.get("region", "GLOBAL"),
        region_meta.get("custom_country", ""),
        region_meta.get("custom_currency", ""),
    )
    total = len(urls)
    q.put({
        "type": "start",
        "total": total,
        "product_name": product_name,
        "workers": 1,
        "region": region,
        "verification_mode": verification_mode,
        "runtime_mode": "public_demo",
    })

    failures = []
    source_comparison = []
    started = time.time()
    for index, source in enumerate(urls, start=1):
        url = source.get("url", "")
        domain = source.get("domain") or _safe_domain(url)
        diagnostics = {
            "protection": "hosted_safe_mode",
            "retry_result": "not_fetched_public_demo",
            "recommended_action": (
                "Open manually for evidence review, or run local power mode for authorized live verification."
            ),
        }
        reason = "Hosted public demo: queued for manual verification instead of live third-party fetch."
        item = _manual_review_result(
            url=url,
            domain=domain,
            duration=round(time.time() - started, 2),
            reason=reason,
            diagnostics=diagnostics,
            source=source,
        )
        item["status"] = "manual_review"
        item["source_title"] = source.get("title", "")
        item["source_tier"] = source.get("source_tier", "")
        failures.append(item)
        source_comparison.append({
            "domain": domain,
            "source": source.get("source", "Catalog"),
            "country": source.get("country", ""),
            "region_match": source.get("region_match", ""),
            "source_tier": source.get("source_tier", ""),
            "local_confidence": source.get("local_confidence", 0),
            "scrape_ready": source.get("scrape_ready", True),
            "status": "manual_review",
        })
        q.put({
            "type": "progress",
            "current": index,
            "total": total,
            "url": url,
            "domain": domain,
            "status": "manual_review",
            "error": "public demo triage",
            "duration": item["duration"],
        })
        time.sleep(0.015)

    manual_review_queue = _build_manual_review_queue(failures)
    local_count = sum(1 for source in urls if source.get("region_match") == "local")
    discovery_count = sum(1 for source in urls if source.get("scrape_ready") is False)
    market_summary = {
        "total_products": 0,
        "manual_review_count": len(manual_review_queue),
        "worker_count": 1,
        "failure_count": len(failures),
        "failure_reasons": {"manual_review": len(failures)},
        "rejection_reasons": {"public demo triage": len(failures)},
        "region": region,
        "verification_mode": verification_mode,
        "verification_label": verification_profile["label"],
        "runtime_mode": "public_demo",
        "raw_product_count": 0,
        "collapsed_duplicates": 0,
        "display_dedupe_groups": [],
        "capability_count": len(CAPABILITY_CATALOG),
        "triage_source_count": total,
        "local_source_count": local_count,
        "discovery_source_count": discovery_count,
        "hosted_safe_mode": True,
    }
    market_intel = {
        "summary": {
            "source_count": total,
            "manual_review_count": len(manual_review_queue),
            "local_source_count": local_count,
            "discovery_source_count": discovery_count,
            "runtime_mode": "public_demo",
        },
        "source_comparison": source_comparison[:60],
        "best_deal": None,
        "price_bands": [],
    }
    risk_intel = {
        "summary": {
            "review_count": len(manual_review_queue),
            "high_risk_count": 0,
            "runtime_mode": "public_demo",
        },
        "highest_risk": [],
    }
    scrape_results[job_id] = {
        "product_name": product_name,
        "products": [],
        "total_found": 0,
        "total_scraped": total,
        "market_summary": market_summary,
        "market_intel": market_intel,
        "risk_intel": risk_intel,
        "manual_review_queue": manual_review_queue,
        "region": region,
        "verification_mode": verification_mode,
        "runtime_mode": "public_demo",
        "failures": failures,
        "timestamp": datetime.now().isoformat(),
    }
    _trim_job_store(scrape_results)
    q.put({
        "type": "complete",
        "total_found": 0,
        "total_scraped": total,
    })


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    host = os.environ.get("HOST", "127.0.0.1")
    print("\n" + "=" * 60)
    print("   Threads Inte")
    print(f"   Open your browser at: http://{host}:{port}")
    print("=" * 60 + "\n")
    app.run(debug=False, host=host, port=port, threaded=True)
