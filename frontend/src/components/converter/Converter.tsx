"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Link from "next/link";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Download,
  FileIcon,
  PackagePlus,
  RotateCcw,
  Trash2,
  X,
} from "lucide-react";
import {
  ApiError,
  createJob,
  deleteJob,
  downloadUrl,
  pollJob,
  type Capabilities,
  type Job,
  type Operation,
} from "@/lib/api";
import { CLIENT_CONCURRENCY } from "@/lib/config";
import { acceptAttr, detectFile, formatBytes, formatLabel, isDangerousName, opSources } from "@/lib/files";
import { useCapabilities } from "../CapabilitiesProvider";
import { Notice, ProgressBar, ServiceStatus, Spinner } from "../ui";
import { FormatBadge, WorkflowSteps } from "../visuals";
import { Dropzone, type PickedFile } from "./Dropzone";
import { OptionsFields } from "./OptionsFields";

type Status =
  | "ready"
  | "invalid"
  | "uploading"
  | "queued"
  | "processing"
  | "finalizing"
  | "succeeded"
  | "failed"
  | "cancelled";

interface Item {
  id: string;
  file: File;
  path?: string;
  format: string | null;
  invalid: string | null;
  opId: string | null;
  options: Record<string, string | number>;
  status: Status;
  upload: number | null;
  progress: number | null;
  job: Job | null;
  error: string | null;
}

const ACTIVE: Status[] = ["uploading", "queued", "processing", "finalizing"];

export const STATUS_TEXT: Record<Status, string> = {
  ready: "Ready",
  invalid: "Cannot convert",
  uploading: "Uploading",
  queued: "Queued",
  processing: "Processing",
  finalizing: "Preparing download",
  succeeded: "Completed",
  failed: "Failed",
  cancelled: "Cancelled",
};

let seq = 0;
const newId = () => `f${Date.now().toString(36)}${(seq++).toString(36)}`;

function defaultOptions(op: Operation | undefined): Record<string, string | number> {
  const o: Record<string, string | number> = {};
  op?.options.forEach((opt) => (o[opt.key] = opt.default));
  return o;
}

function statusFromJob(job: Job): Status {
  if (job.status === "succeeded") return "succeeded";
  if (job.status === "failed") return "failed";
  if (job.status === "cancelled") return "cancelled";
  if (job.status === "queued") return "queued";
  return job.stage === "finalizing" ? "finalizing" : "processing";
}

function expiryText(job: Job, caps: Capabilities): string {
  const t = new Date(job.expires_at * 1000).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
  const grace = caps.limits.delete_after_download_seconds;
  const after =
    grace === 0 ? "immediately after you download it" : `about ${Math.max(1, Math.round(grace / 60))} min after download`;
  return `Available until ${t}. Files are deleted automatically ${after}.`;
}

/**
 * The conversion workflow (SRS FR-03…FR-09, D.3 "Conversion workflow page").
 * - `toolId` fixes the operation (tool pages); otherwise any file can be dropped
 *   and the user chooses from the targets the backend reports as available.
 */
export function Converter({ toolId, onFirstFile }: { toolId?: string; onFirstFile?: () => void }) {
  const { data: caps, available } = useCapabilities();
  const [items, setItems] = useState<Item[]>([]);
  const [announce, setAnnounce] = useState("");
  const [batchNote, setBatchNote] = useState<string | null>(null);
  const controllers = useRef(new Map<string, AbortController>());

  const fixedOp = useMemo(() => (toolId ? caps?.operations.find((o) => o.id === toolId) : undefined), [caps, toolId]);
  const bundle = !!fixedOp?.multi_input;
  const opsById = useMemo(() => new Map((caps?.operations ?? []).map((o) => [o.id, o])), [caps]);

  const targetsFor = useCallback(
    (format: string | null) =>
      format ? available.filter((o) => !o.multi_input && opSources(o).includes(format)) : [],
    [available],
  );

  const patch = useCallback((id: string, p: Partial<Item>) => {
    setItems((list) => list.map((it) => (it.id === id ? { ...it, ...p } : it)));
  }, []);

  // Abort uploads/polling when leaving the page.
  useEffect(() => {
    const map = controllers.current;
    return () => map.forEach((c) => c.abort());
  }, []);

  // ------------------------------------------------------------------ add
  const addFiles = useCallback(
    async (picked: PickedFile[]) => {
      if (!caps) return;
      const limit = bundle ? caps.limits.max_files_per_archive : caps.limits.max_batch_files;
      const room = Math.max(0, limit - items.length);
      if (picked.length > room) {
        setBatchNote(`You can add up to ${limit} files at a time; ${picked.length - room} file(s) were not added.`);
      } else setBatchNote(null);
      const accepted = picked.slice(0, room);
      if (accepted.length && items.length === 0) onFirstFile?.();

      const built = await Promise.all(
        accepted.map(async ({ file, path }): Promise<Item> => {
          const det = await detectFile(file, caps.formats);
          let invalid: string | null = null;
          let opId: string | null = null;
          const label = formatLabel(det.format, caps.formats);
          if (file.size === 0) invalid = "This file is empty. Choose a file that contains data.";
          else if (file.size > caps.limits.max_upload_bytes)
            invalid = `This file is larger than the ${formatBytes(caps.limits.max_upload_bytes)} limit. Please choose a smaller file.`;
          else if (det.executable || isDangerousName(file.name))
            invalid = "Executable or script files are not accepted.";
          else if (bundle) opId = fixedOp!.id;
          else if (det.mismatch)
            invalid = `The file content looks like ${label}, which does not match its extension. Rename it with the correct extension or choose another file.`;
          else if (fixedOp) {
            const ok = !!det.format && opSources(fixedOp).includes(det.format);
            if (!ok)
              invalid = `This tool accepts ${opSources(fixedOp).map((f) => formatLabel(f, caps.formats)).join(", ")} files. The selected file was detected as ${label}.`;
            else opId = fixedOp.id;
          } else {
            const targets = targetsFor(det.format);
            if (!det.format) invalid = "This file type is not supported. See Help for the list of supported formats.";
            else if (targets.length === 0)
              invalid = `Detected type: ${label}. Converting ${label} files is not currently supported.`;
            else opId = (targets.find((t) => t.popular) ?? targets[0]).id;
          }
          return {
            id: newId(),
            file,
            path,
            format: det.format,
            invalid,
            opId,
            options: defaultOptions(opId ? opsById.get(opId) : undefined),
            status: invalid ? "invalid" : "ready",
            upload: null,
            progress: null,
            job: null,
            error: null,
          };
        }),
      );
      setItems((list) => [...list, ...built]);
    },
    [caps, bundle, fixedOp, items.length, onFirstFile, opsById, targetsFor],
  );

  // -------------------------------------------------------------- convert
  const runItem = useCallback(
    async (item: Item) => {
      const op = item.opId ? opsById.get(item.opId) : undefined;
      if (!op) return;
      const ctrl = new AbortController();
      controllers.current.set(item.id, ctrl);
      patch(item.id, { status: "uploading", upload: 0, progress: null, error: null, job: null });
      setAnnounce(`Uploading ${item.file.name}`);
      try {
        const created = await createJob(
          op.id,
          [{ file: item.file }],
          item.options,
          (f) => patch(item.id, { upload: f }),
          ctrl.signal,
        );
        patch(item.id, { job: created, status: statusFromJob(created), upload: 1 });
        const final = await pollJob(
          created.job_id,
          (job) => patch(item.id, { job, status: statusFromJob(job), progress: job.progress }),
          ctrl.signal,
        );
        const st = statusFromJob(final);
        patch(item.id, { status: st, error: final.error?.message ?? null });
        setAnnounce(
          st === "succeeded"
            ? `${item.file.name} converted. Download is ready.`
            : `${item.file.name}: ${final.error?.message ?? "conversion did not complete."}`,
        );
      } catch (e) {
        if (e instanceof ApiError && e.code === "aborted") return;
        const msg = e instanceof ApiError ? e.message : "Something went wrong. Please try again.";
        patch(item.id, { status: "failed", error: msg });
        setAnnounce(`${item.file.name}: ${msg}`);
      } finally {
        controllers.current.delete(item.id);
      }
    },
    [opsById, patch],
  );

  const convertAll = useCallback(async () => {
    const queue = items.filter((i) => i.status === "ready" || i.status === "failed" || i.status === "cancelled");
    let idx = 0;
    const worker = async () => {
      while (idx < queue.length) {
        const item = queue[idx++];
        await runItem(item);
      }
    };
    await Promise.all(Array.from({ length: Math.min(CLIENT_CONCURRENCY, queue.length) }, worker));
  }, [items, runItem]);

  // ----------------------------------------------------- bundle (files→zip)
  const [bundleJob, setBundleJob] = useState<{
    status: Status;
    upload: number | null;
    progress: number | null;
    job: Job | null;
    error: string | null;
  } | null>(null);

  const runBundle = useCallback(async () => {
    if (!fixedOp) return;
    const valid = items.filter((i) => !i.invalid);
    const total = valid.reduce((s, i) => s + i.file.size, 0);
    if (caps && total > caps.limits.max_archive_input_total_bytes) {
      setBundleJob({
        status: "failed",
        upload: null,
        progress: null,
        job: null,
        error: `The selected files total ${formatBytes(total)}, above the ${formatBytes(caps.limits.max_archive_input_total_bytes)} archive limit.`,
      });
      return;
    }
    const ctrl = new AbortController();
    controllers.current.set("bundle", ctrl);
    setBundleJob({ status: "uploading", upload: 0, progress: null, job: null, error: null });
    try {
      const created = await createJob(
        fixedOp.id,
        valid.map((i) => ({ file: i.file, path: i.path ?? i.file.name })),
        {},
        (f) => setBundleJob((b) => (b ? { ...b, upload: f } : b)),
        ctrl.signal,
      );
      const final = await pollJob(
        created.job_id,
        (job) => setBundleJob((b) => (b ? { ...b, job, status: statusFromJob(job), progress: job.progress } : b)),
        ctrl.signal,
      );
      setBundleJob((b) => (b ? { ...b, status: statusFromJob(final), error: final.error?.message ?? null } : b));
      setAnnounce(final.status === "succeeded" ? "Archive ready to download." : "Archive creation failed.");
    } catch (e) {
      if (e instanceof ApiError && e.code === "aborted") return;
      setBundleJob({
        status: "failed",
        upload: null,
        progress: null,
        job: null,
        error: e instanceof ApiError ? e.message : "Something went wrong.",
      });
    } finally {
      controllers.current.delete("bundle");
    }
  }, [caps, fixedOp, items]);

  // --------------------------------------------------------------- remove
  const removeItem = useCallback(
    (item: Item) => {
      if (ACTIVE.includes(item.status) && !window.confirm(`Stop converting “${item.file.name}” and remove it?`)) return;
      controllers.current.get(item.id)?.abort();
      if (item.job && item.status !== "failed") deleteJob(item.job.job_id).catch(() => undefined);
      setItems((list) => list.filter((i) => i.id !== item.id));
    },
    [],
  );

  const clearAll = useCallback(() => {
    const busy = items.some((i) => ACTIVE.includes(i.status)) || (bundleJob && ACTIVE.includes(bundleJob.status));
    if (busy && !window.confirm("Some files are still being converted. Stop and clear everything?")) return;
    controllers.current.forEach((c) => c.abort());
    items.forEach((i) => i.job && deleteJob(i.job.job_id).catch(() => undefined));
    if (bundleJob?.job) deleteJob(bundleJob.job.job_id).catch(() => undefined);
    setItems([]);
    setBundleJob(null);
    setBatchNote(null);
  }, [items, bundleJob]);

  // ---------------------------------------------------------------- render
  if (!caps) return <ServiceStatus />;
  if (toolId && !fixedOp)
    return (
      <Notice tone="warning" title="This tool is not available">
        The requested conversion is not offered by this server. Browse <Link className="underline" href="/tools">all tools</Link>{" "}
        to see what is supported.
      </Notice>
    );
  if (fixedOp && !fixedOp.available)
    return (
      <Notice tone="warning" title="This tool is temporarily unavailable">
        {fixedOp.unavailable_reason} No files will be processed. Other tools keep working.
      </Notice>
    );

  const acceptFormats = fixedOp && !bundle ? opSources(fixedOp) : bundle ? [] : Object.keys(caps.formats);
  const accept = acceptFormats.length ? acceptAttr(acceptFormats, caps.formats) : undefined;
  const readyCount = items.filter((i) => i.status === "ready" || i.status === "failed" || i.status === "cancelled").length;
  const busy = items.some((i) => ACTIVE.includes(i.status));
  const anyDone = items.some((i) => i.status === "succeeded");
  // Everything that could be converted has been: hide the (now useless) Convert button.
  const allDone = anyDone && readyCount === 0 && !busy;
  const step = bundle
    ? !items.length ? 0 : !bundleJob || bundleJob.status === "failed" ? 1 : ACTIVE.includes(bundleJob.status) ? 2 : 3
    : !items.length ? 0 : busy ? 2 : anyDone ? 3 : 1;
  const limitText = `Max file size ${formatBytes(caps.limits.max_upload_bytes)}`;
  const hint = fixedOp
    ? bundle
      ? `${limitText} · up to ${caps.limits.max_files_per_archive} files · folders keep their structure`
      : `${limitText} · accepts ${opSources(fixedOp).map((f) => formatLabel(f, caps.formats)).join(", ")} files`
    : `${limitText} · up to ${caps.limits.max_batch_files} files at once · documents, images, audio, video and more`;

  return (
    <div className="space-y-4">
      <div aria-live="polite" role="status" className="sr-only">
        {announce}
      </div>
      <WorkflowSteps current={step} />
      <Dropzone
        onFiles={addFiles}
        accept={accept}
        multiple
        allowFolder={bundle}
        compact={items.length > 0}
        hint={hint}
        disabled={!!bundleJob && ACTIVE.includes(bundleJob.status)}
      />
      {batchNote && <Notice tone="warning">{batchNote}</Notice>}

      {items.length > 0 && (
        <section aria-label="Selected files" className="card divide-y divide-line">
          {items.map((item) => (
            <QueueRow
              key={item.id}
              item={item}
              caps={caps}
              bundle={bundle}
              fixed={!!fixedOp}
              targets={bundle || fixedOp ? [] : targetsFor(item.format)}
              op={item.opId ? opsById.get(item.opId) : undefined}
              onChange={(p) => patch(item.id, p)}
              onConvert={() => runItem(item)}
              onRemove={() => removeItem(item)}
            />
          ))}
        </section>
      )}

      {items.length > 0 && !bundle && (
        <div className="flex flex-col-reverse gap-2 sm:flex-row sm:items-center sm:justify-between">
          <button type="button" className="btn-ghost" onClick={clearAll}>
            {allDone ? (
              <>
                <RotateCcw className="h-4 w-4" aria-hidden="true" /> Start over
              </>
            ) : (
              <>
                <Trash2 className="h-4 w-4" aria-hidden="true" /> Clear all
              </>
            )}
          </button>
          {!allDone && (
            <button
              type="button"
              className="btn-primary w-full px-6 py-3 text-base sm:w-auto"
              disabled={readyCount === 0}
              onClick={convertAll}
            >
              {busy ? <Spinner className="h-5 w-5" /> : <ArrowRight className="h-5 w-5" aria-hidden="true" />}
              {readyCount > 1 ? `Convert all (${readyCount})` : "Convert"}
            </button>
          )}
        </div>
      )}

      {bundle && items.length > 0 && (
        <div className="space-y-3">
          {!bundleJob || bundleJob.status === "failed" ? (
            <div className="flex flex-col-reverse gap-2 sm:flex-row sm:justify-between">
              <button type="button" className="btn-ghost" onClick={clearAll}>
                <Trash2 className="h-4 w-4" aria-hidden="true" /> Clear all
              </button>
              <button
                type="button"
                className="btn-primary w-full px-6 py-3 text-base sm:w-auto"
                disabled={items.filter((i) => !i.invalid).length === 0}
                onClick={runBundle}
              >
                <PackagePlus className="h-5 w-5" aria-hidden="true" /> Create ZIP ({items.filter((i) => !i.invalid).length} files)
              </button>
            </div>
          ) : null}
          {bundleJob && (
            <JobPanel
              caps={caps}
              status={bundleJob.status}
              upload={bundleJob.upload}
              progress={bundleJob.progress}
              job={bundleJob.job}
              error={bundleJob.error}
              onDelete={() => {
                if (bundleJob.job) deleteJob(bundleJob.job.job_id).catch(() => undefined);
                setBundleJob(null);
                setItems([]);
              }}
            />
          )}
        </div>
      )}
    </div>
  );
}

function QueueRow({
  item,
  caps,
  bundle,
  fixed,
  targets,
  op,
  onChange,
  onConvert,
  onRemove,
}: {
  item: Item;
  caps: Capabilities;
  bundle: boolean;
  fixed: boolean;
  targets: Operation[];
  op: Operation | undefined;
  onChange: (p: Partial<Item>) => void;
  onConvert: () => void;
  onRemove: () => void;
}) {
  const active = ACTIVE.includes(item.status);
  const editable = item.status === "ready" || item.status === "failed" || item.status === "cancelled";
  const selectId = `target-${item.id}`;
  return (
    <div className="p-4 sm:p-5">
      <div className="flex items-start gap-3">
        <span className="mt-0.5 flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-brand-50 text-brand-700">
          <FileIcon className="h-5 w-5" aria-hidden="true" />
        </span>
        <div className="min-w-0 flex-1">
          <p className="truncate text-sm font-semibold text-ink" title={item.path ?? item.file.name}>
            {item.path ?? item.file.name}
          </p>
          <p className="mt-1 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted">
            <span>{formatBytes(item.file.size)}</span>
            <span className="inline-flex items-center gap-1">
              <span className="sr-only">Detected:</span>
              {item.format ? <FormatBadge id={item.format} caps={caps} /> : formatLabel(item.format, caps.formats)}
              {op && !item.invalid && !bundle && (
                <>
                  <ArrowRight className="h-3.5 w-3.5" aria-hidden="true" />
                  <FormatBadge
                    id={op.target}
                    caps={caps}
                    text={
                      op.kind === "extract" ? "FILES" : op.kind === "ocr" ? "TEXT" : op.kind === "captions" ? "CAPTIONS" : undefined
                    }
                  />
                </>
              )}
            </span>
            {!item.invalid && (
              <span className="inline-flex items-center gap-0.5 text-success">
                <CheckCircle2 className="h-3 w-3" aria-hidden="true" /> valid file
              </span>
            )}
          </p>
        </div>
        <button
          type="button"
          className="btn-ghost -mr-2 -mt-1 shrink-0 px-2"
          onClick={onRemove}
          aria-label={`Remove ${item.file.name}`}
        >
          <X className="h-4 w-4" aria-hidden="true" />
        </button>
      </div>

      {item.invalid && (
        <Notice tone="error" className="mt-3">
          {item.invalid}
        </Notice>
      )}

      {!item.invalid && !bundle && (
        <div className="mt-3">
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label htmlFor={selectId} className="field-label">
                Convert to
              </label>
              {fixed || !targets.length ? (
                <p id={selectId} className="field bg-brand-50/50 font-medium">
                  {op?.label}
                </p>
              ) : (
                <select
                  id={selectId}
                  className="field"
                  value={item.opId ?? ""}
                  disabled={!editable}
                  onChange={(e) => {
                    const next = targets.find((t) => t.id === e.target.value);
                    onChange({ opId: e.target.value, options: defaultOptions(next) });
                  }}
                >
                  {targets.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.kind === "extract"
                        ? "Extract files"
                        : t.kind === "captions"
                          ? "Add auto captions (AI)"
                          : t.kind === "ocr"
                          ? "TXT (OCR text recognition)"
                          : `${formatLabel(t.target, caps.formats)}${t.label.includes("(") ? " " + t.label.slice(t.label.indexOf("(")) : ""}`}
                    </option>
                  ))}
                </select>
              )}
            </div>
            {op && op.options.length > 0 && (
              <OptionsFields
                idPrefix={item.id}
                options={op.options}
                values={item.options}
                disabled={!editable}
                onChange={(options) => onChange({ options })}
              />
            )}
          </div>
        </div>
      )}

      {op && !item.invalid && !bundle && op.warnings.length > 0 && item.status === "ready" && (
        <ul className="mt-3 space-y-1 text-xs text-warning-ink">
          {op.warnings.map((w) => (
            <li key={w} className="flex gap-1.5">
              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-warning" aria-hidden="true" />
              {w}
            </li>
          ))}
        </ul>
      )}

      {!bundle && (active || item.status === "succeeded" || item.status === "failed") && (
        <div className="mt-3">
          <JobPanel
            caps={caps}
            status={item.status}
            upload={item.upload}
            progress={item.progress}
            job={item.job}
            error={item.error}
            onRetry={item.status === "failed" ? onConvert : undefined}
            onDelete={item.status === "succeeded" ? onRemove : undefined}
          />
        </div>
      )}
    </div>
  );
}

export function JobPanel({
  caps,
  status,
  upload,
  progress,
  job,
  error,
  onRetry,
  onDelete,
}: {
  caps: Capabilities;
  status: Status;
  upload: number | null;
  progress: number | null;
  job: Job | null;
  error: string | null;
  onRetry?: () => void;
  onDelete?: () => void;
}) {
  if (ACTIVE.includes(status)) {
    const value = status === "uploading" ? upload : status === "processing" ? progress : null;
    const pct = value !== null ? ` ${Math.round(value * 100)}%` : "";
    return (
      <div className="rounded-xl bg-brand-50/60 p-3">
        <div className="mb-2 flex items-center justify-between text-xs font-medium text-brand-800">
          <span className="flex items-center gap-1.5">
            <Spinner className="h-3.5 w-3.5" /> {STATUS_TEXT[status]}
            {status === "queued" && " – waiting for a free worker"}
          </span>
          <span aria-hidden="true">{pct}</span>
        </div>
        <ProgressBar value={value} label={STATUS_TEXT[status]} />
      </div>
    );
  }
  if (status === "failed") {
    return (
      <Notice tone="error" title="Conversion failed">
        <p>{error ?? "The conversion did not complete."}</p>
        {job?.error?.reference && <p className="mt-1 text-xs">Reference: {job.error.reference}</p>}
        {onRetry && (
          <button type="button" className="btn-secondary mt-2 px-3 py-1.5" onClick={onRetry}>
            <RotateCcw className="h-4 w-4" aria-hidden="true" /> Try again
          </button>
        )}
      </Notice>
    );
  }
  if (status !== "succeeded" || !job) return null;
  // 2–3 results (e.g. captioned video + SRT) get one button each; more are offered as a ZIP.
  const few = job.outputs.length > 1 && job.outputs.length <= 3;
  const many = job.outputs.length > 3;
  return (
    <div className="rounded-xl border border-success/30 bg-success-50 p-3.5">
      <p className="flex items-center gap-1.5 text-sm font-semibold text-success">
        <CheckCircle2 className="h-4 w-4" aria-hidden="true" /> Completed
      </p>
      {job.warnings.length > 0 && (
        <ul className="mt-1 list-disc pl-5 text-xs text-warning-ink">
          {job.warnings.map((w) => (
            <li key={w}>{w}</li>
          ))}
        </ul>
      )}
      <div className="mt-3 flex flex-col gap-2 sm:flex-row sm:flex-wrap sm:items-center">
        {few ? (
          job.outputs.map((o, i) => (
            <a
              key={o.index}
              href={downloadUrl(job.job_id, o.index)}
              className={`${i === 0 ? "btn-primary" : "btn-secondary"} w-full sm:w-auto`}
              download
            >
              <Download className="h-4 w-4" aria-hidden="true" />
              Download {o.name}
              <span className="text-xs font-normal opacity-80">{formatBytes(o.size)}</span>
            </a>
          ))
        ) : (
          <a href={downloadUrl(job.job_id)} className="btn-primary w-full sm:w-auto" download>
            <Download className="h-4 w-4" aria-hidden="true" />
            {many ? `Download all (${job.outputs.length} files, ZIP)` : `Download ${job.outputs[0].name}`}
          </a>
        )}
        {!many && !few && <span className="text-xs text-muted">{formatBytes(job.outputs[0].size)}</span>}
        {onDelete && (
          <button
            type="button"
            className="btn-ghost px-2 py-1 text-xs sm:ml-auto"
            onClick={onDelete}
            title="Remove the converted file from the server now instead of waiting for automatic deletion"
          >
            <Trash2 className="h-3.5 w-3.5" aria-hidden="true" /> Delete from server
          </button>
        )}
      </div>
      {many && (
        <details className="mt-3">
          <summary className="cursor-pointer text-sm font-medium text-ink">Download files individually</summary>
          <ul className="mt-2 max-h-64 space-y-1 overflow-auto pr-1">
            {job.outputs.map((o) => (
              <li key={o.index} className="flex items-center justify-between gap-2 rounded-lg bg-surface px-3 py-2 text-sm">
                <span className="min-w-0 truncate" title={o.name}>
                  {o.name}
                </span>
                <a
                  className="btn-ghost shrink-0 px-2 py-1 text-brand-700"
                  href={downloadUrl(job.job_id, o.index)}
                  aria-label={`Download ${o.name}`}
                >
                  <Download className="h-4 w-4" aria-hidden="true" /> {formatBytes(o.size)}
                </a>
              </li>
            ))}
          </ul>
        </details>
      )}
      <p className="mt-2 text-xs text-muted">{expiryText(job, caps)}</p>
    </div>
  );
}
