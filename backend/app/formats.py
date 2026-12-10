"""File format catalogue and content-based detection (magic bytes).

Detection never executes or fully parses untrusted content; it reads a small
header and, for ZIP-based formats, the central directory listing only.
"""

from __future__ import annotations

import gzip
import zipfile
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class FormatSpec:
    id: str
    label: str
    category: str
    extensions: tuple[str, ...]
    mime: str


CATEGORIES: list[dict[str, str]] = [
    {"id": "documents", "label": "Documents & PDF", "description": "PDF, Word, ODT, RTF, TXT"},
    {"id": "images", "label": "Images", "description": "JPG, PNG, WEBP, GIF, BMP, SVG"},
    {"id": "audio", "label": "Audio", "description": "MP3, WAV, AAC, FLAC, OGG"},
    {"id": "video", "label": "Video", "description": "MP4, MOV, MKV, AVI, WEBM"},
    {"id": "spreadsheets", "label": "Spreadsheets", "description": "XLSX, XLS, ODS, CSV"},
    {"id": "presentations", "label": "Presentations", "description": "PPTX, PPT, ODP"},
    {"id": "archives", "label": "Archives", "description": "ZIP, TAR, GZ, 7Z, RAR"},
    {"id": "ebooks", "label": "eBooks", "description": "EPUB, MOBI, PDF"},
]

_F = FormatSpec
FORMATS: dict[str, FormatSpec] = {
    f.id: f
    for f in [
        # documents
        _F("pdf", "PDF", "documents", (".pdf",), "application/pdf"),
        _F(
            "docx",
            "DOCX",
            "documents",
            (".docx",),
            "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ),
        _F("doc", "DOC", "documents", (".doc",), "application/msword"),
        _F("odt", "ODT", "documents", (".odt",), "application/vnd.oasis.opendocument.text"),
        _F("rtf", "RTF", "documents", (".rtf",), "application/rtf"),
        _F("txt", "TXT", "documents", (".txt",), "text/plain; charset=utf-8"),
        # images
        _F("jpg", "JPG", "images", (".jpg", ".jpeg"), "image/jpeg"),
        _F("png", "PNG", "images", (".png",), "image/png"),
        _F("webp", "WEBP", "images", (".webp",), "image/webp"),
        _F("gif", "GIF", "images", (".gif",), "image/gif"),
        _F("bmp", "BMP", "images", (".bmp",), "image/bmp"),
        _F("svg", "SVG", "images", (".svg",), "image/svg+xml"),
        # audio
        _F("mp3", "MP3", "audio", (".mp3",), "audio/mpeg"),
        _F("wav", "WAV", "audio", (".wav",), "audio/wav"),
        _F("aac", "AAC", "audio", (".aac",), "audio/aac"),
        _F("flac", "FLAC", "audio", (".flac",), "audio/flac"),
        _F("ogg", "OGG", "audio", (".ogg", ".oga"), "audio/ogg"),
        # video
        _F("mp4", "MP4", "video", (".mp4", ".m4v"), "video/mp4"),
        _F("mov", "MOV", "video", (".mov",), "video/quicktime"),
        _F("mkv", "MKV", "video", (".mkv",), "video/x-matroska"),
        _F("avi", "AVI", "video", (".avi",), "video/x-msvideo"),
        _F("webm", "WEBM", "video", (".webm",), "video/webm"),
        # spreadsheets
        _F(
            "xlsx",
            "XLSX",
            "spreadsheets",
            (".xlsx",),
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ),
        _F("xls", "XLS", "spreadsheets", (".xls",), "application/vnd.ms-excel"),
        _F(
            "ods",
            "ODS",
            "spreadsheets",
            (".ods",),
            "application/vnd.oasis.opendocument.spreadsheet",
        ),
        _F("csv", "CSV", "spreadsheets", (".csv",), "text/csv; charset=utf-8"),
        # presentations
        _F(
            "pptx",
            "PPTX",
            "presentations",
            (".pptx",),
            "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        ),
        _F("ppt", "PPT", "presentations", (".ppt",), "application/vnd.ms-powerpoint"),
        _F(
            "odp",
            "ODP",
            "presentations",
            (".odp",),
            "application/vnd.oasis.opendocument.presentation",
        ),
        # archives
        _F("zip", "ZIP", "archives", (".zip",), "application/zip"),
        _F("tar", "TAR", "archives", (".tar",), "application/x-tar"),
        _F("tgz", "TAR.GZ", "archives", (".tar.gz", ".tgz"), "application/gzip"),
        _F("gz", "GZ", "archives", (".gz",), "application/gzip"),
        _F("7z", "7Z", "archives", (".7z",), "application/x-7z-compressed"),
        _F("rar", "RAR", "archives", (".rar",), "application/vnd.rar"),
        # ebooks
        _F("epub", "EPUB", "ebooks", (".epub",), "application/epub+zip"),
        _F("mobi", "MOBI", "ebooks", (".mobi",), "application/x-mobipocket-ebook"),
    ]
}

# File extensions that are never accepted, even inside "files to ZIP".
DANGEROUS_EXTENSIONS = {
    ".exe", ".dll", ".com", ".bat", ".cmd", ".msi", ".msp", ".scr", ".pif", ".cpl",
    ".ps1", ".psm1", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".wsh", ".hta", ".jar",
    ".sh", ".bash", ".app", ".apk", ".deb", ".rpm", ".lnk", ".reg", ".sys", ".drv",
    ".so", ".dylib", ".elf", ".bin", ".run", ".command", ".gadget", ".msc",
}  # fmt: skip

OLE_FAMILY = {"doc", "xls", "ppt"}
TEXT_FAMILY = {"txt", "csv"}


def mime_for(format_id: str) -> str:
    spec = FORMATS.get(format_id)
    return spec.mime if spec else "application/octet-stream"


def format_from_filename(name: str) -> str | None:
    lower = name.lower().strip()
    for fmt in FORMATS.values():
        for ext in sorted(fmt.extensions, key=len, reverse=True):
            if ext.count(".") > 1 and lower.endswith(ext):
                return fmt.id
    dot = lower.rfind(".")
    if dot < 0:
        return None
    ext = lower[dot:]
    for fmt in FORMATS.values():
        if ext in fmt.extensions:
            return fmt.id
    return None


def is_dangerous_name(name: str) -> bool:
    lower = name.lower()
    dot = lower.rfind(".")
    return dot >= 0 and lower[dot:] in DANGEROUS_EXTENSIONS


def _is_executable(head: bytes) -> bool:
    return (
        head.startswith(b"MZ")
        or head.startswith(b"\x7fELF")
        or head[:4] in (b"\xfe\xed\xfa\xce", b"\xfe\xed\xfa\xcf", b"\xce\xfa\xed\xfe", b"\xcf\xfa\xed\xfe")
        or head.startswith(b"#!")
    )  # fmt: skip


def _looks_like_text(head: bytes) -> bool:
    if not head or b"\x00" in head:
        return False
    sample = head
    # A multi-byte UTF-8 sequence may be cut at the end of the sample.
    for cut in range(0, 4):
        try:
            (sample[: len(sample) - cut] if cut else sample).decode("utf-8")
            return True
        except UnicodeDecodeError:
            continue
    try:
        sample.decode("cp1252")
    except UnicodeDecodeError:
        return False
    controls = sum(1 for b in sample if b < 9 or 13 < b < 32)
    return controls < max(1, len(sample) // 100)


def _zip_kind(path: Path) -> str:
    try:
        with zipfile.ZipFile(path) as zf:
            names = zf.namelist()
            name_set = set(names)
            if "mimetype" in name_set:
                info = zf.getinfo("mimetype")
                if info.file_size < 200:
                    mt = zf.read("mimetype").decode("ascii", "ignore").strip()
                    return {
                        "application/vnd.oasis.opendocument.text": "odt",
                        "application/vnd.oasis.opendocument.spreadsheet": "ods",
                        "application/vnd.oasis.opendocument.presentation": "odp",
                        "application/epub+zip": "epub",
                    }.get(mt, "zip")
            if "[Content_Types].xml" in name_set:
                if any(n.startswith("word/") for n in names):
                    return "docx"
                if any(n.startswith("xl/") for n in names):
                    return "xlsx"
                if any(n.startswith("ppt/") for n in names):
                    return "pptx"
            return "zip"
    except (zipfile.BadZipFile, OSError, ValueError, NotImplementedError):
        return "corrupt"


def detect_format(path: Path, hint: str | None = None) -> str | None:
    """Return the detected format id, ``"executable"``, ``"corrupt"`` or None (unknown)."""
    with open(path, "rb") as fh:
        head = fh.read(8192)
    if not head:
        return None
    if _is_executable(head):
        return "executable"
    if b"%PDF-" in head[:1024]:
        return "pdf"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if head.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if head[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    if head.startswith(b"BM") and len(head) > 26:
        return "bmp"
    if head[:4] == b"RIFF" and len(head) >= 12:
        kind = head[8:12]
        if kind == b"WEBP":
            return "webp"
        if kind == b"WAVE":
            return "wav"
        if kind == b"AVI ":
            return "avi"
    if head.startswith(b"fLaC"):
        return "flac"
    if head.startswith(b"OggS"):
        return "ogg"
    if head.startswith(b"\x1a\x45\xdf\xa3"):
        return "webm" if b"webm" in head[:64] else "mkv"
    if len(head) >= 12 and head[4:8] in (b"ftyp", b"moov", b"mdat", b"wide", b"free", b"skip"):
        brand = head[8:12]
        if hint in ("mp4", "mov"):
            return hint
        if head[4:8] == b"ftyp" and brand.startswith(b"M4A"):
            return "aac" if hint == "aac" else "mp4"
        return "mov" if brand == b"qt  " else "mp4"
    if head.startswith(b"Rar!\x1a\x07"):
        return "rar"
    if head.startswith(b"7z\xbc\xaf\x27\x1c"):
        return "7z"
    if head.startswith(b"\x1f\x8b"):
        try:
            with gzip.open(path, "rb") as gz:
                inner = gz.read(512)
            if len(inner) >= 262 and inner[257:262] == b"ustar":
                return "tgz"
        except (OSError, EOFError):
            return "corrupt"
        return "gz"
    if len(head) >= 262 and head[257:262] == b"ustar":
        return "tar"
    if len(head) >= 68 and head[60:68] == b"BOOKMOBI":
        return "mobi"
    if head.startswith(b"PK\x03\x04") or head.startswith(b"PK\x05\x06"):
        return _zip_kind(path)
    if head.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
        return hint if hint in OLE_FAMILY else "ole"
    if head.startswith(b"{\\rtf"):
        return "rtf"
    if head.startswith(b"ID3"):
        return hint if hint in ("mp3", "aac") else "mp3"
    if len(head) >= 2 and head[0] == 0xFF and (head[1] & 0xE0) == 0xE0:
        return "aac" if (head[1] & 0x06) == 0 else "mp3"
    if _looks_like_text(head):
        stripped = head.lstrip(b"\xef\xbb\xbf \t\r\n").lower()
        if b"<svg" in stripped[:4096] and (
            stripped.startswith(b"<?xml") or stripped.startswith(b"<svg") or stripped.startswith(b"<!--")
            or stripped.startswith(b"<!doctype svg")
        ):  # fmt: skip
            return "svg"
        return hint if hint in TEXT_FAMILY else "txt"
    return None


def label_for(detected: str | None) -> str:
    if detected is None:
        return "unknown"
    if detected in FORMATS:
        return FORMATS[detected].label
    return {"executable": "executable program", "corrupt": "damaged file", "ole": "legacy Office file"}.get(
        detected, detected
    )
