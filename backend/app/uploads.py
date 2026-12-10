"""Receive, store and validate uploaded files into an isolated job directory."""

from __future__ import annotations

import shutil
from pathlib import Path

from starlette.datastructures import UploadFile

from .config import Settings
from .errors import AppError
from .formats import detect_format, format_from_filename, is_dangerous_name, label_for
from .jobs import InputFile
from .storage import sanitize_filename, sanitize_relative_path

COMPATIBLE = {("gz", "tgz")}  # (operation source, detected) pairs that are acceptable


def _human(n: int) -> str:
    return f"{n // (1024 * 1024)} MB" if n >= 1024 * 1024 else f"{n // 1024} KB"


def _copy(upload: UploadFile, dest: Path, limit: int) -> int:
    written = 0
    upload.file.seek(0)
    with open(dest, "xb") as out:
        while True:
            chunk = upload.file.read(1024 * 1024)
            if not chunk:
                break
            written += len(chunk)
            if written > limit:
                raise AppError("file_too_large", limit=_human(limit))
            out.write(chunk)
    return written


def store_upload(
    upload: UploadFile,
    input_dir: Path,
    index: int,
    expected: str,
    settings: Settings,
    relative_path: str | None = None,
) -> InputFile:
    """Validate one upload. ``expected`` is a format id or ``"any"`` (archive creation)."""
    raw_name = upload.filename or "file"
    name = sanitize_filename(raw_name)
    limit = settings.max_upload_bytes
    if upload.size is not None and upload.size > limit:
        raise AppError("file_too_large", limit=_human(limit))
    if is_dangerous_name(name):
        raise AppError("dangerous_file")

    if expected == "any":
        ext_fmt = format_from_filename(name)
        suffix = ".bin"
    else:
        ext_fmt = format_from_filename(name)
        if ext_fmt != expected and (expected, ext_fmt) not in COMPATIBLE:
            raise AppError("unsupported_format")
        suffix = f".{expected}"

    dest = input_dir / f"{index:03d}{suffix}"
    size = _copy(upload, dest, limit)
    if size == 0:
        raise AppError("empty_file")

    detected = detect_format(dest, hint=expected if expected != "any" else ext_fmt)
    if detected == "executable":
        raise AppError("dangerous_file")
    if expected == "any":
        fmt = detected if detected and detected not in ("corrupt", "ole") else (ext_fmt or "bin")
    else:
        if detected in (None, "corrupt"):
            raise AppError("invalid_file")
        if detected != expected and (expected, detected) not in COMPATIBLE:
            raise AppError("content_mismatch", detected=label_for(detected))
        fmt = expected

    rel = name
    if relative_path:
        rel = sanitize_relative_path(relative_path) or name
    return InputFile(path=dest, name=name, rel=rel, format=fmt, size=size)


def copy_input(src: InputFile, input_dir: Path) -> InputFile:
    dest = input_dir / src.path.name
    shutil.copyfile(src.path, dest)
    return InputFile(path=dest, name=src.name, rel=src.rel, format=src.format, size=src.size)
