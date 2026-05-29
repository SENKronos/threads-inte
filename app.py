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
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
from difflib import SequenceMatcher
from datetime import datetime
from queue import Queue
from urllib.parse import urlparse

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
from smart_scraper.anti_bot import StealthSession
from smart_scraper.extractor import ProductExtractor
from smart_scraper.exporter import DataExporter
from smart_scraper.intelligence import (
    classify_page,
    analyze_sentiment_score,
    unsupervised_listing_extractor,
    normalize_price,
)
from smart_scraper.source_intelligence import (
    build_marketplace_sources,
    build_regional_queries,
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

MAIGRET_EXE = os.path.abspath("maigret_standalone.exe")
MAIGRET_SOURCE = os.path.abspath(os.path.join("maigret-0.6.1", "maigret-0.6.1"))
SHERLOCK_SOURCE = os.path.abspath(os.path.join("sherlock-0.16.0", "sherlock-0.16.0"))
SHERLOCK_DATA = os.path.join(SHERLOCK_SOURCE, "sherlock_project", "resources", "data.json")
OSINT_REPORT_ROOT = os.path.abspath(os.path.join("scratch", "osint_reports"))
MAX_SCRAPE_URLS = 60
MAX_STORED_JOBS = 40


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
        engine = ProductSearchEngine()
        discovered = []
        query_variants = build_regional_queries(product_name, region_code, custom_country, custom_currency)
        for query_variant in query_variants[:3]:
            discovered.extend(engine.search(query_variant, max_results=max(6, max_results // 3)))
        engine.close()
        targeted = build_marketplace_sources(
            product_name,
            limit=24,
            region_code=region_code,
            custom_country=custom_country,
            custom_currency=custom_currency,
        )
        results = rank_sources(product_name, targeted + discovered, max_results=max_results)
        return jsonify({
            "results": results,
            "count": len(results),
            "region": get_region(region_code, custom_country, custom_currency),
            "query_variants": query_variants,
        })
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
    }

    if not urls:
        return jsonify({"error": "No valid public HTTP/HTTPS URLs provided"}), 400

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


@app.route("/api/osint/start", methods=["POST"])
def api_osint_start():
    """Start an authorized username OSINT investigation."""
    data = request.get_json(silent=True) or {}
    usernames = _normalize_osint_usernames(data.get("usernames", ""))
    if not usernames:
        return jsonify({"error": "Enter one to three public usernames or handles."}), 400

    if not data.get("authorized", False):
        return jsonify({"error": "Confirm that this is authorized public OSINT research."}), 400

    profile = data.get("profile", "balanced")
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


def _safe_domain(url: str) -> str:
    try:
        return urlparse(url).netloc.lower().lstrip("www.")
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
        if not url or url in seen or source.get("scrape_ready") is False:
            continue
        if not _is_public_http_url(url):
            continue
        source["url"] = url
        normalized.append(source)
        seen.add(url)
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
    "quick": {"top_sites": 50, "timeout": 8, "connections": 12, "sherlock_sites": 18},
    "balanced": {"top_sites": 150, "timeout": 12, "connections": 18, "sherlock_sites": 48},
    "deep": {"top_sites": 400, "timeout": 16, "connections": 24, "sherlock_sites": 120},
}
OSINT_ENGINE_ALIASES = {
    "maigret": "maigret",
    "sherlock": "sherlock",
}
SHERLOCK_PRIORITY_SITES = [
    "GitHub", "GitLab", "BitBucket", "Gitea", "Gitee", "Twitter", "Instagram",
    "Reddit", "YouTube", "LinkedIn", "Telegram", "Medium", "Bluesky",
    "HackerNews", "HackerOne", "HackerRank", "HackerEarth", "BugCrowd",
    "Keybase", "Patreon", "Snapchat", "VK", "Steamid", "Pinterest", "Steam",
    "Flickr", "Vimeo", "SoundCloud", "Spotify", "Bandcamp", "DeviantART",
    "ArtStation", "Behance", "Dribbble", "Kaggle", "Docker Hub", "NPM",
    "PyPI", "Replit.com", "Codeberg", "BuyMeACoffee", "ProductHunt",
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

    return {
        "summary": {
            "claimed": claimed,
            "data_points": data_points,
            "sites_scanned": sites_scanned,
            "country_counts": dict(countries.most_common(10)),
            "tag_counts": dict(categories.most_common(12)),
            "engine_counts": dict(engine_counts),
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

        merged.append({
            "username": username,
            "claimed_count": len(findings),
            "site_count": scanned or len(findings),
            "data_point_count": sum(item.get("data_point_count", 0) for item in findings),
            "country_counts": dict(country_counts.most_common(8)),
            "tag_counts": dict(tag_counts.most_common(10)),
            "engine_counts": dict(engine_counts),
            "findings": findings,
        })
    return merged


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
            if len(part) >= 2 and part not in STOPWORDS:
                normalized.add(part)
    return normalized


def _score_product_match(query: str, product: ProductData) -> float:
    """Score how closely the extracted item appears to match the user's query."""
    if not query:
        return 0.0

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
            best_token_score = max(best_token_score, (jaccard * 0.45) + (coverage * 0.55))

    sku_bonus = 0.0
    if product.sku and product.sku.lower() in query.lower():
        sku_bonus = 0.15

    return round(min(1.0, max(best_sequence, best_token_score) + sku_bonus), 3)


def _annotate_product_quality(product: ProductData, query: str):
    """Attach match and trust signals before returning data to the GUI."""
    product.match_score = _score_product_match(query, product)

    if query and product.match_score < 0.32:
        product.accuracy_warnings.append("Low match to requested product name")
    elif query and product.match_score < 0.55:
        product.accuracy_warnings.append("Partial match to requested product name")

    data_quality = product.quality_score or product.extraction_confidence or product.completeness_score()
    trust_score = (data_quality * 0.55) + (product.match_score * 0.45)
    if query and product.match_score < 0.32:
        trust_score -= 0.18
    elif query and product.match_score < 0.55:
        trust_score -= 0.08
    trust_score = round(max(0.0, min(1.0, trust_score)), 3)
    product.custom_fields["trust_score"] = trust_score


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

    summary = {
        "price_min": min(prices) if prices else None,
        "price_max": max(prices) if prices else None,
        "price_avg": round(sum(prices) / len(prices), 2) if prices else None,
        "avg_quality": round(sum(qualities) / len(qualities), 3) if qualities else 0,
        "avg_match": round(sum(matches) / len(matches), 3) if matches else 0,
        "avg_trust": round(sum(trust_scores) / len(trust_scores), 3) if trust_scores else 0,
        "strong_results": sum(1 for score in trust_scores if score >= 0.7),
        "warning_count": sum(len(p.get("accuracy_warnings", [])) for p in products),
    }
    return summary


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

        if trust >= 0.78 and match >= 0.68 and quality >= 0.68 and not is_outlier:
            custom["correctness_verdict"] = "verified"
        elif trust >= 0.58 and match >= 0.45:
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


def _extract_listing_products(html: str, url: str, product_name: str, limit: int = 5) -> list:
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
        _annotate_product_quality(product, product_name)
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


def _scrape_one_url(url_info, product_name: str, config: ScraperConfig, q: Queue, total: int) -> dict:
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
            return {
                "status": "failed",
                "url": url,
                "domain": domain,
                "error": "Could not fetch page (blocked or timeout)",
                "duration": round(time.time() - started, 2),
            }

        html, status_code = result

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
            listing_products = _extract_listing_products(html, url, product_name, limit=5)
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

        product = extractor.extract(html, url)
        if not product or not product.name:
            listing_products = _extract_listing_products(html, url, product_name, limit=3)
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

        _annotate_product_quality(product, product_name)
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
    })

    completed = 0
    with ThreadPoolExecutor(max_workers=worker_count) as executor:
        futures = [
            executor.submit(_scrape_one_url, url_info, product_name, config, q, total)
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
    market_summary.update(advanced_summary)
    market_summary["worker_count"] = worker_count
    market_summary["failure_count"] = len(failures)
    market_summary["failure_reasons"] = dict(Counter(item.get("status", "error") for item in failures))
    market_summary["region"] = region

    # Store results
    scrape_results[job_id] = {
        "product_name": product_name,
        "products": all_products,
        "total_found": len(all_products),
        "total_scraped": total,
        "market_summary": market_summary,
        "region": region,
        "failures": failures,
        "timestamp": datetime.now().isoformat(),
    }
    _trim_job_store(scrape_results)

    q.put({
        "type": "complete",
        "total_found": len(all_products),
        "total_scraped": len(urls),
    })


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    host = os.environ.get("HOST", "127.0.0.1")
    print("\n" + "=" * 60)
    print("   Threads Inte")
    print(f"   Open your browser at: http://{host}:{port}")
    print("=" * 60 + "\n")
    app.run(debug=False, host=host, port=port, threaded=True)
