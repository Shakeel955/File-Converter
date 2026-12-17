"""Health, capabilities and conversion job endpoints."""

from __future__ import annotations

import asyncio
import json
import time
import zipfile
from typing import Any

from fastapi import APIRouter, Query, Request
from fastapi.responses import FileResponse, JSONResponse
from starlette.background import BackgroundTask
from starlette.datastructures import UploadFile

from ..errors import AppError
from ..formats import CATEGORIES, FORMATS, format_from_filename
from ..jobs import Job
from ..registry import OPERATIONS, get_operation, operation_to_dict
from ..storage import remove_tree, sanitize_filename
from ..uploads import store_upload
from .deps import enforce_rate_limit, ensure_available, form_str, state

router = APIRouter(prefix="/api")

NO_STORE = {"Cache-Control": "no-store"}


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/capabilities")
async def capabilities(request: Request) -> JSONResponse:
    st = state(request)
    tools = await asyncio.to_thread(st.tools.get)
    s = st.settings
    ops = [operation_to_dict(op, tools) for op in OPERATIONS.values() if op.kind != "internal"]
    ocr_ok = tools.get("tesseract") is not None and tools["tesseract"].available
    payload: dict[str, Any] = {
        "limits": {
            "max_upload_bytes": s.max_upload_bytes,
            "max_batch_files": s.max_batch_files,
            "max_files_per_archive": s.max_files_per_archive,
            "max_archive_input_total_bytes": s.max_archive_input_total_mb * 1024 * 1024,
            "retention_minutes": s.retention_minutes,
            "delete_after_download_seconds": s.delete_after_download_seconds,
            "max_pdf_pages": s.max_pdf_pages,
            "max_media_duration_seconds": s.max_media_duration_seconds,
        },
        "categories": CATEGORIES,
        "formats": {
            f.id: {"label": f.label, "category": f.category, "extensions": list(f.extensions), "mime": f.mime}
            for f in FORMATS.values()
        },
        "operations": ops,
        "features": {
            "image_editor": True,
            "image_editor_formats": ["png", "jpg", "webp", "bmp", "gif"],
            "pdf_editor": True,
            "pdf_text_replace": True,
            "ocr": ocr_ok,
            "ocr_reason": None if ocr_ok else "Tesseract OCR is not installed on this server.",
        },
    }
    return JSONResponse(payload, headers={"Cache-Control": "no-cache"})


@router.post("/jobs", status_code=202)
async def create_job(request: Request) -> JSONResponse:
    st = state(request)
    enforce_rate_limit(request)
    s = st.settings
    form = await request.form(max_files=s.max_files_per_archive + 1, max_fields=s.max_files_per_archive + 10,
                              max_part_size=64 * 1024)  # fmt: skip
    try:
        op = get_operation(form_str(form.get("operation")))
        if op.kind == "internal":
            raise AppError("unsupported_pair")
        ensure_available(op, st)
        try:
            raw_options = json.loads(form_str(form.get("options"), "{}") or "{}")
        except ValueError:
            raise AppError("invalid_option", detail="options must be JSON") from None
        options = op.validate_options(raw_options)
        files = [f for f in form.getlist("files") if isinstance(f, UploadFile)]
        if not files:
            raise AppError("invalid_request", detail="no file was uploaded")
        if not op.multi_input and len(files) != 1:
            raise AppError("invalid_request", detail="this tool accepts exactly one file per job")
        if op.multi_input and len(files) > s.max_files_per_archive:
            raise AppError("invalid_request", detail=f"at most {s.max_files_per_archive} files per archive")
        paths = [form_str(p) for p in form.getlist("paths")]
        st.manager.ensure_capacity()

        job_id, path = st.manager.new_job_dir()
        try:
            inputs = []
            total = 0
            for i, f in enumerate(files):
                rel = paths[i] if op.multi_input and i < len(paths) else None
                expected = "any" if op.multi_input else op.source
                if op.extra_sources:  # one tool, several accepted formats: pick by extension
                    ext_fmt = format_from_filename(f.filename or "")
                    expected = ext_fmt if ext_fmt in op.sources else op.source
                inp = await asyncio.to_thread(store_upload, f, path / "input", i, expected, s, rel)
                total += inp.size
                if op.multi_input and total > s.max_archive_input_total_mb * 1024 * 1024:
                    raise AppError("file_too_large", limit=f"{s.max_archive_input_total_mb} MB total")
                inputs.append(inp)
            job = st.manager.register(job_id, path, op.id, inputs=inputs, options=options)
        except BaseException:
            remove_tree(path)
            raise
        st.manager.submit(job, op)
        return JSONResponse(job.public(), status_code=202, headers=NO_STORE)
    finally:
        await form.close()


@router.get("/jobs/{job_id}")
async def job_status(job_id: str, request: Request) -> JSONResponse:
    st = state(request)
    job = st.manager.get(job_id)
    deadline = time.monotonic() + st.settings.job_poll_wait_seconds
    while job.active and time.monotonic() < deadline and not await request.is_disconnected():
        await asyncio.sleep(0.2)
    return JSONResponse(job.public(), headers=NO_STORE)


@router.delete("/jobs/{job_id}")
async def delete_job(job_id: str, request: Request) -> JSONResponse:
    state(request).manager.cancel(job_id)
    return JSONResponse({"deleted": True}, headers=NO_STORE)


def _bundle(job: Job) -> tuple[str, str]:
    """Create (once) a ZIP of all outputs for multi-file results."""
    out = job.work_dir / "all-results.zip"
    base = sanitize_filename(job.inputs[0].name if job.inputs else "results").rsplit(".", 1)[0]
    name = sanitize_filename(f"{base}-converted.zip")
    if not out.exists():
        job.work_dir.mkdir(exist_ok=True)
        tmp = out.with_suffix(".tmp")
        seen: set[str] = set()
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zf:
            for o in job.outputs:
                arc = o.name
                n = 2
                while arc.lower() in seen:
                    arc = f"{n}_{o.name}"
                    n += 1
                seen.add(arc.lower())
                zf.write(o.path, arc)
        tmp.replace(out)
    return str(out), name


@router.get("/jobs/{job_id}/download")
async def download(job_id: str, request: Request, index: int | None = Query(None, ge=0, le=100_000)) -> FileResponse:
    st = state(request)
    job = st.manager.get(job_id)
    if job.status != "succeeded":
        raise AppError("not_ready")
    if index is None and len(job.outputs) > 1:
        path, name = await asyncio.to_thread(_bundle, job)
        media = "application/zip"
    else:
        i = index or 0
        if i >= len(job.outputs):
            raise AppError("not_found")
        o = job.outputs[i]
        path, name, media = str(o.path), sanitize_filename(o.name.rsplit("/", 1)[-1]), o.content_type
    return FileResponse(
        path,
        media_type=media,
        filename=name,
        content_disposition_type="attachment",
        headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"},
        background=BackgroundTask(st.manager.mark_downloaded, job),
    )
