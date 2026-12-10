"""Speech-to-subtitles helper, run as a separate process by the captions adapter.

Standalone on purpose: it imports only the standard library and faster-whisper
(from the folder given in PYTHONPATH), never the ``app`` package, so the
speech-recognition dependencies stay isolated from the web application.

Usage: python whisper_runner.py <audio.wav> <out.srt> <model_dir> <language|auto> <threads>
Prints JSON lines: {"language": ..} once, {"t": seconds} per segment, {"count": n} at the end.
"""

from __future__ import annotations

import json
import sys
import textwrap

MAX_CHARS = 42  # per caption line (broadcast convention)
MAX_LINES = 2


def _ts(sec: float) -> str:
    ms = max(0, round(sec * 1000))
    h, ms = divmod(ms, 3_600_000)
    m, ms = divmod(ms, 60_000)
    s, ms = divmod(ms, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{ms:03d}"


def _chunks(text: str, start: float, end: float) -> list[tuple[float, float, str]]:
    """Split one recognised segment into captions of at most 2 lines x 42 chars, timed by length."""
    # Balance the lines: e.g. 90 chars become 2 captions of ~2x23 chars, not 42+42+6 (a lone word).
    n_blocks = max(1, -(-len(text) // (MAX_CHARS * MAX_LINES)))
    while True:
        width = min(MAX_CHARS, -(-len(text) // (n_blocks * MAX_LINES)) + 6)
        lines = textwrap.wrap(text, width) or [text]
        if len(lines) <= n_blocks * MAX_LINES:
            break
        n_blocks += 1  # word breaks left a remainder: spread over one more caption
    blocks = ["\n".join(lines[i : i + MAX_LINES]) for i in range(0, len(lines), MAX_LINES)]
    total = sum(len(b) for b in blocks) or 1
    out, t = [], start
    for b in blocks:
        dur = (end - start) * len(b) / total
        out.append((t, t + dur, b))
        t += dur
    return out


def main(argv: list[str]) -> int:
    wav, srt, model_dir, language, threads = argv[1], argv[2], argv[3], argv[4], int(argv[5])
    import wave

    import numpy as np
    from faster_whisper import WhisperModel

    # The adapter already produced 16 kHz mono 16-bit PCM, so read it directly instead of
    # going through faster-whisper's PyAV decoder (version-sensitive and not needed here).
    with wave.open(wav, "rb") as w:
        if w.getframerate() != 16000 or w.getnchannels() != 1 or w.getsampwidth() != 2:
            raise SystemExit("expected 16 kHz mono 16-bit WAV")
        audio = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0

    model = WhisperModel(model_dir, device="cpu", compute_type="int8", cpu_threads=threads, local_files_only=True)
    segments, info = model.transcribe(
        audio,
        language=None if language == "auto" else language,
        vad_filter=True,  # skip silence/music so it is not "transcribed" into noise
        beam_size=5,
        condition_on_previous_text=False,  # avoids repeated-line loops on long videos
    )
    print(json.dumps({"language": info.language, "duration": info.duration}), flush=True)
    n = 0
    with open(srt, "w", encoding="utf-8", newline="\n") as fh:
        for seg in segments:
            text = " ".join(seg.text.split())
            if text:
                for a, b, block in _chunks(text, seg.start, seg.end):
                    n += 1
                    fh.write(f"{n}\n{_ts(a)} --> {_ts(b)}\n{block}\n\n")
            print(json.dumps({"t": seg.end}), flush=True)
    print(json.dumps({"count": n}), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
