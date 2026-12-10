"""OCR through the Tesseract CLI (optional dependency).

OCR output is always delivered as a separate text file; the source is never modified.
"""

from __future__ import annotations

from pathlib import Path

from ..storage import output_name
from ..worker_context import Context, WorkerError

OCR_DPI = 300
MAX_OCR_PAGES = 50


def _tesseract(ctx: Context, image: Path) -> str:
    lines: list[str] = []
    lang = str(ctx.spec.get("tesseract_lang") or "eng")
    res = ctx.run([ctx.tool("tesseract"), str(image), "stdout", "-l", lang], on_line=lines.append)
    if res.returncode != 0:
        raise WorkerError("conversion_failed")
    return "\n".join(lines).strip()


def to_text(ctx: Context) -> None:
    src = ctx.first
    texts: list[str] = []
    if ctx.source == "pdf":
        import pymupdf

        from .pdf import _open_checked

        doc = _open_checked(ctx, src.path)
        page_filter = ctx.spec.get("ocr_page")
        pages = [int(page_filter)] if page_filter is not None else list(range(doc.page_count))
        if len(pages) > MAX_OCR_PAGES:
            raise WorkerError("resource_limit", detail=f"OCR is limited to {MAX_OCR_PAGES} pages")
        for n, pno in enumerate(pages):
            if not 0 <= pno < doc.page_count:
                raise WorkerError("invalid_request", detail="page out of range")
            ctx.check_deadline()
            img = ctx.work_dir / f"ocr_page_{pno}.png"
            doc[pno].get_pixmap(dpi=OCR_DPI, colorspace=pymupdf.csGRAY).save(str(img))
            text = _tesseract(ctx, img)
            img.unlink(missing_ok=True)
            texts.append(f"--- Page {pno + 1} ---\n{text}" if len(pages) > 1 else text)
            ctx.progress((n + 1) / len(pages))
        doc.close()
    else:
        texts.append(_tesseract(ctx, src.path))
    result = "\n\n".join(texts).strip()
    if not result:
        ctx.warn("No text was recognised.")
    out = ctx.output_dir / output_name(src.name, "txt")
    out.write_text("[OCR recognition output - accuracy is not guaranteed]\n\n" + result + "\n", encoding="utf-8")
    ctx.add_output(out, out.name, "txt")
