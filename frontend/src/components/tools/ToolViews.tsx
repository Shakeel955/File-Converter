"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { ArrowRight, ImageIcon, PenLine, Search } from "lucide-react";
import type { Capabilities, Operation } from "@/lib/api";
import { formatLabel, opSources, targetName, toolHref } from "@/lib/files";
import { useCapabilities } from "../CapabilitiesProvider";
import { CategoryIcon, Notice, ServiceStatus } from "../ui";
import { ConversionFlow } from "../visuals";

function targetLabel(op: Operation, caps: Capabilities) {
  return targetName(op, caps.formats);
}

function sourceLabel(op: Operation, caps: Capabilities) {
  return op.source === "any" ? "Any files" : opSources(op).map((f) => formatLabel(f, caps.formats)).join(", ");
}

export function ToolCard({ op, caps }: { op: Operation; caps: Capabilities }) {
  // The pills already say "JPG → PNG"; only show extra words the label adds, e.g. "(OCR)".
  const note = op.label.includes("(") ? op.label.slice(op.label.indexOf("(") + 1).replace(/\)$/, "") : "";
  const simple = op.kind === "convert" && op.source !== "any";
  return (
    <Link
      href={toolHref(op)}
      aria-label={op.label}
      className="group flex items-center gap-3 rounded-xl border border-line bg-surface p-3 transition hover:border-brand-200 hover:shadow-[var(--shadow-card)]"
    >
      <CategoryIcon category={op.category} size="sm" />
      <span className="min-w-0 flex-1">
        {simple ? (
          <ConversionFlow source={op.source} target={op.target} caps={caps} />
        ) : (
          <span className="block truncate text-sm font-semibold text-ink">{op.label}</span>
        )}
        {simple && note && <span className="mt-1 block truncate text-xs text-muted">{note}</span>}
        {!simple && (
          <span className="block truncate text-xs text-muted">
            {sourceLabel(op, caps)} → {targetLabel(op, caps)}
          </span>
        )}
      </span>
      <ArrowRight
        className="h-4 w-4 shrink-0 text-muted transition group-hover:translate-x-0.5 group-hover:text-brand-700"
        aria-hidden="true"
      />
    </Link>
  );
}

export function PopularTools({ limit = 12 }: { limit?: number }) {
  const { data, available } = useCapabilities();
  if (!data) return <ServiceStatus />;
  const popular = available.filter((o) => o.popular).slice(0, limit);
  if (!popular.length) return null;
  return (
    <ul className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
      {popular.map((op, i) => (
        // Phones show the first 6; "View all tools" links to the rest.
        <li key={op.id} className={i >= 6 ? "hidden sm:block" : undefined}>
          <ToolCard op={op} caps={data} />
        </li>
      ))}
    </ul>
  );
}

export function CategoryGrid() {
  const { data, available } = useCapabilities();
  if (!data) return <ServiceStatus />;
  const counts = new Map(data.categories.map((c) => [c.id, available.filter((o) => o.category === c.id).length]));
  const max = Math.max(1, ...counts.values());
  return (
    <ul className="grid grid-cols-2 gap-3 md:grid-cols-4">
      {data.categories.map((c) => {
        const count = counts.get(c.id) ?? 0;
        return (
          <li key={c.id}>
            <Link
              href={`/tools?category=${c.id}`}
              title={`${c.label}: ${count} tools (${c.description})`}
              className="flex h-full flex-col gap-3 rounded-2xl border border-line bg-surface p-4 transition hover:-translate-y-0.5 hover:border-brand-200 hover:shadow-[var(--shadow-lift)]"
            >
              <span className="flex items-center gap-3">
                <CategoryIcon category={c.id} />
                <span className="min-w-0">
                  <span className="block text-sm font-semibold text-ink">{c.label}</span>
                  <span className="line-clamp-2 text-xs text-muted">{c.description}</span>
                </span>
              </span>
              {/* Tool count as a single-hue bar, scaled to the largest category */}
              <span className="mt-auto flex items-center gap-2">
                <span className="h-1.5 flex-1 overflow-hidden rounded-full bg-brand-100" aria-hidden="true">
                  <span
                    className="block h-full rounded-full bg-brand-600"
                    style={{ width: `${Math.max(count ? 4 : 0, (count / max) * 100)}%` }}
                  />
                </span>
                <span className="shrink-0 text-xs font-semibold tabular-nums text-ink">
                  {count > 0 ? `${count} tools` : "Unavailable"}
                </span>
              </span>
            </Link>
          </li>
        );
      })}
    </ul>
  );
}

export function EditorCards() {
  return (
    <div className="grid gap-4 md:grid-cols-2">
      <Link
        href="/image-editor"
        className="card group flex items-start gap-4 p-5 transition hover:border-brand-200 hover:shadow-[var(--shadow-lift)]"
      >
        <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl bg-emerald-50 text-emerald-700">
          <ImageIcon className="h-6 w-6" aria-hidden="true" />
        </span>
        <span>
          <span className="block font-semibold text-ink">Image Text Editor</span>
          <span className="mt-1 block text-sm text-muted">
            Add styled, movable text to JPG, PNG, WEBP, GIF or BMP images and export at the original size.
          </span>
          <span className="mt-2 inline-flex items-center gap-1 text-sm font-semibold text-brand-700">
            Open editor <ArrowRight className="h-4 w-4 transition group-hover:translate-x-0.5" aria-hidden="true" />
          </span>
        </span>
      </Link>
      <Link
        href="/pdf-editor"
        className="card group flex items-start gap-4 p-5 transition hover:border-brand-200 hover:shadow-[var(--shadow-lift)]"
      >
        <span className="flex h-12 w-12 shrink-0 items-center justify-center rounded-2xl bg-rose-50 text-rose-700">
          <PenLine className="h-6 w-6" aria-hidden="true" />
        </span>
        <span>
          <span className="block font-semibold text-ink">PDF Text Editor</span>
          <span className="mt-1 block text-sm text-muted">
            Add text boxes to any page, replace selectable text where it is safely editable, and download a new PDF.
          </span>
          <span className="mt-2 inline-flex items-center gap-1 text-sm font-semibold text-brand-700">
            Open editor <ArrowRight className="h-4 w-4 transition group-hover:translate-x-0.5" aria-hidden="true" />
          </span>
        </span>
      </Link>
    </div>
  );
}

/** Searchable, filterable tool directory (SRS FR-02, D.3 "All Tools page"). */
export function ToolDirectory({ initialCategory = "all" }: { initialCategory?: string }) {
  const { data, available } = useCapabilities();
  const [query, setQuery] = useState("");
  const [category, setCategory] = useState(initialCategory);
  const [source, setSource] = useState("");
  const [target, setTarget] = useState("");

  const filtered = useMemo(() => {
    if (!data) return [];
    const q = query.trim().toLowerCase();
    return available.filter((op) => {
      if (category !== "all" && op.category !== category) return false;
      if (source && !opSources(op).includes(source)) return false;
      if (target && op.target !== target) return false;
      if (!q) return true;
      const hay = `${op.label} ${op.source} ${op.target} ${formatLabel(op.source, data.formats)} ${formatLabel(op.target, data.formats)} ${op.description}`.toLowerCase();
      return q.split(/\s+/).every((w) => hay.includes(w.replace(/^\./, "")));
    });
  }, [data, available, query, category, source, target]);

  if (!data) return <ServiceStatus />;
  const unavailable = data.operations.filter((o) => !o.available);
  const sources = [...new Set(available.flatMap((o) => opSources(o)))].filter((s) => s !== "any").sort();
  const targets = [...new Set(available.map((o) => o.target))].filter((t) => data.formats[t]).sort();
  const groups = data.categories
    .map((c) => ({ cat: c, ops: filtered.filter((o) => o.category === c.id) }))
    .filter((g) => g.ops.length);

  return (
    <div className="space-y-6">
      <div className="card space-y-4 p-4 sm:p-5">
        <div className="relative">
          <label htmlFor="tool-search" className="sr-only">
            Search tools
          </label>
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted" aria-hidden="true" />
          <input
            id="tool-search"
            type="search"
            className="field py-3 pl-9 text-base"
            placeholder='Search, e.g. "pdf to word", "mp4", "zip"'
            value={query}
            onChange={(e) => setQuery(e.target.value)}
          />
        </div>
        <div role="group" aria-label="Filter by category" className="-mx-1 flex gap-2 overflow-x-auto px-1 pb-1">
          {[{ id: "all", label: "All" }, ...data.categories].map((c) => (
            <button
              key={c.id}
              type="button"
              aria-pressed={category === c.id}
              onClick={() => setCategory(c.id)}
              className={`shrink-0 rounded-full border px-3.5 py-1.5 text-sm font-medium transition ${
                category === c.id
                  ? "border-brand-600 bg-brand-600 text-white"
                  : "border-line bg-surface text-ink hover:border-brand-200 hover:bg-brand-50"
              }`}
            >
              {c.label}
            </button>
          ))}
        </div>
        <div className="grid gap-3 sm:grid-cols-2">
          <div>
            <label htmlFor="filter-source" className="field-label">
              From format
            </label>
            <select id="filter-source" className="field" value={source} onChange={(e) => setSource(e.target.value)}>
              <option value="">Any source format</option>
              {sources.map((s) => (
                <option key={s} value={s}>
                  {formatLabel(s, data.formats)}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label htmlFor="filter-target" className="field-label">
              To format
            </label>
            <select id="filter-target" className="field" value={target} onChange={(e) => setTarget(e.target.value)}>
              <option value="">Any target format</option>
              {targets.map((t) => (
                <option key={t} value={t}>
                  {formatLabel(t, data.formats)}
                </option>
              ))}
            </select>
          </div>
        </div>
      </div>

      <p className="text-sm text-muted" role="status" aria-live="polite">
        {filtered.length} tool{filtered.length === 1 ? "" : "s"} found
      </p>

      {groups.map(({ cat, ops }) => (
        <section key={cat.id} aria-labelledby={`cat-${cat.id}`}>
          <h2 id={`cat-${cat.id}`} className="mb-3 flex items-center gap-2 text-lg font-semibold text-ink">
            <CategoryIcon category={cat.id} size="sm" /> {cat.label}
            <span className="text-sm font-normal text-muted">({ops.length})</span>
          </h2>
          <ul className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3">
            {ops.map((op) => (
              <li key={op.id}>
                <ToolCard op={op} caps={data} />
              </li>
            ))}
          </ul>
        </section>
      ))}

      {filtered.length === 0 && (
        <Notice tone="info" title="No matching tools">
          Try a different search term or clear the filters. Only conversions this server can actually perform are listed.
        </Notice>
      )}

      {unavailable.length > 0 && (
        <details className="card p-4">
          <summary className="cursor-pointer text-sm font-semibold text-ink">
            {unavailable.length} conversion(s) are currently unavailable on this server
          </summary>
          <ul className="mt-3 space-y-1 text-sm text-muted">
            {unavailable.map((o) => (
              <li key={o.id}>
                <span className="font-medium text-ink">{o.label}</span> — {o.unavailable_reason}
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  );
}
