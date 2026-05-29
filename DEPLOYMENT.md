# Threads Inte Free Deployment

## Preflight

Run these before publishing:

```powershell
python -m compileall -q app.py smart_scraper
node --check static\js\app.js
python -m flask --app app run --host 127.0.0.1 --port 5001
```

Open `http://127.0.0.1:5001/healthz` and confirm `"ok": true`.

## Best Free Option: Hugging Face Spaces

This is the easiest no-domain/no-paid-server route. Hugging Face gives the app a public URL like:

```text
https://YOUR-USERNAME-threads-inte.hf.space
```

Steps:

1. Create a free Hugging Face account.
2. Create a new Space.
3. Choose **Docker** as the Space SDK.
4. Set visibility to Public or Private.
5. Upload this project or connect the GitHub repo.
6. Hugging Face will build from `Dockerfile`.
7. After the build finishes, open the generated `.hf.space` URL.
8. Check `/healthz`.

The included `Dockerfile` exposes port `7860`, which is the normal Spaces web port.

## Second Free Option: Koyeb

Koyeb offers one free Web Service instance. It is weaker than Hugging Face Spaces, so use the **Quick** OSINT profile for public demos.

Start command:

```bash
gunicorn --bind 0.0.0.0:$PORT --workers 1 --threads 8 --timeout 300 app:app
```

Build command:

```bash
pip install -r requirements.txt
```

## Files To Commit

Commit the app code, `smart_scraper/`, `templates/`, `static/`, `maigret-0.6.1/maigret-0.6.1/`, and `sherlock-0.16.0/sherlock-0.16.0/`.

Do not commit:

- `.venv/`
- `scratch/`
- `scraped_data/`
- `maigret_standalone.exe`
- `*.zip`

Those are already covered by `.gitignore`.

## Render Free

Render also has a free web service option, but free services spin down after inactivity. It works for demos, but users may wait during cold starts.

- Build command: `pip install -r requirements.txt`
- Start command: `gunicorn --bind 0.0.0.0:$PORT --workers 1 --threads 8 --timeout 300 app:app`
- Python version: `.python-version` pins `3.11.11`
- Environment variable: set `SECRET_KEY` to a long random value

Keep `--workers 1`. Threads Inte currently stores live job progress in memory, so multiple workers would split `/api/progress` and `/api/results` across different processes.

## Not Recommended For This App

- PythonAnywhere free: outbound internet is allowlist-restricted, so scraping/OSINT across many sites will fail.
- Vercel/Netlify free: great for static/serverless apps, not a good fit for long-running Flask SSE jobs.

## Public Safety Notes

Threads Inte blocks localhost/private-network scrape targets to reduce SSRF risk. OSINT is limited to public username checks, capped usernames, and does not expose proxy, Tor, CAPTCHA bypass, exploit, credentialed access, or private-data extraction controls.

For a real public launch, put the app behind login or at least a private beta link before sharing widely.
