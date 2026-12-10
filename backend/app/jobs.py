"""In-memory job manager (no database).

Each job owns one isolated directory ``<jobs_root>/<job_id>/`` with ``input/``,
``output/`` and ``work/`` sub-directories. Conversions run in a separate
worker process (``python -m app.worker``) so that timeouts and cancellation
can kill the process tree and a crash in a native library cannot take down
the API server.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from .config import Settings
from .errors import AppError
from .formats import FORMATS, mime_for
from .procs import ProcessCancelled, ProcessTimeout, run_process
from .registry import Operation
from .storage import ROOT_MARKER, ensure_root, is_valid_job_id, is_within, job_dir, new_job_id, remove_tree
from .tools import ToolRegistry

log = logging.getLogger("fileconverter.jobs")
BACKEND_ROOT = Path(__file__).resolve().parent.parent

Status = Literal["queued", "processing", "succeeded", "failed", "cancelled"]


@dataclass
class InputFile:
    path: Path
    name: str  # sanitised original name
    rel: str  # sanitised relative path (archives); equals name otherwise
    format: str
    size: int


@dataclass
class OutputFile:
    index: int
    name: str
    path: Path
    size: int
    content_type: str


@dataclass
class Job:
    id: str
    kind: Literal["job", "pdf_session"]
    operation_id: str
    dir: Path
    created_at: float
    expires_at: float
    status: Status = "queued"
    stage: str = "queued"
    progress: float | None = None
    inputs: list[InputFile] = field(default_factory=list)
    options: dict[str, Any] = field(default_factory=dict)
    outputs: list[OutputFile] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    error: dict[str, Any] | None = None
    meta: dict[str, Any] = field(default_factory=dict)
    started_at: float | None = None
    finished_at: float | None = None
    cancel_event: threading.Event = field(default_factory=threading.Event)
    extra_spec: dict[str, Any] = field(default_factory=dict)

    @property
    def input_dir(self) -> Path:
        return self.dir / "input"

    @property
    def output_dir(self) -> Path:
        return self.dir / "output"

    @property
    def work_dir(self) -> Path:
        return self.dir / "work"

    @property
    def active(self) -> bool:
        return self.status in ("queued", "processing")

    def public(self) -> dict[str, Any]:
        return {
            "job_id": self.id,
            "operation": self.operation_id,
            "status": self.status,
            "stage": self.stage,
            "progress": None if self.progress is None else round(self.progress, 4),
            "created_at": int(self.created_at),
            "expires_at": int(self.expires_at),
            "warnings": self.warnings,
            "error": self.error,
            "outputs": [
                {"index": o.index, "name": o.name, "size": o.size, "content_type": o.content_type} for o in self.outputs
            ]
            if self.status == "succeeded"
            else [],
        }


class JobManager:
    def __init__(self, settings: Settings, tools: ToolRegistry) -> None:
        self.settings = settings
        self.tools = tools
        self.root = settings.jobs_root
        self._jobs: dict[str, Job] = {}
        self._tombstones: dict[str, float] = {}
        self._lock = threading.Lock()
        self._sem: asyncio.Semaphore | None = None
        self._cleanup_task: asyncio.Task[None] | None = None
        self._tasks: set[asyncio.Task[None]] = set()

    # ------------------------------------------------------------------ lifecycle
    async def start(self) -> None:
        ensure_root(self.root)
        self.purge_orphans(startup=True)
        self._sem = asyncio.Semaphore(self.settings.max_concurrent_jobs)
        self._cleanup_task = asyncio.create_task(self._cleanup_loop())

    async def stop(self) -> None:
        if self._cleanup_task:
            self._cleanup_task.cancel()
        for job in list(self._jobs.values()):
            job.cancel_event.set()
        for t in list(self._tasks):
            t.cancel()
        with self._lock:
            jobs = list(self._jobs.values())
            self._jobs.clear()
        for job in jobs:
            remove_tree(job.dir)

    async def _cleanup_loop(self) -> None:
        while True:
            await asyncio.sleep(self.settings.cleanup_interval_seconds)
            try:
                await asyncio.to_thread(self.cleanup_expired)
                await asyncio.to_thread(self.purge_orphans)
            except Exception:
                log.exception("cleanup cycle failed")

    # ------------------------------------------------------------------ creation
    def new_job_dir(self) -> tuple[str, Path]:
        ensure_root(self.root)
        job_id = new_job_id()
        path = job_dir(self.root, job_id)
        for sub in ("input", "output", "work"):
            (path / sub).mkdir(parents=True, exist_ok=False)
        return job_id, path

    def register(
        self,
        job_id: str,
        path: Path,
        operation_id: str,
        *,
        kind: Literal["job", "pdf_session"] = "job",
        inputs: list[InputFile] | None = None,
        options: dict[str, Any] | None = None,
        meta: dict[str, Any] | None = None,
    ) -> Job:
        now = time.time()
        job = Job(
            id=job_id,
            kind=kind,
            operation_id=operation_id,
            dir=path,
            created_at=now,
            expires_at=now + self.settings.retention_minutes * 60,
            inputs=inputs or [],
            options=options or {},
            meta=meta or {},
        )
        with self._lock:
            self._jobs[job_id] = job
        return job

    def queued_count(self) -> int:
        with self._lock:
            return sum(1 for j in self._jobs.values() if j.kind == "job" and j.active)

    def ensure_capacity(self) -> None:
        if self.queued_count() >= self.settings.max_queued_jobs:
            raise AppError("server_busy")

    def submit(self, job: Job, op: Operation) -> None:
        task = asyncio.create_task(self._run(job, op))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    async def run_inline(self, job: Job, op: Operation) -> None:
        """Run a job and wait for it (used for quick editor inspections)."""
        await self._run(job, op)

    async def _run(self, job: Job, op: Operation) -> None:
        assert self._sem is not None
        async with self._sem:
            if job.cancel_event.is_set() or job.status != "queued":
                return
            job.status = "processing"
            job.stage = "processing"
            job.started_at = time.time()
            await asyncio.to_thread(self._execute, job, op)

    # ------------------------------------------------------------------ execution
    def _worker_env(self, job: Job) -> dict[str, str]:
        keep = ("PATH", "SYSTEMROOT", "SystemRoot", "WINDIR", "COMSPEC", "PATHEXT", "LANG", "LC_ALL",
                "TESSDATA_PREFIX", "PROGRAMFILES", "ProgramFiles", "LOCALAPPDATA", "APPDATA",
                "USERPROFILE", "HOME", "NUMBER_OF_PROCESSORS", "PROCESSOR_ARCHITECTURE")  # fmt: skip
        env = {k: v for k, v in os.environ.items() if k in keep}
        tmp = str(job.work_dir)
        env.update(
            {
                "TEMP": tmp,
                "TMP": tmp,
                "TMPDIR": tmp,
                "PYTHONIOENCODING": "utf-8",
                "PYTHONDONTWRITEBYTECODE": "1",
                "CALIBRE_CONFIG_DIRECTORY": str(job.work_dir / "calibre"),
                "CALIBRE_TEMP_DIR": tmp,
            }
        )
        return env

    def _whisper_spec(self) -> dict[str, Any] | None:
        wh = self.tools.get().get("whisper")
        if not wh or not wh.available or not wh.details:
            return None
        return {
            "libs": wh.path,
            "model_path": next(iter(wh.details)),
            "threads": self.settings.whisper_threads,
        }

    def _execute(self, job: Job, op: Operation) -> None:
        s = self.settings
        spec = {
            "job_id": job.id,
            "operation": op.id,
            "adapter": op.adapter,
            # Tools accepting several formats report the actual input format to the adapter.
            "source": job.inputs[0].format if op.extra_sources and job.inputs else op.source,
            "target": op.target,
            "options": job.options,
            "inputs": [{"path": str(i.path), "name": i.name, "rel": i.rel, "format": i.format} for i in job.inputs],
            "output_dir": str(job.output_dir),
            "work_dir": str(job.work_dir),
            "tools": self.tools.paths(),
            "tesseract_lang": s.tesseract_lang,
            "whisper": self._whisper_spec(),
            "limits": {
                "max_image_pixels": s.max_image_pixels,
                "max_pdf_pages": s.max_pdf_pages,
                "max_media_duration_seconds": s.max_media_duration_seconds,
                "max_output_bytes": s.max_output_bytes,
                "max_extract_files": s.max_extract_files,
                "max_extract_total_bytes": s.max_extract_total_mb * 1024 * 1024,
                "max_compression_ratio": s.max_compression_ratio,
                "timeout_seconds": s.timeout_for(op.timeout_class),
            },
            **job.extra_spec,
        }
        spec_path = job.work_dir / "spec.json"
        result_path = job.work_dir / "result.json"
        spec_path.write_text(json.dumps(spec), encoding="utf-8")

        def on_line(line: str) -> None:
            if not line.startswith("{"):
                return
            try:
                msg = json.loads(line)
            except ValueError:
                return
            if "progress" in msg and isinstance(msg["progress"], (int, float)):
                job.progress = max(0.0, min(1.0, float(msg["progress"])))
            if "stage" in msg and isinstance(msg["stage"], str) and msg["stage"] in ("processing", "finalizing"):
                job.stage = msg["stage"]

        started = time.monotonic()
        code = "ok"
        try:
            res = run_process(
                [sys.executable, "-m", "app.worker", str(spec_path)],
                timeout=s.timeout_for(op.timeout_class) + 15,
                cwd=BACKEND_ROOT,
                env=self._worker_env(job),
                on_stdout_line=on_line,
                cancel_event=job.cancel_event,
            )
            result: dict[str, Any] = {}
            if result_path.is_file():
                try:
                    result = json.loads(result_path.read_text(encoding="utf-8"))
                except ValueError:
                    result = {}
            if not result:
                log.warning("job=%s worker exited %s without result: %s", job.id[:8], res.returncode,
                            res.stderr_tail[-800:])  # fmt: skip
                raise AppError("conversion_failed")
            if not result.get("ok"):
                err = result.get("error") or {}
                if err.get("code") == "conversion_failed" and res.stderr_tail.strip():
                    log.warning("job=%s worker error: %s", job.id[:8], res.stderr_tail[-1500:])
                raise AppError(str(err.get("code", "conversion_failed")), **(err.get("params") or {}))
            job.stage = "finalizing"
            self._collect_outputs(job, op, result)
            job.warnings.extend(w for w in result.get("warnings", []) if isinstance(w, str))
            job.status = "succeeded"
            job.stage = "completed"
            job.progress = 1.0
        except ProcessCancelled:
            code = "cancelled"
            job.status = "cancelled"
            job.stage = "cancelled"
            job.error = AppError("cancelled").to_dict()
        except ProcessTimeout:
            code = "timeout"
            self._fail(job, AppError("timeout"))
        except AppError as exc:
            code = exc.code
            self._fail(job, exc)
        except Exception:
            code = "internal_error"
            log.exception("job=%s unexpected failure", job.id[:8])
            self._fail(job, AppError("internal_error", reference=job.id[:8]))
        finally:
            job.finished_at = time.time()
            log.info(
                "job=%s op=%s status=%s code=%s duration=%.2fs",
                job.id[:8], op.id, job.status, code, time.monotonic() - started,
            )  # fmt: skip
            if job.status != "succeeded":
                # Release disk space immediately; keep metadata for status polling.
                remove_tree(job.output_dir)
                remove_tree(job.work_dir)

    def _fail(self, job: Job, exc: AppError) -> None:
        job.status = "failed"
        job.stage = "failed"
        job.progress = None
        job.error = exc.to_dict()
        if exc.code == "internal_error":
            job.error["reference"] = job.id[:8]

    def _collect_outputs(self, job: Job, op: Operation, result: dict[str, Any]) -> None:
        outputs: list[OutputFile] = []
        total = 0
        for idx, item in enumerate(result.get("outputs", [])):
            p = Path(item["path"]).resolve()
            if not is_within(p, job.output_dir) or not p.is_file():
                raise AppError("conversion_failed")
            size = p.stat().st_size
            if size == 0:
                raise AppError("conversion_failed")
            total += size
            fmt = item.get("format") or ""
            outputs.append(
                OutputFile(
                    index=idx,
                    name=str(item.get("name") or p.name)[:200],
                    path=p,
                    size=size,
                    content_type=mime_for(fmt)
                    if fmt in FORMATS
                    else str(item.get("content_type") or "application/octet-stream"),
                )
            )
        if not outputs:
            raise AppError("conversion_failed")
        if total > self.settings.max_output_bytes:
            raise AppError("output_too_large")
        job.outputs = outputs

    # ------------------------------------------------------------------ access
    def get(self, job_id: str, kind: str | None = "job") -> Job:
        if not is_valid_job_id(job_id):
            raise AppError("not_found")
        with self._lock:
            job = self._jobs.get(job_id)
            tomb = job_id in self._tombstones
        if job is None or (kind is not None and job.kind != kind):
            raise AppError("expired" if tomb else "not_found")
        if time.time() > job.expires_at and not job.active:
            self.remove(job_id)
            raise AppError("expired")
        return job

    def cancel(self, job_id: str, kind: str | None = "job") -> None:
        job = self.get(job_id, kind=kind)
        job.cancel_event.set()
        if job.status == "queued":
            job.status = "cancelled"
            job.stage = "cancelled"
        self.remove(job_id)

    def remove(self, job_id: str) -> None:
        with self._lock:
            job = self._jobs.pop(job_id, None)
            self._tombstones[job_id] = time.time()
        if job is not None:
            job.cancel_event.set()
            remove_tree(job.dir)

    def mark_downloaded(self, job: Job) -> None:
        grace = self.settings.delete_after_download_seconds
        job.expires_at = min(job.expires_at, time.time() + grace)
        if grace == 0:
            self.remove(job.id)

    # ------------------------------------------------------------------ cleanup
    def cleanup_expired(self) -> int:
        now = time.time()
        removed = 0
        with self._lock:
            candidates = list(self._jobs.values())
            for jid, t in list(self._tombstones.items()):
                if now - t > 24 * 3600:
                    del self._tombstones[jid]
        for job in candidates:
            if now > job.expires_at:
                if job.active:
                    job.cancel_event.set()  # runaway job past retention: stop it
                self.remove(job.id)
                removed += 1
        return removed

    def purge_orphans(self, startup: bool = False) -> int:
        """Delete job directories that no in-memory job owns (abandoned/crash leftovers)."""
        if not (self.root / ROOT_MARKER).exists():
            return 0
        with self._lock:
            known = set(self._jobs)
        removed = 0
        max_age = 0 if startup else self.settings.retention_minutes * 60
        now = time.time()
        for child in self.root.iterdir():
            if child.name == ROOT_MARKER or not child.is_dir():
                continue
            if not is_valid_job_id(child.name) or child.name in known:
                continue
            try:
                age = now - child.stat().st_mtime
            except OSError:
                continue
            if age >= max_age or startup:
                remove_tree(child)
                removed += 1
        return removed

    def stats(self) -> dict[str, int]:
        with self._lock:
            return {"jobs": len(self._jobs)}
