"""Central conversion capability registry (SRS 4.3, FR-24).

Every operation the product offers is declared here exactly once, with its
source/target formats, adapter, required dependencies, timeout class,
warnings and options. The frontend reads this registry through
``GET /api/capabilities`` and never offers anything that is not declared and
currently available.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import permutations
from typing import Any, Literal

from .config import get_settings
from .errors import AppError
from .formats import FORMATS
from .tools import ToolStatus

Kind = Literal["convert", "extract", "create", "ocr", "captions", "internal"]


@dataclass(frozen=True)
class OptionSpec:
    key: str
    label: str
    type: Literal["select", "range"]
    default: Any
    choices: tuple[tuple[Any, str], ...] = ()
    min: int | None = None
    max: int | None = None

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {"key": self.key, "label": self.label, "type": self.type, "default": self.default}
        if self.choices:
            d["choices"] = [{"value": v, "label": lbl} for v, lbl in self.choices]
        if self.min is not None:
            d["min"] = self.min
            d["max"] = self.max
        return d

    def validate(self, value: Any) -> Any:
        if value is None:
            return self.default
        if self.type == "select":
            for v, _ in self.choices:
                if value == v or str(value) == str(v):
                    return v
            raise AppError("invalid_option", detail=f"{self.key} has an unsupported value")
        try:
            iv = int(value)
        except (TypeError, ValueError):
            raise AppError("invalid_option", detail=f"{self.key} must be a number") from None
        assert self.min is not None and self.max is not None
        if not self.min <= iv <= self.max:
            raise AppError("invalid_option", detail=f"{self.key} must be between {self.min} and {self.max}")
        return iv


@dataclass(frozen=True)
class Operation:
    id: str
    category: str
    source: str
    target: str
    adapter: str
    requires: tuple[str, ...] = ()
    kind: Kind = "convert"
    timeout_class: str = "default"
    warnings: tuple[str, ...] = ()
    options: tuple[OptionSpec, ...] = ()
    popular: bool = False
    multi_input: bool = False
    output_note: str = ""
    label: str = ""
    description: str = ""
    # Further accepted input formats besides ``source`` (one tool for several formats).
    extra_sources: tuple[str, ...] = ()

    @property
    def sources(self) -> tuple[str, ...]:
        return (self.source, *self.extra_sources)

    @property
    def display_label(self) -> str:
        if self.label:
            return self.label
        src = FORMATS[self.source].label if self.source in FORMATS else self.source.upper()
        tgt = FORMATS[self.target].label if self.target in FORMATS else self.target.upper()
        return f"{src} to {tgt}"

    def validate_options(self, raw: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(raw, dict):
            raise AppError("invalid_option", detail="options must be an object")
        known = {o.key for o in self.options}
        unknown = set(raw) - known
        if unknown:
            raise AppError("invalid_option", detail="unknown option")
        return {o.key: o.validate(raw.get(o.key)) for o in self.options}


# ---------------------------------------------------------------------------
# Option presets
QUALITY = OptionSpec("quality", "Quality", "range", 90, min=10, max=100)
DPI = OptionSpec(
    "dpi",
    "Resolution (DPI)",
    "select",
    150,
    ((72, "72 DPI (screen)"), (150, "150 DPI (standard)"), (300, "300 DPI (print)")),
)
AUDIO_BITRATE = OptionSpec(
    "bitrate", "Audio bitrate", "select", "192k",
    (("128k", "128 kbps"), ("192k", "192 kbps"), ("256k", "256 kbps"), ("320k", "320 kbps")),
)  # fmt: skip
VIDEO_RES = OptionSpec(
    "resolution", "Resolution", "select", "original",
    (("original", "Keep original"), ("1080", "1080p"), ("720", "720p"), ("480", "480p")),
)  # fmt: skip

RASTER = ["jpg", "png", "webp", "gif", "bmp"]
AUDIO = ["mp3", "wav", "aac", "flac", "ogg"]
VIDEO = ["mp4", "mov", "mkv", "avi", "webm"]

AUDIO_ENCODERS = {
    "mp3": ("libmp3lame",),
    "wav": ("pcm_s16le",),
    "aac": ("aac",),
    "flac": ("flac",),
    "ogg": ("libvorbis",),
}
VIDEO_ENCODERS = {
    "mp4": ("libx264", "aac"),
    "mov": ("libx264", "aac"),
    "mkv": ("libx264", "aac"),
    "avi": ("mpeg4", "libmp3lame"),
    "webm": ("libvpx-vp9", "libopus"),
}
LOSSY_AUDIO = {"mp3", "aac", "ogg"}

# Everyday video tools (SRS scope reduced on request): everything else is only
# listed when FC_ALL_VIDEO_TOOLS=true.
DAILY_VIDEO = {("mov", "mp4"), ("mkv", "mp4"), ("avi", "mp4"), ("webm", "mp4"), ("mp4", "mp3")}

CAPTION_LANGUAGE = OptionSpec(
    "language", "Spoken language", "select", "auto",
    (("auto", "Detect automatically"), ("en", "English"), ("ur", "Urdu"), ("hi", "Hindi"), ("ar", "Arabic"),
     ("pa", "Punjabi"), ("bn", "Bengali"), ("tr", "Turkish"), ("es", "Spanish"), ("fr", "French"), ("de", "German")),
)  # fmt: skip
CAPTION_OUTPUT = OptionSpec(
    "output", "Result", "select", "video",
    (("video", "Video with captions + SRT file"), ("srt", "Subtitle file only (SRT)")),
)  # fmt: skip
CAPTION_SIZE = OptionSpec(
    "size", "Caption size", "select", "medium", (("small", "Small"), ("medium", "Medium"), ("large", "Large")),
)  # fmt: skip

POPULAR = {
    "pdf-to-docx", "docx-to-pdf", "jpg-to-png", "png-to-jpg", "jpg-to-pdf", "pdf-to-jpg",
    "mp4-to-mp3", "wav-to-mp3", "mov-to-mp4", "xlsx-to-pdf", "pptx-to-pdf", "webp-to-png",
    "files-to-zip", "zip-extract", "epub-to-pdf", "png-to-webp", "mkv-to-mp4",
}  # fmt: skip

LAYOUT_WARNING = "Layout, fonts and spacing may differ from the original."


def _build() -> list[Operation]:
    ops: list[Operation] = []

    def add(**kw: Any) -> None:
        if "id" not in kw:
            kw["id"] = f"{kw['source']}-to-{kw['target']}"
        kw.setdefault("popular", kw["id"] in POPULAR)
        ops.append(Operation(**kw))

    # ---- Images (Pillow / PyMuPDF) ----
    for src, tgt in permutations(RASTER, 2):
        warns: list[str] = []
        if src == "gif":
            warns.append("Only the first frame of an animated GIF is converted.")
        if tgt in ("jpg", "bmp") and src in ("png", "webp", "gif"):
            warns.append("Transparent areas will be filled with white.")
        if tgt == "gif":
            warns.append("GIF supports at most 256 colours, so colour quality may drop.")
        opts = (QUALITY,) if tgt in ("jpg", "webp") else ()
        add(category="images", source=src, target=tgt, adapter="images.convert", warnings=tuple(warns), options=opts)
    for src in RASTER:
        warns = ["Only the first frame of an animated GIF is converted."] if src == "gif" else []
        add(category="images", source=src, target="pdf", adapter="pdf.image_to_pdf", warnings=tuple(warns))
    for tgt in ("png", "jpg", "webp", "pdf"):
        add(
            category="images", source="svg", target=tgt, adapter="images.svg_convert",
            warnings=("SVG files are rasterised safely; scripts, external resources and some advanced effects are ignored.",),
            options=(QUALITY,) if tgt in ("jpg", "webp") else (),
        )  # fmt: skip

    # ---- Documents / PDF ----
    for tgt in ("png", "jpg"):
        add(
            category="documents", source="pdf", target=tgt, adapter="pdf.to_images", options=(DPI,),
            output_note="One image per page; multi-page PDFs can be downloaded individually or as a ZIP.",
        )  # fmt: skip
    add(category="documents", source="pdf", target="txt", adapter="pdf.to_text",
        warnings=("Only selectable text is extracted; scanned pages produce no text (use OCR if available).",))  # fmt: skip
    add(category="documents", source="pdf", target="docx", adapter="pdf.to_docx", timeout_class="office",
        warnings=("PDF-to-Word reconstruction is approximate. " + LAYOUT_WARNING, "Scanned pages become images, not editable text."))  # fmt: skip
    add(category="documents", source="txt", target="pdf", adapter="pdf.text_to_pdf")
    for src in ("docx", "doc", "odt", "rtf"):
        add(category="documents", source=src, target="pdf", adapter="office.convert", requires=("libreoffice",),
            timeout_class="office", warnings=(LAYOUT_WARNING,))  # fmt: skip
    for src, tgt in [("docx", "odt"), ("odt", "docx"), ("doc", "docx"), ("rtf", "docx"), ("docx", "rtf"),
                     ("docx", "txt"), ("odt", "txt"), ("txt", "docx")]:  # fmt: skip
        w = (LAYOUT_WARNING,) if tgt != "txt" else ("Only plain text is kept; formatting and images are removed.",)
        add(category="documents", source=src, target=tgt, adapter="office.convert", requires=("libreoffice",),
            timeout_class="office", warnings=w)  # fmt: skip

    # ---- Spreadsheets ----
    add(category="spreadsheets", source="xlsx", target="csv", adapter="sheets.xlsx_to_csv",
        warnings=("Only the first worksheet is exported; formulas are replaced by their last saved values.",))  # fmt: skip
    add(category="spreadsheets", source="csv", target="xlsx", adapter="sheets.csv_to_xlsx")
    for src in ("xlsx", "xls", "ods"):
        add(category="spreadsheets", source=src, target="pdf", adapter="office.convert", requires=("libreoffice",),
            timeout_class="office", warnings=("Page breaks and column widths may differ. " + LAYOUT_WARNING,))  # fmt: skip
    for src, tgt in [("xls", "xlsx"), ("ods", "xlsx"), ("xlsx", "ods"), ("ods", "csv"), ("xls", "csv"), ("csv", "ods")]:
        w = (
            ("Only the first worksheet is exported as CSV.",)
            if tgt == "csv"
            else ("Macros, some formulas, charts or formatting may change.",)
        )
        add(category="spreadsheets", source=src, target=tgt, adapter="office.convert", requires=("libreoffice",),
            timeout_class="office", warnings=w)  # fmt: skip

    # ---- Presentations ----
    for src in ("pptx", "ppt", "odp"):
        add(category="presentations", source=src, target="pdf", adapter="office.convert", requires=("libreoffice",),
            timeout_class="office", warnings=("Animations and transitions are not kept. " + LAYOUT_WARNING,))  # fmt: skip
    for src, tgt in [("ppt", "pptx"), ("odp", "pptx"), ("pptx", "odp")]:
        add(category="presentations", source=src, target=tgt, adapter="office.convert", requires=("libreoffice",),
            timeout_class="office", warnings=(LAYOUT_WARNING,))  # fmt: skip

    # ---- Audio ----
    for src, tgt in permutations(AUDIO, 2):
        warns = []
        if tgt in LOSSY_AUDIO:
            warns.append("Lossy compression: some audio detail is discarded.")
        add(category="audio", source=src, target=tgt, adapter="media.convert", timeout_class="media",
            requires=("ffmpeg", "ffprobe", *(f"enc:{e}" for e in AUDIO_ENCODERS[tgt])),
            options=(AUDIO_BITRATE,) if tgt in LOSSY_AUDIO else (), warnings=tuple(warns))  # fmt: skip

    # ---- Video ----
    all_video = get_settings().all_video_tools
    for src, tgt in permutations(VIDEO, 2):
        if not all_video and (src, tgt) not in DAILY_VIDEO:
            continue
        warns = ["Video is re-encoded; quality and file size may change."]
        if tgt == "webm":
            warns.append("WEBM (VP9) encoding is slow; large videos may hit the time limit.")
        add(category="video", source=src, target=tgt, adapter="media.convert", timeout_class="media",
            requires=("ffmpeg", "ffprobe", *(f"enc:{e}" for e in VIDEO_ENCODERS[tgt])),
            options=(VIDEO_RES,), warnings=tuple(warns))  # fmt: skip
    for src in VIDEO:
        for tgt in ("mp3", "wav", "aac"):
            if not all_video and (src, tgt) not in DAILY_VIDEO:
                continue
            add(category="video", source=src, target=tgt, adapter="media.convert", timeout_class="media",
                label=f"{FORMATS[src].label} to {FORMATS[tgt].label} (extract audio)",
                requires=("ffmpeg", "ffprobe", *(f"enc:{e}" for e in AUDIO_ENCODERS[tgt])),
                options=(AUDIO_BITRATE,) if tgt in LOSSY_AUDIO else (),
                warnings=("Only the first audio track is extracted.",))  # fmt: skip

    add(id="video-auto-captions", category="video", source="mp4", extra_sources=("mov", "mkv", "avi", "webm"),
        target="mp4", adapter="captions.auto", kind="captions", timeout_class="media", popular=True,
        requires=("ffmpeg", "ffprobe", "whisper", "enc:libx264", "enc:aac"),
        label="Add auto captions to video",
        description="AI listens to the speech in your video and writes captions. Download the video with the "
                    "captions shown on screen, plus an editable SRT subtitle file.",
        options=(CAPTION_LANGUAGE, CAPTION_OUTPUT, CAPTION_SIZE),
        output_note="You get an MP4 with captions on screen and an SRT file you can edit or upload to YouTube.",
        warnings=("Captions are made by AI speech recognition and can contain mistakes; check them before publishing.",
                  "Processing takes about 1–3 minutes per minute of video."))  # fmt: skip

    # ---- Archives ----
    add(id="files-to-zip", category="archives", source="any", target="zip", adapter="archives.create_zip",
        kind="create", multi_input=True, label="Files to ZIP",
        description="Bundle several files (or a folder) into one ZIP archive.")  # fmt: skip
    for src in ("zip", "tar", "tgz", "gz"):
        add(id=f"{src}-extract", category="archives", source=src, target="files", adapter="archives.extract",
            kind="extract", label=f"Extract {FORMATS[src].label}",
            description="Unpack the archive and download the files individually or re-packed as ZIP.")  # fmt: skip
    for src in ("7z", "rar"):
        req = ("7z", "7z:rar") if src == "rar" else ("7z",)
        add(id=f"{src}-extract", category="archives", source=src, target="files", adapter="archives.extract_7z",
            kind="extract", requires=req, label=f"Extract {FORMATS[src].label}",
            description="Unpack the archive and download the files individually or re-packed as ZIP.")  # fmt: skip
    for src, tgt in [("zip", "tgz"), ("zip", "tar"), ("tar", "zip"), ("tgz", "zip")]:
        add(category="archives", source=src, target=tgt, adapter="archives.repack",
            warnings=("Symbolic links and special files are skipped.",))  # fmt: skip
    for src in ("7z", "rar"):
        req = ("7z", "7z:rar") if src == "rar" else ("7z",)
        add(category="archives", source=src, target="zip", adapter="archives.repack_7z", requires=req)
    add(category="archives", source="zip", target="7z", adapter="archives.zip_to_7z", requires=("7z",))

    # ---- eBooks ----
    add(category="ebooks", source="epub", target="pdf", adapter="pdf.ebook_to_pdf",
        warnings=("Reflowable eBook text is laid out on fixed pages; styling may differ.",))  # fmt: skip
    add(category="ebooks", source="mobi", target="pdf", adapter="pdf.ebook_to_pdf",
        warnings=("DRM-protected eBooks cannot be converted. Styling may differ.",))  # fmt: skip
    for src, tgt in [("epub", "mobi"), ("mobi", "epub"), ("pdf", "epub"), ("docx", "epub")]:
        add(category="ebooks", source=src, target=tgt, adapter="ebooks.calibre", requires=("calibre",),
            timeout_class="office", warnings=("DRM-protected eBooks cannot be converted. " + LAYOUT_WARNING,))  # fmt: skip

    # ---- OCR ----
    for src in ("pdf", "png", "jpg"):
        add(id=f"{src}-ocr-to-txt", category="documents" if src == "pdf" else "images", source=src, target="txt",
            adapter="ocr.to_text", kind="ocr", requires=("tesseract",), timeout_class="office",
            label=f"{FORMATS[src].label} to Text (OCR)",
            warnings=("OCR output is machine recognition; accuracy depends on scan quality and is not guaranteed.",))  # fmt: skip

    # ---- Internal operations used by the editors (not listed as tools) ----
    add(id="image-edit-export", category="images", source="png", target="image", adapter="images.edit_export",
        kind="internal")  # fmt: skip
    add(id="pdf-edit-export", category="documents", source="pdf", target="pdf", adapter="pdf.edit_export",
        kind="internal")  # fmt: skip
    add(id="pdf-inspect", category="documents", source="pdf", target="json", adapter="pdf.inspect",
        kind="internal")  # fmt: skip
    add(id="pdf-page-ocr", category="documents", source="pdf", target="txt", adapter="ocr.to_text",
        kind="internal", requires=("tesseract",), timeout_class="office")  # fmt: skip
    return ops


OPERATIONS: dict[str, Operation] = {}
for _op in _build():
    if _op.id in OPERATIONS:  # pragma: no cover - guarded by tests
        raise RuntimeError(f"duplicate operation id {_op.id}")
    OPERATIONS[_op.id] = _op

DEPENDENCY_LABELS = {
    "ffmpeg": "FFmpeg",
    "ffprobe": "FFprobe",
    "libreoffice": "LibreOffice",
    "tesseract": "Tesseract OCR",
    "7z": "7-Zip",
    "calibre": "Calibre (ebook-convert)",
    "whisper": "Whisper speech recognition",
}


def unavailable_reason(op: Operation, tools: dict[str, ToolStatus]) -> str | None:
    for req in op.requires:
        if req.startswith("enc:"):
            enc = req[4:]
            ff = tools.get("ffmpeg")
            if not ff or not ff.available or enc not in ff.details:
                return f"The installed FFmpeg build lacks the '{enc}' encoder."
        elif req == "7z:rar":
            sz = tools.get("7z")
            if not sz or "rar" not in sz.details:
                return "The installed 7-Zip build cannot read RAR archives."
            if not getattr(sz, "enable_rar", False):
                return "RAR support is disabled on this server (FC_ENABLE_RAR)."
        else:
            t = tools.get(req)
            if not t or not t.available:
                return f"{DEPENDENCY_LABELS.get(req, req)} is not installed on this server."
    return None


def dependency_name(op: Operation) -> str:
    base = [r for r in op.requires if not r.startswith(("enc:", "7z:"))]
    if base:
        return ", ".join(DEPENDENCY_LABELS.get(r, r) for r in base)
    prefix = op.adapter.split(".")[0]
    return {"images": "Pillow", "pdf": "PyMuPDF", "sheets": "openpyxl", "archives": "Python standard library"}.get(
        prefix, "Python"
    ) + (" + pdf2docx" if op.adapter == "pdf.to_docx" else "")


def operation_to_dict(op: Operation, tools: dict[str, ToolStatus]) -> dict[str, Any]:
    reason = unavailable_reason(op, tools)
    return {
        "id": op.id,
        "category": op.category,
        "source": op.source,
        "sources": list(op.sources),
        "target": op.target,
        "kind": op.kind,
        "label": op.display_label,
        "description": op.description,
        "dependency": dependency_name(op),
        "available": reason is None,
        "unavailable_reason": reason,
        "warnings": list(op.warnings),
        "options": [o.to_dict() for o in op.options],
        "popular": op.popular,
        "multi_input": op.multi_input,
        "output_note": op.output_note,
    }


def get_operation(op_id: str) -> Operation:
    op = OPERATIONS.get(op_id)
    if op is None:
        raise AppError("unsupported_pair")
    return op
