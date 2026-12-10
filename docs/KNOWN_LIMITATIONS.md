# Known limitations (Version 1)

## Conversions

* **Fidelity is not guaranteed.** Office conversions use LibreOffice; layout,
  fonts, charts, macros, formulas and animations may change. PDF → DOCX
  (pdf2docx) is a reconstruction and is approximate; scanned pages become images.
* **Spreadsheets → CSV** export the first sheet only, values not formulas.
  CSV → XLSX stores formula-like cells (starting with `=`, `+`, `@`, or a
  non-numeric `-`) as plain text to prevent
  spreadsheet formula injection.
* **Fonts.** Server-side rendering only has the fonts installed on the server;
  missing fonts are substituted.
* **RAR** extraction is disabled by default (`FC_ENABLE_RAR=false`). It needs a
  7-Zip build with RAR support and was not tested because no free tool can
  create RAR test fixtures. RAR *creation* is not offered.
* **eBooks** need Calibre. MOBI output is the legacy format; DRM-protected books
  are rejected.
* **Media** is limited to 30 minutes per file (configurable) and the
  processing timeout. Video conversion re-encodes (H.264/AAC for MP4/MOV/MKV,
  VP9/Opus for WebM, MPEG-4/MP3 for AVI); it is CPU-intensive.
* **Animated GIF/WebP** conversions keep the first frame only.
* **Encrypted / password-protected** documents and archives are rejected.
* Only the operations listed in `docs/CONVERSION_MATRIX.md` exist; chained
  conversions (e.g. XLS → CSV via XLSX) are not automatic unless listed.

## PDF editor

* Existing text can be replaced only for selectable, horizontal text that is
  not in a Type 3 font and contains only Windows-1252 characters. Replacement
  text is drawn with a standard PDF font (Helvetica/Times/Courier) of the same
  size, so it can look slightly different from the original font.
* Longer replacement text is not reflowed; it may overlap neighbouring content.
* The original glyphs are removed with a redaction that keeps images and vector
  graphics, but annotations overlapping the area may be affected.
* New text boxes support Windows-1252 (Western European) characters only.
* Scanned PDFs have no editable text; OCR extracts text for reading/copying
  but does not make the PDF searchable and is not guaranteed to be accurate.
* Page previews are rendered on the server, limited to 300 pages per PDF.

## Image editor

* Text is rendered in the browser with the fonts available there and exported
  at the original resolution (max 40 megapixels). Exports are re-encoded, so
  EXIF metadata is not kept.
* Animated images are edited as a single frame.

## Operations / architecture

* Jobs are kept in memory: a backend restart forgets running jobs (their files
  are purged on the next start). Run one backend worker process per instance;
  scaling out needs sticky routing.
* Timeouts are enforced by killing the worker process tree; LibreOffice may
  need a moment to release its per-job profile on Windows.
* Rate limiting is in-memory per instance and per client IP.
* Deletion removes files from the server's temporary storage; it is not a
  forensic wipe and does not cover provider-level snapshots.
* The Docker files were not built on the development machine (no Docker
  available there).
