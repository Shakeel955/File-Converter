"use client";

import Link from "next/link";
import { useEffect } from "react";
import { AlertTriangle, CheckCircle2, ChevronRight, Info } from "lucide-react";
import { formatLabel, opSources, targetName } from "@/lib/files";
import { SITE_NAME } from "@/lib/config";
import { useCapabilities } from "../CapabilitiesProvider";
import { AdSlot } from "../layout/AdSlot";
import { CategoryIcon } from "../ui";
import { ConversionFlow } from "../visuals";
import { Converter } from "./Converter";

/** Dedicated conversion tool page: tool name and supported formats on top, workflow below. */
export function ToolPage({ toolId }: { toolId: string }) {
  const { data } = useCapabilities();
  const op = data?.operations.find((o) => o.id === toolId);
  const related =
    data?.operations.filter((o) => o.available && op && opSources(o).includes(op.source) && o.id !== op.id) ?? [];

  useEffect(() => {
    if (op) document.title = `${op.label} · ${SITE_NAME}`;
  }, [op]);

  return (
    <div className="container-page pt-6 sm:pt-8">
      <nav aria-label="Breadcrumb" className="text-sm text-muted">
        <ol className="flex flex-wrap items-center gap-1">
          <li>
            <Link href="/" className="hover:text-brand-700">
              Home
            </Link>
          </li>
          <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
          <li>
            <Link href="/tools" className="hover:text-brand-700">
              All tools
            </Link>
          </li>
          <ChevronRight className="h-3.5 w-3.5" aria-hidden="true" />
          <li aria-current="page" className="text-ink">
            {op?.label ?? "Converter"}
          </li>
        </ol>
      </nav>

      <div className="mt-4 grid gap-6 lg:grid-cols-[minmax(0,1fr)_300px]">
        <div className="min-w-0">
          <div className="flex items-start gap-3">
            {op && <CategoryIcon category={op.category} size="lg" />}
            <div>
              <h1 className="text-2xl font-bold text-ink sm:text-3xl">{op?.label ?? "Converter"}</h1>
              {op && data && op.kind === "convert" && op.source !== "any" && (
                <div className="mt-2">
                  <ConversionFlow source={op.source} target={op.target} caps={data} size="md" />
                </div>
              )}
              {op && data && (
                <p className="mt-1 text-sm text-muted sm:text-base">
                  {op.description ||
                    (op.kind === "ocr"
                      ? `Recognise text in ${formatLabel(op.source, data.formats)} files and download it as plain text.`
                      : `Convert ${formatLabel(op.source, data.formats)} files to ${formatLabel(op.target, data.formats)} online, free and without registration.`)}
                </p>
              )}
            </div>
          </div>
          <div className="card mt-5 p-3 sm:p-5">
            <Converter toolId={toolId} />
          </div>
        </div>

        {op && data && (
          <aside className="space-y-4">
            {(op.output_note || op.kind !== "convert" || op.source === "any") && (
              <div className="card p-4">
                <h2 className="text-sm font-semibold text-ink">What you get</h2>
                <p className="mt-2 flex items-center gap-2 text-sm text-ink">
                  <CheckCircle2 className="h-4 w-4 text-success" aria-hidden="true" />
                  {op.source === "any" ? "Any file" : opSources(op).map((f) => formatLabel(f, data.formats)).join(", ")} →{" "}
                  {op.kind === "extract" ? "Extracted files" : targetName(op, data.formats)}
                </p>
                {op.output_note && (
                  <p className="mt-2 flex gap-1.5 text-xs text-muted">
                    <Info className="mt-0.5 h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                    {op.output_note}
                  </p>
                )}
              </div>
            )}
            {op.warnings.length > 0 && (
              <div className="card p-4">
                <h2 className="text-sm font-semibold text-ink">Good to know</h2>
                <ul className="mt-2 space-y-2 text-xs text-warning-ink">
                  {op.warnings.map((w) => (
                    <li key={w} className="flex gap-1.5">
                      <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-warning" aria-hidden="true" />
                      {w}
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {related.length > 0 && (
              <div className="card p-4">
                <h2 className="text-sm font-semibold text-ink">
                  Other {op.source === "any" ? "" : formatLabel(op.source, data.formats)} tools
                </h2>
                <ul className="mt-2 flex flex-wrap gap-2">
                  {related.slice(0, 12).map((r) => (
                    <li key={r.id}>
                      <Link
                        href={`/convert/${r.id}`}
                        className="inline-block rounded-full border border-line px-3 py-1 text-xs font-medium text-ink hover:border-brand-200 hover:bg-brand-50"
                      >
                        {r.kind === "extract" || r.kind === "captions" ? r.label : `→ ${targetName(r, data.formats)}`}
                      </Link>
                    </li>
                  ))}
                </ul>
              </div>
            )}
            <AdSlot placement="sidebar" className="hidden lg:block" />
          </aside>
        )}
      </div>
    </div>
  );
}
