import type { Capabilities, Operation } from "./api";

export function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes < 0) return "—";
  if (bytes < 1024) return `${bytes} B`;
  const units = ["KB", "MB", "GB"];
  let v = bytes / 1024;
  let i = 0;
  while (v >= 1024 && i < units.length - 1) {
    v /= 1024;
    i++;
  }
  return `${v >= 10 || Number.isInteger(v) ? Math.round(v) : v.toFixed(1)} ${units[i]}`;
}

/** Map a filename to a backend format id using the capability catalogue. */
export function formatFromName(name: string, formats: Capabilities["formats"]): string | null {
  const lower = name.toLowerCase().trim();
  let best: { id: string; len: number } | null = null;
  for (const [id, f] of Object.entries(formats)) {
    for (const ext of f.extensions) {
      if (lower.endsWith(ext) && (!best || ext.length > best.len)) best = { id, len: ext.length };
    }
  }
  return best?.id ?? null;
}

const DANGEROUS = new Set([
  ".exe", ".dll", ".com", ".bat", ".cmd", ".msi", ".msp", ".scr", ".pif", ".cpl", ".ps1", ".psm1", ".vbs", ".vbe",
  ".js", ".jse", ".wsf", ".wsh", ".hta", ".jar", ".sh", ".bash", ".app", ".apk", ".deb", ".rpm", ".lnk", ".reg",
  ".sys", ".drv", ".so", ".dylib", ".elf", ".bin", ".run", ".command", ".gadget", ".msc",
]);

export function isDangerousName(name: string): boolean {
  const i = name.lastIndexOf(".");
  return i >= 0 && DANGEROUS.has(name.slice(i).toLowerCase());
}

/**
 * Lightweight client-side signature check (the server re-validates everything).
 * Returns a format id, "executable", or null when the header is not conclusive.
 */
export function sniffHeader(bytes: Uint8Array, extFormat: string | null): string | null {
  const b = bytes;
  const ascii = (start: number, len: number) => String.fromCharCode(...b.slice(start, start + len));
  if (b.length < 4) return null;
  if (ascii(0, 2) === "MZ" || (b[0] === 0x7f && ascii(1, 3) === "ELF")) return "executable";
  if (ascii(0, 5) === "%PDF-") return "pdf";
  if (b[0] === 0x89 && ascii(1, 3) === "PNG") return "png";
  if (b[0] === 0xff && b[1] === 0xd8 && b[2] === 0xff) return "jpg";
  if (ascii(0, 4) === "GIF8") return "gif";
  if (ascii(0, 4) === "RIFF" && b.length >= 12) {
    const kind = ascii(8, 4);
    if (kind === "WEBP") return "webp";
    if (kind === "WAVE") return "wav";
    if (kind === "AVI ") return "avi";
  }
  if (ascii(0, 4) === "fLaC") return "flac";
  if (ascii(0, 4) === "OggS") return "ogg";
  if (ascii(0, 4) === "Rar!") return "rar";
  if (b[0] === 0x37 && b[1] === 0x7a && b[2] === 0xbc && b[3] === 0xaf) return "7z";
  if (b.length >= 12 && ["ftyp", "moov", "mdat", "wide"].includes(ascii(4, 4))) {
    return extFormat === "mov" || extFormat === "mp4" ? extFormat : "mp4";
  }
  if (b[0] === 0x1a && b[1] === 0x45 && b[2] === 0xdf && b[3] === 0xa3) {
    return extFormat === "webm" || extFormat === "mkv" ? extFormat : "mkv";
  }
  if (ascii(0, 2) === "PK") {
    const zipFamily = ["zip", "docx", "xlsx", "pptx", "odt", "ods", "odp", "epub"];
    return extFormat && zipFamily.includes(extFormat) ? extFormat : "zip";
  }
  if (b[0] === 0x1f && b[1] === 0x8b) return extFormat === "tgz" ? "tgz" : extFormat === "gz" ? "gz" : "gz";
  if (b[0] === 0xd0 && b[1] === 0xcf && b[2] === 0x11 && b[3] === 0xe0) {
    return extFormat && ["doc", "xls", "ppt"].includes(extFormat) ? extFormat : null;
  }
  if (ascii(0, 5) === "{\\rtf") return "rtf";
  if (ascii(0, 3) === "ID3") return extFormat === "aac" ? "aac" : "mp3";
  return null;
}

export async function detectFile(file: File, formats: Capabilities["formats"]): Promise<{
  format: string | null;
  mismatch: boolean;
  executable: boolean;
}> {
  const extFormat = formatFromName(file.name, formats);
  let sniffed: string | null = null;
  try {
    const head = new Uint8Array(await file.slice(0, 64).arrayBuffer());
    sniffed = sniffHeader(head, extFormat);
  } catch {
    sniffed = null;
  }
  if (sniffed === "executable") return { format: null, mismatch: false, executable: true };
  // tar.gz vs gz is decided on the server.
  const compatible = (a: string | null, b: string | null) => a === b || (a === "tgz" && b === "gz");
  if (sniffed && extFormat && !compatible(extFormat, sniffed)) {
    return { format: sniffed, mismatch: true, executable: false };
  }
  return { format: extFormat ?? sniffed, mismatch: false, executable: false };
}

export function formatLabel(id: string | null | undefined, formats: Capabilities["formats"]): string {
  if (!id) return "Unknown";
  return formats[id]?.label ?? id.toUpperCase();
}

/** Input formats an operation accepts (older backends only send ``source``). */
export function opSources(op: Pick<Operation, "source" | "sources">): string[] {
  return op.sources?.length ? op.sources : [op.source];
}

/** Short name of what an operation produces, for badges and lists. */
export function targetName(op: Pick<Operation, "kind" | "target">, formats: Capabilities["formats"]): string {
  if (op.kind === "extract") return "Files";
  if (op.kind === "ocr") return "Text (OCR)";
  if (op.kind === "captions") return "Captions";
  return formatLabel(op.target, formats);
}

export function toolHref(op: Pick<Operation, "id">): string {
  return `/convert/${op.id}`;
}

export function acceptAttr(formatIds: string[], formats: Capabilities["formats"]): string {
  return formatIds.flatMap((id) => formats[id]?.extensions ?? []).join(",");
}
