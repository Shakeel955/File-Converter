"""Safe subprocess execution: argument arrays only, timeouts, process-tree kill."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

IS_WINDOWS = sys.platform == "win32"


class ProcessTimeout(Exception):
    pass


class ProcessCancelled(Exception):
    pass


@dataclass
class ProcessResult:
    returncode: int
    stderr_tail: str


def kill_tree(proc: subprocess.Popen[bytes]) -> None:
    if proc.poll() is not None:
        return
    try:
        if IS_WINDOWS:
            subprocess.run(
                ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                capture_output=True,
                check=False,
                creationflags=subprocess.CREATE_NO_WINDOW,  # type: ignore[attr-defined]
            )
        else:
            os.killpg(proc.pid, signal.SIGKILL)  # type: ignore[attr-defined,unused-ignore]
    except (OSError, ProcessLookupError):
        pass
    try:
        proc.kill()
        proc.wait(timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        pass


def run_process(
    args: list[str],
    *,
    timeout: float,
    cwd: Path | None = None,
    env: Mapping[str, str] | None = None,
    on_stdout_line: Callable[[str], None] | None = None,
    cancel_event: threading.Event | None = None,
    deadline: float | None = None,
) -> ProcessResult:
    """Run ``args`` (never through a shell). Kills the whole tree on timeout/cancel."""
    if not args or not isinstance(args, list):
        raise ValueError("args must be a non-empty list")
    flags = 0
    if IS_WINDOWS:
        flags = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP  # type: ignore[attr-defined,unused-ignore]
    proc = subprocess.Popen(
        args,
        cwd=str(cwd) if cwd else None,
        env=dict(env) if env is not None else None,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        creationflags=flags,
        start_new_session=not IS_WINDOWS,
    )
    stderr_chunks: list[bytes] = []

    def _read_stdout() -> None:
        assert proc.stdout is not None
        for raw in proc.stdout:
            if on_stdout_line is not None:
                try:
                    on_stdout_line(raw.decode("utf-8", "replace").rstrip("\r\n"))
                except Exception:  # noqa: BLE001 - callback must not kill the reader
                    pass

    def _read_stderr() -> None:
        assert proc.stderr is not None
        for raw in proc.stderr:
            stderr_chunks.append(raw)
            if len(stderr_chunks) > 200:
                del stderr_chunks[:100]

    t_out = threading.Thread(target=_read_stdout, daemon=True)
    t_err = threading.Thread(target=_read_stderr, daemon=True)
    t_out.start()
    t_err.start()
    end = time.monotonic() + timeout
    if deadline is not None:
        end = min(end, deadline)
    try:
        while True:
            if proc.poll() is not None:
                break
            if cancel_event is not None and cancel_event.is_set():
                kill_tree(proc)
                raise ProcessCancelled()
            if time.monotonic() > end:
                kill_tree(proc)
                raise ProcessTimeout()
            time.sleep(0.1)
    finally:
        if proc.poll() is None:
            kill_tree(proc)
        t_out.join(timeout=5)
        t_err.join(timeout=5)
    tail = b"".join(stderr_chunks)[-4000:].decode("utf-8", "replace")
    return ProcessResult(proc.returncode, tail)
