"""Image adapters (Pillow; SVG rasterised by MuPDF after sanitisation)."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps

from ..storage import output_name
from ..worker_context import Context, WorkerError

PIL_FORMAT = {"jpg": "JPEG", "png": "PNG", "webp": "WEBP", "gif": "GIF", "bmp": "BMP"}


def _flatten(im: Image.Image, background: tuple[int, int, int] = (255, 255, 255)) -> Image.Image:
    if im.mode in ("RGBA", "LA") or (im.mode == "P" and "transparency" in im.info):
        rgba = im.convert("RGBA")
        bg = Image.new("RGB", rgba.size, background)
        bg.paste(rgba, mask=rgba.getchannel("A"))
        return bg
    return im.convert("RGB")


def prepare_for(im: Image.Image, target: str) -> Image.Image:
    if target in ("jpg", "bmp"):
        return _flatten(im)
    if im.mode in ("CMYK", "YCbCr", "I;16", "I", "F"):
        im = im.convert("RGB")
    if target == "gif":
        if im.mode not in ("P", "L"):
            return im.convert("RGBA") if "A" in im.mode else im.convert("RGB")
        return im
    if target in ("png", "webp") and im.mode not in ("RGB", "RGBA", "L", "LA", "P"):
        im = im.convert("RGBA")
    return im


def save_image(im: Image.Image, out: Path, target: str, quality: int = 90) -> None:
    fmt = PIL_FORMAT[target]
    kwargs: dict[str, Any] = {}
    if target == "jpg":
        kwargs = {"quality": quality, "optimize": True}
    elif target == "webp":
        kwargs = {"quality": quality, "method": 4}
    elif target == "png":
        kwargs = {"optimize": False}
    im.save(out, fmt, **kwargs)


def open_first_frame(path: Path) -> tuple[Image.Image, bool]:
    """Return (first frame, is_animated)."""
    with Image.open(path) as src:
        animated = getattr(src, "n_frames", 1) > 1
        src.seek(0)
        src.load()
        im = src.copy()
    try:
        im = ImageOps.exif_transpose(im) or im
    except Exception:  # noqa: BLE001 - malformed EXIF should not block conversion
        pass
    return im, animated


def convert(ctx: Context) -> None:
    src = ctx.first
    im, animated = open_first_frame(src.path)
    if animated:
        ctx.warn("The image is animated; only the first frame was converted.")
    out = ctx.output_dir / output_name(src.name, ctx.target)
    save_image(prepare_for(im, ctx.target), out, ctx.target, int(ctx.options.get("quality", 90)))
    ctx.add_output(out, out.name, ctx.target)


# ---------------------------------------------------------------- SVG ---------
_SVG_NS = "{http://www.w3.org/2000/svg}"
_XLINK = "{http://www.w3.org/1999/xlink}href"
_BANNED_TAGS = {"script", "foreignObject", "iframe", "embed", "object", "audio", "video", "animate", "set",
                "animateTransform", "animateMotion", "handler", "listener"}  # fmt: skip


def sanitize_svg(data: bytes) -> bytes:
    """Parse with defusedxml (no DTD/entities) and remove active/external content."""
    from defusedxml import ElementTree as DET  # noqa: N814
    from defusedxml.common import DefusedXmlException

    try:
        root = DET.fromstring(data, forbid_dtd=True, forbid_entities=True, forbid_external=True)
    except (DefusedXmlException, Exception) as exc:
        raise WorkerError("invalid_file") from exc
    if not root.tag.endswith("svg"):
        raise WorkerError("invalid_file")

    def local(tag: str) -> str:
        return tag.split("}", 1)[-1]

    for parent in list(root.iter()):
        for child in list(parent):
            if not isinstance(child.tag, str) or local(child.tag) in _BANNED_TAGS:
                parent.remove(child)
    for el in root.iter():
        for attr in list(el.attrib):
            name = local(attr).lower()
            val = el.attrib[attr].strip()
            if name.startswith("on"):
                del el.attrib[attr]
            elif name == "href" or attr == _XLINK:
                if not (val.startswith("#") or re.match(r"^data:image/(png|jpe?g|gif|webp);base64,", val, re.I)):
                    del el.attrib[attr]
            elif name == "style" and re.search(r"url\(\s*['\"]?(?!#)", val, re.I):
                el.attrib[attr] = re.sub(r"url\([^)]*\)", "none", val, flags=re.I)
    from xml.etree import ElementTree as ET

    return ET.tostring(root)


def svg_convert(ctx: Context) -> None:
    import pymupdf

    src = ctx.first
    raw = src.path.read_bytes()
    if len(raw) > 20 * 1024 * 1024:
        raise WorkerError("resource_limit", detail="SVG files are limited to 20 MB")
    clean = sanitize_svg(raw)
    try:
        doc = pymupdf.open(stream=clean, filetype="svg")
    except Exception as exc:
        raise WorkerError("corrupt_file") from exc
    page = doc[0]
    out = ctx.output_dir / output_name(src.name, ctx.target)
    if ctx.target == "pdf":
        pdf_bytes = doc.convert_to_pdf()
        out.write_bytes(pdf_bytes)
        ctx.add_output(out, out.name, "pdf")
        return
    w, h = page.rect.width, page.rect.height
    if w <= 0 or h <= 0:
        raise WorkerError("invalid_file")
    longest = max(w, h)
    zoom = 1.0
    if longest < 1024:
        zoom = 1024 / longest  # small icons: render crisply
    if longest * zoom > 4096:
        zoom = 4096 / longest
    pix = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=ctx.target != "jpg")
    if pix.width * pix.height > int(ctx.limits["max_image_pixels"]):
        raise WorkerError("resource_limit", detail="image has too many pixels")
    mode = "RGBA" if pix.alpha else "RGB"
    im = Image.frombytes(mode, (pix.width, pix.height), pix.samples)
    save_image(prepare_for(im, ctx.target), out, ctx.target, int(ctx.options.get("quality", 90)))
    ctx.add_output(out, out.name, ctx.target)


# ------------------------------------------------------- image editor export --
def edit_export(ctx: Context) -> None:
    """Re-encode the browser-rendered edit (PNG) into the requested format."""
    export = ctx.spec["export"]
    target = export["format"]
    if target not in PIL_FORMAT:
        raise WorkerError("invalid_option", detail="unsupported export format")
    with Image.open(ctx.first.path) as src:
        if src.format != "PNG":
            raise WorkerError("invalid_file")
        src.load()
        im = src.copy()
    if (im.width, im.height) != (int(export["width"]), int(export["height"])):
        raise WorkerError("invalid_request", detail="rendered image size does not match the original")
    out = ctx.output_dir / output_name(export["name"], target)
    save_image(prepare_for(im, target), out, target, int(export.get("quality", 92)))
    ctx.add_output(out, out.name, target)
