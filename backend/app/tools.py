"""Detection of optional external processing tools.

Each tool is resolved from (1) an explicit ``FC_*_PATH`` setting, (2) PATH,
(3) well-known install locations. A tool that cannot be found or does not
respond is reported unavailable; the related operations are disabled.
"""

from __future__ import annotations

import glob
import os
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

from .config import Settings

IS_WINDOWS = sys.platform == "win32"


@dataclass
class ToolStatus:
    name: str
    path: str | None = None
    available: bool = False
    version: str | None = None
    details: set[str] = field(default_factory=set)  # e.g. ffmpeg encoders
    enable_rar: bool = False


def _windows_candidates(tool: str) -> list[str]:
    pf = [
        os.environ.get("ProgramFiles", r"C:\Program Files"),
        os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"),
    ]
    local = os.environ.get("LOCALAPPDATA", "")
    pats: dict[str, list[str]] = {
        "ffmpeg": [rf"{local}\Microsoft\WinGet\Packages\*FFmpeg*\*\bin\ffmpeg.exe", r"C:\ffmpeg\bin\ffmpeg.exe"],
        "ffprobe": [rf"{local}\Microsoft\WinGet\Packages\*FFmpeg*\*\bin\ffprobe.exe", r"C:\ffmpeg\bin\ffprobe.exe"],
        "soffice": [rf"{p}\LibreOffice\program\soffice.com" for p in pf] + [rf"{p}\LibreOffice\program\soffice.exe" for p in pf],
        "tesseract": [rf"{p}\Tesseract-OCR\tesseract.exe" for p in pf] + [rf"{local}\Programs\Tesseract-OCR\tesseract.exe"],
        "7z": [rf"{p}\7-Zip\7z.exe" for p in pf],
        "ebook-convert": [rf"{p}\Calibre2\ebook-convert.exe" for p in pf],
    }  # fmt: skip
    found: list[str] = []
    for pat in pats.get(tool, []):
        found.extend(sorted(glob.glob(pat)))
    return found


def resolve_tool(explicit: str | None, names: list[str], win_key: str) -> str | None:
    if explicit:
        p = Path(explicit)
        return str(p) if p.is_file() else None
    for n in names:
        hit = shutil.which(n)
        if hit:
            return hit
    if IS_WINDOWS:
        cands = _windows_candidates(win_key)
        if cands:
            return cands[0]
    return None


def _run(args: list[str], timeout: float = 20) -> str | None:
    flags = subprocess.CREATE_NO_WINDOW if IS_WINDOWS else 0  # type: ignore[attr-defined]
    try:
        res = subprocess.run(args, capture_output=True, timeout=timeout, check=False, creationflags=flags)
        return (res.stdout or b"").decode("utf-8", "replace") + (res.stderr or b"").decode("utf-8", "replace")
    except (OSError, subprocess.SubprocessError):
        return None


def whisper_model_path(models_dir: Path, model: str) -> Path | None:
    """Folder holding ``model.bin`` for a downloaded faster-whisper model, if present."""
    if not models_dir.is_dir():
        return None
    for hit in sorted(models_dir.glob(f"models--Systran--faster-whisper-{model}/snapshots/*/model.bin")):
        return hit.parent
    direct = models_dir / model / "model.bin"
    return direct.parent if direct.is_file() else None


def detect_whisper(s: Settings) -> ToolStatus:
    """faster-whisper is usable when its library folder and the configured model both exist.

    Nothing is downloaded at runtime: jobs run offline against the local model.
    """
    st = ToolStatus("whisper")
    libs, models = s.whisper_libs_dir, s.whisper_model_dir
    if not libs or not models or not (libs / "faster_whisper" / "__init__.py").is_file():
        return st
    model_path = whisper_model_path(models, s.whisper_model)
    if model_path is None:
        return st
    st.path = str(libs)
    st.available = True
    st.version = s.whisper_model
    st.details = {str(model_path)}
    return st


class ToolRegistry:
    """Caches tool detection; refreshed periodically by the cleanup loop."""

    REFRESH_SECONDS = 600

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._lock = threading.Lock()
        self._tools: dict[str, ToolStatus] = {}
        self._checked_at = 0.0

    def refresh(self) -> dict[str, ToolStatus]:
        s = self.settings
        tools: dict[str, ToolStatus] = {}

        ffmpeg = ToolStatus("ffmpeg", resolve_tool(s.ffmpeg_path, ["ffmpeg"], "ffmpeg"))
        if ffmpeg.path:
            out = _run([ffmpeg.path, "-hide_banner", "-encoders"])
            if out:
                ffmpeg.available = True
                for line in out.splitlines():
                    parts = line.split()
                    if len(parts) >= 2 and len(parts[0]) == 6 and parts[0][0] in "VAS":
                        ffmpeg.details.add(parts[1])
        tools["ffmpeg"] = ffmpeg

        ffprobe = ToolStatus("ffprobe", resolve_tool(s.ffprobe_path, ["ffprobe"], "ffprobe"))
        if ffprobe.path and _run([ffprobe.path, "-version"]):
            ffprobe.available = True
        tools["ffprobe"] = ffprobe

        soffice = ToolStatus("libreoffice", resolve_tool(s.soffice_path, ["soffice", "libreoffice"], "soffice"))
        if soffice.path:
            out = _run([soffice.path, "--headless", "--version"], timeout=60)
            if out and "LibreOffice" in out:
                soffice.available = True
                soffice.version = out.strip().splitlines()[0][:80]
        tools["libreoffice"] = soffice

        tess = ToolStatus("tesseract", resolve_tool(s.tesseract_path, ["tesseract"], "tesseract"))
        if tess.path:
            out = _run([tess.path, "--list-langs"])
            if out:
                langs = {ln.strip() for ln in out.splitlines()[1:] if ln.strip()}
                wanted = set(s.tesseract_lang.split("+"))
                if wanted <= langs:
                    tess.available = True
                    tess.details = langs
        tools["tesseract"] = tess

        sz = ToolStatus("7z", resolve_tool(s.sevenzip_path, ["7z", "7zz", "7za"], "7z"))
        if sz.path:
            out = _run([sz.path, "i"])
            if out and "7-Zip" in out:
                sz.available = True
                sz.details = {"rar"} if "Rar" in out else set()
                sz.enable_rar = s.enable_rar
        tools["7z"] = sz

        calibre = ToolStatus("calibre", resolve_tool(s.ebook_convert_path, ["ebook-convert"], "ebook-convert"))
        if calibre.path and _run([calibre.path, "--version"], timeout=60):
            calibre.available = True
        tools["calibre"] = calibre

        tools["whisper"] = detect_whisper(s)

        with self._lock:
            self._tools = tools
            self._checked_at = time.monotonic()
        return tools

    def get(self) -> dict[str, ToolStatus]:
        with self._lock:
            stale = not self._tools or time.monotonic() - self._checked_at > self.REFRESH_SECONDS
        if stale:
            return self.refresh()
        with self._lock:
            return dict(self._tools)

    def paths(self) -> dict[str, str]:
        return {k: v.path for k, v in self.get().items() if v.available and v.path}
