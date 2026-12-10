# Supported conversion matrix

Generated from `backend/app/registry.py` by `python -m scripts.gen_matrix`.
The live list is always `GET /api/capabilities`; the UI only offers operations
whose engine is available. The *Status here* column reflects the machine this
file was generated on.

## Documents & PDF

| Operation id | From | To | Engine | Status here | Notes |
|---|---|---|---|---|---|
| `pdf-to-png` | PDF | PNG | PyMuPDF | available |  |
| `pdf-to-jpg` | PDF | JPG | PyMuPDF | available |  |
| `pdf-to-txt` | PDF | TXT | PyMuPDF | available | Only selectable text is extracted; scanned pages produce no text (use OCR if available). |
| `pdf-to-docx` | PDF | DOCX | PyMuPDF + pdf2docx | available | PDF-to-Word reconstruction is approximate. Layout, fonts and spacing may differ from the original.; Scanned pages become images, not editable text. |
| `txt-to-pdf` | TXT | PDF | PyMuPDF | available |  |
| `docx-to-pdf` | DOCX | PDF | LibreOffice | available | Layout, fonts and spacing may differ from the original. |
| `doc-to-pdf` | DOC | PDF | LibreOffice | available | Layout, fonts and spacing may differ from the original. |
| `odt-to-pdf` | ODT | PDF | LibreOffice | available | Layout, fonts and spacing may differ from the original. |
| `rtf-to-pdf` | RTF | PDF | LibreOffice | available | Layout, fonts and spacing may differ from the original. |
| `docx-to-odt` | DOCX | ODT | LibreOffice | available | Layout, fonts and spacing may differ from the original. |
| `odt-to-docx` | ODT | DOCX | LibreOffice | available | Layout, fonts and spacing may differ from the original. |
| `doc-to-docx` | DOC | DOCX | LibreOffice | available | Layout, fonts and spacing may differ from the original. |
| `rtf-to-docx` | RTF | DOCX | LibreOffice | available | Layout, fonts and spacing may differ from the original. |
| `docx-to-rtf` | DOCX | RTF | LibreOffice | available | Layout, fonts and spacing may differ from the original. |
| `docx-to-txt` | DOCX | TXT | LibreOffice | available | Only plain text is kept; formatting and images are removed. |
| `odt-to-txt` | ODT | TXT | LibreOffice | available | Only plain text is kept; formatting and images are removed. |
| `txt-to-docx` | TXT | DOCX | LibreOffice | available | Layout, fonts and spacing may differ from the original. |
| `pdf-ocr-to-txt` | PDF | TXT | Tesseract OCR | available | OCR output is machine recognition; accuracy depends on scan quality and is not guaranteed. |

## Images

| Operation id | From | To | Engine | Status here | Notes |
|---|---|---|---|---|---|
| `jpg-to-png` | JPG | PNG | Pillow | available |  |
| `jpg-to-webp` | JPG | WEBP | Pillow | available |  |
| `jpg-to-gif` | JPG | GIF | Pillow | available | GIF supports at most 256 colours, so colour quality may drop. |
| `jpg-to-bmp` | JPG | BMP | Pillow | available |  |
| `png-to-jpg` | PNG | JPG | Pillow | available | Transparent areas will be filled with white. |
| `png-to-webp` | PNG | WEBP | Pillow | available |  |
| `png-to-gif` | PNG | GIF | Pillow | available | GIF supports at most 256 colours, so colour quality may drop. |
| `png-to-bmp` | PNG | BMP | Pillow | available | Transparent areas will be filled with white. |
| `webp-to-jpg` | WEBP | JPG | Pillow | available | Transparent areas will be filled with white. |
| `webp-to-png` | WEBP | PNG | Pillow | available |  |
| `webp-to-gif` | WEBP | GIF | Pillow | available | GIF supports at most 256 colours, so colour quality may drop. |
| `webp-to-bmp` | WEBP | BMP | Pillow | available | Transparent areas will be filled with white. |
| `gif-to-jpg` | GIF | JPG | Pillow | available | Only the first frame of an animated GIF is converted.; Transparent areas will be filled with white. |
| `gif-to-png` | GIF | PNG | Pillow | available | Only the first frame of an animated GIF is converted. |
| `gif-to-webp` | GIF | WEBP | Pillow | available | Only the first frame of an animated GIF is converted. |
| `gif-to-bmp` | GIF | BMP | Pillow | available | Only the first frame of an animated GIF is converted.; Transparent areas will be filled with white. |
| `bmp-to-jpg` | BMP | JPG | Pillow | available |  |
| `bmp-to-png` | BMP | PNG | Pillow | available |  |
| `bmp-to-webp` | BMP | WEBP | Pillow | available |  |
| `bmp-to-gif` | BMP | GIF | Pillow | available | GIF supports at most 256 colours, so colour quality may drop. |
| `jpg-to-pdf` | JPG | PDF | PyMuPDF | available |  |
| `png-to-pdf` | PNG | PDF | PyMuPDF | available |  |
| `webp-to-pdf` | WEBP | PDF | PyMuPDF | available |  |
| `gif-to-pdf` | GIF | PDF | PyMuPDF | available | Only the first frame of an animated GIF is converted. |
| `bmp-to-pdf` | BMP | PDF | PyMuPDF | available |  |
| `svg-to-png` | SVG | PNG | Pillow | available | SVG files are rasterised safely; scripts, external resources and some advanced effects are ignored. |
| `svg-to-jpg` | SVG | JPG | Pillow | available | SVG files are rasterised safely; scripts, external resources and some advanced effects are ignored. |
| `svg-to-webp` | SVG | WEBP | Pillow | available | SVG files are rasterised safely; scripts, external resources and some advanced effects are ignored. |
| `svg-to-pdf` | SVG | PDF | Pillow | available | SVG files are rasterised safely; scripts, external resources and some advanced effects are ignored. |
| `png-ocr-to-txt` | PNG | TXT | Tesseract OCR | available | OCR output is machine recognition; accuracy depends on scan quality and is not guaranteed. |
| `jpg-ocr-to-txt` | JPG | TXT | Tesseract OCR | available | OCR output is machine recognition; accuracy depends on scan quality and is not guaranteed. |

## Audio

| Operation id | From | To | Engine | Status here | Notes |
|---|---|---|---|---|---|
| `mp3-to-wav` | MP3 | WAV | FFmpeg, FFprobe | available |  |
| `mp3-to-aac` | MP3 | AAC | FFmpeg, FFprobe | available | Lossy compression: some audio detail is discarded. |
| `mp3-to-flac` | MP3 | FLAC | FFmpeg, FFprobe | available |  |
| `mp3-to-ogg` | MP3 | OGG | FFmpeg, FFprobe | available | Lossy compression: some audio detail is discarded. |
| `wav-to-mp3` | WAV | MP3 | FFmpeg, FFprobe | available | Lossy compression: some audio detail is discarded. |
| `wav-to-aac` | WAV | AAC | FFmpeg, FFprobe | available | Lossy compression: some audio detail is discarded. |
| `wav-to-flac` | WAV | FLAC | FFmpeg, FFprobe | available |  |
| `wav-to-ogg` | WAV | OGG | FFmpeg, FFprobe | available | Lossy compression: some audio detail is discarded. |
| `aac-to-mp3` | AAC | MP3 | FFmpeg, FFprobe | available | Lossy compression: some audio detail is discarded. |
| `aac-to-wav` | AAC | WAV | FFmpeg, FFprobe | available |  |
| `aac-to-flac` | AAC | FLAC | FFmpeg, FFprobe | available |  |
| `aac-to-ogg` | AAC | OGG | FFmpeg, FFprobe | available | Lossy compression: some audio detail is discarded. |
| `flac-to-mp3` | FLAC | MP3 | FFmpeg, FFprobe | available | Lossy compression: some audio detail is discarded. |
| `flac-to-wav` | FLAC | WAV | FFmpeg, FFprobe | available |  |
| `flac-to-aac` | FLAC | AAC | FFmpeg, FFprobe | available | Lossy compression: some audio detail is discarded. |
| `flac-to-ogg` | FLAC | OGG | FFmpeg, FFprobe | available | Lossy compression: some audio detail is discarded. |
| `ogg-to-mp3` | OGG | MP3 | FFmpeg, FFprobe | available | Lossy compression: some audio detail is discarded. |
| `ogg-to-wav` | OGG | WAV | FFmpeg, FFprobe | available |  |
| `ogg-to-aac` | OGG | AAC | FFmpeg, FFprobe | available | Lossy compression: some audio detail is discarded. |
| `ogg-to-flac` | OGG | FLAC | FFmpeg, FFprobe | available |  |

## Video

| Operation id | From | To | Engine | Status here | Notes |
|---|---|---|---|---|---|
| `mov-to-mp4` | MOV | MP4 | FFmpeg, FFprobe | available | Video is re-encoded; quality and file size may change. |
| `mkv-to-mp4` | MKV | MP4 | FFmpeg, FFprobe | available | Video is re-encoded; quality and file size may change. |
| `avi-to-mp4` | AVI | MP4 | FFmpeg, FFprobe | available | Video is re-encoded; quality and file size may change. |
| `webm-to-mp4` | WEBM | MP4 | FFmpeg, FFprobe | available | Video is re-encoded; quality and file size may change. |
| `mp4-to-mp3` | MP4 | MP3 | FFmpeg, FFprobe | available | Only the first audio track is extracted. |
| `video-auto-captions` | MP4, MOV, MKV, AVI, WEBM | MP4 | FFmpeg, FFprobe, Whisper speech recognition | available | Captions are made by AI speech recognition and can contain mistakes; check them before publishing.; Processing takes about 1–3 minutes per minute of video. |

## Spreadsheets

| Operation id | From | To | Engine | Status here | Notes |
|---|---|---|---|---|---|
| `xlsx-to-csv` | XLSX | CSV | openpyxl | available | Only the first worksheet is exported; formulas are replaced by their last saved values. |
| `csv-to-xlsx` | CSV | XLSX | openpyxl | available |  |
| `xlsx-to-pdf` | XLSX | PDF | LibreOffice | available | Page breaks and column widths may differ. Layout, fonts and spacing may differ from the original. |
| `xls-to-pdf` | XLS | PDF | LibreOffice | available | Page breaks and column widths may differ. Layout, fonts and spacing may differ from the original. |
| `ods-to-pdf` | ODS | PDF | LibreOffice | available | Page breaks and column widths may differ. Layout, fonts and spacing may differ from the original. |
| `xls-to-xlsx` | XLS | XLSX | LibreOffice | available | Macros, some formulas, charts or formatting may change. |
| `ods-to-xlsx` | ODS | XLSX | LibreOffice | available | Macros, some formulas, charts or formatting may change. |
| `xlsx-to-ods` | XLSX | ODS | LibreOffice | available | Macros, some formulas, charts or formatting may change. |
| `ods-to-csv` | ODS | CSV | LibreOffice | available | Only the first worksheet is exported as CSV. |
| `xls-to-csv` | XLS | CSV | LibreOffice | available | Only the first worksheet is exported as CSV. |
| `csv-to-ods` | CSV | ODS | LibreOffice | available | Macros, some formulas, charts or formatting may change. |

## Presentations

| Operation id | From | To | Engine | Status here | Notes |
|---|---|---|---|---|---|
| `pptx-to-pdf` | PPTX | PDF | LibreOffice | available | Animations and transitions are not kept. Layout, fonts and spacing may differ from the original. |
| `ppt-to-pdf` | PPT | PDF | LibreOffice | available | Animations and transitions are not kept. Layout, fonts and spacing may differ from the original. |
| `odp-to-pdf` | ODP | PDF | LibreOffice | available | Animations and transitions are not kept. Layout, fonts and spacing may differ from the original. |
| `ppt-to-pptx` | PPT | PPTX | LibreOffice | available | Layout, fonts and spacing may differ from the original. |
| `odp-to-pptx` | ODP | PPTX | LibreOffice | available | Layout, fonts and spacing may differ from the original. |
| `pptx-to-odp` | PPTX | ODP | LibreOffice | available | Layout, fonts and spacing may differ from the original. |

## Archives

| Operation id | From | To | Engine | Status here | Notes |
|---|---|---|---|---|---|
| `files-to-zip` | ANY | ZIP | Python standard library | available |  |
| `zip-extract` | ZIP | FILES | Python standard library | available |  |
| `tar-extract` | TAR | FILES | Python standard library | available |  |
| `tgz-extract` | TGZ | FILES | Python standard library | available |  |
| `gz-extract` | GZ | FILES | Python standard library | available |  |
| `7z-extract` | 7Z | FILES | 7-Zip | available |  |
| `rar-extract` | RAR | FILES | 7-Zip | unavailable (RAR support is disabled on this server (FC_ENABLE_RAR).) |  |
| `zip-to-tgz` | ZIP | TGZ | Python standard library | available | Symbolic links and special files are skipped. |
| `zip-to-tar` | ZIP | TAR | Python standard library | available | Symbolic links and special files are skipped. |
| `tar-to-zip` | TAR | ZIP | Python standard library | available | Symbolic links and special files are skipped. |
| `tgz-to-zip` | TGZ | ZIP | Python standard library | available | Symbolic links and special files are skipped. |
| `7z-to-zip` | 7Z | ZIP | 7-Zip | available |  |
| `rar-to-zip` | RAR | ZIP | 7-Zip | unavailable (RAR support is disabled on this server (FC_ENABLE_RAR).) |  |
| `zip-to-7z` | ZIP | 7Z | 7-Zip | available |  |

## eBooks

| Operation id | From | To | Engine | Status here | Notes |
|---|---|---|---|---|---|
| `epub-to-pdf` | EPUB | PDF | PyMuPDF | available | Reflowable eBook text is laid out on fixed pages; styling may differ. |
| `mobi-to-pdf` | MOBI | PDF | PyMuPDF | available | DRM-protected eBooks cannot be converted. Styling may differ. |
| `epub-to-mobi` | EPUB | MOBI | Calibre (ebook-convert) | available | DRM-protected eBooks cannot be converted. Layout, fonts and spacing may differ from the original. |
| `mobi-to-epub` | MOBI | EPUB | Calibre (ebook-convert) | available | DRM-protected eBooks cannot be converted. Layout, fonts and spacing may differ from the original. |
| `pdf-to-epub` | PDF | EPUB | Calibre (ebook-convert) | available | DRM-protected eBooks cannot be converted. Layout, fonts and spacing may differ from the original. |
| `docx-to-epub` | DOCX | EPUB | Calibre (ebook-convert) | available | DRM-protected eBooks cannot be converted. Layout, fonts and spacing may differ from the original. |

Total public operations: 112.
