"use client";

import type { OperationOption } from "@/lib/api";

/** Renders only the options the selected operation declares (SRS D.3). */
export function OptionsFields({
  idPrefix,
  options,
  values,
  onChange,
  disabled,
}: {
  idPrefix: string;
  options: OperationOption[];
  values: Record<string, string | number>;
  onChange: (v: Record<string, string | number>) => void;
  disabled?: boolean;
}) {
  return (
    <>
      {options.map((opt) => {
        const id = `${idPrefix}-${opt.key}`;
        const value = values[opt.key] ?? opt.default;
        if (opt.type === "select") {
          return (
            <div key={opt.key}>
              <label htmlFor={id} className="field-label">
                {opt.label}
              </label>
              <select
                id={id}
                className="field"
                value={String(value)}
                disabled={disabled}
                onChange={(e) => {
                  const choice = opt.choices?.find((c) => String(c.value) === e.target.value);
                  onChange({ ...values, [opt.key]: choice ? choice.value : e.target.value });
                }}
              >
                {opt.choices?.map((c) => (
                  <option key={String(c.value)} value={String(c.value)}>
                    {c.label}
                  </option>
                ))}
              </select>
            </div>
          );
        }
        return (
          <div key={opt.key}>
            <label htmlFor={id} className="field-label">
              {opt.label}: <span className="text-ink">{value}</span>
            </label>
            <input
              id={id}
              type="range"
              className="h-10 w-full accent-brand-600"
              min={opt.min}
              max={opt.max}
              value={Number(value)}
              disabled={disabled}
              onChange={(e) => onChange({ ...values, [opt.key]: Number(e.target.value) })}
            />
          </div>
        );
      })}
    </>
  );
}
