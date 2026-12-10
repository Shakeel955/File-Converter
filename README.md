# Online File Converter & Editor

A free, guest-only web application to convert documents, images, audio, video,
spreadsheets, presentations, archives and eBooks, and to add/replace text on
images and PDFs. No login, no database, no payments: files live in isolated
temporary folders and are deleted automatically.

| Part | Stack |
|---|---|
| Frontend | Next.js 16 (App Router) · TypeScript · Tailwind CSS 4 · lucide-react |
| Backend | Python 3.12 · FastAPI · Pillow · PyMuPDF · pdf2docx · openpyxl |
| Engines | FFmpeg · LibreOffice · Tesseract (optional) · 7-Zip (optional) · Calibre (optional) |

```
backend/            FastAPI app (app/), tests (tests/), scripts/gen_matrix.py
frontend/           Next.js app (src/), unit tests (tests/unit), e2e tests (tests/e2e)
docs/               CONVERSION_MATRIX.md, DEPLOYMENT.md, KNOWN_LIMITATIONS.md
docker-compose.yml  Two-container stack (backend + frontend)
dev.ps1             Starts both dev servers on Windows
```

## How it works

* The backend keeps a **capability registry** (`backend/app/registry.py`). At
  start-up it detects which engines are installed and exposes only working
  operations through `GET /api/capabilities`. The UI is built from that list, so
  a missing engine hides its tools instead of failing later.
* Each upload becomes a **job** with a random 32-character id and its own folder
  `<temp>/fileconverter-jobs/<id>/{input,output,work}`. Jobs are tracked in
  memory (no database), run in an isolated worker subprocess with a timeout, and
  report real progress where the engine provides it.
* Results are deleted ~2 minutes after download, or after 60 minutes at most
  (both configurable). Leftover folders are purged on start-up.
* Security: extension + magic-byte validation, executable rejection, 100 MB
  per-file limit, ZIP-slip / symlink / bomb protection, subprocess argument
  arrays (no shell), per-job LibreOffice profiles, sanitized filenames, safe
  error messages, rate limiting, security headers.

## Setup on Windows

### 1. Prerequisites

```powershell
winget install Python.Python.3.12
winget install OpenJS.NodeJS.LTS
# Conversion engines (each enables a group of tools)
winget install Gyan.FFmpeg                       # audio / video
winget install TheDocumentFoundation.LibreOffice # Word / Excel / PowerPoint / ODF
winget install 7zip.7zip                         # 7z extraction and creation
winget install UB-Mannheim.TesseractOCR          # optional: OCR
winget install calibre.calibre                   # optional: EPUB / MOBI
```

Open a **new** terminal afterwards so PATH changes apply. Engines installed in
their default folders are found automatically; otherwise set the `FC_*_PATH`
variables in `backend/.env` (see `backend/.env.example`).

### 2. Backend

```powershell
cd backend
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
copy .env.example .env          # optional, defaults work for local use
```

### 3. Frontend

```powershell
cd frontend
npm install
copy .env.example .env.local    # NEXT_PUBLIC_API_URL=http://localhost:8000
```

## Running

```powershell
.\dev.ps1            # opens two windows: backend :8000, frontend :3000
```

or manually:

```powershell
# terminal 1
cd backend;  .venv\Scripts\python -m uvicorn app.main:app --reload --port 8000
# terminal 2
cd frontend; npm run dev
```

Open http://localhost:3000. API docs (non-production): http://localhost:8000/api/docs.
`GET /api/health` and `GET /api/capabilities` show service status and the
detected engines.

## Testing

```powershell
# Backend: unit + API + security + full conversion matrix (~10 min)
cd backend
.venv\Scripts\python -m pytest
.venv\Scripts\python -m pytest -m "not slow"     # quick subset
.venv\Scripts\python -m ruff check .
.venv\Scripts\python -m mypy app

# Frontend
cd frontend
npm run lint
npm run typecheck
npm test                 # vitest unit tests
npm run build

# End-to-end + responsive (mobile 412px, tablet 820px, desktop 1440px).
# Start the backend on :8000 and `npm run build; npm start` (or dev) on :3000 first.
npx playwright install chromium
npm run test:e2e
```

Test fixtures for every format are generated on the fly
(`backend/tests/fixtures.py`, also runnable as
`.venv\Scripts\python -m tests.fixtures <dir>`). Tests for engines that are not
installed are skipped and reported.

Regenerate the supported-pairs document after changing the registry:
`cd backend; .venv\Scripts\python -m scripts.gen_matrix`.

## Configuration

Backend variables use the `FC_` prefix (full list in `backend/.env.example`):
`FC_MAX_UPLOAD_MB` (100), `FC_RETENTION_MINUTES` (60),
`FC_DELETE_AFTER_DOWNLOAD_SECONDS` (120), `FC_MAX_CONCURRENT_JOBS` (2),
`FC_CORS_ORIGINS`, `FC_TEMP_DIR`, timeouts, tool paths, `FC_ENABLE_RAR`.

Video tools are limited to everyday conversions (MOV/MKV/AVI/WEBM → MP4,
MP4 → MP3) plus **Add auto captions**. Set `FC_ALL_VIDEO_TOOLS=true` to show
the full video set again.

### Auto captions (optional, offline AI)

Captions use [faster-whisper](https://github.com/SYSTRAN/faster-whisper) on
the CPU. Install the library and a model **outside** the venv (here on D:):

```powershell
cd backend
.venv\Scripts\python -m pip install --target D:\FileConverter\python-libs faster-whisper
.venv\Scripts\python -c "from huggingface_hub import snapshot_download as d; d('Systran/faster-whisper-base', cache_dir=r'D:\FileConverter\whisper-models')"
```

Then in `backend/.env`:

```
FC_WHISPER_LIBS_DIR=D:\FileConverter\python-libs
FC_WHISPER_MODEL_DIR=D:\FileConverter\whisper-models
FC_WHISPER_MODEL=base     # "small" is more accurate but needs ~1 GB free RAM
```

The tool outputs an MP4 with burned-in captions plus an `.srt` file (or only
the `.srt`). Language can be auto-detected or chosen (English, Urdu, Hindi,
Arabic, …). The tool is hidden automatically when Whisper is not configured.

Frontend variables (`frontend/.env.example`): `NEXT_PUBLIC_API_URL`,
`NEXT_PUBLIC_SITE_NAME`, and advertising settings. Ads are **off** unless
`NEXT_PUBLIC_ADS_PROVIDER=adsense` and a publisher id are set; no ad script is
loaded otherwise. `NEXT_PUBLIC_ADS_PLACEHOLDERS=true` shows labelled grey boxes
in development. Ad slots: side rails (160×600), banner (728×90 / mobile
320×50), inline (responsive) and tool-page sidebar (300×250).

Dark mode is optional: light is the default, the sun/moon button in the header
switches it and the choice is remembered in the browser.

## Troubleshooting

| Symptom | Fix |
|---|---|
| UI says “Could not reach the conversion service” | Backend not running, or `NEXT_PUBLIC_API_URL` wrong, or the frontend origin is missing from `FC_CORS_ORIGINS`. Restart `npm run dev` after editing `.env.local`. |
| Office / audio / video tools missing | Engine not detected. Check `GET /api/capabilities` → `tools`; install it or set `FC_SOFFICE_PATH`, `FC_FFMPEG_PATH`, … and restart the backend. |
| Office conversions time out on the first run | LibreOffice initialises its profile on first use; retry, or raise `FC_TIMEOUT_OFFICE_SECONDS`. |
| OCR tools missing | Install Tesseract and the `eng` language data (`FC_TESSERACT_LANG`). |
| RAR tools missing | Disabled by default (`FC_ENABLE_RAR=true` to enable; requires a 7-Zip build with RAR support). |
| `python` opens the Microsoft Store | Use `py -3.12` or the full path; disable the App Execution Alias. |
| Port already in use | `Get-NetTCPConnection -LocalPort 8000` to find the process, or use another port and update `NEXT_PUBLIC_API_URL`. |

See [docs/KNOWN_LIMITATIONS.md](docs/KNOWN_LIMITATIONS.md) and
[docs/DEPLOYMENT.md](docs/DEPLOYMENT.md).
