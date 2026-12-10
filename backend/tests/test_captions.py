"""Reduced everyday video tool set and AI auto-captions."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.main import create_app
from app.registry import OPERATIONS
from app.tools import ToolRegistry, detect_whisper

from .conftest import make_settings, submit, wait_for
from .fixtures import FixtureFactory

SPOKEN = "Hello everyone. Welcome to the file converter. This video has automatic captions."


def test_only_everyday_video_tools_are_listed() -> None:
    video = {op.id for op in OPERATIONS.values() if op.category == "video"}
    assert video == {"mov-to-mp4", "mkv-to-mp4", "avi-to-mp4", "webm-to-mp4", "mp4-to-mp3", "video-auto-captions"}


def test_captions_tool_accepts_every_video_format(client: TestClient) -> None:
    caps = client.get("/api/capabilities").json()
    op = next(o for o in caps["operations"] if o["id"] == "video-auto-captions")
    assert op["kind"] == "captions"
    assert set(op["sources"]) == {"mp4", "mov", "mkv", "avi", "webm"}
    assert {o["key"] for o in op["options"]} == {"language", "output", "size"}


def test_captions_rejects_non_video(client: TestClient, fixtures: FixtureFactory) -> None:
    pdf = fixtures.get("pdf")
    r = submit(client, "video-auto-captions", [(pdf.name, pdf.read_bytes())])
    assert r.status_code in (415, 422, 503)


# ---------------------------------------------------------------- end to end
def _whisper_settings() -> Settings:
    return Settings()  # reads backend/.env, where FC_WHISPER_* point at the local install


def _speech_video(dest: Path, ffmpeg: str) -> Path:
    """MP4 with real speech, made with the Windows text-to-speech engine."""
    wav = dest.with_suffix(".wav")
    ps = (
        "Add-Type -AssemblyName System.Speech; $s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
        f"$s.Rate = -1; $s.SetOutputToWaveFile('{wav}'); $s.Speak('{SPOKEN}'); $s.Dispose()"
    )
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True, capture_output=True, timeout=120)
    subprocess.run(
        [ffmpeg, "-hide_banner", "-y", "-f", "lavfi", "-i", "color=c=0x334455:s=640x360:r=25", "-i", str(wav),
         "-shortest", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-f", "mov", str(dest)],
        check=True, capture_output=True, timeout=120,
    )  # fmt: skip
    return dest


@pytest.mark.slow
@pytest.mark.skipif(sys.platform != "win32", reason="speech fixture uses Windows text-to-speech")
def test_auto_captions_end_to_end(tmp_path: Path) -> None:
    env = _whisper_settings()
    if not detect_whisper(env).available:
        pytest.skip("faster-whisper library/model not configured (FC_WHISPER_LIBS_DIR / FC_WHISPER_MODEL_DIR)")
    settings = make_settings(
        tmp_path / "jobs",
        whisper_libs_dir=env.whisper_libs_dir,
        whisper_model_dir=env.whisper_model_dir,
        whisper_model=env.whisper_model,
    )
    ffmpeg = ToolRegistry(settings).paths()["ffmpeg"]
    video = _speech_video(tmp_path / "talk.mov", ffmpeg)  # a MOV: the tool takes every video format

    with TestClient(create_app(settings)) as c:
        r = submit(c, "video-auto-captions", [(video.name, video.read_bytes())], {"language": "en"})
        assert r.status_code == 202, r.text
        job = wait_for(c, r.json()["job_id"], timeout=600)
        assert job["status"] == "succeeded", job
        names = [o["name"] for o in job["outputs"]]
        assert names == ["talk-captions.mp4", "talk.srt"]

        srt = c.get(f"/api/jobs/{job['job_id']}/download", params={"index": 1}).content.decode("utf-8")
        assert "-->" in srt
        text = " ".join(srt.lower().split())  # captions wrap across lines
        for word in ("welcome", "file converter", "captions"):
            assert word in text, srt
        mp4 = c.get(f"/api/jobs/{job['job_id']}/download", params={"index": 0})
        assert mp4.status_code == 200 and mp4.content[4:8] == b"ftyp"

        # SRT-only mode returns just the subtitle file
        r = submit(c, "video-auto-captions", [(video.name, video.read_bytes())], {"output": "srt"})
        job = wait_for(c, r.json()["job_id"], timeout=600)
        assert job["status"] == "succeeded", job
        assert [o["name"] for o in job["outputs"]] == ["talk.srt"]
