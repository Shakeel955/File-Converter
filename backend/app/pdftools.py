"""PDF editor helpers shared by the API (inspection/preview) and the worker (export).

Coordinates exchanged with the browser are in *displayed* page points
(origin top-left, page rotation applied), matching the rendered preview.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pymupdf

FAMILIES: dict[str, tuple[str, str, str, str]] = {
    # family: (regular, bold, italic, bold-italic) base-14 font names
    "helvetica": ("helv", "hebo", "heit", "hebi"),
    "times": ("tiro", "tibo", "tiit", "tibi"),
    "courier": ("cour", "cobo", "coit", "cobi"),
}
# Distance from the top of a CSS line box (line-height 1.2) to the first baseline,
# as a fraction of the font size, for the browser fonts used in the preview.
BASELINE_FACTOR = {"helvetica": 0.95, "times": 0.94, "courier": 0.87}
LINE_HEIGHT = 1.2
MAX_SPANS_PER_PAGE = 4000


class PdfEditError(Exception):
    def __init__(self, code: str, **params: Any) -> None:
        super().__init__(code)
        self.code = code
        self.params = params


def font_for(family: str, bold: bool, italic: bool) -> str:
    names = FAMILIES.get(family, FAMILIES["helvetica"])
    return names[(1 if bold else 0) + (2 if italic else 0)]


def unsupported_chars(text: str) -> str:
    """Characters the standard (WinAnsi) PDF fonts cannot render."""
    bad: list[str] = []
    for ch in text:
        if ch in "\n\r\t":
            continue
        try:
            ch.encode("cp1252")
        except UnicodeEncodeError:
            if ch not in bad:
                bad.append(ch)
    return "".join(bad[:10])


def hex_to_rgb(color: str) -> tuple[float, float, float]:
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", color or ""):
        raise PdfEditError("invalid_request", detail="colour must be #RRGGBB")
    return tuple(int(color[i : i + 2], 16) / 255 for i in (1, 3, 5))  # type: ignore[return-value]


def int_to_hex(color: int) -> str:
    return f"#{(color >> 16) & 255:02x}{(color >> 8) & 255:02x}{color & 255:02x}"


def open_pdf(path: Path) -> pymupdf.Document:
    try:
        doc = pymupdf.open(path, filetype="pdf")
    except Exception as exc:
        raise PdfEditError("corrupt_file") from exc
    if doc.needs_pass:
        doc.close()
        raise PdfEditError("encrypted_file")
    if not doc.is_pdf or doc.page_count == 0:
        doc.close()
        raise PdfEditError("invalid_file")
    return doc


def _type3_fonts(page: pymupdf.Page) -> set[str]:
    names: set[str] = set()
    for f in page.get_fonts(full=False):
        ftype, basefont = f[2], f[3]
        if ftype == "Type3":
            names.add(basefont.split("+")[-1])
    return names


def page_spans(page: pymupdf.Page) -> list[dict[str, Any]]:
    """Text spans with display coordinates and an editability verdict."""
    type3 = _type3_fonts(page)
    rot = page.rotation_matrix
    spans: list[dict[str, Any]] = []
    data = page.get_text("dict", flags=pymupdf.TEXT_PRESERVE_WHITESPACE)
    for bi, block in enumerate(data.get("blocks", [])):
        if block.get("type") != 0:
            continue
        for li, line in enumerate(block.get("lines", [])):
            horizontal = tuple(round(v, 3) for v in line.get("dir", (1, 0))) == (1.0, 0.0)
            for si, span in enumerate(line.get("spans", [])):
                text = span.get("text", "")
                if not text.strip():
                    continue
                font = str(span.get("font", ""))
                reason = None
                if font in type3 or font.startswith("Type3"):
                    reason = "Type 3 (drawn) font"
                elif not horizontal:
                    reason = "rotated text"
                elif span.get("size", 0) < 1:
                    reason = "text too small"
                elif unsupported_chars(text):
                    reason = "uses characters outside the standard PDF fonts"
                disp = pymupdf.Rect(span["bbox"]) * rot
                spans.append(
                    {
                        "id": f"{bi}-{li}-{si}",
                        "text": text,
                        "bbox": [round(disp.x0, 2), round(disp.y0, 2), round(disp.x1, 2), round(disp.y1, 2)],
                        "size": round(float(span.get("size", 0)), 2),
                        "font": font[:60],
                        "color": int_to_hex(int(span.get("color", 0))),
                        "bold": bool(span.get("flags", 0) & 16),
                        "italic": bool(span.get("flags", 0) & 2),
                        "editable": reason is None,
                        "reason": reason,
                    }
                )
                if len(spans) >= MAX_SPANS_PER_PAGE:
                    return spans
    return spans


def _raw_span(page: pymupdf.Page, span_id: str) -> dict[str, Any] | None:
    try:
        bi, li, si = (int(x) for x in span_id.split("-"))
        data = page.get_text("dict", flags=pymupdf.TEXT_PRESERVE_WHITESPACE)
        span = data["blocks"][bi]["lines"][li]["spans"][si]
        return dict(span)
    except (ValueError, KeyError, IndexError, TypeError):
        return None


def _family_from_span(font: str, flags: int) -> str:
    lower = font.lower()
    if flags & 8 or "courier" in lower or "mono" in lower:
        return "courier"
    if flags & 4 or "times" in lower or ("serif" in lower and "sans" not in lower):
        return "times"
    return "helvetica"


def page_info(page: pymupdf.Page) -> dict[str, Any]:
    text = page.get_text("text").strip()
    images = page.get_images(full=False)
    return {
        "width": round(page.rect.width, 2),
        "height": round(page.rect.height, 2),
        "rotation": page.rotation,
        "has_text": bool(text),
        "has_images": bool(images),
        "likely_scanned": (not text) and bool(images),
    }


@dataclass
class Overlay:
    page: int
    x: float
    y: float
    text: str
    family: str
    size: float
    color: str
    bold: bool
    italic: bool
    opacity: float


def apply_edits(doc: pymupdf.Document, overlays: list[dict[str, Any]], replacements: list[dict[str, Any]]) -> int:
    """Apply text replacements then overlays. Returns number of changes."""
    changes = 0
    by_page: dict[int, list[dict[str, Any]]] = {}
    for rep in replacements:
        by_page.setdefault(int(rep["page"]), []).append(rep)

    for pno, reps in by_page.items():
        if not 0 <= pno < doc.page_count:
            raise PdfEditError("invalid_request", detail="page out of range")
        page = doc[pno]
        allowed = {s["id"]: s for s in page_spans(page) if s["editable"]}
        planned: list[tuple[dict[str, Any], dict[str, Any], str]] = []
        for rep in reps:
            sid = str(rep["span_id"])
            if sid not in allowed:
                raise PdfEditError("not_editable", detail="the selected text is not safely editable")
            raw = _raw_span(page, sid)
            if raw is None or raw.get("text") != rep.get("original"):
                raise PdfEditError("not_editable", detail="the page text changed; reload the editor")
            new_text = str(rep["text"])
            bad = unsupported_chars(new_text)
            if bad:
                raise PdfEditError("unsupported_text", detail=bad)
            planned.append((rep, raw, new_text))
        for _, raw, _ in planned:
            r = pymupdf.Rect(raw["bbox"])
            inset = r.height * 0.12
            page.add_redact_annot(pymupdf.Rect(r.x0, r.y0 + inset, r.x1, r.y1 - inset), fill=False)  # type: ignore[arg-type]  # False = keep background
        page.apply_redactions(
            images=pymupdf.PDF_REDACT_IMAGE_NONE,
            graphics=pymupdf.PDF_REDACT_LINE_ART_NONE,
            text=pymupdf.PDF_REDACT_TEXT_REMOVE,
        )
        for _, raw, new_text in planned:
            if not new_text.strip():
                changes += 1
                continue  # replacement with empty text == delete
            flags = int(raw.get("flags", 0))
            family = _family_from_span(str(raw.get("font", "")), flags)
            fontname = font_for(family, bool(flags & 16), bool(flags & 2))
            color = int(raw.get("color", 0))
            page.insert_text(
                pymupdf.Point(raw["origin"]),
                new_text.replace("\n", " "),
                fontsize=float(raw["size"]),
                fontname=fontname,
                color=hex_to_rgb(int_to_hex(color)),
            )
            changes += 1

    for ov in overlays:
        pno = int(ov["page"])
        if not 0 <= pno < doc.page_count:
            raise PdfEditError("invalid_request", detail="page out of range")
        text = str(ov["text"])
        if not text.strip():
            continue
        bad = unsupported_chars(text)
        if bad:
            raise PdfEditError("unsupported_text", detail=bad)
        page = doc[pno]
        family = ov.get("family", "helvetica")
        size = float(ov["size"])
        x, y = float(ov["x"]), float(ov["y"])
        baseline = pymupdf.Point(x, y + size * BASELINE_FACTOR.get(family, 0.95))
        point = baseline * page.derotation_matrix
        page.insert_text(
            point,
            text.replace("\r\n", "\n").replace("\r", "\n"),
            fontsize=size,
            fontname=font_for(family, bool(ov.get("bold")), bool(ov.get("italic"))),
            color=hex_to_rgb(str(ov.get("color", "#000000"))),
            fill_opacity=float(ov.get("opacity", 1.0)),
            lineheight=LINE_HEIGHT,
            rotate=page.rotation,
        )
        changes += 1
    return changes


def render_page_png(path: Path, page_no: int, zoom: float) -> bytes:
    doc = open_pdf(path)
    try:
        if not 0 <= page_no < doc.page_count:
            raise PdfEditError("not_found")
        page = doc[page_no]
        pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
        return pix.tobytes("png")
    finally:
        doc.close()
