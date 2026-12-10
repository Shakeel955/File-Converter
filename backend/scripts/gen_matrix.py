"""Regenerate docs/CONVERSION_MATRIX.md from the capability registry.

Usage (from backend/):  .venv/Scripts/python -m scripts.gen_matrix
"""

from __future__ import annotations

from pathlib import Path

from app.config import get_settings
from app.formats import CATEGORIES
from app.registry import OPERATIONS, dependency_name, unavailable_reason
from app.tools import ToolRegistry

OUT = Path(__file__).resolve().parents[2] / "docs" / "CONVERSION_MATRIX.md"


def main() -> None:
    tools = ToolRegistry(get_settings()).refresh()
    lines = [
        "# Supported conversion matrix",
        "",
        "Generated from `backend/app/registry.py` by `python -m scripts.gen_matrix`.",
        "The live list is always `GET /api/capabilities`; the UI only offers operations",
        "whose engine is available. The *Status here* column reflects the machine this",
        "file was generated on.",
        "",
    ]
    for cat in CATEGORIES:
        ops = [o for o in OPERATIONS.values() if o.category == cat["id"] and o.kind != "internal"]
        if not ops:
            continue
        header = "| Operation id | From | To | Engine | Status here | Notes |"
        lines += [f"## {cat['label']}", "", header, "|---|---|---|---|---|---|"]
        for o in ops:
            reason = unavailable_reason(o, tools)
            status = "available" if reason is None else f"unavailable ({reason})"
            notes = "; ".join(o.warnings) or ""
            sources = ", ".join(s.upper() for s in o.sources)
            lines.append(
                f"| `{o.id}` | {sources} | {o.target.upper()} | {dependency_name(o)} | {status} | {notes} |"
            )
        lines.append("")
    total = len([o for o in OPERATIONS.values() if o.kind != "internal"])
    lines.append(f"Total public operations: {total}.")
    OUT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {OUT} ({total} operations)")


if __name__ == "__main__":
    main()
