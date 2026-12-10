# Deployment guide

The app is two stateless-looking services, but the **backend keeps jobs in
memory and on local disk**. Run exactly one backend process per instance and
route a user's requests to the same instance (or run a single instance).

## Option A — Docker Compose (single host)

> The Dockerfiles were written for this project but were not built on the
> development machine (Docker was not installed there). Build and smoke-test
> them before relying on them.

```bash
export PUBLIC_SITE_URL=https://convert.example.com      # used for CORS
export PUBLIC_API_URL=https://api.convert.example.com   # baked into the frontend build
docker compose build          # add --build-arg INSTALL_CALIBRE=true for eBooks
docker compose up -d
curl -s localhost:8000/api/capabilities | head -c 400   # check detected engines
```

The backend image installs FFmpeg, LibreOffice (Writer/Calc/Impress),
Tesseract (English) and p7zip. Calibre is optional (`INSTALL_CALIBRE=true`,
adds ~1 GB). `/tmp` is a tmpfs volume so job files never touch persistent disk;
size it to at least `max_concurrent_jobs × (max upload + max output)`.

## Option B — Linux VM without Docker

```bash
sudo apt install python3.12-venv ffmpeg libreoffice-writer libreoffice-calc \
  libreoffice-impress tesseract-ocr tesseract-ocr-eng p7zip-full fonts-dejavu fonts-liberation
cd backend && python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
FC_ENVIRONMENT=production FC_CORS_ORIGINS=https://convert.example.com \
  .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1 --proxy-headers

cd frontend && npm ci && NEXT_PUBLIC_API_URL=https://api.convert.example.com npm run build
node .next/standalone/server.js     # after copying .next/static and public into .next/standalone
```

Run both under systemd (or similar) with a dedicated unprivileged user.

## Reverse proxy and HTTPS

Terminate TLS in a reverse proxy (Caddy, nginx, a cloud load balancer). Required
settings:

* **Request body limit** above the app limit: the backend accepts up to
  `max(FC_MAX_UPLOAD_MB, FC_MAX_ARCHIVE_INPUT_TOTAL_MB) + 2` MB per request
  (202 MB with defaults). nginx: `client_max_body_size 210m;`
* **Timeouts**: uploads of 100 MB on slow links and downloads need generous
  read/send timeouts (e.g. 300 s). Conversions themselves are asynchronous.
* **Buffering**: disable request buffering for the API if possible
  (`proxy_request_buffering off;`) so upload progress is real.
* If the proxy sets `X-Forwarded-For`, set `FC_TRUST_PROXY_HEADERS=true` so
  rate limiting sees client IPs (only when the backend is not directly reachable).

Example Caddyfile:

```
convert.example.com {
    reverse_proxy 127.0.0.1:3000
}
api.convert.example.com {
    request_body { max_size 210MB }
    reverse_proxy 127.0.0.1:8000
}
```

## Production checklist

* `FC_ENVIRONMENT=production` — disables `/api/docs`, enables HSTS.
* `FC_CORS_ORIGINS` = the exact public frontend origin(s).
* `NEXT_PUBLIC_API_URL` = the public backend URL (build-time value).
* Adjust `FC_MAX_CONCURRENT_JOBS` to CPU/RAM (LibreOffice and FFmpeg are heavy;
  ~1 job per 2 CPU cores and 1–2 GB RAM is a safe start).
* Restrict outbound network access of the backend host/container: converters
  never need the internet, and this blocks document-embedded remote fetches.
* Keep `FC_TEMP_DIR` on local (ideally tmpfs) storage that is not backed up.
* Monitor `GET /api/health`; logs go to stdout and contain job references and
  error codes, never file contents.
* Advertising: set `NEXT_PUBLIC_ADS_PROVIDER=adsense`,
  `NEXT_PUBLIC_ADSENSE_CLIENT=ca-pub-…` and slot ids at build time, and add a
  consent banner/CMP where required by law. Leave unset to ship without ads.

## Scaling

Horizontal scaling needs sticky routing by job id (or a shared job store,
which Version 1 deliberately does not include). The simplest path is a larger
single instance with a higher `FC_MAX_CONCURRENT_JOBS`.
