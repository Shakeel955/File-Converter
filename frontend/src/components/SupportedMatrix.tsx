"use client";

import { formatBytes, formatLabel, opSources, targetName } from "@/lib/files";
import { useCapabilities } from "./CapabilitiesProvider";
import { ServiceStatus } from "./ui";

/** Exact list of supported conversion pairs, straight from the backend registry. */
export function SupportedMatrix() {
  const { data } = useCapabilities();
  if (!data) return <ServiceStatus />;
  return (
    <div className="space-y-4">
      {data.categories.map((cat) => {
        const ops = data.operations.filter((o) => o.category === cat.id);
        if (!ops.length) return null;
        const bySource = new Map<string, typeof ops>();
        ops.forEach((o) => opSources(o).forEach((s) => bySource.set(s, [...(bySource.get(s) ?? []), o])));
        return (
          <div key={cat.id} className="card overflow-hidden">
            <h3 className="border-b border-line bg-brand-50/50 px-4 py-2.5 text-sm font-semibold text-ink">{cat.label}</h3>
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead className="text-xs uppercase text-muted">
                  <tr>
                    <th scope="col" className="px-4 py-2 font-semibold">From</th>
                    <th scope="col" className="px-4 py-2 font-semibold">To</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {[...bySource.entries()].map(([src, list]) => (
                    <tr key={src}>
                      <th scope="row" className="whitespace-nowrap px-4 py-2 font-medium text-ink">
                        {src === "any" ? "Any files" : formatLabel(src, data.formats)}
                      </th>
                      <td className="px-4 py-2">
                        <ul className="flex flex-wrap gap-1.5">
                          {list.map((o) => (
                            <li
                              key={o.id}
                              title={o.available ? o.dependency : o.unavailable_reason ?? ""}
                              className={`rounded-md px-2 py-0.5 text-xs font-medium ${
                                o.available ? "bg-success-50 text-success" : "bg-line/60 text-muted line-through"
                              }`}
                            >
                              {targetName(o, data.formats)}
                              {!o.available && <span className="sr-only"> (currently unavailable)</span>}
                            </li>
                          ))}
                        </ul>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        );
      })}
      <p className="text-xs text-muted">
        Green = available now. Struck-through = declared but unavailable on this server (a required engine is not
        installed). Limits: {formatBytes(data.limits.max_upload_bytes)} per file, files kept for at most{" "}
        {data.limits.retention_minutes} minutes.
      </p>
    </div>
  );
}

export function RetentionFacts() {
  const { data } = useCapabilities();
  const minutes = data?.limits.retention_minutes ?? 60;
  const grace = data?.limits.delete_after_download_seconds ?? 120;
  return (
    <ul className="list-disc space-y-1 pl-5">
      <li>
        Files are deleted automatically{" "}
        {grace === 0 ? "immediately after the result is downloaded" : `about ${Math.max(1, Math.round(grace / 60))} minute(s) after the result is downloaded`}
        , and in any case no later than <strong>{minutes} minutes</strong> after upload.
      </li>
      <li>You can delete a result yourself at any time with the “Delete now” button.</li>
      <li>Maximum file size: {formatBytes(data?.limits.max_upload_bytes ?? 100 * 1024 * 1024)} per file.</li>
    </ul>
  );
}
