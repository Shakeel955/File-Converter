"""Validated application settings.

All operational limits live here and are read from environment variables
(prefix ``FC_``) or a ``.env`` file. Nothing else in the code base should
hard-code limits or paths.
"""

from __future__ import annotations

import tempfile
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

MB = 1024 * 1024


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="FC_", extra="ignore", env_file_encoding="utf-8")

    environment: Literal["development", "production", "test"] = "development"

    # Upload / request limits
    max_upload_mb: int = Field(100, ge=1, le=4096)
    max_files_per_archive: int = Field(20, ge=1, le=500)
    max_archive_input_total_mb: int = Field(200, ge=1, le=8192)
    max_batch_files: int = Field(10, ge=1, le=100)

    # Lifecycle
    retention_minutes: int = Field(60, ge=1, le=24 * 60)
    delete_after_download_seconds: int = Field(120, ge=0, le=24 * 3600)
    cleanup_interval_seconds: int = Field(60, ge=5, le=3600)
    temp_dir: Path | None = None

    # Processing limits
    max_concurrent_jobs: int = Field(2, ge=1, le=64)
    max_queued_jobs: int = Field(20, ge=1, le=10_000)
    # Hold status requests of unfinished jobs open for up to this long. Needed on
    # request-driven hosts (Vercel), which may pause an instance with no open request.
    job_poll_wait_seconds: int = Field(0, ge=0, le=60)
    timeout_default_seconds: int = Field(120, ge=5)
    timeout_office_seconds: int = Field(240, ge=10)
    timeout_media_seconds: int = Field(900, ge=10)
    max_output_mb: int = Field(500, ge=1)
    max_image_pixels: int = Field(100_000_000, ge=1_000_000)
    max_pdf_pages: int = Field(300, ge=1)
    max_media_duration_seconds: int = Field(1800, ge=1)
    max_extract_files: int = Field(1000, ge=1)
    max_extract_total_mb: int = Field(500, ge=1)
    max_compression_ratio: int = Field(200, ge=2)

    # Network / abuse
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    rate_limit_requests: int = Field(60, ge=1)
    rate_limit_window_seconds: int = Field(600, ge=1)
    trust_proxy_headers: bool = False

    # Optional explicit tool paths (otherwise auto-detected)
    ffmpeg_path: str | None = None
    ffprobe_path: str | None = None
    soffice_path: str | None = None
    tesseract_path: str | None = None
    tesseract_lang: str = "eng"
    sevenzip_path: str | None = None
    ebook_convert_path: str | None = None
    # RAR extraction works through 7-Zip but cannot be covered by the bundled
    # test-suite (RAR archives cannot be created with free tools). Enable only
    # after verifying with your own sample (see docs/KNOWN_LIMITATIONS.md).
    enable_rar: bool = False

    # Video tools: by default only the everyday conversions are offered
    # (MOV/MKV/AVI/WEBM -> MP4, MP4 -> MP3, auto captions). Set true to also
    # list every video<->video pair and WAV/AAC audio extraction again.
    all_video_tools: bool = False

    # AI auto-captions (faster-whisper). The library is installed with
    # `pip install --target <whisper_libs_dir> faster-whisper` and the model is
    # downloaded into <whisper_model_dir>; both may live on any drive.
    whisper_libs_dir: Path | None = None
    whisper_model_dir: Path | None = None
    whisper_model: Literal["tiny", "base", "small", "medium", "large-v3"] = "small"
    whisper_threads: int = Field(0, ge=0, le=64)  # 0 = let the library decide

    @field_validator("tesseract_lang")
    @classmethod
    def _lang(cls, v: str) -> str:
        import re

        if not re.fullmatch(r"[A-Za-z_+]{2,40}", v):
            raise ValueError("invalid tesseract language spec")
        return v

    # ---- derived values -------------------------------------------------
    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * MB

    @property
    def max_request_bytes(self) -> int:
        # Largest legitimate request is an archive-creation upload.
        return max(self.max_upload_bytes, self.max_archive_input_total_mb * MB) + 2 * MB

    @property
    def max_output_bytes(self) -> int:
        return self.max_output_mb * MB

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def jobs_root(self) -> Path:
        base = self.temp_dir or Path(tempfile.gettempdir()) / "fileconverter-jobs"
        return Path(base).resolve()

    def timeout_for(self, kind: str) -> int:
        return {
            "office": self.timeout_office_seconds,
            "media": self.timeout_media_seconds,
        }.get(kind, self.timeout_default_seconds)


@lru_cache
def get_settings() -> Settings:
    return Settings()
