"""Image and PDF editor endpoints."""

from __future__ import annotations

import asyncio
import json
import threading
from typing import Any, Literal

from fastapi import APIRouter, Query, Request
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field
from starlette.datastructures import UploadFile

from ..errors import ERROR_MESSAGES, AppError
from ..jobs import Job
from ..pdftools import PdfEditError, open_pdf, page_spans, render_page_png, unsupported_chars
from ..registry import get_operation
from ..storage import remove_tree, sanitize_filename
from ..uploads import copy_input, store_upload
from .deps import enforce_rate_limit, ensure_available, form_str, state

router = APIRouter(prefix="/api/edit")
NO_STORE = {"Cache-Control": "no-store"}
_render_lock = threading.BoundedSemaphore(2)


def _pdf_error(exc: PdfEditError) -> AppError:
    return AppError(exc.code, **exc.params)


# ------------------------------------------------------------------ image -----
@router.post("/image", status_code=202)
async def export_image(request: Request) -> JSONResponse:
    """Accept the browser-rendered edit (PNG at original size) and re-encode it."""
    st = state(request)
    enforce_rate_limit(request)
    form = await request.form(max_files=1, max_fields=10, max_part_size=4096)
    try:
        upload = form.get("file")
        if not isinstance(upload, UploadFile):
            raise AppError("invalid_request", detail="no image was uploaded")
        fmt = form_str(form.get("format"), "png")
        if fmt not in ("png", "jpg", "webp", "bmp", "gif"):
            raise AppError("invalid_option", detail="unsupported export format")
        try:
            width = int(form_str(form.get("width")))
            height = int(form_str(form.get("height")))
            quality = int(form_str(form.get("quality"), "92"))
        except ValueError:
            raise AppError("invalid_request", detail="width, height and quality must be numbers") from None
        if not (1 <= width <= 30000 and 1 <= height <= 30000 and 10 <= quality <= 100):
            raise AppError("invalid_request", detail="dimensions or quality out of range")
        if width * height > st.settings.max_image_pixels:
            raise AppError("resource_limit", detail="image has too many pixels")
        name = sanitize_filename(form_str(form.get("name"), "edited-image"))
        op = get_operation("image-edit-export")
        st.manager.ensure_capacity()
        job_id, path = st.manager.new_job_dir()
        try:
            inp = await asyncio.to_thread(store_upload, upload, path / "input", 0, "png", st.settings)
            job = st.manager.register(job_id, path, op.id, inputs=[inp])
        except BaseException:
            remove_tree(path)
            raise
        stem = name.rsplit(".", 1)[0] if "." in name else name
        job.extra_spec = {
            "export": {
                "format": fmt,
                "width": width,
                "height": height,
                "quality": quality,
                "name": f"{stem}-edited.png",
            }
        }
        st.manager.submit(job, op)
        return JSONResponse(job.public(), status_code=202, headers=NO_STORE)
    finally:
        await form.close()


# ------------------------------------------------------------------ pdf -------
def _session_public(job: Job, request: Request) -> dict[str, Any]:
    tools = state(request).tools.get()
    ocr = tools.get("tesseract")
    return {
        "session_id": job.id,
        "name": job.inputs[0].name if job.inputs else "document.pdf",
        "page_count": job.meta.get("page_count", 0),
        "pages": job.meta.get("pages", []),
        "encrypted": job.meta.get("encrypted", False),
        "expires_at": int(job.expires_at),
        "features": {
            "text_replace": True,
            "ocr": bool(ocr and ocr.available),
            "ocr_reason": None if ocr and ocr.available else "Tesseract OCR is not installed on this server.",
        },
    }


@router.post("/pdf/sessions", status_code=201)
async def create_pdf_session(request: Request) -> JSONResponse:
    st = state(request)
    enforce_rate_limit(request)
    form = await request.form(max_files=1, max_fields=5, max_part_size=4096)
    try:
        upload = form.get("file")
        if not isinstance(upload, UploadFile):
            raise AppError("invalid_request", detail="no PDF was uploaded")
        st.manager.ensure_capacity()
        job_id, path = st.manager.new_job_dir()
        try:
            inp = await asyncio.to_thread(store_upload, upload, path / "input", 0, "pdf", st.settings)
            job = st.manager.register(job_id, path, "pdf-inspect", kind="pdf_session", inputs=[inp])
        except BaseException:
            remove_tree(path)
            raise
    finally:
        await form.close()
    await st.manager.run_inline(job, get_operation("pdf-inspect"))
    if job.status != "succeeded":
        err = job.error or AppError("conversion_failed").to_dict()
        st.manager.remove(job.id)
        status = ERROR_MESSAGES.get(str(err.get("code")), (422, ""))[0]
        return JSONResponse({"error": err}, status_code=status)
    job.meta = json.loads(job.outputs[0].path.read_text(encoding="utf-8"))
    return JSONResponse(_session_public(job, request), status_code=201, headers=NO_STORE)


@router.get("/pdf/sessions/{session_id}")
async def get_pdf_session(session_id: str, request: Request) -> JSONResponse:
    job = state(request).manager.get(session_id, kind="pdf_session")
    return JSONResponse(_session_public(job, request), headers=NO_STORE)


@router.delete("/pdf/sessions/{session_id}")
async def delete_pdf_session(session_id: str, request: Request) -> JSONResponse:
    state(request).manager.cancel(session_id, kind="pdf_session")
    return JSONResponse({"deleted": True}, headers=NO_STORE)


def _render(job: Job, page: int, zoom: float) -> bytes:
    cache = job.work_dir / f"preview_{page}_{int(zoom * 100)}.png"
    if cache.is_file():
        return cache.read_bytes()
    with _render_lock:
        data = render_page_png(job.inputs[0].path, page, zoom)
    job.work_dir.mkdir(exist_ok=True)
    cache.write_bytes(data)
    return data


@router.get("/pdf/sessions/{session_id}/pages/{page}/image")
async def page_image(
    session_id: str, page: int, request: Request, zoom: float = Query(1.5, ge=0.5, le=3.0)
) -> Response:
    job = state(request).manager.get(session_id, kind="pdf_session")
    if not 0 <= page < int(job.meta.get("page_count", 0)):
        raise AppError("not_found")
    zoom = round(zoom * 4) / 4  # quantise to limit cache variants
    try:
        data = await asyncio.to_thread(_render, job, page, zoom)
    except PdfEditError as exc:
        raise _pdf_error(exc) from None
    return Response(data, media_type="image/png", headers={"Cache-Control": "private, max-age=600"})


def _spans(job: Job, page: int) -> list[dict[str, Any]]:
    doc = open_pdf(job.inputs[0].path)
    try:
        return page_spans(doc[page])
    finally:
        doc.close()


@router.get("/pdf/sessions/{session_id}/pages/{page}/text")
async def page_text(session_id: str, page: int, request: Request) -> JSONResponse:
    job = state(request).manager.get(session_id, kind="pdf_session")
    if not 0 <= page < int(job.meta.get("page_count", 0)):
        raise AppError("not_found")
    try:
        spans = await asyncio.to_thread(_spans, job, page)
    except PdfEditError as exc:
        raise _pdf_error(exc) from None
    return JSONResponse({"page": page, "spans": spans}, headers=NO_STORE)


class OverlayIn(BaseModel):
    page: int = Field(ge=0, le=100_000)
    x: float = Field(ge=-2000, le=20000)
    y: float = Field(ge=-2000, le=20000)
    text: str = Field(max_length=5000)
    family: Literal["helvetica", "times", "courier"] = "helvetica"
    size: float = Field(14, ge=4, le=300)
    color: str = Field("#000000", pattern=r"^#[0-9a-fA-F]{6}$")
    bold: bool = False
    italic: bool = False
    opacity: float = Field(1.0, ge=0.05, le=1.0)


class ReplacementIn(BaseModel):
    page: int = Field(ge=0, le=100_000)
    span_id: str = Field(pattern=r"^\d{1,6}-\d{1,6}-\d{1,6}$")
    original: str = Field(max_length=5000)
    text: str = Field(max_length=5000)


class PdfExportIn(BaseModel):
    session_id: str = Field(min_length=32, max_length=32)
    overlays: list[OverlayIn] = Field(default_factory=list, max_length=500)
    replacements: list[ReplacementIn] = Field(default_factory=list, max_length=500)
    name: str | None = Field(None, max_length=200)


@router.post("/pdf", status_code=202)
async def export_pdf(body: PdfExportIn, request: Request) -> JSONResponse:
    st = state(request)
    enforce_rate_limit(request)
    session = st.manager.get(body.session_id, kind="pdf_session")
    page_count = int(session.meta.get("page_count", 0))
    if not body.overlays and not body.replacements:
        raise AppError("invalid_request", detail="there are no edits to apply")
    items: list[OverlayIn | ReplacementIn] = [*body.overlays, *body.replacements]
    for item in items:
        if item.page >= page_count:
            raise AppError("invalid_request", detail="page out of range")
        bad = unsupported_chars(item.text)
        if bad:
            raise AppError("unsupported_text", detail=bad)
    op = get_operation("pdf-edit-export")
    st.manager.ensure_capacity()
    job_id, path = st.manager.new_job_dir()
    try:
        inp = await asyncio.to_thread(copy_input, session.inputs[0], path / "input")
        job = st.manager.register(job_id, path, op.id, inputs=[inp])
    except BaseException:
        remove_tree(path)
        raise
    job.extra_spec = {
        "edits": {
            "overlays": [o.model_dump() for o in body.overlays],
            "replacements": [r.model_dump() for r in body.replacements],
            "name": sanitize_filename(body.name or session.inputs[0].name),
        }
    }
    st.manager.submit(job, op)
    return JSONResponse(job.public(), status_code=202, headers=NO_STORE)


class OcrIn(BaseModel):
    page: int = Field(ge=0, le=100_000)


@router.post("/pdf/sessions/{session_id}/ocr", status_code=202)
async def ocr_page(session_id: str, body: OcrIn, request: Request) -> JSONResponse:
    st = state(request)
    enforce_rate_limit(request)
    session = st.manager.get(session_id, kind="pdf_session")
    op = get_operation("pdf-page-ocr")
    ensure_available(op, st)
    if body.page >= int(session.meta.get("page_count", 0)):
        raise AppError("invalid_request", detail="page out of range")
    st.manager.ensure_capacity()
    job_id, path = st.manager.new_job_dir()
    try:
        inp = await asyncio.to_thread(copy_input, session.inputs[0], path / "input")
        job = st.manager.register(job_id, path, op.id, inputs=[inp])
    except BaseException:
        remove_tree(path)
        raise
    job.extra_spec = {"ocr_page": body.page}
    st.manager.submit(job, op)
    return JSONResponse(job.public(), status_code=202, headers=NO_STORE)
