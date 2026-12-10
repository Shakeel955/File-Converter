"""Archive safety (ZIP Slip, symlinks, bombs), filename sanitising, SVG sanitising, processes."""

from __future__ import annotations

import io
import sys
import tarfile
import time
import zipfile

import pytest
from fastapi.testclient import TestClient

from app.adapters.images import sanitize_svg
from app.formats import detect_format
from app.procs import ProcessTimeout, run_process
from app.storage import sanitize_filename, sanitize_relative_path

from .conftest import make_settings, submit, wait_for


def _zip(entries: dict[str, bytes], symlink: str | None = None) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, data in entries.items():
            zf.writestr(name, data)
        if symlink:
            info = zipfile.ZipInfo(symlink)
            info.external_attr = 0o120777 << 16
            zf.writestr(info, "/etc/passwd")
    return buf.getvalue()


def test_zip_slip_entries_are_skipped(client: TestClient, jobs_root) -> None:  # type: ignore[no-untyped-def]
    data = _zip({"../../evil.txt": b"pwn", "/abs/evil2.txt": b"pwn", "C:/win/evil3.txt": b"pwn",
                 "safe/ok.txt": b"fine"}, symlink="link")  # fmt: skip
    r = submit(client, "zip-extract", [("a.zip", data)])
    job = wait_for(client, r.json()["job_id"])
    assert job["status"] == "succeeded", job
    assert [o["name"] for o in job["outputs"]] == ["safe/ok.txt"]
    assert any("unsafe" in w for w in job["warnings"])
    assert any("Symbolic" in w for w in job["warnings"])
    # Nothing escaped the job directory
    assert not list(jobs_root.parent.rglob("evil*.txt"))


def test_tar_traversal_and_links_skipped(client: TestClient) -> None:
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w") as tf:
        for name in ("../escape.txt", "ok.txt"):
            info = tarfile.TarInfo(name)
            info.size = 2
            tf.addfile(info, io.BytesIO(b"hi"))
        link = tarfile.TarInfo("passwd")
        link.type = tarfile.SYMTYPE
        link.linkname = "/etc/passwd"
        tf.addfile(link)
        hard = tarfile.TarInfo("hard")
        hard.type = tarfile.LNKTYPE
        hard.linkname = "ok.txt"
        tf.addfile(hard)
    r = submit(client, "tar-extract", [("a.tar", buf.getvalue())])
    job = wait_for(client, r.json()["job_id"])
    assert [o["name"] for o in job["outputs"]] == ["ok.txt"]


def test_zip_bomb_rejected(tmp_path) -> None:  # type: ignore[no-untyped-def]
    bomb = _zip({"zeros.bin": b"\x00" * (60 * 1024 * 1024)})
    assert len(bomb) < 200_000
    with TestClient(create_app_small(tmp_path)) as c:
        r = submit(c, "zip-extract", [("bomb.zip", bomb)])
        job = wait_for(c, r.json()["job_id"])
        assert job["status"] == "failed"
        assert job["error"]["code"] == "unsafe_archive"
        assert not list(tmp_path.rglob("zeros.bin"))


def test_extracted_size_and_file_count_limits(tmp_path) -> None:  # type: ignore[no-untyped-def]
    import os

    many = _zip({f"f{i}.txt": b"x" for i in range(30)})
    big = _zip({"rand.bin": os.urandom(3 * 1024 * 1024)})
    with TestClient(create_app_small(tmp_path)) as c:
        job = wait_for(c, submit(c, "zip-extract", [("m.zip", many)]).json()["job_id"])
        assert job["error"]["code"] == "unsafe_archive" and "files" in job["error"]["message"]
        job = wait_for(c, submit(c, "zip-extract", [("b.zip", big)]).json()["job_id"])
        assert job["error"]["code"] == "unsafe_archive"


def create_app_small(tmp_path):  # type: ignore[no-untyped-def]
    from app.main import create_app

    return create_app(make_settings(tmp_path, max_extract_files=20, max_extract_total_mb=2, max_compression_ratio=50))


def test_nested_archives_are_not_recursively_extracted(client: TestClient) -> None:
    inner = _zip({"deep.txt": b"x"})
    outer = _zip({"inner.zip": inner})
    job = wait_for(client, submit(client, "zip-extract", [("o.zip", outer)]).json()["job_id"])
    assert [o["name"] for o in job["outputs"]] == ["inner.zip"]


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("../../etc/passwd", "passwd"),
        ("C:\\Windows\\system32\\cmd.exe", "cmd.exe"),
        ('re<po>rt:"?.pdf', "report.pdf"),
        ("CON.txt", "_CON.txt"),
        ("   ...   ", "file"),
        ("a" * 300 + ".png", "a" * 116 + ".png"),
        ("résumé 2026.docx", "résumé 2026.docx"),
        ("line\nbreak.txt", "linebreak.txt"),
    ],
)
def test_sanitize_filename(raw: str, expected: str) -> None:
    assert sanitize_filename(raw) == expected


@pytest.mark.parametrize("bad", ["../x", "/abs", "C:/x", "a/../../b", "", "./"])
def test_sanitize_relative_path_rejects(bad: str) -> None:
    assert sanitize_relative_path(bad) is None


def test_sanitize_relative_path_keeps_structure() -> None:
    assert sanitize_relative_path("folder/sub/file.txt") == "folder/sub/file.txt"
    assert sanitize_relative_path("folder\\sub\\x.txt") == "folder/sub/x.txt"


def test_svg_sanitizer_strips_active_content() -> None:
    svg = (
        b'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink">'
        b'<script>alert(1)</script><rect onload="x()" style="fill:url(http://evil/x)"/>'
        b'<image xlink:href="file:///etc/passwd"/><use href="#ok"/><foreignObject/></svg>'
    )
    out = sanitize_svg(svg)
    assert b"script" not in out and b"onload" not in out and b"foreignObject" not in out
    assert b"file:///" not in out and b"http://evil" not in out
    assert b"#ok" in out


def test_svg_entity_expansion_rejected() -> None:
    from app.worker_context import WorkerError

    billion = b'<?xml version="1.0"?><!DOCTYPE l [<!ENTITY a "aaaa">]><svg>&a;</svg>'
    with pytest.raises(WorkerError):
        sanitize_svg(billion)


def test_process_timeout_kills_tree() -> None:
    start = time.monotonic()
    with pytest.raises(ProcessTimeout):
        run_process([sys.executable, "-c", "import time; time.sleep(30)"], timeout=1)
    assert time.monotonic() - start < 10


def test_detect_formats(tmp_path) -> None:  # type: ignore[no-untyped-def]
    cases = {
        "a.exe": (b"MZ\x90\x00", "executable"),
        "a.sh": (b"#!/bin/sh\nrm -rf /", "executable"),
        "a.pdf": (b"%PDF-1.4\n", "pdf"),
        "a.txt": (b"hello", "txt"),
        "a.bin": (b"\x00\x01\x02\x03\xff\xfe", None),
    }
    for name, (data, expected) in cases.items():
        p = tmp_path / name
        p.write_bytes(data)
        assert detect_format(p) == expected, name
