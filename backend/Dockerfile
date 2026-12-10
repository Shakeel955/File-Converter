# Backend: FastAPI + conversion engines.
FROM python:3.12-slim

ARG INSTALL_CALIBRE=false
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    FC_ENVIRONMENT=production \
    FC_TEMP_DIR=/tmp/fileconverter-jobs

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      ffmpeg \
      libreoffice-writer libreoffice-calc libreoffice-impress \
      tesseract-ocr tesseract-ocr-eng \
      p7zip-full \
      fonts-dejavu fonts-liberation \
 && if [ "$INSTALL_CALIBRE" = "true" ]; then apt-get install -y --no-install-recommends calibre; fi \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY app ./app

RUN useradd --create-home --uid 10001 appuser && mkdir -p /tmp/fileconverter-jobs && chown appuser /tmp/fileconverter-jobs
USER appuser

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s CMD python -c "import urllib.request;urllib.request.urlopen('http://127.0.0.1:8000/api/health')"
# Jobs are tracked in memory: run exactly ONE worker process per instance.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--proxy-headers"]
