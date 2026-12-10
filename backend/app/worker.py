"""Conversion worker process entry point: ``python -m app.worker <spec.json>``.

Runs exactly one adapter for one job, isolated from the API server process.
Progress is reported as JSON lines on stdout; the final result is written to
``<work_dir>/result.json``. Technical details go to stderr (server logs only).
"""

from __future__ import annotations

import importlib
import json
import sys
import time
import traceback
import warnings
from pathlib import Path
from typing import Any

from .worker_context import Context, InputRef, WorkerError

ADAPTERS = {
    "images": "app.adapters.images",
    "pdf": "app.adapters.pdf",
    "sheets": "app.adapters.sheets",
    "office": "app.adapters.office",
    "media": "app.adapters.media",
    "archives": "app.adapters.archives",
    "ebooks": "app.adapters.ebooks",
    "ocr": "app.adapters.ocr",
    "captions": "app.adapters.captions",
}


def _write_result(work_dir: Path, payload: dict[str, Any]) -> None:
    tmp = work_dir / "result.json.tmp"
    tmp.write_text(json.dumps(payload), encoding="utf-8")
    tmp.replace(work_dir / "result.json")


def main(argv: list[str]) -> int:
    spec_path = Path(argv[1])
    spec = json.loads(spec_path.read_text(encoding="utf-8"))
    work_dir = Path(spec["work_dir"])
    limits = spec["limits"]
    ctx = Context(
        spec=spec,
        inputs=[InputRef(Path(i["path"]), i["name"], i["rel"], i["format"]) for i in spec["inputs"]],
        output_dir=Path(spec["output_dir"]),
        work_dir=work_dir,
        options=spec.get("options") or {},
        tools=spec.get("tools") or {},
        limits=limits,
        source=spec["source"],
        target=spec["target"],
        deadline=time.monotonic() + float(limits["timeout_seconds"]),
    )
    try:
        from PIL import Image

        Image.MAX_IMAGE_PIXELS = int(limits["max_image_pixels"])
        warnings.simplefilter("error", Image.DecompressionBombWarning)

        module_key, func_name = spec["adapter"].split(".", 1)
        module = importlib.import_module(ADAPTERS[module_key])
        func = getattr(module, func_name)
        ctx.stage("processing")
        func(ctx)
        if not ctx.outputs:
            raise WorkerError("conversion_failed")
        ctx.stage("finalizing")
        _write_result(work_dir, {"ok": True, "outputs": ctx.outputs, "warnings": ctx.warnings})
        return 0
    except WorkerError as exc:
        _write_result(work_dir, {"ok": False, "error": {"code": exc.code, "params": exc.params}})
        return 1
    except Exception as exc:  # noqa: BLE001
        code = "conversion_failed"
        name = type(exc).__name__
        if name in ("DecompressionBombError", "DecompressionBombWarning"):
            code = "resource_limit"
            params: dict[str, Any] = {"detail": "image has too many pixels"}
        elif name in ("UnidentifiedImageError", "FileDataError", "BadZipFile", "ReadError", "EmptyFileError"):
            code, params = "corrupt_file", {}
        elif isinstance(exc, MemoryError):
            code, params = "resource_limit", {"detail": "not enough memory"}
        else:
            params = {}
        traceback.print_exc(file=sys.stderr)
        _write_result(work_dir, {"ok": False, "error": {"code": code, "params": params}})
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
