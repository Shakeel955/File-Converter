"""AI auto-captions: speech recognition with faster-whisper, captions burned in with FFmpeg/libass.

Steps (with real progress):
  1. extract the first audio track as 16 kHz mono WAV          0.00 - 0.05
  2. transcribe it in an isolated helper process -> SRT        0.05 - 0.75 (0.98 for SRT-only)
  3. optionally re-encode the video with the captions on it    0.75 - 0.99
"""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any

from ..storage import output_name
from ..worker_context import Context, WorkerError
from . import media

RUNNER = Path(__file__).resolve().parent.parent / "whisper_runner.py"
FONT_SIZE = {"small": 14, "medium": 18, "large": 24}  # libass units (PlayResY 288)
# Scripts that need a font with the right glyphs; libass shapes them with HarfBuzz.
FONT_FOR_LANGUAGE = {"hi": "Nirmala UI", "bn": "Nirmala UI", "pa": "Nirmala UI"}
DEFAULT_FONT = "Arial"  # covers Latin, Arabic and Urdu


def _ffmpeg_progress(ctx: Context, duration: float, lo: float, hi: float):  # type: ignore[no-untyped-def]
    def on_line(line: str) -> None:
        if duration > 0 and line.startswith(("out_time_us=", "out_time_ms=")):
            try:
                sec = int(line.split("=", 1)[1]) / 1_000_000
            except ValueError:
                return
            ctx.progress(lo + (hi - lo) * min(1.0, sec / duration))

    return on_line


def auto(ctx: Context) -> None:
    wh = ctx.spec.get("whisper")
    if not wh:
        raise WorkerError("dependency_unavailable")
    ffmpeg = ctx.tool("ffmpeg")
    info = media.probe(ctx)
    streams = info.get("streams", [])
    if not any(s.get("codec_type") == "audio" for s in streams):
        raise WorkerError("invalid_request", detail="the video has no sound, so there is nothing to caption")
    has_video = any(
        s.get("codec_type") == "video" and not (s.get("disposition") or {}).get("attached_pic") for s in streams
    )
    if not has_video:
        raise WorkerError("invalid_request", detail="the file has no video track")
    try:
        duration = float(info.get("format", {}).get("duration") or 0)
    except (TypeError, ValueError):
        duration = 0.0
    max_dur = float(ctx.limits["max_media_duration_seconds"])
    if duration > max_dur:
        raise WorkerError("resource_limit", detail=f"media longer than {int(max_dur // 60)} minutes")

    want_video = ctx.options.get("output", "video") == "video"
    t_hi = 0.75 if want_video else 0.98

    # 1. audio for the recogniser
    wav = ctx.work_dir / "speech.wav"
    res = ctx.run(
        [ffmpeg, "-hide_banner", "-nostdin", "-y", "-i", str(ctx.first.path), "-map", "0:a:0", "-vn", "-ac", "1",
         "-ar", "16000", "-c:a", "pcm_s16le", "-t", str(int(max_dur)), "-progress", "pipe:1", "-nostats", str(wav)],
        on_line=_ffmpeg_progress(ctx, duration, 0.0, 0.05),
    )  # fmt: skip
    if res.returncode != 0 or not wav.is_file():
        raise WorkerError("corrupt_file")

    # 2. speech -> SRT (separate process; library and model come from the configured folders)
    srt = ctx.work_dir / "captions.srt"
    env = dict(os.environ)
    env.update({"PYTHONPATH": str(wh["libs"]), "HF_HUB_OFFLINE": "1", "PYTHONIOENCODING": "utf-8"})
    found: dict[str, Any] = {"language": "", "count": 0}

    def on_whisper(line: str) -> None:
        try:
            msg = json.loads(line)
        except ValueError:
            return
        if "language" in msg:
            found["language"] = str(msg["language"] or "")
        if "count" in msg:
            found["count"] = int(msg["count"])
        if "t" in msg and duration > 0:
            ctx.progress(0.05 + (t_hi - 0.05) * min(1.0, float(msg["t"]) / duration))

    language = str(ctx.options.get("language", "auto"))
    res = ctx.run(
        [sys.executable, "-s", str(RUNNER), str(wav), str(srt), str(wh["model_path"]), language,
         str(int(wh.get("threads") or 0))],
        on_line=on_whisper, env=env, cwd=ctx.work_dir,
    )  # fmt: skip
    if res.returncode != 0 or not srt.is_file():
        raise WorkerError("conversion_failed")
    if found["count"] == 0:
        if not want_video:
            raise WorkerError("invalid_request", detail="no speech was detected in this video")
        ctx.warn("No speech was detected in this video, so no captions were added.")

    base = output_name(ctx.first.name, "mp4")[: -len(".mp4")]
    srt_out = ctx.output_dir / f"{base}.srt"

    # 3. burn the captions into the picture
    if want_video:
        out = ctx.output_dir / f"{base}-captions.mp4"
        vf = "scale=trunc(iw/2)*2:trunc(ih/2)*2"
        if found["count"]:
            lang = str(found["language"] or language)
            font = FONT_FOR_LANGUAGE.get(lang, DEFAULT_FONT)
            size = FONT_SIZE.get(str(ctx.options.get("size", "medium")), 18)
            style = (f"FontName={font},FontSize={size},Bold=1,PrimaryColour=&H00FFFFFF,OutlineColour=&H00000000,"
                     "BorderStyle=1,Outline=1.6,Shadow=0,MarginV=20")  # fmt: skip
            # Relative path (cwd = work dir) avoids escaping drive letters inside the filter graph.
            vf += f",subtitles=captions.srt:charenc=UTF-8:force_style='{style}'"
        args = [ffmpeg, "-hide_banner", "-nostdin", "-y", "-i", str(ctx.first.path),
                "-map", "0:v:0", "-map", "0:a:0?", "-sn", "-dn", "-vf", vf, *media._video_args("mp4"),
                "-t", str(int(max_dur)), "-fs", str(int(ctx.limits["max_output_bytes"])),
                "-progress", "pipe:1", "-nostats", str(out)]  # fmt: skip
        res = ctx.run(args, on_line=_ffmpeg_progress(ctx, duration, t_hi, 0.99), cwd=ctx.work_dir)
        if res.returncode != 0 or not out.is_file() or out.stat().st_size == 0:
            raise WorkerError("conversion_failed")
        if out.stat().st_size >= int(ctx.limits["max_output_bytes"]):
            raise WorkerError("output_too_large")
        ctx.add_output(out, out.name, "mp4")

    if found["count"]:
        shutil.copyfile(srt, srt_out)
        ctx.add_output(srt_out, srt_out.name, "srt", "application/x-subrip")
    ctx.progress(1.0)
