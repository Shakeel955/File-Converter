"use client";

import { ArrowRight, Check, Download, FileUp, ListChecks, RefreshCw, type LucideIcon } from "lucide-react";
import type { Capabilities } from "@/lib/api";
import { formatBytes, formatLabel } from "@/lib/files";
import { useCapabilities } from "./CapabilitiesProvider";
import { CATEGORY_META } from "./ui";

/** Coloured pill for a file format; the colour follows the format's category. */
export function FormatBadge({
  id,
  caps,
  size = "sm",
  text,
}: {
  id: string;
  caps: Capabilities;
  size?: "sm" | "md";
  text?: string;
}) {
  const meta = CATEGORY_META[caps.formats[id]?.category ?? ""];
  const tone = meta ? `${meta.tint} ${meta.text}` : "bg-brand-50 text-brand-700";
  const pad = size === "md" ? "px-2.5 py-1 text-sm" : "px-2 py-0.5 text-xs";
  return (
    <span className={`inline-flex shrink-0 items-center rounded-md font-bold tracking-wide ${pad} ${tone}`}>
      {text ?? (id === "any" ? "ANY" : formatLabel(id, caps.formats))}
    </span>
  );
}

/** "PNG → JPG" shown as two format pills joined by an arrow. */
export function ConversionFlow({
  source,
  target,
  caps,
  size = "sm",
  targetText,
}: {
  source: string;
  target: string;
  caps: Capabilities;
  size?: "sm" | "md";
  targetText?: string;
}) {
  return (
    <span className="inline-flex items-center gap-1.5" aria-hidden="true">
      <FormatBadge id={source} caps={caps} size={size} />
      <ArrowRight className={size === "md" ? "h-4 w-4 text-muted" : "h-3.5 w-3.5 text-muted"} />
      <FormatBadge id={target} caps={caps} size={size} text={targetText} />
    </span>
  );
}

// ------------------------------------------------------------ workflow steps
const STEPS: { label: string; icon: LucideIcon }[] = [
  { label: "Upload", icon: FileUp },
  { label: "Choose format", icon: ListChecks },
  { label: "Convert", icon: RefreshCw },
  { label: "Download", icon: Download },
];

/**
 * Where the user is in the conversion workflow. `current` is the 0-based active
 * step; steps before it are shown as done. `current = 4` means everything is done.
 */
export function WorkflowSteps({ current }: { current: number }) {
  return (
    <ol className="grid grid-cols-4 gap-1.5 sm:gap-2" aria-label="Conversion progress">
      {STEPS.map((s, i) => {
        const done = i < current;
        const active = i === current;
        const Icon = done ? Check : s.icon;
        return (
          <li
            key={s.label}
            aria-current={active ? "step" : undefined}
            className="flex min-w-0 flex-col items-center gap-1 text-center sm:flex-row sm:gap-2 sm:text-left"
          >
            <span
              className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-full border text-xs transition ${
                done
                  ? "border-success bg-success text-white"
                  : active
                    ? "border-brand-600 bg-brand-600 text-white shadow-[0_0_0_4px_var(--color-brand-100)]"
                    : "border-line bg-surface text-muted"
              }`}
            >
              <Icon className="h-3.5 w-3.5" aria-hidden="true" />
            </span>
            <span
              className={`min-w-0 text-[11px] leading-tight sm:text-xs ${
                active ? "font-semibold text-ink" : done ? "font-medium text-success" : "text-muted"
              }`}
            >
              <span className="sr-only">{done ? "Done: " : active ? "Current step: " : "Next: "}</span>
              {s.label}
            </span>
            {i < STEPS.length - 1 && (
              <span
                className={`hidden h-0.5 flex-1 rounded-full lg:block ${done ? "bg-success/60" : "bg-line"}`}
                aria-hidden="true"
              />
            )}
          </li>
        );
      })}
    </ol>
  );
}

// ------------------------------------------------------------------ stats
/** Headline numbers taken live from the backend capability registry. */
export function StatsStrip() {
  const { data, available } = useCapabilities();
  if (!data) return null;
  const formats = new Set(available.flatMap((o) => [o.source, o.target]).filter((f) => data.formats[f]));
  const minutes = data.limits.retention_minutes;
  const tiles = [
    { label: "Conversion tools", value: available.length.toLocaleString() },
    { label: "File formats", value: formats.size.toLocaleString() },
    { label: "Max file size", value: formatBytes(data.limits.max_upload_bytes) },
    { label: "Files deleted within", value: minutes >= 60 && minutes % 60 === 0 ? `${minutes / 60} h` : `${minutes} min` },
  ];
  return (
    <dl className="grid grid-cols-2 gap-px overflow-hidden rounded-2xl border border-line bg-line sm:grid-cols-4">
      {tiles.map((t) => (
        <div key={t.label} className="bg-surface px-4 py-3.5 text-center">
          <dt className="text-xs text-muted">{t.label}</dt>
          <dd className="mt-0.5 text-xl font-semibold tabular-nums text-ink sm:text-2xl">{t.value}</dd>
        </div>
      ))}
    </dl>
  );
}
