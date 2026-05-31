# Threads Inte - AI Project Handoff

Public app:
https://huggingface.co/spaces/GGHJK/threads-inte

## One-Line Summary

Threads Inte is a Flask-based cyber research console that combines public product/source intelligence with public username OSINT workflows in one cinematic web UI.

## What The Tool Does

Threads Inte has two main modes:

1. Product / Tool Intel
   - Searches for product or tool information across public web sources.
   - Supports region-aware and country-aware searching.
   - Accepts custom public HTTP/HTTPS URLs for scraping.
   - Extracts structured product intelligence such as title, price, currency, source URL, availability signals, metadata, confidence, and raw evidence.
   - Provides live progress updates, result cards, report/export controls, and a Clear All reset flow.

2. Identity OSINT
   - Runs public username checks using Maigret-inspired and Sherlock-inspired workflows.
   - Lets the user select engines.
   - Merges and deduplicates findings into a fused OSINT result set.
   - Provides progress streaming, report links, source counts, and analyst-friendly status output.

The application is designed for responsible public-information research, cybersecurity learning, market intelligence, and analyst workflows. It is not designed for private access, exploitation, credential theft, account takeover, stealth, or intrusion.

## Current Public Deployment

Platform:
Hugging Face Spaces

SDK:
Docker

Port:
7860

Primary entrypoint:
app.py

Runtime command:
gunicorn --bind 0.0.0.0:${PORT:-7860} --workers 1 --threads 8 --timeout 300 app:app

## Main Files And Folders

Core backend:
- app.py
  - Flask app.
  - Product search/scrape APIs.
  - OSINT job APIs.
  - Server-sent event progress streams.
  - Export and report routes.
  - Clear All server state reset.
  - Health check endpoint.

Product intelligence package:
- smart_scraper/config.py
- smart_scraper/source_intelligence.py
- smart_scraper/search_engine.py
- smart_scraper/crawler.py
- smart_scraper/extractor.py
- smart_scraper/intelligence.py
- smart_scraper/engine.py
- smart_scraper/exporter.py
- smart_scraper/models.py
- smart_scraper/anti_bot.py

Frontend:
- templates/index.html
  - Main single-page interface.
- static/js/app.js
  - Frontend state, requests, live streams, rendering, Clear All, themes, tabs.
- static/css/style.css
  - Cinematic cyber lab UI, animations, themes, responsive layout.

Bundled public OSINT engines:
- maigret-0.6.1/maigret-0.6.1/
- sherlock-0.16.0/sherlock-0.16.0/

Deployment:
- Dockerfile
- requirements.txt
- README.md
- DEPLOYMENT.md
- .dockerignore
- .gitignore
- .python-version
- Procfile

## Important API Routes

Page and health:
- GET /
- GET /healthz

Product intelligence:
- POST /api/search
- POST /api/scrape
- GET /api/progress/<job_id>
- GET /api/results/<job_id>
- POST /api/export/<job_id>

Shared state:
- POST /api/clear

Identity OSINT:
- POST /api/osint/start
- GET /api/osint/progress/<job_id>
- GET /api/osint/results/<job_id>
- GET /api/osint/report/<job_id>/<filename>

## Safety And Abuse-Prevention Boundaries

Current intended boundaries:
- Public information only.
- Public product pages and public username profiles only.
- No private network scraping.
- No localhost scraping.
- No credentials.
- No exploit modules.
- No malware.
- No proxy/Tor/CAPTCHA-bypass control surface.
- No account takeover or private-data extraction features.

The backend validates scrape URLs and blocks private/local targets to reduce SSRF risk. Public deployment should still be treated carefully because scraping and OSINT jobs can consume resources and may be restricted by target-site terms.

## Known Design Choices

- The app uses one Gunicorn worker because live job progress is stored in memory. Multiple workers could split job progress/results between processes.
- Progress is streamed to the browser through server-sent events.
- Hugging Face Spaces rejected binary assets, so the deployed UI uses CSS/HTML animated background effects instead of a local MP4.
- Maigret and Sherlock are bundled as source folders so the app can run without relying on broken local standalone executables.

## How To Run Locally

PowerShell:

```powershell
cd "D:\SLT(ACT)\MYTOOLS\Training ground2\release_threads_inte"
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
python -m flask --app app run --host 127.0.0.1 --port 5001
```

Open:
http://127.0.0.1:5001

Health check:
http://127.0.0.1:5001/healthz

## Useful Review Requests For Another AI

Suggested prompt:

```text
Review this project as a senior Python/Flask engineer and frontend UX engineer.
Focus on correctness, deployment reliability, security boundaries, scraping robustness,
OSINT result quality, maintainability, and UI polish. Do not add offensive, intrusive,
or credential-based cyber capabilities. Keep the tool limited to public information
research and responsible analysis.
```

Suggested improvement focus:
- Find backend bugs or route edge cases.
- Improve product extraction accuracy.
- Improve result confidence scoring.
- Improve public deployment stability on free hosting.
- Improve UI accessibility, mobile layout, and loading/error states.
- Suggest tests for product scraping and OSINT job progress.
- Suggest rate limits, job limits, and better resource controls for public use.

## What To Attach To Another AI

For a quick overview:
- AI_HANDOFF.md
- README.md
- DEPLOYMENT.md
- Public app URL

For a serious code review:
- app.py
- requirements.txt
- Dockerfile
- templates/index.html
- static/js/app.js
- static/css/style.css
- smart_scraper/ folder
- README.md
- DEPLOYMENT.md
- AI_HANDOFF.md

For full source access:
- Attach the full release_threads_inte folder, excluding:
  - .git/
  - .venv/
  - __pycache__/
  - scratch/
  - scraped_data/
  - any .env file
  - any token, password, cookie, or browser profile data

## Current Status

The app has been deployed publicly on Hugging Face Spaces and reached the Running state.
