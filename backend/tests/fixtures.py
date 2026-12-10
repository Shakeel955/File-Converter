"""Small sample files for every supported source format, generated on demand.

Fixtures are generated programmatically (so no binary blobs live in git) and
cached per test session. ``python -m tests.fixtures <dir>`` writes them all to
a folder for manual testing.
"""

from __future__ import annotations

import io
import shutil
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

from PIL import Image, ImageDraw

from app.config import Settings
from app.tools import ToolRegistry

FIXTURE_NAMES = {
    "jpg": "sample.jpg", "png": "sample.png", "webp": "sample.webp", "gif": "sample.gif", "bmp": "sample.bmp",
    "svg": "sample.svg", "pdf": "sample.pdf", "txt": "sample.txt", "docx": "sample.docx", "doc": "sample.doc",
    "odt": "sample.odt", "rtf": "sample.rtf", "xlsx": "sample.xlsx", "xls": "sample.xls", "ods": "sample.ods",
    "csv": "sample.csv", "pptx": "sample.pptx", "ppt": "sample.ppt", "odp": "sample.odp", "mp3": "sample.mp3",
    "wav": "sample.wav", "aac": "sample.aac", "flac": "sample.flac", "ogg": "sample.ogg", "mp4": "sample.mp4",
    "mov": "sample.mov", "mkv": "sample.mkv", "avi": "sample.avi", "webm": "sample.webm", "zip": "sample.zip",
    "tar": "sample.tar", "tgz": "sample.tar.gz", "gz": "notes.txt.gz", "7z": "sample.7z", "epub": "sample.epub",
    "mobi": "sample.mobi",
}  # fmt: skip


class FixtureFactory:
    def __init__(self, root: Path) -> None:
        self.root = root
        root.mkdir(parents=True, exist_ok=True)
        self.tools = ToolRegistry(Settings()).paths()

    def get(self, fmt: str) -> Path:
        path = self.root / FIXTURE_NAMES[fmt]
        if not path.exists():
            getattr(self, f"_make_{fmt}")(path)
        return path

    # ---- helpers ------------------------------------------------------
    def _run(self, args: list[str], cwd: Path | None = None) -> None:
        subprocess.run(args, check=True, capture_output=True, cwd=cwd, timeout=300)

    def _lo(self, src: Path, fmt: str, dest: Path) -> None:
        soffice = self.tools.get("libreoffice")
        if not soffice:
            raise RuntimeError("LibreOffice unavailable")
        out = self.root / "lo_out"
        out.mkdir(exist_ok=True)
        prof = (self.root / "lo_profile").resolve().as_uri()
        self._run([soffice, f"-env:UserInstallation={prof}", "--headless", "--norestore", "--convert-to", fmt,
                   "--outdir", str(out), str(src)])  # fmt: skip
        produced = out / f"{src.stem}.{fmt.split(':')[0]}"
        shutil.move(str(produced), dest)

    def _ffmpeg(self, dest: Path, extra: list[str], video: bool) -> None:
        ff = self.tools["ffmpeg"]
        src = ["-f", "lavfi", "-i", "sine=frequency=440:duration=1"]
        if video:
            src = ["-f", "lavfi", "-i", "testsrc=size=160x120:rate=15:duration=1", *src]
        self._run([ff, "-hide_banner", "-y", *src, *extra, "-shortest", str(dest)])

    def _image(self) -> Image.Image:
        im = Image.new("RGBA", (64, 48), (255, 255, 255, 0))
        d = ImageDraw.Draw(im)
        d.rectangle((4, 4, 40, 30), fill=(91, 53, 232, 255))
        d.ellipse((30, 20, 60, 44), fill=(22, 138, 85, 200))
        return im

    # ---- images ---------------------------------------------------------
    def _make_png(self, p: Path) -> None:
        self._image().save(p, "PNG")

    def _make_jpg(self, p: Path) -> None:
        self._image().convert("RGB").save(p, "JPEG", quality=90)

    def _make_webp(self, p: Path) -> None:
        self._image().save(p, "WEBP")

    def _make_bmp(self, p: Path) -> None:
        self._image().convert("RGB").save(p, "BMP")

    def _make_gif(self, p: Path) -> None:
        a = self._image().convert("RGB")
        b = a.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        a.save(p, "GIF", save_all=True, append_images=[b], duration=200, loop=0)

    def _make_svg(self, p: Path) -> None:
        p.write_text(
            '<?xml version="1.0"?>\n<svg xmlns="http://www.w3.org/2000/svg" '
            'xmlns:xlink="http://www.w3.org/1999/xlink" width="120" height="80" viewBox="0 0 120 80">'
            '<script>alert(1)</script><rect width="120" height="80" fill="#5B35E8" onclick="alert(2)"/>'
            '<image xlink:href="http://example.invalid/x.png" width="10" height="10"/>'
            '<circle cx="60" cy="40" r="25" fill="#ffffff"/></svg>',
            encoding="utf-8",
        )

    # ---- documents --------------------------------------------------------
    def _make_pdf(self, p: Path) -> None:
        import pymupdf

        doc = pymupdf.open()
        for i in range(2):
            page = doc.new_page()
            page.insert_text((72, 100), f"Hello PDF page {i + 1}", fontsize=18, fontname="helv")
            page.insert_text((72, 140), "Quarterly report 2026", fontsize=12, fontname="tiro")
        doc.save(p)

    def _make_txt(self, p: Path) -> None:
        p.write_text("Hello text file\nSecond line with unicode: café\n" + "Lorem ipsum " * 50, encoding="utf-8")

    def _make_csv(self, p: Path) -> None:
        p.write_text("name,qty,price\nApple,3,1.25\nBanana,12,0.5\n=cmd,1,2\n", encoding="utf-8")

    def _make_rtf(self, p: Path) -> None:
        p.write_text(r"{\rtf1\ansi\deff0 {\fonttbl {\f0 Times New Roman;}}\f0\fs24 Hello RTF document.\par}",
                     encoding="ascii")  # fmt: skip

    def _make_docx(self, p: Path) -> None:
        import docx

        d = docx.Document()
        d.add_heading("Hello DOCX", level=1)
        d.add_paragraph("This is a small Word document used in automated tests.")
        d.save(str(p))

    def _make_odt(self, p: Path) -> None:
        self._lo(self.get("docx"), "odt", p)

    def _make_doc(self, p: Path) -> None:
        self._lo(self.get("docx"), "doc:MS Word 97", p)

    # ---- spreadsheets / presentations --------------------------------------
    def _make_xlsx(self, p: Path) -> None:
        from openpyxl import Workbook

        wb = Workbook()
        ws = wb.active
        assert ws is not None
        ws.append(["name", "qty"])
        ws.append(["Apple", 3])
        ws.append(["Pear", 5])
        wb.create_sheet("Second").append(["x"])
        wb.save(p)

    def _make_xls(self, p: Path) -> None:
        self._lo(self.get("xlsx"), "xls:MS Excel 97", p)

    def _make_ods(self, p: Path) -> None:
        self._lo(self.get("xlsx"), "ods", p)

    def _make_pptx(self, p: Path) -> None:
        from pptx import Presentation

        prs = Presentation()
        slide = prs.slides.add_slide(prs.slide_layouts[1])
        slide.shapes.title.text = "Hello PPTX"
        slide.placeholders[1].text = "Automated test slide"
        prs.save(str(p))

    def _make_ppt(self, p: Path) -> None:
        self._lo(self.get("pptx"), "ppt:MS PowerPoint 97", p)

    def _make_odp(self, p: Path) -> None:
        self._lo(self.get("pptx"), "odp", p)

    # ---- media -----------------------------------------------------------------
    def _make_mp3(self, p: Path) -> None:
        self._ffmpeg(p, ["-c:a", "libmp3lame", "-b:a", "64k"], False)

    def _make_wav(self, p: Path) -> None:
        self._ffmpeg(p, ["-c:a", "pcm_s16le"], False)

    def _make_aac(self, p: Path) -> None:
        self._ffmpeg(p, ["-c:a", "aac", "-b:a", "64k", "-f", "adts"], False)

    def _make_flac(self, p: Path) -> None:
        self._ffmpeg(p, ["-c:a", "flac"], False)

    def _make_ogg(self, p: Path) -> None:
        self._ffmpeg(p, ["-c:a", "libvorbis"], False)

    def _make_mp4(self, p: Path) -> None:
        self._ffmpeg(p, ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac"], True)

    def _make_mov(self, p: Path) -> None:
        self._ffmpeg(p, ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-f", "mov"], True)

    def _make_mkv(self, p: Path) -> None:
        self._ffmpeg(p, ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac"], True)

    def _make_avi(self, p: Path) -> None:
        self._ffmpeg(p, ["-c:v", "mpeg4", "-c:a", "libmp3lame"], True)

    def _make_webm(self, p: Path) -> None:
        self._ffmpeg(p, ["-c:v", "libvpx-vp9", "-deadline", "realtime", "-c:a", "libopus"], True)

    # ---- archives --------------------------------------------------------------
    def _members(self) -> dict[str, bytes]:
        return {"readme.txt": b"hello archive\n", "docs/notes.txt": b"nested file\n", "img/dot.png": _png_bytes()}

    def _make_zip(self, p: Path) -> None:
        with zipfile.ZipFile(p, "w", zipfile.ZIP_DEFLATED) as zf:
            for n, b in self._members().items():
                zf.writestr(n, b)

    def _tar(self, p: Path, mode: str) -> None:
        with tarfile.open(p, mode) as tf:
            for n, b in self._members().items():
                info = tarfile.TarInfo(n)
                info.size = len(b)
                tf.addfile(info, io.BytesIO(b))

    def _make_tar(self, p: Path) -> None:
        self._tar(p, "w")

    def _make_tgz(self, p: Path) -> None:
        self._tar(p, "w:gz")

    def _make_gz(self, p: Path) -> None:
        import gzip

        p.write_bytes(gzip.compress(b"compressed notes\n" * 20))

    def _make_7z(self, p: Path) -> None:
        src = self.root / "7z_src"
        for n, b in self._members().items():
            (src / n).parent.mkdir(parents=True, exist_ok=True)
            (src / n).write_bytes(b)
        self._run([self.tools["7z"], "a", "-t7z", str(p.resolve()), "readme.txt", "docs", "img"], cwd=src)

    # ---- ebooks ------------------------------------------------------------------
    def _make_epub(self, p: Path) -> None:
        container = (
            '<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
            '<rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>'
            "</rootfiles></container>"
        )
        opf = (
            '<?xml version="1.0" encoding="utf-8"?><package xmlns="http://www.idpf.org/2007/opf" version="3.0" '
            'unique-identifier="id"><metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
            '<dc:identifier id="id">urn:uuid:12345678-1234-1234-1234-123456789abc</dc:identifier>'
            "<dc:title>Sample Book</dc:title><dc:language>en</dc:language>"
            '<meta property="dcterms:modified">2026-01-01T00:00:00Z</meta></metadata>'
            '<manifest><item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>'
            '<item id="c1" href="ch1.xhtml" media-type="application/xhtml+xml"/></manifest>'
            '<spine><itemref idref="c1"/></spine></package>'
        )
        nav = (
            '<?xml version="1.0" encoding="utf-8"?><html xmlns="http://www.w3.org/1999/xhtml" '
            'xmlns:epub="http://www.idpf.org/2007/ops"><head><title>Nav</title></head><body>'
            '<nav epub:type="toc"><ol><li><a href="ch1.xhtml">Chapter 1</a></li></ol></nav></body></html>'
        )
        ch1 = (
            '<?xml version="1.0" encoding="utf-8"?><html xmlns="http://www.w3.org/1999/xhtml"><head>'
            "<title>Chapter 1</title></head><body><h1>Chapter 1</h1><p>Hello eBook world.</p></body></html>"
        )
        with zipfile.ZipFile(p, "w") as zf:
            zf.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip", compress_type=zipfile.ZIP_STORED)
            zf.writestr("META-INF/container.xml", container, compress_type=zipfile.ZIP_DEFLATED)
            zf.writestr("OEBPS/content.opf", opf, compress_type=zipfile.ZIP_DEFLATED)
            zf.writestr("OEBPS/nav.xhtml", nav, compress_type=zipfile.ZIP_DEFLATED)
            zf.writestr("OEBPS/ch1.xhtml", ch1, compress_type=zipfile.ZIP_DEFLATED)

    def _make_mobi(self, p: Path) -> None:
        tool = self.tools.get("calibre")
        if not tool:
            raise RuntimeError("Calibre unavailable")
        self._run([tool, str(self.get("epub")), str(p)])


def _png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (4, 4), (255, 0, 0)).save(buf, "PNG")
    return buf.getvalue()


if __name__ == "__main__":
    target = Path(sys.argv[1] if len(sys.argv) > 1 else "sample-files")
    fx = FixtureFactory(target)
    for fmt in FIXTURE_NAMES:
        try:
            print("ok  ", fx.get(fmt))
        except Exception as exc:
            print("skip", fmt, exc)
