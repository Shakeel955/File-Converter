"""Temporary job storage helpers: random IDs, isolated directories, safe names."""

from __future__ import annotations

import re
import secrets
import shutil
import unicodedata
from pathlib import Path

JOB_ID_RE = re.compile(r"^[A-Za-z0-9_-]{32}$")
ROOT_MARKER = ".fileconverter-jobs-root"
_WINDOWS_RESERVED = {
    "con", "prn", "aux", "nul",
    *(f"com{i}" for i in range(1, 10)),
    *(f"lpt{i}" for i in range(1, 10)),
}  # fmt: skip


def new_job_id() -> str:
    # 24 random bytes -> 32 URL-safe characters (192 bits): unguessable.
    return secrets.token_urlsafe(24)


def is_valid_job_id(job_id: str) -> bool:
    return bool(JOB_ID_RE.fullmatch(job_id or ""))


def sanitize_filename(name: str, default: str = "file", max_len: int = 120) -> str:
    """Return a safe, display-friendly base filename (no directories)."""
    name = unicodedata.normalize("NFKC", name or "")
    name = name.replace("\\", "/").split("/")[-1]
    name = "".join(ch for ch in name if ch.isprintable() and ch not in '<>:"/\\|?*\x00')
    name = re.sub(r"\s+", " ", name).strip(" .")
    if not name:
        name = default
    stem, dot, ext = name.rpartition(".")
    if not dot:
        stem, ext = name, ""
    if stem.lower() in _WINDOWS_RESERVED or not stem:
        stem = f"_{stem}" if stem else default
    ext = ext[:15]
    max_stem = max(1, max_len - len(ext) - 1)
    stem = stem[:max_stem]
    return f"{stem}.{ext}" if ext else stem


def sanitize_relative_path(rel: str, max_depth: int = 16) -> str | None:
    """Sanitise an archive-internal relative path. Returns None when unsafe."""
    rel = (rel or "").replace("\\", "/")
    if rel.startswith("/") or re.match(r"^[A-Za-z]:", rel):
        return None
    parts = [p for p in rel.split("/") if p not in ("", ".")]
    if not parts or len(parts) > max_depth or any(p == ".." for p in parts):
        return None
    clean = [sanitize_filename(p, default="item") for p in parts]
    return "/".join(clean)


def output_name(original: str, new_ext: str) -> str:
    base = sanitize_filename(original)
    lower = base.lower()
    for multi in (".tar.gz",):
        if lower.endswith(multi):
            base = base[: -len(multi)]
            break
    else:
        stem, dot, _ = base.rpartition(".")
        if dot and stem:
            base = stem
    return sanitize_filename(f"{base}.{new_ext.lstrip('.')}")


def ensure_root(root: Path) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    marker = root / ROOT_MARKER
    if not marker.exists():
        marker.write_text("Temporary job storage for the file converter. Safe to delete.\n", encoding="utf-8")
    return root


def job_dir(root: Path, job_id: str) -> Path:
    if not is_valid_job_id(job_id):
        raise ValueError("invalid job id")
    path = (root / job_id).resolve()
    if path.parent != root.resolve():
        raise ValueError("job path escapes root")
    return path


def remove_tree(path: Path) -> None:
    shutil.rmtree(path, ignore_errors=True)


def is_within(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False
