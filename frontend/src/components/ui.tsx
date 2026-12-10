"use client";

import {
  AlertTriangle,
  Archive,
  BookOpen,
  CheckCircle2,
  FileSpreadsheet,
  FileText,
  Film,
  Image as ImageIcon,
  Info,
  Loader2,
  Music,
  Presentation,
  RefreshCw,
  XCircle,
  type LucideIcon,
} from "lucide-react";
import { useCapabilities } from "./CapabilitiesProvider";

export const CATEGORY_META: Record<string, { icon: LucideIcon; tint: string; text: string }> = {
  documents: { icon: FileText, tint: "bg-rose-50", text: "text-rose-700" },
  images: { icon: ImageIcon, tint: "bg-emerald-50", text: "text-emerald-700" },
  audio: { icon: Music, tint: "bg-amber-50", text: "text-amber-800" },
  video: { icon: Film, tint: "bg-violet-50", text: "text-violet-700" },
  spreadsheets: { icon: FileSpreadsheet, tint: "bg-green-50", text: "text-green-800" },
  presentations: { icon: Presentation, tint: "bg-orange-50", text: "text-orange-700" },
  archives: { icon: Archive, tint: "bg-sky-50", text: "text-sky-800" },
  ebooks: { icon: BookOpen, tint: "bg-indigo-50", text: "text-indigo-700" },
};

export function CategoryIcon({ category, size = "md" }: { category: string; size?: "sm" | "md" | "lg" }) {
  const meta = CATEGORY_META[category] ?? CATEGORY_META.documents;
  const Icon = meta.icon;
  const box = size === "sm" ? "h-8 w-8 rounded-lg" : size === "lg" ? "h-12 w-12 rounded-2xl" : "h-10 w-10 rounded-xl";
  const icon = size === "sm" ? "h-4 w-4" : size === "lg" ? "h-6 w-6" : "h-5 w-5";
  return (
    <span className={`inline-flex shrink-0 items-center justify-center ${box} ${meta.tint} ${meta.text}`} aria-hidden="true">
      <Icon className={icon} />
    </span>
  );
}

type Tone = "info" | "success" | "warning" | "error";
const TONES: Record<Tone, { cls: string; icon: LucideIcon }> = {
  info: { cls: "border-brand-200 bg-brand-50 text-brand-800", icon: Info },
  success: { cls: "border-success/30 bg-success-50 text-success", icon: CheckCircle2 },
  warning: { cls: "border-warning/30 bg-warning-50 text-warning-ink", icon: AlertTriangle },
  error: { cls: "border-danger/30 bg-danger-50 text-danger", icon: XCircle },
};

export function Notice({
  tone = "info",
  title,
  children,
  className = "",
}: {
  tone?: Tone;
  title?: string;
  children?: React.ReactNode;
  className?: string;
}) {
  const t = TONES[tone];
  const Icon = t.icon;
  return (
    <div className={`flex gap-3 rounded-xl border px-3.5 py-3 text-sm ${t.cls} ${className}`}>
      <Icon className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
      <div className="min-w-0">
        {title && <p className="font-semibold">{title}</p>}
        {children && <div className={title ? "mt-0.5" : ""}>{children}</div>}
      </div>
    </div>
  );
}

export function Spinner({ className = "h-4 w-4" }: { className?: string }) {
  return <Loader2 className={`animate-spin ${className}`} aria-hidden="true" />;
}

/** Real progress when known, otherwise an honest indeterminate bar (SRS FR-07). */
export function ProgressBar({ value, label }: { value: number | null; label: string }) {
  if (value === null) {
    return (
      <div
        role="progressbar"
        aria-label={label}
        aria-valuetext="In progress"
        className="relative h-2 w-full overflow-hidden rounded-full bg-brand-100"
      >
        <div className="progress-indeterminate absolute inset-y-0 w-2/5 rounded-full bg-brand-600" />
      </div>
    );
  }
  const pct = Math.round(Math.max(0, Math.min(1, value)) * 100);
  return (
    <div
      role="progressbar"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={pct}
      className="h-2 w-full overflow-hidden rounded-full bg-brand-100"
    >
      <div className="h-full rounded-full bg-brand-600 transition-[width] duration-300" style={{ width: `${pct}%` }} />
    </div>
  );
}

export function ServiceStatus() {
  const { error, loading, reload, data } = useCapabilities();
  if (loading && !data)
    return (
      <p className="flex items-center gap-2 text-sm text-muted" role="status">
        <Spinner /> Loading available tools…
      </p>
    );
  if (error && !data)
    return (
      <Notice tone="error" title="Conversion service unavailable">
        <p>{error}</p>
        <button type="button" onClick={reload} className="btn-secondary mt-2 px-3 py-1.5">
          <RefreshCw className="h-4 w-4" aria-hidden="true" /> Try again
        </button>
      </Notice>
    );
  return null;
}
