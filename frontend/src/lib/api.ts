import { API_BASE } from "./config";

// ---------------------------------------------------------------- types ----
export interface OptionChoice {
  value: string | number;
  label: string;
}
export interface OperationOption {
  key: string;
  label: string;
  type: "select" | "range";
  default: string | number;
  choices?: OptionChoice[];
  min?: number;
  max?: number;
}
export interface Operation {
  id: string;
  category: string;
  source: string;
  /** Every accepted input format (``source`` first). */
  sources: string[];
  target: string;
  kind: "convert" | "extract" | "create" | "ocr" | "captions";
  label: string;
  description: string;
  dependency: string;
  available: boolean;
  unavailable_reason: string | null;
  warnings: string[];
  options: OperationOption[];
  popular: boolean;
  multi_input: boolean;
  output_note: string;
}
export interface FormatInfo {
  label: string;
  category: string;
  extensions: string[];
  mime: string;
}
export interface Category {
  id: string;
  label: string;
  description: string;
}
export interface Capabilities {
  limits: {
    max_upload_bytes: number;
    max_batch_files: number;
    max_files_per_archive: number;
    max_archive_input_total_bytes: number;
    retention_minutes: number;
    delete_after_download_seconds: number;
    max_pdf_pages: number;
    max_media_duration_seconds: number;
  };
  categories: Category[];
  formats: Record<string, FormatInfo>;
  operations: Operation[];
  features: {
    image_editor: boolean;
    image_editor_formats: string[];
    pdf_editor: boolean;
    pdf_text_replace: boolean;
    ocr: boolean;
    ocr_reason: string | null;
  };
}
export type JobState = "queued" | "processing" | "succeeded" | "failed" | "cancelled";
export interface JobOutput {
  index: number;
  name: string;
  size: number;
  content_type: string;
}
export interface Job {
  job_id: string;
  operation: string;
  status: JobState;
  stage: string;
  progress: number | null;
  created_at: number;
  expires_at: number;
  warnings: string[];
  error: { code: string; message: string; reference?: string } | null;
  outputs: JobOutput[];
}
export interface PdfPageInfo {
  width: number;
  height: number;
  rotation: number;
  has_text: boolean;
  has_images: boolean;
  likely_scanned: boolean;
  editable_spans: number;
}
export interface PdfSession {
  session_id: string;
  name: string;
  page_count: number;
  pages: PdfPageInfo[];
  encrypted: boolean;
  expires_at: number;
  features: { text_replace: boolean; ocr: boolean; ocr_reason: string | null };
}
export interface PdfSpan {
  id: string;
  text: string;
  bbox: [number, number, number, number];
  size: number;
  font: string;
  color: string;
  bold: boolean;
  italic: boolean;
  editable: boolean;
  reason: string | null;
}

// --------------------------------------------------------------- errors ----
export class ApiError extends Error {
  constructor(
    public code: string,
    message: string,
    public status = 0,
  ) {
    super(message);
  }
}

const NETWORK_MESSAGE =
  "The conversion service could not be reached. Check your connection or try again in a moment.";

async function parseError(res: Response): Promise<ApiError> {
  try {
    const body = await res.json();
    if (body?.error?.message) return new ApiError(body.error.code ?? "error", body.error.message, res.status);
  } catch {
    /* fall through */
  }
  return new ApiError("http_error", `The request failed (HTTP ${res.status}). Please try again.`, res.status);
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_BASE}${path}`, { ...init, cache: "no-store" });
  } catch {
    throw new ApiError("network", NETWORK_MESSAGE);
  }
  if (!res.ok) throw await parseError(res);
  return (await res.json()) as T;
}

// ------------------------------------------------------------ endpoints ----
export const getCapabilities = () => request<Capabilities>("/api/capabilities");
export const getJob = (id: string) => request<Job>(`/api/jobs/${encodeURIComponent(id)}`);
export const deleteJob = (id: string) =>
  request<{ deleted: boolean }>(`/api/jobs/${encodeURIComponent(id)}`, { method: "DELETE" });

export function downloadUrl(jobId: string, index?: number): string {
  const q = index === undefined ? "" : `?index=${index}`;
  return `${API_BASE}/api/jobs/${encodeURIComponent(jobId)}/download${q}`;
}

/** Upload with real (byte-level) progress using XMLHttpRequest. */
export function uploadForm<T>(
  path: string,
  form: FormData,
  onProgress?: (fraction: number) => void,
  signal?: AbortSignal,
): Promise<T> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${API_BASE}${path}`);
    xhr.responseType = "json";
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable && onProgress) onProgress(e.loaded / e.total);
    };
    xhr.onload = () => {
      const body = xhr.response;
      if (xhr.status >= 200 && xhr.status < 300) resolve(body as T);
      else if (body?.error?.message) reject(new ApiError(body.error.code, body.error.message, xhr.status));
      else reject(new ApiError("http_error", `The upload failed (HTTP ${xhr.status}).`, xhr.status));
    };
    xhr.onerror = () => reject(new ApiError("network", NETWORK_MESSAGE));
    xhr.onabort = () => reject(new ApiError("aborted", "The upload was cancelled."));
    signal?.addEventListener("abort", () => xhr.abort());
    xhr.send(form);
  });
}

export function createJob(
  operation: string,
  files: { file: File; path?: string }[],
  options: Record<string, unknown>,
  onProgress?: (f: number) => void,
  signal?: AbortSignal,
): Promise<Job> {
  const form = new FormData();
  form.append("operation", operation);
  form.append("options", JSON.stringify(options));
  for (const f of files) {
    form.append("files", f.file, f.file.name);
    if (f.path) form.append("paths", f.path);
  }
  return uploadForm<Job>("/api/jobs", form, onProgress, signal);
}

/** Poll a job until it reaches a terminal state. */
export async function pollJob(
  id: string,
  onUpdate: (job: Job) => void,
  signal?: AbortSignal,
  intervalMs = 900,
): Promise<Job> {
  for (;;) {
    if (signal?.aborted) throw new ApiError("aborted", "Cancelled.");
    const job = await getJob(id);
    onUpdate(job);
    if (job.status !== "queued" && job.status !== "processing") return job;
    await new Promise((r) => setTimeout(r, intervalMs));
  }
}

// ---- editors
export function exportImage(blob: Blob, meta: { width: number; height: number; format: string; quality: number; name: string }, onProgress?: (f: number) => void) {
  const form = new FormData();
  form.append("file", blob, "render.png");
  form.append("width", String(meta.width));
  form.append("height", String(meta.height));
  form.append("format", meta.format);
  form.append("quality", String(meta.quality));
  form.append("name", meta.name);
  return uploadForm<Job>("/api/edit/image", form, onProgress);
}

export function createPdfSession(file: File, onProgress?: (f: number) => void) {
  const form = new FormData();
  form.append("file", file, file.name);
  return uploadForm<PdfSession>("/api/edit/pdf/sessions", form, onProgress);
}
export const deletePdfSession = (id: string) =>
  request<{ deleted: boolean }>(`/api/edit/pdf/sessions/${encodeURIComponent(id)}`, { method: "DELETE" });
export const pdfPageImageUrl = (id: string, page: number, zoom: number) =>
  `${API_BASE}/api/edit/pdf/sessions/${encodeURIComponent(id)}/pages/${page}/image?zoom=${zoom}`;
export const getPdfSpans = (id: string, page: number) =>
  request<{ page: number; spans: PdfSpan[] }>(`/api/edit/pdf/sessions/${encodeURIComponent(id)}/pages/${page}/text`);

export interface PdfOverlayPayload {
  page: number;
  x: number;
  y: number;
  text: string;
  family: "helvetica" | "times" | "courier";
  size: number;
  color: string;
  bold: boolean;
  italic: boolean;
  opacity: number;
}
export interface PdfReplacementPayload {
  page: number;
  span_id: string;
  original: string;
  text: string;
}
export const exportPdf = (body: {
  session_id: string;
  overlays: PdfOverlayPayload[];
  replacements: PdfReplacementPayload[];
  name?: string;
}) =>
  request<Job>("/api/edit/pdf", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
export const ocrPdfPage = (id: string, page: number) =>
  request<Job>(`/api/edit/pdf/sessions/${encodeURIComponent(id)}/ocr`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ page }),
  });
export async function fetchText(url: string): Promise<string> {
  let res: Response;
  try {
    res = await fetch(url, { cache: "no-store" });
  } catch {
    throw new ApiError("network", NETWORK_MESSAGE);
  }
  if (!res.ok) throw await parseError(res);
  return res.text();
}
