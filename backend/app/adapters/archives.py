"""Archive creation/extraction with defences against ZIP Slip, symlinks and bombs.

Safety rules (SRS section 9):
* member names are normalised; absolute paths, drive letters and ``..`` are rejected;
* symlinks, hard links and device files are never materialised;
* file count, total extracted bytes and compression ratio are bounded, and the
  byte budget is enforced while streaming (declared sizes are not trusted);
* nested archives are kept as plain files (no recursive extraction).
"""

from __future__ import annotations

import gzip
import os
import shutil
import stat
import tarfile
import zipfile
from collections.abc import Iterator
from pathlib import Path
from typing import IO

from ..storage import is_within, output_name, sanitize_filename, sanitize_relative_path
from ..worker_context import Context, WorkerError

CHUNK = 1024 * 1024


class Budget:
    def __init__(self, ctx: Context, compressed_size: int) -> None:
        self.max_files = int(ctx.limits["max_extract_files"])
        self.max_bytes = int(ctx.limits["max_extract_total_bytes"])
        self.max_ratio = int(ctx.limits["max_compression_ratio"])
        self.compressed = max(1, compressed_size)
        self.files = 0
        self.bytes = 0

    def add_file(self) -> None:
        self.files += 1
        if self.files > self.max_files:
            raise WorkerError("unsafe_archive", detail=f"more than {self.max_files} files")

    def add_bytes(self, n: int) -> None:
        self.bytes += n
        if self.bytes > self.max_bytes:
            raise WorkerError("unsafe_archive", detail="extracted size exceeds the limit")
        if self.bytes > 10 * CHUNK and self.bytes / self.compressed > self.max_ratio:
            raise WorkerError("unsafe_archive", detail="suspicious compression ratio (possible archive bomb)")


def _stream_copy(src: IO[bytes], dest: Path, budget: Budget, ctx: Context) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    with open(dest, "xb") as out:
        while True:
            chunk = src.read(CHUNK)
            if not chunk:
                break
            budget.add_bytes(len(chunk))
            out.write(chunk)
            ctx.check_deadline()


def _unique(path: Path) -> Path:
    if not path.exists():
        return path
    stem, suffix = path.stem, path.suffix
    for i in range(2, 10_000):
        cand = path.with_name(f"{stem} ({i}){suffix}")
        if not cand.exists():
            return cand
    raise WorkerError("unsafe_archive", detail="too many duplicate names")


def _safe_target(root: Path, member_name: str, ctx: Context) -> Path | None:
    rel = sanitize_relative_path(member_name)
    if rel is None:
        ctx.warn("Some entries with unsafe paths (absolute or '..') were skipped.")
        return None
    dest = (root / rel).resolve()
    if not is_within(dest, root):
        ctx.warn("Some entries with unsafe paths were skipped.")
        return None
    return _unique(dest)


def extract_zip(ctx: Context, archive: Path, root: Path) -> None:
    budget = Budget(ctx, archive.stat().st_size)
    with zipfile.ZipFile(archive) as zf:
        infos = zf.infolist()
        for info in infos:
            if info.is_dir():
                continue
            mode = info.external_attr >> 16
            if stat.S_ISLNK(mode):
                ctx.warn("Symbolic links inside the archive were skipped.")
                continue
            if info.flag_bits & 0x1:
                raise WorkerError("encrypted_file")
            if info.compress_size and info.file_size / max(1, info.compress_size) > budget.max_ratio * 5:
                raise WorkerError("unsafe_archive", detail="suspicious compression ratio (possible archive bomb)")
            dest = _safe_target(root, info.filename, ctx)
            if dest is None:
                continue
            budget.add_file()
            with zf.open(info) as src:
                _stream_copy(src, dest, budget, ctx)


def extract_tar(ctx: Context, archive: Path, root: Path) -> None:
    budget = Budget(ctx, archive.stat().st_size)
    with tarfile.open(archive, mode="r:*") as tf:
        for member in tf:  # streaming iteration
            if member.isdir():
                continue
            if not member.isfile():
                ctx.warn("Links and special files inside the archive were skipped.")
                continue
            dest = _safe_target(root, member.name, ctx)
            if dest is None:
                continue
            budget.add_file()
            src = tf.extractfile(member)
            if src is None:
                continue
            with src:
                _stream_copy(src, dest, budget, ctx)


def extract_gz(ctx: Context, archive: Path, root: Path, original_name: str) -> None:
    budget = Budget(ctx, archive.stat().st_size)
    name = original_name[:-3] if original_name.lower().endswith(".gz") else original_name + ".out"
    dest = root / sanitize_filename(name, default="file")
    budget.add_file()
    with gzip.open(archive, "rb") as src:
        _stream_copy(src, dest, budget, ctx)  # type: ignore[arg-type]


def _extract_any(ctx: Context, fmt: str, archive: Path, root: Path, original_name: str) -> None:
    root.mkdir(parents=True, exist_ok=True)
    try:
        if fmt == "zip":
            extract_zip(ctx, archive, root)
        elif fmt in ("tar", "tgz"):
            extract_tar(ctx, archive, root)
        elif fmt == "gz":
            extract_gz(ctx, archive, root, original_name)
        else:
            raise WorkerError("unsupported_pair")
    except (zipfile.BadZipFile, tarfile.TarError, EOFError, gzip.BadGzipFile, zipfile.LargeZipFile):
        raise WorkerError("corrupt_file") from None
    except NotImplementedError:  # e.g. unsupported ZIP compression method
        raise WorkerError("corrupt_file") from None


def _walk_files(root: Path) -> Iterator[Path]:
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames.sort()
        for fn in sorted(filenames):
            p = Path(dirpath) / fn
            if p.is_symlink() or not p.is_file():
                continue
            yield p


def _publish_extracted(ctx: Context, root: Path) -> None:
    files = list(_walk_files(root))
    if not files:
        raise WorkerError("invalid_request", detail="the archive contains no files")
    for i, p in enumerate(files):
        rel = p.relative_to(root).as_posix()
        dest = ctx.output_dir / f"{i:04d}_{sanitize_filename(p.name)}"
        shutil.move(str(p), dest)
        ctx.add_output(dest, rel)
        ctx.progress((i + 1) / len(files))


def _write_zip(ctx: Context, items: list[tuple[Path, str]], out: Path) -> None:
    seen: set[str] = set()
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for i, (path, arc) in enumerate(items):
            name = arc
            n = 2
            while name.lower() in seen:
                stem, dot, ext = arc.rpartition(".")
                name = f"{stem} ({n}).{ext}" if dot and stem else f"{arc} ({n})"
                n += 1
            seen.add(name.lower())
            zf.write(path, name)
            ctx.check_deadline()
            ctx.progress((i + 1) / len(items))


def _write_tar(ctx: Context, items: list[tuple[Path, str]], out: Path, gz: bool) -> None:
    with tarfile.open(out, "w:gz" if gz else "w") as tf:
        for path, arc in items:
            info = tf.gettarinfo(str(path), arcname=arc)
            info.uid = info.gid = 0
            info.uname = info.gname = ""
            info.mode = 0o644
            with open(path, "rb") as fh:
                tf.addfile(info, fh)
            ctx.check_deadline()


# ------------------------------------------------------------------ adapters --
def create_zip(ctx: Context) -> None:
    items = [(i.path, i.rel) for i in ctx.inputs]
    tops = {rel.split("/", 1)[0] for _, rel in items if "/" in rel}
    base = tops.pop() if len(tops) == 1 and all("/" in r for _, r in items) else "files"
    out = ctx.output_dir / sanitize_filename(f"{base}.zip")
    _write_zip(ctx, items, out)
    ctx.add_output(out, out.name, "zip")


def extract(ctx: Context) -> None:
    root = ctx.work_dir / "extract"
    _extract_any(ctx, ctx.source, ctx.first.path, root, ctx.first.name)
    _publish_extracted(ctx, root)


def repack(ctx: Context) -> None:
    root = ctx.work_dir / "extract"
    _extract_any(ctx, ctx.source, ctx.first.path, root, ctx.first.name)
    items = [(p, p.relative_to(root).as_posix()) for p in _walk_files(root)]
    if not items:
        raise WorkerError("invalid_request", detail="the archive contains no files")
    out = ctx.output_dir / output_name(ctx.first.name, {"tgz": "tar.gz"}.get(ctx.target, ctx.target))
    if ctx.target == "zip":
        _write_zip(ctx, items, out)
    else:
        _write_tar(ctx, items, out, gz=ctx.target == "tgz")
    ctx.add_output(out, out.name, ctx.target)


# ---------------------------------------------------------------- 7-Zip ------
def _7z_list(ctx: Context, archive: Path) -> list[dict[str, str]]:
    lines: list[str] = []
    res = ctx.run([ctx.tool("7z"), "l", "-slt", "-ba", "-pX", "-sccUTF-8", "--", str(archive)], on_line=lines.append)
    text = "\n".join(lines) + "\n" + res.stderr_tail
    if "Wrong password" in text or "Can not open encrypted archive" in text:
        raise WorkerError("encrypted_file")
    if res.returncode != 0:
        raise WorkerError("corrupt_file")
    entries: list[dict[str, str]] = []
    cur: dict[str, str] = {}
    for line in lines:
        if not line.strip():
            if cur:
                entries.append(cur)
                cur = {}
            continue
        k, sep, v = line.partition(" = ")
        if sep:
            cur[k.strip()] = v
    if cur:
        entries.append(cur)
    return entries


def _extract_7z_safe(ctx: Context, archive: Path, root: Path) -> None:
    budget = Budget(ctx, archive.stat().st_size)
    entries = _7z_list(ctx, archive)
    declared = 0
    for e in entries:
        if "Path" not in e:
            continue
        attrs = e.get("Attributes", "")
        if e.get("Folder") == "+" or attrs.startswith("D"):
            continue
        if e.get("Encrypted") == "+":
            raise WorkerError("encrypted_file")
        if sanitize_relative_path(e["Path"]) is None:
            raise WorkerError("unsafe_archive", detail="entries with unsafe paths")
        budget.add_file()
        try:
            declared += int(e.get("Size") or 0)
        except ValueError:
            pass
    if declared > budget.max_bytes:
        raise WorkerError("unsafe_archive", detail="extracted size exceeds the limit")
    if declared > 10 * CHUNK and declared / budget.compressed > budget.max_ratio:
        raise WorkerError("unsafe_archive", detail="suspicious compression ratio (possible archive bomb)")
    root.mkdir(parents=True, exist_ok=True)
    res = ctx.run([ctx.tool("7z"), "x", "-y", "-pX", "-snl-", "-bso0", "-bsp0", f"-o{root}", "--", str(archive)])
    if res.returncode not in (0, 1):  # 1 = warnings
        raise WorkerError("corrupt_file")
    # Post-extraction verification: remove links, enforce containment and real size.
    actual = 0
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        for name in dirnames + filenames:
            p = Path(dirpath) / name
            if p.is_symlink():
                p.unlink(missing_ok=True)
                ctx.warn("Symbolic links inside the archive were skipped.")
            elif not is_within(p, root):
                raise WorkerError("unsafe_archive", detail="entries with unsafe paths")
            elif p.is_file():
                actual += p.stat().st_size
    if actual > budget.max_bytes:
        raise WorkerError("unsafe_archive", detail="extracted size exceeds the limit")


def extract_7z(ctx: Context) -> None:
    root = ctx.work_dir / "extract"
    _extract_7z_safe(ctx, ctx.first.path, root)
    _publish_extracted(ctx, root)


def repack_7z(ctx: Context) -> None:
    root = ctx.work_dir / "extract"
    _extract_7z_safe(ctx, ctx.first.path, root)
    items = [(p, p.relative_to(root).as_posix()) for p in _walk_files(root)]
    if not items:
        raise WorkerError("invalid_request", detail="the archive contains no files")
    out = ctx.output_dir / output_name(ctx.first.name, "zip")
    _write_zip(ctx, items, out)
    ctx.add_output(out, out.name, "zip")


def zip_to_7z(ctx: Context) -> None:
    root = ctx.work_dir / "extract"
    _extract_any(ctx, "zip", ctx.first.path, root, ctx.first.name)
    entries = sorted(p.name for p in root.iterdir())
    if not entries:
        raise WorkerError("invalid_request", detail="the archive contains no files")
    out = ctx.output_dir / output_name(ctx.first.name, "7z")
    res = ctx.run([ctx.tool("7z"), "a", "-t7z", "-mx=5", "-bso0", "-bsp0", "--", str(out), *entries], cwd=root)
    if res.returncode != 0 or not out.is_file():
        raise WorkerError("conversion_failed")
    ctx.add_output(out, out.name, "7z")
