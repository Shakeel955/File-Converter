"""Worker-side context and error types (imported by adapters and the worker entry point).

Kept separate from ``app.worker`` because that module runs as ``__main__``;
defining these classes there would create two distinct ``WorkerError`` types.
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .procs import ProcessResult, ProcessTimeout, run_process
from .storage import is_within


class WorkerError(Exception):
    def __init__(self, code: str, **params: Any) -> None:
        super().__init__(code)
        self.code = code
        self.params = params


@dataclass
class InputRef:
    path: Path
    name: str
    rel: str
    format: str


@dataclass
class Context:
    spec: dict[str, Any]
    inputs: list[InputRef]
    output_dir: Path
    work_dir: Path
    options: dict[str, Any]
    tools: dict[str, str]
    limits: dict[str, Any]
    source: str
    target: str
    deadline: float
    outputs: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    _last_progress: float = -1.0

    # -- reporting ----------------------------------------------------------
    def progress(self, fraction: float) -> None:
        fraction = max(0.0, min(1.0, fraction))
        if fraction - self._last_progress >= 0.01 or fraction >= 1.0:
            self._last_progress = fraction
            print(json.dumps({"progress": round(fraction, 4)}), flush=True)

    def stage(self, stage: str) -> None:
        print(json.dumps({"stage": stage}), flush=True)

    def warn(self, msg: str) -> None:
        if msg not in self.warnings:
            self.warnings.append(msg)

    def add_output(self, path: Path, name: str, fmt: str | None = None, content_type: str | None = None) -> None:
        path = Path(path)
        if not is_within(path, self.output_dir):
            raise WorkerError("conversion_failed")
        if not path.is_file() or path.stat().st_size == 0:
            raise WorkerError("conversion_failed")
        self.outputs.append({"path": str(path), "name": name, "format": fmt, "content_type": content_type})
        total = sum(Path(o["path"]).stat().st_size for o in self.outputs)
        if total > int(self.limits["max_output_bytes"]):
            raise WorkerError("output_too_large")

    # -- limits / helpers ----------------------------------------------------
    def check_deadline(self) -> None:
        if time.monotonic() > self.deadline:
            raise WorkerError("timeout")

    def remaining(self) -> float:
        return max(1.0, self.deadline - time.monotonic())

    def tool(self, name: str) -> str:
        path = self.tools.get(name)
        if not path:
            raise WorkerError("dependency_unavailable")
        return path

    def run(self, args: list[str], *, cwd: Path | None = None, on_line: Any = None, env: Any = None) -> ProcessResult:
        try:
            return run_process(args, timeout=self.remaining(), cwd=cwd, on_stdout_line=on_line, env=env)
        except ProcessTimeout:
            raise WorkerError("timeout") from None

    @property
    def first(self) -> InputRef:
        return self.inputs[0]
