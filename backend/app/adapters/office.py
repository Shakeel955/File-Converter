"""Office conversions through headless LibreOffice (``soffice --convert-to``)."""

from __future__ import annotations

import shutil

from ..storage import output_name
from ..worker_context import Context, WorkerError

# target -> soffice --convert-to argument (format[:filter[:options]])
FILTERS = {
    "pdf": "pdf",
    "docx": "docx:MS Word 2007 XML",
    "odt": "odt",
    "rtf": "rtf",
    "txt": "txt:Text (encoded):UTF8",
    "xlsx": "xlsx:Calc MS Excel 2007 XML",
    "ods": "ods",
    "csv": "csv:Text - txt - csv (StarCalc):44,34,76,1",
    "pptx": "pptx:Impress MS PowerPoint 2007 XML",
    "odp": "odp",
}


def convert(ctx: Context) -> None:
    soffice = ctx.tool("libreoffice")
    src = ctx.first
    target = ctx.target
    if target not in FILTERS:
        raise WorkerError("unsupported_pair")
    # Copy input to a neutral name so LibreOffice never sees user-controlled names.
    staging = ctx.work_dir / "lo_in"
    staging.mkdir(exist_ok=True)
    in_path = staging / f"source.{ctx.source}"
    shutil.copyfile(src.path, in_path)
    out_dir = ctx.work_dir / "lo_out"
    out_dir.mkdir(exist_ok=True)
    profile = (ctx.work_dir / "lo_profile").resolve()
    args = [
        soffice,
        f"-env:UserInstallation={profile.as_uri()}",
        "--headless",
        "--invisible",
        "--norestore",
        "--nolockcheck",
        "--nodefault",
        "--nofirststartwizard",
    ]
    if ctx.source == "csv":
        args.append("--infilter=CSV:44,34,76,1")
    elif ctx.source == "txt":
        args.append("--infilter=Text (encoded):UTF8")
    args += ["--convert-to", FILTERS[target], "--outdir", str(out_dir), str(in_path)]
    res = ctx.run(args, cwd=ctx.work_dir)
    produced = out_dir / f"source.{target}"
    if not produced.is_file() or produced.stat().st_size == 0:
        tail = res.stderr_tail.lower()
        if "password" in tail or "encrypt" in tail:
            raise WorkerError("encrypted_file")
        raise WorkerError("conversion_failed")
    final = ctx.output_dir / output_name(src.name, target)
    shutil.move(str(produced), final)
    ctx.add_output(final, final.name, target)
