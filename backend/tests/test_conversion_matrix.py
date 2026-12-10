"""Every advertised operation: one positive test (valid fixture) and one negative test.

Operations whose dependency is missing on the test machine are skipped (and
are reported unavailable by the API, see test_api.py).
"""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.formats import detect_format, mime_for
from app.registry import OPERATIONS, unavailable_reason
from app.tools import ToolRegistry

from .conftest import submit, wait_for
from .fixtures import FixtureFactory

TOOLS = ToolRegistry(Settings(_env_file=None)).get()  # type: ignore[call-arg]
PUBLIC_OPS = [op for op in OPERATIONS.values() if op.kind != "internal"]

# Expected detected format of the output for each target
TARGET_DETECT = {"tgz": "tgz", "tar": "tar", "zip": "zip", "7z": "7z"}


def _skip_reason(op_id: str) -> str | None:
    op = OPERATIONS[op_id]
    if op.source == "rar":
        return "RAR fixtures cannot be created with free tools"
    return unavailable_reason(op, TOOLS)


@pytest.mark.slow
@pytest.mark.parametrize("op_id", [op.id for op in PUBLIC_OPS])
def test_operation_succeeds(op_id: str, client: TestClient, fixtures: FixtureFactory, tmp_path: Path) -> None:
    reason = _skip_reason(op_id)
    if reason:
        pytest.skip(reason)
    op = OPERATIONS[op_id]
    if op.multi_input:
        files = [(fixtures.get(f).name, fixtures.get(f).read_bytes()) for f in ("png", "txt", "pdf")]
        r = submit(client, op_id, files, paths=["set/a.png", "set/b.txt", "set/sub/c.pdf"])
    else:
        src = fixtures.get(op.source)
        r = submit(client, op_id, [(src.name, src.read_bytes())])
    assert r.status_code == 202, r.text
    job = wait_for(client, r.json()["job_id"])
    assert job["status"] == "succeeded", job
    assert job["progress"] == 1.0
    assert job["outputs"]

    first = job["outputs"][0]
    d = client.get(f"/api/jobs/{job['job_id']}/download", params={"index": 0})
    assert d.status_code == 200
    assert d.headers["content-disposition"].startswith("attachment;")
    assert d.headers["x-content-type-options"] == "nosniff"
    assert len(d.content) == first["size"] > 0
    out = tmp_path / "out.bin"
    out.write_bytes(d.content)

    if op.kind == "extract":
        names = {o["name"] for o in job["outputs"]}
        if op.source == "gz":
            assert names == {"notes.txt"}
        else:
            assert {"readme.txt", "docs/notes.txt", "img/dot.png"} <= names
        return
    if op.multi_input:
        with zipfile.ZipFile(io.BytesIO(d.content)) as zf:
            assert sorted(zf.namelist()) == ["set/a.png", "set/b.txt", "set/sub/c.pdf"]
        return
    expected = TARGET_DETECT.get(op.target, op.target)
    detected = detect_format(out, hint=op.target)
    if op.target in ("txt", "csv"):
        assert detected in ("txt", "csv")
        text = d.content.decode("utf-8-sig")
        assert text.strip()
        if op.kind == "ocr":
            assert "OCR" in text
    else:
        assert detected == expected, f"{op_id}: produced {detected}"
    assert d.headers["content-type"].split(";")[0] == mime_for(op.target).split(";")[0]


@pytest.mark.parametrize("op_id", [op.id for op in PUBLIC_OPS])
def test_operation_rejects_invalid_input(op_id: str, client: TestClient) -> None:
    op = OPERATIONS[op_id]
    if unavailable_reason(op, TOOLS) and op.source != "rar":
        r = submit(client, op_id, [("x.bin", b"x")])
        assert r.status_code == 503
        return
    if op.source == "rar":
        r = submit(client, op_id, [("broken.rar", b"\x00garbage" * 20)])
        assert r.status_code in (422, 503)
        return
    if op.multi_input:
        r = submit(client, op_id, [("tool.exe", b"MZ\x90\x00binary")])
        assert r.status_code == 415
        assert r.json()["error"]["code"] == "dangerous_file"
        return
    ext = {"tgz": "tar.gz"}.get(op.source, op.source)
    garbage = b"\x00\x01\x02garbage-not-a-real-file\x00" * 10
    r = submit(client, op_id, [(f"broken.{ext}", garbage)])
    if r.status_code == 202:  # some formats are only proven corrupt by the converter itself
        job = wait_for(client, r.json()["job_id"])
        assert job["status"] == "failed", job
        assert job["error"]["code"] in ("corrupt_file", "invalid_file", "conversion_failed", "invalid_request")
        assert "\\" not in job["error"]["message"] and "Traceback" not in job["error"]["message"]
    else:
        assert r.status_code == 422, r.text
        assert r.json()["error"]["code"] in ("invalid_file", "content_mismatch", "corrupt_file")
