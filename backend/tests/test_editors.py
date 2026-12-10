"""Image editor export and PDF editor (sessions, previews, spans, overlays, replacement, OCR)."""

from __future__ import annotations

import io

import pymupdf
import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw, ImageFont

from app.registry import OPERATIONS, unavailable_reason

from .conftest import wait_for
from .fixtures import FixtureFactory
from .test_conversion_matrix import TOOLS


def _png(w: int, h: int) -> bytes:
    buf = io.BytesIO()
    Image.new("RGBA", (w, h), (10, 200, 30, 255)).save(buf, "PNG")
    return buf.getvalue()


def _image_export(client: TestClient, data: bytes, w: int, h: int, fmt: str):  # type: ignore[no-untyped-def]
    return client.post(
        "/api/edit/image",
        data={"width": str(w), "height": str(h), "format": fmt, "quality": "90", "name": "holiday.jpg"},
        files={"file": ("render.png", data, "image/png")},
    )


@pytest.mark.parametrize("fmt", ["png", "jpg", "webp", "bmp", "gif"])
def test_image_editor_export_preserves_dimensions(client: TestClient, fmt: str) -> None:
    r = _image_export(client, _png(321, 123), 321, 123, fmt)
    assert r.status_code == 202, r.text
    job = wait_for(client, r.json()["job_id"])
    assert job["status"] == "succeeded", job
    assert job["outputs"][0]["name"] == f"holiday-edited.{fmt}"
    d = client.get(f"/api/jobs/{job['job_id']}/download")
    im = Image.open(io.BytesIO(d.content))
    assert im.size == (321, 123)


def test_image_editor_rejects_dimension_change_and_non_png(client: TestClient, fixtures: FixtureFactory) -> None:
    job = wait_for(client, _image_export(client, _png(100, 50), 200, 50, "png").json()["job_id"])
    assert job["status"] == "failed"
    r = _image_export(client, fixtures.get("jpg").read_bytes(), 64, 48, "png")
    assert r.status_code == 422
    r = _image_export(client, _png(10, 10), 10, 10, "tiff")
    assert r.status_code == 400


def _pdf_bytes(rotate: int = 0) -> bytes:
    doc = pymupdf.open()
    for i in range(2):
        p = doc.new_page(width=595, height=842)
        p.insert_text((72, 100), f"Invoice number {i + 1}", fontsize=16, fontname="helv")
        p.insert_text((72, 200), "Total due: 100 USD", fontsize=12, fontname="tiro")
        if rotate:
            p.set_rotation(rotate)
    return doc.tobytes()


def _session(client: TestClient, data: bytes) -> dict:  # type: ignore[type-arg]
    r = client.post("/api/edit/pdf/sessions", files={"file": ("doc.pdf", data, "application/pdf")})
    assert r.status_code == 201, r.text
    return r.json()  # type: ignore[no-any-return]


def _export(client: TestClient, payload: dict) -> bytes:  # type: ignore[type-arg]
    r = client.post("/api/edit/pdf", json=payload)
    assert r.status_code == 202, r.text
    job = wait_for(client, r.json()["job_id"])
    assert job["status"] == "succeeded", job
    return client.get(f"/api/jobs/{job['job_id']}/download").content


def test_pdf_session_preview_and_spans(client: TestClient) -> None:
    s = _session(client, _pdf_bytes())
    assert s["page_count"] == 2
    assert s["pages"][0]["width"] == 595 and s["pages"][0]["has_text"]
    img = client.get(f"/api/edit/pdf/sessions/{s['session_id']}/pages/1/image", params={"zoom": 1})
    assert img.headers["content-type"] == "image/png"
    assert Image.open(io.BytesIO(img.content)).size == (595, 842)
    spans = client.get(f"/api/edit/pdf/sessions/{s['session_id']}/pages/0/text").json()["spans"]
    texts = {sp["text"] for sp in spans}
    assert "Invoice number 1" in texts
    assert all(sp["editable"] for sp in spans)
    assert client.get(f"/api/edit/pdf/sessions/{s['session_id']}/pages/5/image").status_code == 404


def test_pdf_overlay_and_replacement_export(client: TestClient) -> None:
    s = _session(client, _pdf_bytes())
    spans = client.get(f"/api/edit/pdf/sessions/{s['session_id']}/pages/0/text").json()["spans"]
    target = next(sp for sp in spans if sp["text"] == "Invoice number 1")
    out = _export(client, {
        "session_id": s["session_id"],
        "overlays": [{"page": 1, "x": 300, "y": 400, "text": "APPROVED\nby finance", "size": 20,
                      "color": "#c43d4d", "family": "times", "bold": True, "opacity": 0.8}],
        "replacements": [{"page": 0, "span_id": target["id"], "original": target["text"], "text": "Invoice number 42"}],
    })  # fmt: skip
    doc = pymupdf.open(stream=out, filetype="pdf")
    assert doc.page_count == 2
    p0 = doc[0].get_text()
    assert "Invoice number 42" in p0 and "Invoice number 1" not in p0
    assert "Total due: 100 USD" in p0  # neighbouring text untouched
    p1 = doc[1]
    assert "APPROVED" in p1.get_text() and "by finance" in p1.get_text()
    rect = p1.search_for("APPROVED")[0]
    assert abs(rect.x0 - 300) < 3 and abs(rect.y0 - 400) < 6  # placed where the user put it
    # Original session file is untouched
    orig = client.get(f"/api/edit/pdf/sessions/{s['session_id']}/pages/0/text").json()["spans"]
    assert any(sp["text"] == "Invoice number 1" for sp in orig)


def test_pdf_overlay_on_rotated_page(client: TestClient) -> None:
    s = _session(client, _pdf_bytes(rotate=90))
    assert s["pages"][0]["width"] == 842  # displayed size
    out = _export(client, {"session_id": s["session_id"],
                           "overlays": [{"page": 0, "x": 100, "y": 50, "text": "Upright", "size": 18}]})  # fmt: skip
    page = pymupdf.open(stream=out, filetype="pdf")[0]
    rect = page.search_for("Upright")[0] * page.rotation_matrix  # to displayed coordinates
    assert abs(rect.x0 - 100) < 4 and 45 <= rect.y0 <= 60
    assert rect.width > rect.height  # reads horizontally on screen


def test_pdf_edit_validation(client: TestClient) -> None:
    s = _session(client, _pdf_bytes())
    sid = s["session_id"]
    r = client.post(
        "/api/edit/pdf", json={"session_id": sid, "overlays": [{"page": 0, "x": 1, "y": 1, "text": "日本"}]}
    )
    assert r.status_code == 422 and r.json()["error"]["code"] == "unsupported_text"
    r = client.post("/api/edit/pdf", json={"session_id": sid, "overlays": [{"page": 9, "x": 1, "y": 1, "text": "x"}]})
    assert r.status_code == 400
    r = client.post("/api/edit/pdf", json={"session_id": sid})
    assert r.status_code == 400
    r = client.post("/api/edit/pdf", json={"session_id": sid, "replacements": [
        {"page": 0, "span_id": "0-0-0", "original": "not the text", "text": "x"}]})  # fmt: skip
    job = wait_for(client, r.json()["job_id"])
    assert job["status"] == "failed" and job["error"]["code"] == "not_editable"
    r = client.post("/api/edit/pdf", json={"session_id": "B" * 32, "overlays": []})
    assert r.status_code == 404


def test_pdf_session_rejects_encrypted_and_non_pdf(client: TestClient, fixtures: FixtureFactory) -> None:
    doc = pymupdf.open()
    doc.new_page().insert_text((50, 50), "secret")
    enc = doc.tobytes(encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw="pw", owner_pw="pw")
    r = client.post("/api/edit/pdf/sessions", files={"file": ("s.pdf", enc)})
    assert r.status_code == 422 and r.json()["error"]["code"] == "encrypted_file"
    r = client.post("/api/edit/pdf/sessions", files={"file": ("x.pdf", fixtures.get("png").read_bytes())})
    assert r.status_code == 422


def test_scanned_page_detection_and_ocr(client: TestClient) -> None:
    im = Image.new("RGB", (1200, 300), "white")
    draw = ImageDraw.Draw(im)
    try:
        font = ImageFont.truetype("arial.ttf", 90)
    except OSError:
        font = ImageFont.load_default(size=90)
    draw.text((40, 90), "HELLO SCAN", fill="black", font=font)
    buf = io.BytesIO()
    im.save(buf, "PNG")
    doc = pymupdf.open()
    page = doc.new_page(width=600, height=150)
    page.insert_image(page.rect, stream=buf.getvalue())
    s = _session(client, doc.tobytes())
    assert s["pages"][0]["likely_scanned"] is True
    if unavailable_reason(OPERATIONS["pdf-page-ocr"], TOOLS):
        assert s["features"]["ocr"] is False
        r = client.post(f"/api/edit/pdf/sessions/{s['session_id']}/ocr", json={"page": 0})
        assert r.status_code == 503
        return
    assert s["features"]["ocr"] is True
    r = client.post(f"/api/edit/pdf/sessions/{s['session_id']}/ocr", json={"page": 0})
    job = wait_for(client, r.json()["job_id"])
    assert job["status"] == "succeeded", job
    text = client.get(f"/api/jobs/{job['job_id']}/download").text
    assert "HELLO" in text.upper()
    assert "OCR recognition output" in text


def test_pdf_session_delete(client: TestClient) -> None:
    s = _session(client, _pdf_bytes())
    assert client.delete(f"/api/edit/pdf/sessions/{s['session_id']}").status_code == 200
    assert client.get(f"/api/edit/pdf/sessions/{s['session_id']}").status_code == 410
