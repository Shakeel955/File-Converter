"""PDF and document adapters built on PyMuPDF (and pdf2docx for PDF -> DOCX)."""

from __future__ import annotations

import html
import json
from pathlib import Path

import pymupdf

from ..pdftools import PdfEditError, apply_edits, open_pdf, page_info, page_spans
from ..storage import output_name, sanitize_filename
from ..worker_context import Context, WorkerError
from .images import open_first_frame, prepare_for


def _open_checked(ctx: Context, path: Path) -> pymupdf.Document:
    try:
        doc = open_pdf(path)
    except PdfEditError as exc:
        raise WorkerError(exc.code, **exc.params) from None
    if doc.page_count > int(ctx.limits["max_pdf_pages"]):
        doc.close()
        raise WorkerError("resource_limit", detail=f"more than {ctx.limits['max_pdf_pages']} pages")
    return doc


def to_images(ctx: Context) -> None:
    src = ctx.first
    doc = _open_checked(ctx, src.path)
    dpi = int(ctx.options.get("dpi", 150))
    max_px = int(ctx.limits["max_image_pixels"])
    stem = output_name(src.name, "x")[:-2]
    n = doc.page_count
    width = len(str(n))
    for i in range(doc.page_count):
        page = doc[i]
        ctx.check_deadline()
        w_px = page.rect.width * dpi / 72
        h_px = page.rect.height * dpi / 72
        page_dpi = dpi
        if w_px * h_px > max_px:  # huge page: reduce resolution instead of exhausting memory
            page_dpi = max(36, int(dpi * (max_px / (w_px * h_px)) ** 0.5))
            ctx.warn("Some very large pages were rendered at a lower resolution.")
        pix = page.get_pixmap(dpi=page_dpi, alpha=False)
        suffix = f"-page-{i + 1:0{width}d}" if n > 1 else ""
        out = ctx.output_dir / sanitize_filename(f"{stem}{suffix}.{ctx.target}")
        if ctx.target == "jpg":
            pix.save(str(out), output="jpg", jpg_quality=90)
        else:
            pix.save(str(out), output="png")
        ctx.add_output(out, out.name, ctx.target)
        ctx.progress((i + 1) / n)
    doc.close()


def to_text(ctx: Context) -> None:
    src = ctx.first
    doc = _open_checked(ctx, src.path)
    parts: list[str] = []
    n = doc.page_count
    for i in range(doc.page_count):
        page = doc[i]
        ctx.check_deadline()
        parts.append(page.get_text("text"))
        ctx.progress((i + 1) / n)
    doc.close()
    text = "\n\f\n".join(p.rstrip() for p in parts).strip()
    if not text:
        ctx.warn("No selectable text was found. The PDF may be scanned; try OCR if it is available.")
        text = ""
    out = ctx.output_dir / output_name(src.name, "txt")
    out.write_text(text + "\n", encoding="utf-8")
    ctx.add_output(out, out.name, "txt")


def to_docx(ctx: Context) -> None:
    import logging

    from pdf2docx import Converter

    logging.getLogger().setLevel(logging.ERROR)
    src = ctx.first
    doc = _open_checked(ctx, src.path)
    doc.close()
    out = ctx.output_dir / output_name(src.name, "docx")
    cv = Converter(str(src.path))
    try:
        cv.convert(str(out), start=0, end=None)
    finally:
        cv.close()
    ctx.add_output(out, out.name, "docx")


def _read_text(path: Path, limit_chars: int = 3_000_000) -> str:
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else ("utf-8-sig", "cp1252"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    else:
        text = raw.decode("utf-8", "replace")
    if len(text) > limit_chars:
        raise WorkerError("resource_limit", detail=f"text longer than {limit_chars:,} characters")
    return text


def text_to_pdf(ctx: Context) -> None:
    src = ctx.first
    text = _read_text(src.path).replace("\r\n", "\n").replace("\r", "\n").expandtabs(4)
    lines = text.split("\n")
    body = "".join(f"<p>{html.escape(line) if line.strip() else '&#160;'}</p>" for line in lines)
    css = "p{font-family:monospace;font-size:10pt;margin:0;white-space:pre-wrap;}"
    story = pymupdf.Story(html=f"<body>{body}</body>", user_css=css)
    out = ctx.output_dir / output_name(src.name, "pdf")
    writer = pymupdf.DocumentWriter(str(out))
    mediabox = pymupdf.paper_rect("a4")
    where = pymupdf.Rect(mediabox.x0 + 54, mediabox.y0 + 54, mediabox.x1 - 54, mediabox.y1 - 54)
    more = 1
    pages = 0
    while more:
        ctx.check_deadline()
        dev = writer.begin_page(mediabox)
        more, _ = story.place(where)
        story.draw(dev)
        writer.end_page()
        pages += 1
        if pages > int(ctx.limits["max_pdf_pages"]) * 5:
            writer.close()
            raise WorkerError("resource_limit", detail="the text produces too many pages")
    writer.close()
    ctx.add_output(out, out.name, "pdf")


def image_to_pdf(ctx: Context) -> None:
    src = ctx.first
    im, animated = open_first_frame(src.path)
    if animated:
        ctx.warn("The image is animated; only the first frame was converted.")
    im = prepare_for(im, "jpg")  # PDF pages need an opaque RGB image
    out = ctx.output_dir / output_name(src.name, "pdf")
    im.save(out, "PDF", resolution=96.0)
    ctx.add_output(out, out.name, "pdf")


def ebook_to_pdf(ctx: Context) -> None:
    src = ctx.first
    filetype = {"epub": "epub", "mobi": "mobi"}[ctx.source]
    try:
        doc = pymupdf.open(src.path, filetype=filetype)
    except Exception as exc:
        raise WorkerError("corrupt_file") from exc
    if doc.needs_pass or doc.is_encrypted:
        raise WorkerError("encrypted_file")
    if doc.page_count == 0:
        raise WorkerError("invalid_file")
    if doc.page_count > int(ctx.limits["max_pdf_pages"]) * 5:
        raise WorkerError("resource_limit", detail="the book is too long")
    ctx.check_deadline()
    pdf_bytes = doc.convert_to_pdf()
    out = ctx.output_dir / output_name(src.name, "pdf")
    out.write_bytes(pdf_bytes)
    ctx.add_output(out, out.name, "pdf")


# ---------------------------------------------------------------- PDF editor --
def inspect(ctx: Context) -> None:
    """Validate an uploaded PDF for the editor and describe its pages."""
    src = ctx.first
    doc = _open_checked(ctx, src.path)
    pages = []
    for i in range(doc.page_count):
        page = doc[i]
        ctx.check_deadline()
        info = page_info(page)
        info["editable_spans"] = sum(1 for s in page_spans(page) if s["editable"])
        pages.append(info)
        ctx.progress((i + 1) / doc.page_count)
    meta = {"page_count": doc.page_count, "pages": pages, "encrypted": bool(doc.is_encrypted)}
    doc.close()
    out = ctx.output_dir / "inspect.json"
    out.write_text(json.dumps(meta), encoding="utf-8")
    ctx.add_output(out, "inspect.json", content_type="application/json")


def edit_export(ctx: Context) -> None:
    edits = ctx.spec["edits"]
    src = ctx.first
    doc = _open_checked(ctx, src.path)
    try:
        changes = apply_edits(doc, edits.get("overlays", []), edits.get("replacements", []))
    except PdfEditError as exc:
        raise WorkerError(exc.code, **exc.params) from None
    if changes == 0:
        raise WorkerError("invalid_request", detail="there are no edits to apply")
    out = ctx.output_dir / output_name(edits.get("name") or src.name, "pdf")
    if out.name.lower() == src.name.lower():
        out = out.with_name(out.stem + "-edited.pdf")
    doc.save(str(out), garbage=3, deflate=True)
    doc.close()
    ctx.add_output(out, out.name, "pdf")
