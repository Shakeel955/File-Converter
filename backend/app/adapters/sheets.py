"""Spreadsheet adapters that need no LibreOffice (openpyxl + csv)."""

from __future__ import annotations

import csv
import io
import zipfile

from openpyxl import Workbook, load_workbook

from ..storage import output_name
from ..worker_context import Context, WorkerError

MAX_CELLS = 5_000_000
MAX_UNCOMPRESSED = 500 * 1024 * 1024


def xlsx_to_csv(ctx: Context) -> None:
    src = ctx.first
    # Guard against zip bombs before openpyxl inflates the XML parts.
    with zipfile.ZipFile(src.path) as zf:
        total = sum(i.file_size for i in zf.infolist())
        if total > MAX_UNCOMPRESSED:
            raise WorkerError("resource_limit", detail="the workbook expands to too much data")
    wb = load_workbook(src.path, read_only=True, data_only=True)
    try:
        sheets = wb.sheetnames
        if not sheets:
            raise WorkerError("invalid_file")
        if len(sheets) > 1:
            ctx.warn(f'The workbook has {len(sheets)} sheets; only the first ("{sheets[0][:40]}") was exported.')
        ws = wb[sheets[0]]
        out = ctx.output_dir / output_name(src.name, "csv")
        cells = 0
        with open(out, "w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.writer(fh)
            for row in ws.iter_rows(values_only=True):
                cells += len(row)
                if cells > MAX_CELLS:
                    raise WorkerError("resource_limit", detail="too many cells")
                writer.writerow(["" if v is None else v for v in row])
                if cells % 50_000 < len(row):
                    ctx.check_deadline()
    finally:
        wb.close()
    if out.stat().st_size == 0:
        out.write_text("\n", encoding="utf-8")
    ctx.add_output(out, out.name, "csv")


def csv_to_xlsx(ctx: Context) -> None:
    src = ctx.first
    raw = src.path.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", "replace")
    try:
        dialect = csv.Sniffer().sniff(text[:20000], delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel  # type: ignore[assignment]
    wb = Workbook(write_only=True)
    ws = wb.create_sheet("Sheet1")
    cells = 0
    for row in csv.reader(io.StringIO(text), dialect):
        cells += len(row)
        if cells > MAX_CELLS:
            raise WorkerError("resource_limit", detail="too many cells")
        ws.append([_coerce(v) for v in row])
    out = ctx.output_dir / output_name(src.name, "xlsx")
    wb.save(out)
    ctx.add_output(out, out.name, "xlsx")


def _coerce(value: str) -> object:
    v = value.strip()
    # Neutralise spreadsheet formula injection: keep as text.
    if v[:1] in ("=", "+", "@") or (v[:1] == "-" and not _is_number(v)):
        return value
    if _is_number(v):
        try:
            return int(v) if v.lstrip("-").isdigit() and len(v) < 16 else float(v)
        except ValueError:
            return value
    return value


def _is_number(v: str) -> bool:
    try:
        float(v)
        return v.lower() not in ("nan", "inf", "-inf", "infinity", "-infinity")
    except ValueError:
        return False
