"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  ArrowDown,
  ArrowUp,
  Bold,
  Download,
  ImagePlus,
  Italic,
  Redo2,
  RotateCcw,
  Trash2,
  Type,
  Undo2,
  AlignCenter,
  AlignLeft,
  AlignRight,
} from "lucide-react";
import { ApiError, exportImage, pollJob, type Job } from "@/lib/api";
import { formatBytes } from "@/lib/files";
import { useCapabilities } from "../CapabilitiesProvider";
import { Dropzone } from "../converter/Dropzone";
import { JobPanel } from "../converter/Converter";
import { Notice, ServiceStatus, Spinner } from "../ui";
import { PanelTabs, ToolButton, useElementWidth, useHistory, useUnsavedWarning } from "./editorShared";
import { FONT_FAMILIES, drawLayers, hitTest, type Measurer, type TextLayer } from "./imageText";

const ACCEPT = ".jpg,.jpeg,.png,.webp,.gif,.bmp";
const ACCEPT_MIME = ["image/jpeg", "image/png", "image/webp", "image/gif", "image/bmp"];
const MAX_EDIT_PIXELS = 40_000_000; // keep within mobile/desktop canvas limits
const EXPORT_FORMATS = [
  { id: "png", label: "PNG (lossless)" },
  { id: "jpg", label: "JPG" },
  { id: "webp", label: "WEBP" },
  { id: "bmp", label: "BMP" },
  { id: "gif", label: "GIF (256 colours)" },
];

interface LoadedImage {
  el: HTMLImageElement;
  url: string;
  width: number;
  height: number;
  name: string;
  size: number;
  format: string;
}

type PanelKey = "text" | "layers" | "export";
let layerSeq = 0;

function useMeasurer(): Measurer {
  return useMemo(() => {
    const canvas = typeof document !== "undefined" ? document.createElement("canvas") : null;
    const ctx = canvas?.getContext("2d") ?? null;
    return {
      measure(text: string, font: string) {
        if (!ctx) return text.length * 10;
        ctx.font = font;
        return ctx.measureText(text || " ").width;
      },
    };
  }, []);
}

export function ImageEditor() {
  const { data: caps } = useCapabilities();
  const [img, setImg] = useState<LoadedImage | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const history = useHistory<TextLayer[]>([]);
  const layers = history.value;
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [panel, setPanel] = useState<PanelKey>("text");
  const [exportFormat, setExportFormat] = useState("png");
  const [quality, setQuality] = useState(92);
  const [exportState, setExportState] = useState<{
    status: "uploading" | "queued" | "processing" | "finalizing" | "succeeded" | "failed";
    upload: number | null;
    progress: number | null;
    job: Job | null;
    error: string | null;
  } | null>(null);
  const [dirty, setDirty] = useState(false);
  const [announce, setAnnounce] = useState("");
  const measurer = useMeasurer();
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const [wrapRef, wrapWidth] = useElementWidth<HTMLDivElement>();
  const drag = useRef<{ id: string; dx: number; dy: number } | null>(null);

  useUnsavedWarning(dirty && layers.length > 0);

  const selected = layers.find((l) => l.id === selectedId) ?? null;

  // ---------------------------------------------------------------- load
  const loadFile = useCallback(
    async (file: File) => {
      setLoadError(null);
      if (!caps) return;
      const ext = file.name.toLowerCase().split(".").pop() ?? "";
      if (!ACCEPT.split(",").includes(`.${ext}`) || (file.type && !ACCEPT_MIME.includes(file.type))) {
        setLoadError("Please choose a JPG, PNG, WEBP, GIF or BMP image.");
        return;
      }
      if (file.size > caps.limits.max_upload_bytes) {
        setLoadError(`This image is larger than the ${formatBytes(caps.limits.max_upload_bytes)} limit.`);
        return;
      }
      setLoading(true);
      const url = URL.createObjectURL(file);
      const el = new Image();
      el.decoding = "async";
      el.src = url;
      try {
        await el.decode();
      } catch {
        URL.revokeObjectURL(url);
        setLoading(false);
        setLoadError("The image could not be read. It may be damaged or in an unsupported variant.");
        return;
      }
      setLoading(false);
      if (el.naturalWidth * el.naturalHeight > MAX_EDIT_PIXELS) {
        URL.revokeObjectURL(url);
        setLoadError(
          `This image is ${el.naturalWidth}×${el.naturalHeight} pixels, too large to edit in the browser (max ${MAX_EDIT_PIXELS / 1_000_000} megapixels).`,
        );
        return;
      }
      setImg((old) => {
        if (old) URL.revokeObjectURL(old.url);
        return {
          el,
          url,
          width: el.naturalWidth,
          height: el.naturalHeight,
          name: file.name,
          size: file.size,
          format: ext === "jpeg" ? "jpg" : ext,
        };
      });
      setExportFormat(["png", "jpg", "webp", "bmp", "gif"].includes(ext === "jpeg" ? "jpg" : ext) ? (ext === "jpeg" ? "jpg" : ext) : "png");
      history.reset([]);
      setSelectedId(null);
      setExportState(null);
      setDirty(false);
      setAnnounce(`Image loaded: ${el.naturalWidth} by ${el.naturalHeight} pixels.`);
    },
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [caps],
  );

  useEffect(
    () => () => {
      if (img) URL.revokeObjectURL(img.url);
    },
    [img],
  );

  // --------------------------------------------------------------- render
  const displayWidth = img ? Math.min(wrapWidth || 0, img.width) : 0;
  const scale = img && displayWidth ? displayWidth / img.width : 1;

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas || !img || !displayWidth) return;
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const w = Math.round(img.width * scale);
    const h = Math.round(img.height * scale);
    canvas.width = Math.round(w * dpr);
    canvas.height = Math.round(h * dpr);
    canvas.style.width = `${w}px`;
    canvas.style.height = `${h}px`;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    ctx.clearRect(0, 0, w, h);
    ctx.drawImage(img.el, 0, 0, w, h);
    drawLayers(ctx, layers, scale, selectedId, measurer);
  }, [img, layers, selectedId, scale, displayWidth, measurer]);

  // ---------------------------------------------------------------- edits
  const updateSelected = (p: Partial<TextLayer>, record = true) => {
    if (!selected) return;
    const fn = (ls: TextLayer[]) => ls.map((l) => (l.id === selected.id ? { ...l, ...p } : l));
    if (record) history.commit(fn);
    else history.replace(fn);
    setDirty(true);
  };

  const addText = () => {
    if (!img) return;
    const size = Math.max(16, Math.round(Math.min(img.width, img.height) / 12));
    const layer: TextLayer = {
      id: `t${++layerSeq}`,
      text: "Your text",
      x: img.width / 2,
      y: img.height / 2 + layers.length * size * 0.6,
      fontFamily: "Arial",
      fontSize: size,
      color: "#ffffff",
      bold: true,
      italic: false,
      align: "center",
      opacity: 1,
      rotation: 0,
    };
    history.commit((ls) => [...ls, layer]);
    setSelectedId(layer.id);
    setPanel("text");
    setDirty(true);
    setAnnounce("Text layer added.");
  };

  const deleteSelected = () => {
    if (!selected) return;
    history.commit((ls) => ls.filter((l) => l.id !== selected.id));
    setSelectedId(null);
    setAnnounce("Text layer deleted.");
  };

  const moveLayer = (id: string, dir: -1 | 1) => {
    history.commit((ls) => {
      const i = ls.findIndex((l) => l.id === id);
      const j = i + dir;
      if (i < 0 || j < 0 || j >= ls.length) return ls;
      const next = [...ls];
      [next[i], next[j]] = [next[j], next[i]];
      return next;
    });
  };

  const resetAll = () => {
    if (layers.length && !window.confirm("Remove all text layers? This cannot be undone.")) return;
    history.reset([]);
    setSelectedId(null);
    setExportState(null);
    setDirty(false);
  };

  const changeImage = () => {
    if (layers.length && dirty && !window.confirm("Discard your edits and choose another image?")) return;
    if (img) URL.revokeObjectURL(img.url);
    setImg(null);
    history.reset([]);
    setSelectedId(null);
    setExportState(null);
    setDirty(false);
  };

  // ------------------------------------------------------- pointer / keys
  const toImage = (e: React.PointerEvent) => {
    const rect = canvasRef.current!.getBoundingClientRect();
    return { x: ((e.clientX - rect.left) / rect.width) * img!.width, y: ((e.clientY - rect.top) / rect.height) * img!.height };
  };

  const onPointerDown = (e: React.PointerEvent<HTMLCanvasElement>) => {
    if (!img) return;
    const p = toImage(e);
    const hit = [...layers].reverse().find((l) => hitTest(l, p.x, p.y, measurer, 6 / scale));
    setSelectedId(hit?.id ?? null);
    if (hit) {
      history.checkpoint();
      drag.current = { id: hit.id, dx: p.x - hit.x, dy: p.y - hit.y };
      e.currentTarget.setPointerCapture(e.pointerId);
    }
  };
  const onPointerMove = (e: React.PointerEvent<HTMLCanvasElement>) => {
    const d = drag.current;
    if (!d || !img) return;
    const p = toImage(e);
    const x = Math.max(0, Math.min(img.width, p.x - d.dx));
    const y = Math.max(0, Math.min(img.height, p.y - d.dy));
    history.replace((ls) => ls.map((l) => (l.id === d.id ? { ...l, x, y } : l)));
    setDirty(true);
  };
  const onPointerUp = () => {
    drag.current = null;
  };

  const onKeyDown = (e: React.KeyboardEvent) => {
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "z") {
      e.preventDefault();
      if (e.shiftKey) history.redo();
      else history.undo();
      return;
    }
    if (!selected || !img) return;
    const step = Math.max(1, Math.round(img.width / 200)) * (e.shiftKey ? 10 : 1);
    const moves: Record<string, [number, number]> = {
      ArrowLeft: [-step, 0],
      ArrowRight: [step, 0],
      ArrowUp: [0, -step],
      ArrowDown: [0, step],
    };
    if (moves[e.key]) {
      e.preventDefault();
      const [dx, dy] = moves[e.key];
      updateSelected({
        x: Math.max(0, Math.min(img.width, selected.x + dx)),
        y: Math.max(0, Math.min(img.height, selected.y + dy)),
      });
    } else if (e.key === "Delete" || e.key === "Backspace") {
      e.preventDefault();
      deleteSelected();
    } else if (e.key === "Escape") setSelectedId(null);
  };

  // ---------------------------------------------------------------- export
  const doExport = async () => {
    if (!img) return;
    setExportState({ status: "uploading", upload: 0, progress: null, job: null, error: null });
    try {
      const off = document.createElement("canvas");
      off.width = img.width;
      off.height = img.height;
      const ctx = off.getContext("2d");
      if (!ctx) throw new Error("canvas");
      ctx.drawImage(img.el, 0, 0);
      drawLayers(ctx, layers, 1, null, measurer);
      const blob = await new Promise<Blob | null>((r) => off.toBlob(r, "image/png"));
      if (!blob) throw new Error("toBlob");
      const created = await exportImage(
        blob,
        { width: img.width, height: img.height, format: exportFormat, quality, name: img.name },
        (f) => setExportState((s) => (s ? { ...s, upload: f } : s)),
      );
      const final = await pollJob(created.job_id, (job) =>
        setExportState((s) =>
          s
            ? {
                ...s,
                job,
                progress: job.progress,
                status: job.status === "queued" ? "queued" : job.stage === "finalizing" ? "finalizing" : "processing",
              }
            : s,
        ),
      );
      setExportState((s) =>
        s ? { ...s, job: final, status: final.status === "succeeded" ? "succeeded" : "failed", error: final.error?.message ?? null } : s,
      );
      if (final.status === "succeeded") {
        setDirty(false);
        setAnnounce("Export complete. Your edited image is ready to download.");
      }
    } catch (e) {
      setExportState({
        status: "failed",
        upload: null,
        progress: null,
        job: null,
        error: e instanceof ApiError ? e.message : "The image could not be exported in this browser.",
      });
    }
  };

  // ---------------------------------------------------------------- view
  if (!caps) return <ServiceStatus />;
  if (!img) {
    return (
      <div className="mx-auto max-w-3xl space-y-3">
        <Dropzone
          multiple={false}
          accept={ACCEPT}
          title="Drop an image to start editing"
          buttonLabel="Choose Image"
          hint={`JPG, PNG, WEBP, GIF or BMP · max ${formatBytes(caps.limits.max_upload_bytes)} · your original file is never modified`}
          onFiles={(f) => f[0] && loadFile(f[0].file)}
        />
        {loading && (
          <p className="flex items-center gap-2 text-sm text-muted" role="status">
            <Spinner /> Loading image…
          </p>
        )}
        {loadError && <Notice tone="error">{loadError}</Notice>}
      </div>
    );
  }

  const busy = exportState && ["uploading", "queued", "processing", "finalizing"].includes(exportState.status);
  const panelCls = (k: PanelKey) => `${panel === k ? "block" : "hidden"} lg:block`;

  return (
    <div className="grid gap-4 lg:grid-cols-[76px_minmax(0,1fr)_320px]">
      <div aria-live="polite" role="status" className="sr-only">
        {announce}
      </div>
      {/* Tool rail: vertical on desktop, horizontal scroller on mobile */}
      <div
        role="toolbar"
        aria-label="Editor tools"
        className="card flex gap-1 overflow-x-auto p-1.5 lg:sticky lg:top-20 lg:h-fit lg:flex-col lg:overflow-visible"
      >
        <ToolButton label="Add text" onClick={addText}>
          <Type className="h-5 w-5" aria-hidden="true" />
        </ToolButton>
        <ToolButton label="Undo" onClick={history.undo} disabled={!history.canUndo} shortcut="Control+Z">
          <Undo2 className="h-5 w-5" aria-hidden="true" />
        </ToolButton>
        <ToolButton label="Redo" onClick={history.redo} disabled={!history.canRedo} shortcut="Control+Shift+Z">
          <Redo2 className="h-5 w-5" aria-hidden="true" />
        </ToolButton>
        <ToolButton label="Delete" onClick={deleteSelected} disabled={!selected} shortcut="Delete">
          <Trash2 className="h-5 w-5" aria-hidden="true" />
        </ToolButton>
        <ToolButton label="Reset" onClick={resetAll} disabled={!layers.length}>
          <RotateCcw className="h-5 w-5" aria-hidden="true" />
        </ToolButton>
        <ToolButton label="New image" onClick={changeImage}>
          <ImagePlus className="h-5 w-5" aria-hidden="true" />
        </ToolButton>
      </div>

      {/* Canvas */}
      <div className="min-w-0">
        <div ref={wrapRef} className="card checkerboard flex min-h-[200px] items-center justify-center overflow-hidden p-2">
          <canvas
            ref={canvasRef}
            tabIndex={0}
            role="img"
            aria-label={`Image ${img.name} with ${layers.length} text layer(s). Click a text to select it; drag or use arrow keys to move the selected text.`}
            onPointerDown={onPointerDown}
            onPointerMove={onPointerMove}
            onPointerUp={onPointerUp}
            onPointerCancel={onPointerUp}
            onKeyDown={onKeyDown}
            className="max-w-full cursor-move touch-none select-none"
          />
        </div>
        <p className="mt-2 text-xs text-muted">
          {img.name} · {img.width}×{img.height}px · {formatBytes(img.size)} · Exports keep the original dimensions.
          {img.format === "gif" && " Animated GIFs are edited and exported as a single frame."}
        </p>
        {!layers.length && (
          <button type="button" className="btn-primary mt-3 w-full sm:w-auto" onClick={addText}>
            <Type className="h-4 w-4" aria-hidden="true" /> Add your first text
          </button>
        )}
      </div>

      {/* Properties / layers / export */}
      <div className="space-y-3">
        <PanelTabs
          idPrefix="img"
          active={panel}
          onChange={setPanel}
          tabs={[
            { key: "text", label: "Text" },
            { key: "layers", label: `Layers (${layers.length})` },
            { key: "export", label: "Export" },
          ]}
        />
        <section id="img-panel-text" role="tabpanel" aria-labelledby="img-tab-text" className={`card p-4 ${panelCls("text")}`}>
          <h2 className="mb-3 text-sm font-semibold text-ink">Text properties</h2>
          {!selected ? (
            <p className="text-sm text-muted">Select a text layer on the image or add a new one.</p>
          ) : (
            <TextProperties layer={selected} update={updateSelected} checkpoint={history.checkpoint} img={img} />
          )}
        </section>

        <section id="img-panel-layers" role="tabpanel" aria-labelledby="img-tab-layers" className={`card p-4 ${panelCls("layers")}`}>
          <h2 className="mb-3 text-sm font-semibold text-ink">Layers</h2>
          {!layers.length && <p className="text-sm text-muted">No text layers yet.</p>}
          <ul className="space-y-1.5">
            {[...layers].reverse().map((l, ri) => {
              const i = layers.length - 1 - ri;
              return (
                <li key={l.id} className={`flex items-center gap-1 rounded-lg border px-2 py-1 ${l.id === selectedId ? "border-brand-600 bg-brand-50" : "border-line"}`}>
                  <button
                    type="button"
                    className="min-w-0 flex-1 truncate px-1 py-1 text-left text-sm"
                    onClick={() => setSelectedId(l.id)}
                    aria-pressed={l.id === selectedId}
                  >
                    {l.text.split("\n")[0] || "(empty)"}
                  </button>
                  <button type="button" className="btn-ghost p-1.5" aria-label="Bring forward" disabled={i === layers.length - 1} onClick={() => moveLayer(l.id, 1)}>
                    <ArrowUp className="h-4 w-4" aria-hidden="true" />
                  </button>
                  <button type="button" className="btn-ghost p-1.5" aria-label="Send backward" disabled={i === 0} onClick={() => moveLayer(l.id, -1)}>
                    <ArrowDown className="h-4 w-4" aria-hidden="true" />
                  </button>
                </li>
              );
            })}
          </ul>
        </section>

        <section id="img-panel-export" role="tabpanel" aria-labelledby="img-tab-export" className={`card space-y-3 p-4 ${panelCls("export")}`}>
          <h2 className="text-sm font-semibold text-ink">Export</h2>
          <div>
            <label htmlFor="img-format" className="field-label">
              Format
            </label>
            <select id="img-format" className="field" value={exportFormat} onChange={(e) => setExportFormat(e.target.value)} disabled={!!busy}>
              {EXPORT_FORMATS.map((f) => (
                <option key={f.id} value={f.id}>
                  {f.label}
                </option>
              ))}
            </select>
          </div>
          {(exportFormat === "jpg" || exportFormat === "webp") && (
            <div>
              <label htmlFor="img-quality" className="field-label">
                Quality: <span className="text-ink">{quality}</span>
              </label>
              <input id="img-quality" type="range" min={10} max={100} value={quality} onChange={(e) => setQuality(Number(e.target.value))} className="h-10 w-full accent-brand-600" />
            </div>
          )}
          {exportFormat === "jpg" || exportFormat === "bmp" ? (
            <p className="text-xs text-muted">Transparent areas become white in {exportFormat.toUpperCase()}.</p>
          ) : null}
          <button type="button" className="btn-primary w-full py-3" onClick={doExport} disabled={!!busy || !layers.length}>
            {busy ? <Spinner /> : <Download className="h-4 w-4" aria-hidden="true" />} Export &amp; download
          </button>
          {!layers.length && <p className="text-xs text-muted">Add at least one text layer to export.</p>}
          {exportState && (
            <JobPanel
              caps={caps}
              status={exportState.status}
              upload={exportState.upload}
              progress={exportState.progress}
              job={exportState.job}
              error={exportState.error}
              onRetry={doExport}
            />
          )}
        </section>
      </div>
    </div>
  );
}

function TextProperties({
  layer,
  update,
  checkpoint,
  img,
}: {
  layer: TextLayer;
  update: (p: Partial<TextLayer>, record?: boolean) => void;
  checkpoint: () => void;
  img: LoadedImage;
}) {
  const id = (k: string) => `layer-${k}`;
  return (
    <div className="space-y-3">
      <div>
        <label htmlFor={id("text")} className="field-label">
          Text
        </label>
        <textarea id={id("text")} rows={3} className="field resize-y" value={layer.text} onChange={(e) => update({ text: e.target.value })} />
      </div>
      <div className="grid grid-cols-2 gap-3">
        <div className="col-span-2 sm:col-span-1 lg:col-span-2">
          <label htmlFor={id("font")} className="field-label">
            Font
          </label>
          <select id={id("font")} className="field" value={layer.fontFamily} onChange={(e) => update({ fontFamily: e.target.value })}>
            {FONT_FAMILIES.map((f) => (
              <option key={f.label} value={f.label}>
                {f.label}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label htmlFor={id("size")} className="field-label">
            Size (px)
          </label>
          <input id={id("size")} type="number" min={4} max={2000} className="field" value={Math.round(layer.fontSize)} onChange={(e) => update({ fontSize: Math.max(4, Math.min(2000, Number(e.target.value) || 4)) })} />
        </div>
        <div>
          <label htmlFor={id("color")} className="field-label">
            Colour
          </label>
          <input id={id("color")} type="color" className="h-[38px] w-full cursor-pointer rounded-xl border border-line bg-surface p-1" value={layer.color} onChange={(e) => update({ color: e.target.value })} />
        </div>
      </div>
      <div className="flex flex-wrap gap-2" role="group" aria-label="Style and alignment">
        <button type="button" aria-pressed={layer.bold} aria-label="Bold" className={`btn-secondary px-3 ${layer.bold ? "border-brand-600 bg-brand-50 text-brand-700" : ""}`} onClick={() => update({ bold: !layer.bold })}>
          <Bold className="h-4 w-4" aria-hidden="true" />
        </button>
        <button type="button" aria-pressed={layer.italic} aria-label="Italic" className={`btn-secondary px-3 ${layer.italic ? "border-brand-600 bg-brand-50 text-brand-700" : ""}`} onClick={() => update({ italic: !layer.italic })}>
          <Italic className="h-4 w-4" aria-hidden="true" />
        </button>
        <span className="mx-1 w-px bg-line" aria-hidden="true" />
        {(
          [
            ["left", AlignLeft],
            ["center", AlignCenter],
            ["right", AlignRight],
          ] as const
        ).map(([a, Icon]) => (
          <button key={a} type="button" aria-pressed={layer.align === a} aria-label={`Align ${a}`} className={`btn-secondary px-3 ${layer.align === a ? "border-brand-600 bg-brand-50 text-brand-700" : ""}`} onClick={() => update({ align: a })}>
            <Icon className="h-4 w-4" aria-hidden="true" />
          </button>
        ))}
      </div>
      <div>
        <label htmlFor={id("opacity")} className="field-label">
          Opacity: <span className="text-ink">{Math.round(layer.opacity * 100)}%</span>
        </label>
        <input id={id("opacity")} type="range" min={5} max={100} value={Math.round(layer.opacity * 100)} onPointerDown={checkpoint} onKeyDown={checkpoint} onChange={(e) => update({ opacity: Number(e.target.value) / 100 }, false)} className="h-8 w-full accent-brand-600" />
      </div>
      <div>
        <label htmlFor={id("rotation")} className="field-label">
          Rotation: <span className="text-ink">{layer.rotation}°</span>
        </label>
        <input id={id("rotation")} type="range" min={-180} max={180} value={layer.rotation} onPointerDown={checkpoint} onKeyDown={checkpoint} onChange={(e) => update({ rotation: Number(e.target.value) }, false)} className="h-8 w-full accent-brand-600" />
      </div>
      <div className="grid grid-cols-2 gap-3">
        <div>
          <label htmlFor={id("x")} className="field-label">
            X (centre)
          </label>
          <input id={id("x")} type="number" min={0} max={img.width} className="field" value={Math.round(layer.x)} onChange={(e) => update({ x: Math.max(0, Math.min(img.width, Number(e.target.value) || 0)) })} />
        </div>
        <div>
          <label htmlFor={id("y")} className="field-label">
            Y (centre)
          </label>
          <input id={id("y")} type="number" min={0} max={img.height} className="field" value={Math.round(layer.y)} onChange={(e) => update({ y: Math.max(0, Math.min(img.height, Number(e.target.value) || 0)) })} />
        </div>
      </div>
    </div>
  );
}
