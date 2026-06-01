# Free Public Deployment

Threads Inte now has a lightweight public-demo profile for free hosts. It keeps
the UI, regional catalog, strict country source intelligence, exports, and
manual-review diagnostics online without running live third-party scraping or
OSINT probes from the host.

This is intentional: free public hosts commonly suspend apps that generate
high-volume outbound requests. Use local mode for live authorized research.

## Best Free Targets

### Render

Render is the easiest first try because this repo includes `render.yaml`.

1. Push this repository to GitHub.
2. Open Render and choose **New + > Blueprint**.
3. Connect the GitHub repository.
4. Render should detect `render.yaml`.
5. Confirm the service uses:
   - Runtime: Docker
   - Plan: Free
   - Dockerfile: `Dockerfile.public`
   - Health check path: `/healthz`
6. Deploy.

Expected public behavior:

- `/healthz` returns `ok: true`.
- `/api/search` works with strict region catalog results.
- `/api/scrape` and `/api/osint/start` return manual-review responses in public demo mode.

### Koyeb

Koyeb also has a free web service instance.

1. Push this repository to GitHub.
2. Create a new Koyeb Web Service from the GitHub repo.
3. Select Dockerfile deployment.
4. Set Dockerfile path to `Dockerfile.public`.
5. Set port to `7860`.
6. Add environment variables:
   - `THREADS_INTE_PUBLIC_DEMO=1`
   - `THREADS_INTE_ALLOW_EXTERNAL_FETCH=0`
7. Deploy.

## Local Power Mode

Run the full local mode on your own machine:

```powershell
$env:THREADS_INTE_ALLOW_EXTERNAL_FETCH="1"
$env:THREADS_INTE_LOCAL_POWER="1"
python app.py
```

Public hosts should stay in demo mode unless you have explicit permission from
the platform and from the sites you are accessing.
