"""Audio/video conversion with FFmpeg; real progress from ``-progress pipe:1``."""

from __future__ import annotations

import json
from typing import Any

from ..storage import output_name
from ..worker_context import Context, WorkerError

AUDIO_TARGETS = {"mp3", "wav", "aac", "flac", "ogg"}


def probe(ctx: Context) -> dict[str, Any]:
    ffprobe = ctx.tool("ffprobe")
    lines: list[str] = []
    res = ctx.run(
        [ffprobe, "-v", "error", "-print_format", "json", "-show_format", "-show_streams", str(ctx.first.path)],
        on_line=lines.append,
    )
    if res.returncode != 0:
        raise WorkerError("corrupt_file")
    try:
        data: dict[str, Any] = json.loads("\n".join(lines))
    except ValueError:
        raise WorkerError("corrupt_file") from None
    return data


def _audio_args(target: str, bitrate: str) -> list[str]:
    return {
        "mp3": ["-c:a", "libmp3lame", "-b:a", bitrate],
        "aac": ["-c:a", "aac", "-b:a", bitrate, "-f", "adts"],
        "ogg": ["-c:a", "libvorbis", "-b:a", bitrate],
        "wav": ["-c:a", "pcm_s16le"],
        "flac": ["-c:a", "flac"],
    }[target]


def _video_args(target: str) -> list[str]:
    x264 = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p"]
    return {
        "mp4": [*x264, "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart"],
        "mov": [*x264, "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart"],
        "mkv": [*x264, "-c:a", "aac", "-b:a", "160k"],
        "avi": ["-c:v", "mpeg4", "-q:v", "4", "-c:a", "libmp3lame", "-b:a", "192k"],
        "webm": ["-c:v", "libvpx-vp9", "-b:v", "0", "-crf", "34", "-deadline", "realtime", "-cpu-used", "8",
                 "-row-mt", "1", "-pix_fmt", "yuv420p", "-c:a", "libopus", "-b:a", "128k"],
    }[target]  # fmt: skip


def convert(ctx: Context) -> None:
    ffmpeg = ctx.tool("ffmpeg")
    info = probe(ctx)
    streams = info.get("streams", [])
    has_audio = any(s.get("codec_type") == "audio" for s in streams)
    has_video = any(
        s.get("codec_type") == "video" and not (s.get("disposition") or {}).get("attached_pic") for s in streams
    )
    try:
        duration = float(info.get("format", {}).get("duration") or 0)
    except (TypeError, ValueError):
        duration = 0.0
    max_dur = float(ctx.limits["max_media_duration_seconds"])
    if duration > max_dur:
        raise WorkerError("resource_limit", detail=f"media longer than {int(max_dur // 60)} minutes")

    target = ctx.target
    audio_only = target in AUDIO_TARGETS
    if audio_only and not has_audio:
        raise WorkerError("invalid_request", detail="the file has no audio track")
    if not audio_only and not has_video:
        raise WorkerError("invalid_request", detail="the file has no video track")

    out = ctx.output_dir / output_name(ctx.first.name, target)
    args = [ffmpeg, "-hide_banner", "-nostdin", "-y", "-i", str(ctx.first.path)]
    if duration <= 0:
        # Unknown duration: still bound the output length.
        args += ["-t", str(int(max_dur))]
    if audio_only:
        args += ["-vn", "-sn", "-dn", "-map", "0:a:0", *_audio_args(target, str(ctx.options.get("bitrate", "192k")))]
    else:
        args += ["-map", "0:v:0"]
        if has_audio:
            args += ["-map", "0:a:0?"]
        args += ["-sn", "-dn"]
        res_opt = str(ctx.options.get("resolution", "original"))
        if res_opt == "original":
            vf = "scale=trunc(iw/2)*2:trunc(ih/2)*2"
        else:
            vf = f"scale=-2:'min(ih,{int(res_opt)})'"
        args += ["-vf", vf, *_video_args(target)]
    args += ["-fs", str(int(ctx.limits["max_output_bytes"])), "-progress", "pipe:1", "-nostats", str(out)]

    def on_line(line: str) -> None:
        if duration > 0 and (line.startswith("out_time_us=") or line.startswith("out_time_ms=")):
            try:
                us = int(line.split("=", 1)[1])
            except ValueError:
                return
            ctx.progress(min(0.99, us / 1_000_000 / duration))

    res = ctx.run(args, on_line=on_line)
    if res.returncode != 0 or not out.is_file() or out.stat().st_size == 0:
        tail = res.stderr_tail.lower()
        if "invalid data" in tail or "could not find codec" in tail or "moov atom not found" in tail:
            raise WorkerError("corrupt_file")
        raise WorkerError("conversion_failed")
    if out.stat().st_size >= int(ctx.limits["max_output_bytes"]):
        raise WorkerError("output_too_large")
    ctx.progress(1.0)
    ctx.add_output(out, out.name, target)
