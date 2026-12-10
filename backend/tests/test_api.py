"""API behaviour: limits, validation, downloads, lifecycle/cleanup, capabilities."""

from __future__ import annotations

import io
import time
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image

from app.main import create_app
from app.registry import OPERATIONS
from app.storage import is_valid_job_id

from .conftest import make_settings, submit, wait_for
from .fixtures import FixtureFactory


def test_health_reveals_nothing_sensitive(client: TestClient) -> None:
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


def test_capabilities_lists_only_public_ops(client: TestClient) -> None:
    cap = client.get("/api/capabilities").json()
    ids = {o["id"] for o in cap["operations"]}
    assert "image-edit-export" not in ids and "pdf-edit-export" not in ids
    assert cap["limits"]["max_upload_bytes"] == 100 * 1024 * 1024
    for o in cap["operations"]:
        assert o["source"] in cap["formats"] or o["source"] == "any"
        assert o["target"] in cap["formats"] or o["target"] == "files"
        if not o["available"]:
            assert o["unavailable_reason"]
    assert len({c["id"] for c in cap["categories"]}) == 8


def test_default_limit_is_100_mb() -> None:
    from app.config import Settings

    assert Settings(_env_file=None).max_upload_mb == 100  # type: ignore[call-arg]


def test_upload_limit_boundary(tmp_path: Path) -> None:
    app = create_app(make_settings(tmp_path, max_upload_mb=1, max_archive_input_total_mb=1))
    with TestClient(app) as c:
        exact = b"a" * (1024 * 1024)
        r = submit(c, "txt-to-pdf", [("ok.txt", exact)])
        assert r.status_code == 202, r.text
        r = submit(c, "txt-to-pdf", [("big.txt", exact + b"a" * 100)])
        assert r.status_code == 413
        body = r.json()["error"]
        assert body["code"] == "file_too_large"
        assert "1 MB" in body["message"]
        # Oversized request rejected by the body-limit middleware before parsing
        r = c.post("/api/jobs", content=b"x" * (4 * 1024 * 1024), headers={"content-type": "application/octet-stream"})
        assert r.status_code == 413


def test_unsupported_pair_and_internal_ops_rejected(client: TestClient, fixtures: FixtureFactory) -> None:
    png = fixtures.get("png").read_bytes()
    r = submit(client, "png-to-mp3", [("a.png", png)])
    assert r.status_code == 400
    assert r.json()["error"]["code"] == "unsupported_pair"
    r = submit(client, "image-edit-export", [("a.png", png)])
    assert r.json()["error"]["code"] == "unsupported_pair"


def test_wrong_extension_for_tool(client: TestClient, fixtures: FixtureFactory) -> None:
    r = submit(client, "jpg-to-png", [("photo.png", fixtures.get("png").read_bytes())])
    assert r.status_code == 415
    assert r.json()["error"]["code"] == "unsupported_format"


def test_content_mismatch_reports_detected_type(client: TestClient, fixtures: FixtureFactory) -> None:
    r = submit(client, "jpg-to-png", [("photo.jpg", fixtures.get("png").read_bytes())])
    assert r.status_code == 422
    err = r.json()["error"]
    assert err["code"] == "content_mismatch"
    assert "PNG" in err["message"]


def test_executable_disguised_as_image_rejected(client: TestClient) -> None:
    r = submit(client, "png-to-jpg", [("cat.png", b"MZ\x90\x00" + b"\x00" * 100)])
    assert r.status_code == 415
    assert r.json()["error"]["code"] == "dangerous_file"


def test_empty_file(client: TestClient) -> None:
    r = submit(client, "png-to-jpg", [("empty.png", b"")])
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "empty_file"


def test_invalid_options(client: TestClient, fixtures: FixtureFactory) -> None:
    png = fixtures.get("png").read_bytes()
    assert submit(client, "png-to-jpg", [("a.png", png)], {"quality": 500}).status_code == 400
    assert submit(client, "png-to-jpg", [("a.png", png)], {"evil": 1}).status_code == 400
    r = client.post("/api/jobs", data={"operation": "png-to-jpg", "options": "{not json"},
                    files=[("files", ("a.png", png))])  # fmt: skip
    assert r.status_code == 400


def test_one_file_per_job(client: TestClient, fixtures: FixtureFactory) -> None:
    png = fixtures.get("png").read_bytes()
    r = submit(client, "png-to-jpg", [("a.png", png), ("b.png", png)])
    assert r.status_code == 400


def test_job_ids_are_random_and_unknown_ids_404(client: TestClient, fixtures: FixtureFactory) -> None:
    png = fixtures.get("png").read_bytes()
    ids = {submit(client, "png-to-jpg", [("a.png", png)]).json()["job_id"] for _ in range(3)}
    assert len(ids) == 3 and all(is_valid_job_id(i) for i in ids)
    assert client.get("/api/jobs/" + "A" * 32).status_code == 404
    assert client.get("/api/jobs/../../etc/passwd").status_code == 404
    assert client.get("/api/jobs/short/download").status_code == 404


def test_download_safe_filename_and_headers(client: TestClient, fixtures: FixtureFactory) -> None:
    png = fixtures.get("png").read_bytes()
    r = submit(client, "png-to-jpg", [(r"..\..\evil<>:|name?.png", png)])
    job = wait_for(client, r.json()["job_id"])
    assert job["outputs"][0]["name"] == "evilname.jpg"
    d = client.get(f"/api/jobs/{job['job_id']}/download")
    assert d.headers["content-type"] == "image/jpeg"
    assert 'filename="evilname.jpg"' in d.headers["content-disposition"]
    assert d.headers["cache-control"] == "no-store"
    Image.open(io.BytesIO(d.content)).verify()


def test_multi_output_bundle(client: TestClient, fixtures: FixtureFactory) -> None:
    r = submit(client, "pdf-to-png", [("doc.pdf", fixtures.get("pdf").read_bytes())], {"dpi": 72})
    job = wait_for(client, r.json()["job_id"])
    assert [o["name"] for o in job["outputs"]] == ["doc-page-1.png", "doc-page-2.png"]
    d = client.get(f"/api/jobs/{job['job_id']}/download")
    assert d.headers["content-type"] == "application/zip"
    import zipfile

    assert sorted(zipfile.ZipFile(io.BytesIO(d.content)).namelist()) == ["doc-page-1.png", "doc-page-2.png"]


def test_failed_job_reports_safely_and_releases_files(client: TestClient, jobs_root: Path) -> None:
    # Valid PDF header, broken body: passes sniffing but fails in the converter.
    r = submit(client, "pdf-to-png", [("bad.pdf", b"%PDF-1.7\n" + b"\x00garbage" * 50)])
    assert r.status_code == 202
    job = wait_for(client, r.json()["job_id"])
    assert job["status"] == "failed"
    assert job["error"]["code"] in ("corrupt_file", "invalid_file", "conversion_failed")
    assert not (jobs_root / job["job_id"] / "output").exists()
    assert not (jobs_root / job["job_id"] / "work").exists()
    assert client.get(f"/api/jobs/{job['job_id']}/download").status_code == 409


def test_cleanup_after_download_and_expiry(tmp_path: Path, fixtures: FixtureFactory) -> None:
    app = create_app(make_settings(tmp_path, delete_after_download_seconds=0))
    with TestClient(app) as c:
        r = submit(c, "png-to-jpg", [("a.png", fixtures.get("png").read_bytes())])
        job = wait_for(c, r.json()["job_id"])
        jdir = tmp_path / job["job_id"]
        assert jdir.is_dir()
        assert c.get(f"/api/jobs/{job['job_id']}/download").status_code == 200
        assert not jdir.exists()  # deleted immediately after download
        r = c.get(f"/api/jobs/{job['job_id']}")
        assert r.status_code == 410
        assert r.json()["error"]["code"] == "expired"

    app = create_app(make_settings(tmp_path, retention_minutes=1))
    with TestClient(app) as c:
        manager = app.state.fc.manager
        r = submit(c, "png-to-jpg", [("a.png", fixtures.get("png").read_bytes())])
        job = wait_for(c, r.json()["job_id"])
        jdir = tmp_path / job["job_id"]
        assert jdir.is_dir()
        manager.get(job["job_id"]).expires_at = time.time() - 1
        assert manager.cleanup_expired() == 1
        assert not jdir.exists()
        assert c.get(f"/api/jobs/{job['job_id']}/download").status_code == 410


def test_delete_job_removes_files(client: TestClient, fixtures: FixtureFactory, jobs_root: Path) -> None:
    r = submit(client, "png-to-jpg", [("a.png", fixtures.get("png").read_bytes())])
    job = wait_for(client, r.json()["job_id"])
    assert (jobs_root / job["job_id"]).exists()
    assert client.delete(f"/api/jobs/{job['job_id']}").status_code == 200
    assert not (jobs_root / job["job_id"]).exists()


def test_orphan_directories_purged_on_startup(tmp_path: Path) -> None:
    orphan = tmp_path / ("Z" * 32)
    orphan.mkdir(parents=True)
    (orphan / "leftover.txt").write_text("x")
    (tmp_path / ".fileconverter-jobs-root").write_text("marker")
    unrelated = tmp_path / "not-a-job"
    unrelated.mkdir()
    with TestClient(create_app(make_settings(tmp_path))):
        assert not orphan.exists()
        assert unrelated.exists()  # never touches non-job directories


def test_missing_dependency_degrades_gracefully(tmp_path: Path, fixtures: FixtureFactory) -> None:
    missing = str(tmp_path / "nope.exe")
    settings = make_settings(tmp_path, ffmpeg_path=missing, ffprobe_path=missing, soffice_path=missing)
    with TestClient(create_app(settings)) as c:
        cap = c.get("/api/capabilities").json()
        ops = {o["id"]: o for o in cap["operations"]}
        assert not ops["wav-to-mp3"]["available"]
        assert "FFmpeg" in ops["wav-to-mp3"]["unavailable_reason"]
        assert not ops["docx-to-pdf"]["available"]
        assert ops["png-to-jpg"]["available"]
        r = submit(c, "wav-to-mp3", [("a.wav", fixtures.get("wav").read_bytes())])
        assert r.status_code == 503
        assert r.json()["error"]["code"] == "dependency_unavailable"
        r = submit(c, "png-to-jpg", [("a.png", fixtures.get("png").read_bytes())])
        assert wait_for(c, r.json()["job_id"])["status"] == "succeeded"
        assert c.get("/api/health").json() == {"status": "ok"}


def test_rate_limit(tmp_path: Path, fixtures: FixtureFactory) -> None:
    with TestClient(create_app(make_settings(tmp_path, rate_limit_requests=2))) as c:
        png = fixtures.get("png").read_bytes()
        assert submit(c, "png-to-jpg", [("a.png", png)]).status_code == 202
        assert submit(c, "png-to-jpg", [("a.png", png)]).status_code == 202
        r = submit(c, "png-to-jpg", [("a.png", png)])
        assert r.status_code == 429


def test_queue_bound(tmp_path: Path, fixtures: FixtureFactory) -> None:
    with TestClient(create_app(make_settings(tmp_path, max_queued_jobs=1, max_concurrent_jobs=1))) as c:
        wav = fixtures.get("wav").read_bytes()
        statuses = [submit(c, "wav-to-flac", [("a.wav", wav)]).status_code for _ in range(4)]
        assert 503 in statuses


def test_security_headers_and_cors(client: TestClient) -> None:
    r = client.get("/api/health", headers={"Origin": "http://localhost:3000"})
    assert r.headers["x-content-type-options"] == "nosniff"
    assert r.headers["access-control-allow-origin"] == "http://localhost:3000"
    r = client.get("/api/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in r.headers


def test_errors_never_leak_internals(client: TestClient) -> None:
    r = client.post("/api/jobs", content=b"--x\r\nbroken", headers={"content-type": "multipart/form-data; boundary=x"})
    assert r.status_code == 400
    assert "Traceback" not in r.text and "\\" not in r.text


def test_every_category_has_an_operation() -> None:
    cats = {op.category for op in OPERATIONS.values() if op.kind != "internal"}
    assert cats == {"documents", "images", "audio", "video", "spreadsheets", "presentations", "archives", "ebooks"}
