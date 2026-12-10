"""eBook conversions through Calibre's ``ebook-convert`` (optional dependency)."""

from __future__ import annotations

import shutil

from ..storage import output_name
from ..worker_context import Context, WorkerError


def calibre(ctx: Context) -> None:
    tool = ctx.tool("calibre")
    src = ctx.first
    staging = ctx.work_dir / "calibre_io"
    staging.mkdir(exist_ok=True)
    (ctx.work_dir / "calibre").mkdir(exist_ok=True)
    in_path = staging / f"source.{ctx.source}"
    shutil.copyfile(src.path, in_path)
    produced = staging / f"result.{ctx.target}"
    res = ctx.run([tool, str(in_path), str(produced)], cwd=staging)
    if res.returncode != 0 or not produced.is_file() or produced.stat().st_size == 0:
        tail = res.stderr_tail.lower()
        if "drm" in tail:
            raise WorkerError("encrypted_file")
        raise WorkerError("conversion_failed")
    final = ctx.output_dir / output_name(src.name, ctx.target)
    shutil.move(str(produced), final)
    ctx.add_output(final, final.name, ctx.target)
