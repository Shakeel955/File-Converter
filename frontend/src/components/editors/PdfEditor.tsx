"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Bold,
  ChevronLeft,
  ChevronRight,
  Copy,
  Download,
  FilePlus2,
  Italic,
  MousePointerClick,
  Redo2,
  ScanText,
  TextCursorInput,
  Trash2,
  Type,
  Undo2,
  ZoomIn,
  ZoomOut,
} from "lucide-react";
import {
  ApiError,
  createPdfSession,
  deletePdfSession,
  downloadUrl,
  exportPdf,
  fetchText,
  getPdfSpans,
  ocrPdfPage,
  pdfPageImageUrl,
  pollJob,
  type Job,
  type PdfSession,
  type PdfSpan,
} from "@/lib/api";
import { formatBytes } from "@/lib/files";
import { useCapabilities } from "../CapabilitiesProvider";
import { JobPanel } from "../converter/Converter";
import { Dropzone } from "../converter/Dropzone";
import { Notice, ProgressBar, ServiceStatus, Spinner } from "../ui";
import { PanelTabs, useElementWidth, useHistory, useUnsavedWarning } from "./editorShared";
import { PDF_FAMILIES, renderZoom, unsupportedPdfChars, type PdfFamily } from "./pdfText";

interface Overlay {
  id: string;
  page: number;
  x: number;
  y: number;
  text: string;
  family: PdfFamily;
  size: number;
  color: string;
  bold: boolean;
  italic: boolean;
  opacity: number;
}
interface Replacement {
  page: number;
  span_id: string;
  original: string;
  text: string;
  bbox: [number, number, number, number];
  size: number;
  bold: boolean;
  italic: boolean;
  color: string;
}
interface EditState {
  overlays: Overlay[];
  replacements: Record<string, Replacement>; // key `${page}:${span_id}`
}
type Mode = "add" | "existing";
type PanelKey = "props" | "changes" | "export";
type ExportState = {
  status: "uploading" | "queued" | "processing" | "finalizing" | "succeeded" | "failed";
  upload: number | null;
  progress: number | null;
  job: Job | null;
  error: string | null;
};

let ovSeq = 0;
const ZOOMS = [0.5, 0.75, 1, 1.25, 1.5, 2];

export function PdfEditor() {
  const { data: caps } = useCapabilities();
  const [session, setSession] = useState<PdfSession | null>(null);
  const [upload, setUpload] = useState<number | null>(null);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [page, setPage] = useState(0);
  const [zoom, setZoom] = useState(1);
  const [mode, setMode] = useState<Mode>("add");
  const [panel, setPanel] = useState<PanelKey>("props");
  const history = useHistory<EditState>({ overlays: [], replacements: {} });
  const edits = history.value;
  const [selected, setSelected] = useState<string | null>(null);
  const [selectedSpan, setSelectedSpan] = useState<PdfSpan | null>(null);
  const [spans, setSpans] = useState<Record<number, PdfSpan[] | "loading" | "error">>({});
  // Load state is keyed by URL so a new page/zoom automatically counts as "loading".
  const [imgStatus, setImgStatus] = useState<{ url: string; ok: boolean } | null>(null);
  const requestedSpans = useRef(new Set<string>());
  const [exportState, setExportState] = useState<ExportState | null>(null);
  const [ocr, setOcr] = useState<{ page: number; status: "running" | "done" | "error"; text?: string; error?: string } | null>(null);
  const [announce, setAnnounce] = useState("");
  const [wrapRef, wrapWidth] = useElementWidth<HTMLDivElement>();
  const drag = useRef<{ id: string; sx: number; sy: number; ox: number; oy: number } | null>(null);

  const changeCount = edits.overlays.filter((o) => o.text.trim()).length + Object.keys(edits.replacements).length;
  useUnsavedWarning(changeCount > 0 && exportState?.status !== "succeeded");

  const info = session?.pages[page];
  const fitWidth = Math.max(200, wrapWidth - 2);
  const displayWidth = info ? Math.round(Math.min(fitWidth * zoom, 4000)) : 0;
  const scale = info ? displayWidth / info.width : 1; // CSS px per PDF point
  const [dpr] = useState(() => (typeof window === "undefined" ? 1 : Math.min(window.devicePixelRatio || 1, 2)));
  const rz = info ? renderZoom(displayWidth, info.width, dpr) : 1;
  const imgUrl = session ? pdfPageImageUrl(session.session_id, page, rz) : "";

  const imgLoading = imgStatus?.url !== imgUrl;
  const imgError = imgStatus?.url === imgUrl && !imgStatus.ok;

  const overlay = edits.overlays.find((o) => o.id === selected) ?? null;
  const pageOverlays = edits.overlays.filter((o) => o.page === page);
  const pageReplacements = Object.values(edits.replacements).filter((r) => r.page === page);
  const pageSpans = spans[page] ?? (session && mode === "existing" ? "loading" : undefined);

  // -------------------------------------------------------------- upload
  const onFile = useCallback(
    async (file: File) => {
      if (!caps) return;
      setUploadError(null);
      if (!file.name.toLowerCase().endsWith(".pdf")) {
        setUploadError("Please choose a PDF file.");
        return;
      }
      if (file.size > caps.limits.max_upload_bytes) {
        setUploadError(`This PDF is larger than the ${formatBytes(caps.limits.max_upload_bytes)} limit.`);
        return;
      }
      setUpload(0);
      try {
        const s = await createPdfSession(file, (f) => setUpload(f));
        setSession(s);
        setPage(0);
        setZoom(1);
        history.reset({ overlays: [], replacements: {} });
        setSpans({});
        setSelected(null);
        setSelectedSpan(null);
        setExportState(null);
        setOcr(null);
        setAnnounce(`PDF loaded with ${s.page_count} page(s).`);
      } catch (e) {
        setUploadError(e instanceof ApiError ? e.message : "The PDF could not be uploaded.");
      } finally {
        setUpload(null);
      }
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [caps],
  );

  const closeSession = () => {
    if (changeCount > 0 && exportState?.status !== "succeeded" && !window.confirm("Discard your edits and open another PDF?"))
      return;
    if (session) deletePdfSession(session.session_id).catch(() => undefined);
    setSession(null);
    history.reset({ overlays: [], replacements: {} });
    setExportState(null);
    setOcr(null);
  };

  // ---------------------------------------------------- existing text spans
  useEffect(() => {
    if (!session || mode !== "existing") return;
    const key = `${session.session_id}:${page}`;
    if (requestedSpans.current.has(key)) return;
    requestedSpans.current.add(key);
    getPdfSpans(session.session_id, page)
      .then((r) => setSpans((s) => ({ ...s, [page]: r.spans })))
      .catch(() => setSpans((s) => ({ ...s, [page]: "error" })));
  }, [session, mode, page]);

  // ---------------------------------------------------------- overlays
  const addOverlay = (x?: number, y?: number) => {
    if (!info) return;
    const o: Overlay = {
      id: `o${++ovSeq}`,
      page,
      x: x ?? Math.round(info.width * 0.12),
      y: y ?? Math.round(info.height * 0.1 + pageOverlays.length * 24),
      text: "New text",
      family: "helvetica",
      size: 14,
      color: "#000000",
      bold: false,
      italic: false,
      opacity: 1,
    };
    history.commit((s) => ({ ...s, overlays: [...s.overlays, o] }));
    setSelected(o.id);
    setSelectedSpan(null);
    setPanel("props");
    setAnnounce(`Text box added on page ${page + 1}.`);
  };

  const updateOverlay = (id: string, p: Partial<Overlay>, record = true) => {
    const fn = (s: EditState) => ({ ...s, overlays: s.overlays.map((o) => (o.id === id ? { ...o, ...p } : o)) });
    if (record) history.commit(fn);
    else history.replace(fn);
  };
  const deleteOverlay = (id: string) => {
    history.commit((s) => ({ ...s, overlays: s.overlays.filter((o) => o.id !== id) }));
    if (selected === id) setSelected(null);
    setAnnounce("Text box deleted.");
  };

  const setReplacement = (span: PdfSpan, text: string) => {
    const key = `${page}:${span.id}`;
    history.commit((s) => {
      const next = { ...s.replacements };
      if (text === span.text) delete next[key];
      else
        next[key] = {
          page,
          span_id: span.id,
          original: span.text,
          text,
          bbox: span.bbox,
          size: span.size,
          bold: span.bold,
          italic: span.italic,
          color: span.color,
        };
      return { ...s, replacements: next };
    });
  };

  const onPageClick = (e: React.MouseEvent<HTMLDivElement>) => {
    if (mode !== "add" || !info || e.target !== e.currentTarget) return;
    const rect = e.currentTarget.getBoundingClientRect();
    addOverlay(Math.round((e.clientX - rect.left) / scale), Math.round((e.clientY - rect.top) / scale));
  };

  const onOverlayPointerDown = (e: React.PointerEvent, o: Overlay) => {
    e.stopPropagation();
    setSelected(o.id);
    setSelectedSpan(null);
    history.checkpoint();
    drag.current = { id: o.id, sx: e.clientX, sy: e.clientY, ox: o.x, oy: o.y };
    (e.currentTarget as HTMLElement).setPointerCapture(e.pointerId);
  };
  const onOverlayPointerMove = (e: React.PointerEvent) => {
    const d = drag.current;
    if (!d || !info) return;
    const x = Math.max(-20, Math.min(info.width - 5, d.ox + (e.clientX - d.sx) / scale));
    const y = Math.max(-20, Math.min(info.height - 5, d.oy + (e.clientY - d.sy) / scale));
    updateOverlay(d.id, { x: Math.round(x * 10) / 10, y: Math.round(y * 10) / 10 }, false);
  };
  const onOverlayKey = (e: React.KeyboardEvent, o: Overlay) => {
    const step = e.shiftKey ? 10 : 1;
    const m: Record<string, [number, number]> = { ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step] };
    if (m[e.key]) {
      e.preventDefault();
      updateOverlay(o.id, { x: o.x + m[e.key][0], y: o.y + m[e.key][1] });
    } else if (e.key === "Delete") {
      e.preventDefault();
      deleteOverlay(o.id);
    } else if (e.key === "Enter") {
      setSelected(o.id);
      setPanel("props");
      document.getElementById("ov-text")?.focus();
    }
  };

  // ------------------------------------------------------------- export
  const invalidChars = useMemo(() => {
    const all = edits.overlays.map((o) => o.text).join("") + Object.values(edits.replacements).map((r) => r.text).join("");
    return unsupportedPdfChars(all);
  }, [edits]);

  const doExport = async () => {
    if (!session) return;
    setExportState({ status: "uploading", upload: null, progress: null, job: null, error: null });
    try {
      const created = await exportPdf({
        session_id: session.session_id,
        name: session.name,
        overlays: edits.overlays
          .filter((o) => o.text.trim())
          .map(({ page: p, x, y, text, family, size, color, bold, italic, opacity }) => ({
            page: p, x, y, text, family, size, color, bold, italic, opacity,
          })),
        replacements: Object.values(edits.replacements).map(({ page: p, span_id, original, text }) => ({
          page: p, span_id, original, text,
        })),
      });
      setExportState((s) => (s ? { ...s, job: created, status: "queued" } : s));
      const final = await pollJob(created.job_id, (job) =>
        setExportState((s) =>
          s ? { ...s, job, progress: job.progress, status: job.status === "queued" ? "queued" : job.stage === "finalizing" ? "finalizing" : "processing" } : s,
        ),
      );
      setExportState((s) =>
        s ? { ...s, job: final, status: final.status === "succeeded" ? "succeeded" : "failed", error: final.error?.message ?? null } : s,
      );
      setAnnounce(final.status === "succeeded" ? "Edited PDF ready to download." : "Export failed.");
    } catch (e) {
      setExportState({ status: "failed", upload: null, progress: null, job: null, error: e instanceof ApiError ? e.message : "Export failed." });
    }
  };

  const runOcr = async () => {
    if (!session) return;
    setOcr({ page, status: "running" });
    try {
      const job = await ocrPdfPage(session.session_id, page);
      const final = await pollJob(job.job_id, () => undefined);
      if (final.status !== "succeeded") throw new ApiError("failed", final.error?.message ?? "OCR failed.");
      const text = await fetchText(downloadUrl(final.job_id));
      setOcr({ page, status: "done", text: text.replace(/^\[OCR recognition output[^\]]*\]\s*/, "") });
    } catch (e) {
      setOcr({ page, status: "error", error: e instanceof ApiError ? e.message : "OCR failed." });
    }
  };

  // --------------------------------------------------------------- view
  if (!caps) return <ServiceStatus />;
  if (!session) {
    return (
      <div className="mx-auto max-w-3xl space-y-3">
        <Dropzone
          multiple={false}
          accept=".pdf,application/pdf"
          title="Drop a PDF to start editing"
          buttonLabel="Choose PDF"
          disabled={upload !== null}
          hint={`PDF · max ${formatBytes(caps.limits.max_upload_bytes)} · up to ${caps.limits.max_pdf_pages} pages · your original stays unchanged`}
          onFiles={(f) => f[0] && onFile(f[0].file)}
        />
        {upload !== null && (
          <div className="card p-4" role="status">
            <p className="mb-2 flex items-center gap-2 text-sm font-medium text-brand-800">
              <Spinner /> {upload < 1 ? `Uploading ${Math.round(upload * 100)}%` : "Checking pages…"}
            </p>
            <ProgressBar value={upload < 1 ? upload : null} label="Uploading PDF" />
          </div>
        )}
        {uploadError && <Notice tone="error">{uploadError}</Notice>}
      </div>
    );
  }

  const busy = exportState && ["uploading", "queued", "processing", "finalizing"].includes(exportState.status);
  const panelCls = (k: PanelKey) => `${panel === k ? "block" : "hidden"} lg:block`;
  const familyCss = (f: PdfFamily) => PDF_FAMILIES.find((x) => x.id === f)!.css;

  return (
    <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_320px]">
      <div aria-live="polite" role="status" className="sr-only">
        {announce}
      </div>
      <div className="min-w-0 space-y-3">
        {/* Toolbar */}
        <div className="card flex flex-wrap items-center gap-2 p-2" role="toolbar" aria-label="PDF editor tools">
          <div role="group" aria-label="Editing mode" className="flex rounded-xl bg-brand-50 p-1">
            <button type="button" aria-pressed={mode === "add"} onClick={() => setMode("add")}
              className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium ${mode === "add" ? "bg-surface text-brand-700 shadow-sm" : "text-muted"}`}>
              <Type className="h-4 w-4" aria-hidden="true" /> Add text
            </button>
            <button type="button" aria-pressed={mode === "existing"} onClick={() => { setMode("existing"); setSelected(null); }}
              className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium ${mode === "existing" ? "bg-surface text-brand-700 shadow-sm" : "text-muted"}`}>
              <TextCursorInput className="h-4 w-4" aria-hidden="true" /> Edit existing
            </button>
          </div>
          <div className="flex items-center gap-1">
            <button type="button" className="btn-ghost p-2" onClick={history.undo} disabled={!history.canUndo} aria-label="Undo">
              <Undo2 className="h-4 w-4" aria-hidden="true" />
            </button>
            <button type="button" className="btn-ghost p-2" onClick={history.redo} disabled={!history.canRedo} aria-label="Redo">
              <Redo2 className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
          <div className="flex items-center gap-1">
            <button type="button" className="btn-ghost p-2" aria-label="Zoom out" disabled={zoom <= ZOOMS[0]}
              onClick={() => setZoom(ZOOMS[Math.max(0, ZOOMS.indexOf(zoom) - 1)])}>
              <ZoomOut className="h-4 w-4" aria-hidden="true" />
            </button>
            <button type="button" className="btn-ghost min-w-14 px-2 py-1 text-xs" onClick={() => setZoom(1)} aria-label="Fit to width">
              {zoom === 1 ? "Fit" : `${Math.round(zoom * 100)}%`}
            </button>
            <button type="button" className="btn-ghost p-2" aria-label="Zoom in" disabled={zoom >= ZOOMS[ZOOMS.length - 1]}
              onClick={() => setZoom(ZOOMS[Math.min(ZOOMS.length - 1, ZOOMS.indexOf(zoom) + 1)])}>
              <ZoomIn className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
          <div className="ml-auto flex items-center gap-1">
            <button type="button" className="btn-ghost p-2" aria-label="Previous page" disabled={page === 0} onClick={() => setPage((p) => p - 1)}>
              <ChevronLeft className="h-4 w-4" aria-hidden="true" />
            </button>
            <label className="flex items-center gap-1 text-sm text-muted">
              <span className="sr-only">Page number</span>
              <select className="field w-auto py-1" value={page} onChange={(e) => setPage(Number(e.target.value))}>
                {session.pages.map((_, i) => (
                  <option key={i} value={i}>{i + 1}</option>
                ))}
              </select>
              <span aria-hidden="true">/ {session.page_count}</span>
            </label>
            <button type="button" className="btn-ghost p-2" aria-label="Next page" disabled={page >= session.page_count - 1} onClick={() => setPage((p) => p + 1)}>
              <ChevronRight className="h-4 w-4" aria-hidden="true" />
            </button>
          </div>
        </div>

        {/* Page-level notices */}
        {mode === "add" && (
          <p className="flex items-center gap-2 text-xs text-muted">
            <MousePointerClick className="h-4 w-4" aria-hidden="true" /> Click anywhere on the page to place a text box, then drag it or use the arrow keys.
          </p>
        )}
        {mode === "existing" && info && (
          info.likely_scanned ? (
            <Notice tone="warning" title="This page looks scanned">
              It has no selectable text, so existing text cannot be edited. You can still add text boxes.{" "}
              {session.features.ocr ? "Use OCR (Export panel) to extract the text." : "OCR is unavailable: it is not configured on this server."}
            </Notice>
          ) : info.editable_spans === 0 ? (
            <Notice tone="warning" title="No safely editable text on this page">
              Text here uses drawn/outlined fonts, rotation or characters the standard PDF fonts cannot reproduce. Add a text box instead.
            </Notice>
          ) : (
            <Notice tone="info">
              Click highlighted text to replace it. Replacement uses a standard font of the same size, so it may look slightly different. Greyed text cannot be edited reliably.
            </Notice>
          )
        )}

        {/* Page view */}
        <div ref={wrapRef} className="card overflow-auto bg-canvas p-1" style={{ maxHeight: "80vh" }}>
          {info && (
            <div
              className={`relative mx-auto bg-white shadow-md ${mode === "add" ? "cursor-crosshair" : ""}`}
              style={{ width: displayWidth, height: Math.round(info.height * scale) }}
              onClick={onPageClick}
            >
              {/* eslint-disable-next-line @next/next/no-img-element */}
              <img
                src={imgUrl}
                alt={`Page ${page + 1} of ${session.page_count}`}
                className="pointer-events-none absolute inset-0 h-full w-full select-none"
                draggable={false}
                onLoad={() => setImgStatus({ url: imgUrl, ok: true })}
                onError={() => setImgStatus({ url: imgUrl, ok: false })}
              />
              {imgLoading && !imgError && (
                <div className="absolute inset-0 flex items-center justify-center"><Spinner className="h-6 w-6 text-brand-600" /></div>
              )}
              {imgError && (
                <div className="absolute inset-0 flex items-center justify-center p-6">
                  <Notice tone="error" title="Page preview unavailable">
                    The editing session may have expired (files are deleted automatically). Please open the PDF again.
                  </Notice>
                </div>
              )}

              {/* existing text spans */}
              {mode === "existing" && Array.isArray(pageSpans) &&
                pageSpans.map((sp) => {
                  const rep = edits.replacements[`${page}:${sp.id}`];
                  const [x0, y0, x1, y1] = sp.bbox;
                  return (
                    <button
                      key={sp.id}
                      type="button"
                      disabled={!sp.editable}
                      title={sp.editable ? `Edit: ${sp.text}` : `Not editable: ${sp.reason}`}
                      aria-label={sp.editable ? `Edit text: ${sp.text}` : `Not editable (${sp.reason}): ${sp.text}`}
                      onClick={(e) => {
                        e.stopPropagation();
                        setSelectedSpan(sp);
                        setSelected(null);
                        setPanel("props");
                      }}
                      className={`absolute rounded-sm border ${
                        !sp.editable
                          ? "cursor-not-allowed border-muted/40 bg-muted/10"
                          : selectedSpan?.id === sp.id
                            ? "border-brand-600 bg-brand-600/15"
                            : rep
                              ? "border-success bg-success/10"
                              : "border-brand-600/40 bg-brand-600/5 hover:bg-brand-600/15"
                      }`}
                      style={{ left: x0 * scale - 1, top: y0 * scale - 1, width: (x1 - x0) * scale + 2, height: (y1 - y0) * scale + 2 }}
                    />
                  );
                })}
              {mode === "existing" && pageSpans === "loading" && (
                <div className="absolute right-2 top-2 rounded-lg bg-surface/90 px-2 py-1 text-xs shadow"><Spinner className="mr-1 inline h-3 w-3" />Finding text…</div>
              )}

              {/* replacement previews */}
              {pageReplacements.map((r) => {
                const [x0, y0, x1, y1] = r.bbox;
                return (
                  <div key={r.span_id} aria-hidden="true"
                    className="pointer-events-none absolute flex items-center overflow-visible whitespace-pre bg-white/95 outline outline-1 outline-success/60"
                    style={{ left: x0 * scale, top: y0 * scale, minWidth: (x1 - x0) * scale, height: (y1 - y0) * scale, fontSize: r.size * scale, color: r.color, fontWeight: r.bold ? 700 : 400, fontStyle: r.italic ? "italic" : "normal", fontFamily: "Helvetica, Arial, sans-serif", lineHeight: 1 }}>
                    {r.text}
                  </div>
                );
              })}

              {/* overlays */}
              {pageOverlays.map((o) => (
                <div
                  key={o.id}
                  role="button"
                  tabIndex={0}
                  aria-label={`Text box: ${o.text}. Arrow keys move, Delete removes, Enter edits.`}
                  aria-pressed={selected === o.id}
                  onPointerDown={(e) => onOverlayPointerDown(e, o)}
                  onPointerMove={onOverlayPointerMove}
                  onPointerUp={() => (drag.current = null)}
                  onPointerCancel={() => (drag.current = null)}
                  onKeyDown={(e) => onOverlayKey(e, o)}
                  onFocus={() => setSelected(o.id)}
                  onClick={(e) => e.stopPropagation()}
                  className={`absolute cursor-move touch-none select-none whitespace-pre rounded-sm ${selected === o.id ? "outline outline-2 outline-offset-2 outline-brand-600" : "outline outline-1 outline-dashed outline-brand-600/50"}`}
                  style={{
                    left: o.x * scale,
                    top: o.y * scale,
                    fontSize: o.size * scale,
                    lineHeight: 1.2,
                    fontFamily: familyCss(o.family),
                    fontWeight: o.bold ? 700 : 400,
                    fontStyle: o.italic ? "italic" : "normal",
                    color: o.color,
                    opacity: o.opacity,
                  }}
                >
                  {o.text || " "}
                </div>
              ))}
            </div>
          )}
        </div>
        <p className="text-xs text-muted">
          {session.name} · page {page + 1} of {session.page_count}
          {info ? ` · ${Math.round(info.width)}×${Math.round(info.height)} pt` : ""} · session files are deleted automatically by{" "}
          {new Date(session.expires_at * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}.
        </p>
      </div>

      {/* Side panels */}
      <div className="space-y-3">
        <PanelTabs idPrefix="pdf" active={panel} onChange={setPanel}
          tabs={[{ key: "props", label: "Properties" }, { key: "changes", label: `Changes (${changeCount})` }, { key: "export", label: "Export" }]} />

        <section id="pdf-panel-props" role="tabpanel" aria-labelledby="pdf-tab-props" className={`card space-y-3 p-4 ${panelCls("props")}`}>
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-ink">Properties</h2>
            {mode === "add" && (
              <button type="button" className="btn-secondary px-3 py-1.5" onClick={() => addOverlay()}>
                <Type className="h-4 w-4" aria-hidden="true" /> Add text box
              </button>
            )}
          </div>
          {overlay ? (
            <OverlayProps overlay={overlay} pages={session.page_count} update={(p, r) => updateOverlay(overlay.id, p, r)} checkpoint={history.checkpoint}
              onDelete={() => deleteOverlay(overlay.id)} />
          ) : selectedSpan ? (
            <SpanEditor key={`${page}:${selectedSpan.id}`} span={selectedSpan}
              current={edits.replacements[`${page}:${selectedSpan.id}`]?.text ?? selectedSpan.text}
              onApply={(t) => { setReplacement(selectedSpan, t); setAnnounce("Text replacement saved."); }} />
          ) : (
            <p className="text-sm text-muted">
              {mode === "add" ? "Select a text box, or click the page to add one." : "Select highlighted text on the page to replace it."}
            </p>
          )}
        </section>

        <section id="pdf-panel-changes" role="tabpanel" aria-labelledby="pdf-tab-changes" className={`card p-4 ${panelCls("changes")}`}>
          <h2 className="mb-2 text-sm font-semibold text-ink">Changes</h2>
          {changeCount === 0 && <p className="text-sm text-muted">No changes yet.</p>}
          <ul className="space-y-1.5 text-sm">
            {edits.overlays.filter((o) => o.text.trim()).map((o) => (
              <li key={o.id} className="flex items-center gap-2">
                <button type="button" className="min-w-0 flex-1 truncate rounded-lg px-2 py-1 text-left hover:bg-brand-50"
                  onClick={() => { setPage(o.page); setMode("add"); setSelected(o.id); setPanel("props"); }}>
                  <span className="text-muted">p{o.page + 1} · added:</span> {o.text}
                </button>
                <button type="button" className="btn-ghost p-1.5" aria-label={`Delete text box ${o.text}`} onClick={() => deleteOverlay(o.id)}>
                  <Trash2 className="h-4 w-4" aria-hidden="true" />
                </button>
              </li>
            ))}
            {Object.entries(edits.replacements).map(([k, r]) => (
              <li key={k} className="flex items-center gap-2">
                <span className="min-w-0 flex-1 truncate px-2 py-1"><span className="text-muted">p{r.page + 1} · replaced:</span> {r.original} → {r.text || "(removed)"}</span>
                <button type="button" className="btn-ghost p-1.5" aria-label={`Undo replacement of ${r.original}`}
                  onClick={() => history.commit((s) => { const n = { ...s.replacements }; delete n[k]; return { ...s, replacements: n }; })}>
                  <Trash2 className="h-4 w-4" aria-hidden="true" />
                </button>
              </li>
            ))}
          </ul>
        </section>

        <section id="pdf-panel-export" role="tabpanel" aria-labelledby="pdf-tab-export" className={`card space-y-3 p-4 ${panelCls("export")}`}>
          <h2 className="text-sm font-semibold text-ink">Export</h2>
          {invalidChars && (
            <Notice tone="error">These characters cannot be written with the standard PDF fonts: “{invalidChars}”. Remove them to export.</Notice>
          )}
          <button type="button" className="btn-primary w-full py-3" onClick={doExport} disabled={!!busy || changeCount === 0 || !!invalidChars}>
            {busy ? <Spinner /> : <Download className="h-4 w-4" aria-hidden="true" />} Export edited PDF
          </button>
          <p className="text-xs text-muted">A new PDF is created; your uploaded original is not modified.</p>
          {exportState && (
            <JobPanel caps={caps} status={exportState.status} upload={exportState.upload} progress={exportState.progress}
              job={exportState.job} error={exportState.error} onRetry={doExport} />
          )}
          <div className="border-t border-line pt-3">
            <h3 className="flex items-center gap-1.5 text-sm font-semibold text-ink"><ScanText className="h-4 w-4" aria-hidden="true" /> OCR (scanned pages)</h3>
            {session.features.ocr ? (
              <>
                <p className="mt-1 text-xs text-muted">Recognise text on the current page. Results are machine recognition and may contain errors; the PDF is not changed.</p>
                <button type="button" className="btn-secondary mt-2 w-full" onClick={runOcr} disabled={ocr?.status === "running"}>
                  {ocr?.status === "running" ? <Spinner /> : <ScanText className="h-4 w-4" aria-hidden="true" />} Run OCR on page {page + 1}
                </button>
                {ocr?.status === "error" && <Notice tone="error" className="mt-2">{ocr.error}</Notice>}
                {ocr?.status === "done" && (
                  <div className="mt-2 space-y-2">
                    <label htmlFor="ocr-out" className="field-label">Recognised text (page {ocr.page + 1})</label>
                    <textarea id="ocr-out" readOnly rows={6} className="field text-xs" value={ocr.text || "(no text recognised)"} />
                    <button type="button" className="btn-ghost w-full" onClick={() => navigator.clipboard?.writeText(ocr.text ?? "")}>
                      <Copy className="h-4 w-4" aria-hidden="true" /> Copy text
                    </button>
                  </div>
                )}
              </>
            ) : (
              <p className="mt-1 text-xs text-muted">OCR is unavailable: {session.features.ocr_reason ?? "not configured on this server."}</p>
            )}
          </div>
          <button type="button" className="btn-ghost w-full" onClick={closeSession}>
            <FilePlus2 className="h-4 w-4" aria-hidden="true" /> Open another PDF
          </button>
        </section>
      </div>
    </div>
  );
}

function OverlayProps({
  overlay: o,
  pages,
  update,
  checkpoint,
  onDelete,
}: {
  overlay: Overlay;
  pages: number;
  update: (p: Partial<Overlay>, record?: boolean) => void;
  checkpoint: () => void;
  onDelete: () => void;
}) {
  const bad = unsupportedPdfChars(o.text);
  return (
    <div className="space-y-3">
      <div>
        <label htmlFor="ov-text" className="field-label">Text</label>
        <textarea id="ov-text" rows={3} className="field resize-y" value={o.text} onChange={(e) => update({ text: e.target.value })}
          aria-invalid={!!bad} aria-describedby={bad ? "ov-text-err" : undefined} />
        {bad && <p id="ov-text-err" className="mt-1 text-xs text-danger">Unsupported characters: “{bad}” (standard PDF fonts cover Western European text).</p>}
      </div>
      <div>
        <label htmlFor="ov-font" className="field-label">Font</label>
        <select id="ov-font" className="field" value={o.family} onChange={(e) => update({ family: e.target.value as PdfFamily })}>
          {PDF_FAMILIES.map((f) => <option key={f.id} value={f.id}>{f.label}</option>)}
        </select>
      </div>
      <div className="grid grid-cols-2 gap-3">
        <div>
          <label htmlFor="ov-size" className="field-label">Size (pt)</label>
          <input id="ov-size" type="number" min={4} max={300} className="field" value={o.size} onChange={(e) => update({ size: Math.max(4, Math.min(300, Number(e.target.value) || 4)) })} />
        </div>
        <div>
          <label htmlFor="ov-color" className="field-label">Colour</label>
          <input id="ov-color" type="color" className="h-[38px] w-full cursor-pointer rounded-xl border border-line bg-surface p-1" value={o.color} onChange={(e) => update({ color: e.target.value })} />
        </div>
      </div>
      <div className="flex gap-2" role="group" aria-label="Font style">
        <button type="button" aria-pressed={o.bold} aria-label="Bold" className={`btn-secondary px-3 ${o.bold ? "border-brand-600 bg-brand-50 text-brand-700" : ""}`} onClick={() => update({ bold: !o.bold })}>
          <Bold className="h-4 w-4" aria-hidden="true" />
        </button>
        <button type="button" aria-pressed={o.italic} aria-label="Italic" className={`btn-secondary px-3 ${o.italic ? "border-brand-600 bg-brand-50 text-brand-700" : ""}`} onClick={() => update({ italic: !o.italic })}>
          <Italic className="h-4 w-4" aria-hidden="true" />
        </button>
      </div>
      <div>
        <label htmlFor="ov-opacity" className="field-label">Opacity: <span className="text-ink">{Math.round(o.opacity * 100)}%</span></label>
        <input id="ov-opacity" type="range" min={5} max={100} value={Math.round(o.opacity * 100)} className="h-8 w-full accent-brand-600"
          onPointerDown={checkpoint} onKeyDown={checkpoint} onChange={(e) => update({ opacity: Number(e.target.value) / 100 }, false)} />
      </div>
      <div className="grid grid-cols-3 gap-2">
        <div>
          <label htmlFor="ov-x" className="field-label">X (pt)</label>
          <input id="ov-x" type="number" className="field px-2" value={o.x} onChange={(e) => update({ x: Number(e.target.value) || 0 })} />
        </div>
        <div>
          <label htmlFor="ov-y" className="field-label">Y (pt)</label>
          <input id="ov-y" type="number" className="field px-2" value={o.y} onChange={(e) => update({ y: Number(e.target.value) || 0 })} />
        </div>
        <div>
          <label htmlFor="ov-page" className="field-label">Page</label>
          <select id="ov-page" className="field px-2" value={o.page} onChange={(e) => update({ page: Number(e.target.value) })}>
            {Array.from({ length: pages }, (_, i) => <option key={i} value={i}>{i + 1}</option>)}
          </select>
        </div>
      </div>
      <button type="button" className="btn-danger w-full" onClick={onDelete}>
        <Trash2 className="h-4 w-4" aria-hidden="true" /> Delete text box
      </button>
    </div>
  );
}

function SpanEditor({ span, current, onApply }: { span: PdfSpan; current: string; onApply: (t: string) => void }) {
  const [text, setText] = useState(current);
  const bad = unsupportedPdfChars(text);
  return (
    <div className="space-y-3">
      <p className="text-xs text-muted">
        Original ({span.font}, {span.size}pt): <span className="text-ink">“{span.text}”</span>
      </p>
      <div>
        <label htmlFor="span-text" className="field-label">Replacement text</label>
        <input id="span-text" className="field" value={text} onChange={(e) => setText(e.target.value)} aria-invalid={!!bad} />
        {bad && <p className="mt-1 text-xs text-danger">Unsupported characters: “{bad}”.</p>}
        {text.length > span.text.length * 1.3 + 3 && (
          <p className="mt-1 text-xs text-warning-ink">Longer text may overlap neighbouring content.</p>
        )}
      </div>
      <div className="flex gap-2">
        <button type="button" className="btn-primary flex-1" disabled={!!bad} onClick={() => onApply(text)}>Apply</button>
        <button type="button" className="btn-secondary" onClick={() => { setText(span.text); onApply(span.text); }}>Revert</button>
      </div>
      <p className="text-xs text-muted">Leave empty to remove the text.</p>
    </div>
  );
}
