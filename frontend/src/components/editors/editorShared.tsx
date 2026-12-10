"use client";

import { useCallback, useEffect, useRef, useState } from "react";

/** Undo/redo history for an immutable state value. */
export function useHistory<T>(initial: T) {
  const [state, setState] = useState<{ past: T[]; present: T; future: T[] }>({
    past: [],
    present: initial,
    future: [],
  });
  return {
    value: state.present,
    canUndo: state.past.length > 0,
    canRedo: state.future.length > 0,
    /** Replace the present value and record the previous one for undo. */
    commit(next: T | ((prev: T) => T)) {
      setState((s) => {
        const value = typeof next === "function" ? (next as (p: T) => T)(s.present) : next;
        if (Object.is(value, s.present)) return s;
        return { past: [...s.past.slice(-99), s.present], present: value, future: [] };
      });
    },
    /** Update without creating a history entry (e.g. during a drag). */
    replace(next: T | ((prev: T) => T)) {
      setState((s) => ({
        ...s,
        present: typeof next === "function" ? (next as (p: T) => T)(s.present) : next,
      }));
    },
    /** Snapshot current value onto the undo stack (call at drag start). */
    checkpoint() {
      setState((s) => ({ past: [...s.past.slice(-99), s.present], present: s.present, future: [] }));
    },
    undo() {
      setState((s) =>
        s.past.length
          ? { past: s.past.slice(0, -1), present: s.past[s.past.length - 1], future: [s.present, ...s.future] }
          : s,
      );
    },
    redo() {
      setState((s) =>
        s.future.length ? { past: [...s.past, s.present], present: s.future[0], future: s.future.slice(1) } : s,
      );
    },
    reset(value: T) {
      setState({ past: [], present: value, future: [] });
    },
  };
}

/** Warn before leaving the page with unsaved editor work (SRS D.6). */
export function useUnsavedWarning(active: boolean) {
  useEffect(() => {
    if (!active) return;
    const handler = (e: BeforeUnloadEvent) => {
      e.preventDefault();
      e.returnValue = "";
    };
    window.addEventListener("beforeunload", handler);
    return () => window.removeEventListener("beforeunload", handler);
  }, [active]);
}

/**
 * Width of an element that may mount later (e.g. after a file is chosen).
 * Uses a callback ref so the observer attaches whenever the element appears.
 */
export function useElementWidth<T extends HTMLElement>() {
  const [width, setWidth] = useState(0);
  const observer = useRef<ResizeObserver | null>(null);
  const ref = useCallback((el: T | null) => {
    observer.current?.disconnect();
    observer.current = null;
    if (!el) return;
    const ro = new ResizeObserver(([entry]) => setWidth(entry.contentRect.width));
    ro.observe(el);
    observer.current = ro;
  }, []);
  return [ref, width] as const;
}

export function PanelTabs<K extends string>({
  tabs,
  active,
  onChange,
  idPrefix,
}: {
  tabs: { key: K; label: string }[];
  active: K;
  onChange: (k: K) => void;
  idPrefix: string;
}) {
  return (
    <div role="tablist" aria-label="Editor panels" className="grid grid-cols-3 gap-1 rounded-xl bg-brand-50 p-1 lg:hidden">
      {tabs.map((t) => (
        <button
          key={t.key}
          role="tab"
          type="button"
          id={`${idPrefix}-tab-${t.key}`}
          aria-selected={active === t.key}
          aria-controls={`${idPrefix}-panel-${t.key}`}
          onClick={() => onChange(t.key)}
          className={`rounded-lg px-2 py-2 text-sm font-medium transition ${
            active === t.key ? "bg-surface text-brand-700 shadow-sm" : "text-muted hover:text-ink"
          }`}
        >
          {t.label}
        </button>
      ))}
    </div>
  );
}

export function ToolButton({
  label,
  onClick,
  disabled,
  children,
  shortcut,
}: {
  label: string;
  onClick: () => void;
  disabled?: boolean;
  children: React.ReactNode;
  shortcut?: string;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      title={shortcut ? `${label} (${shortcut})` : label}
      aria-label={label}
      aria-keyshortcuts={shortcut}
      className="flex min-w-14 flex-col items-center gap-1 rounded-xl px-2 py-2 text-[11px] font-medium text-ink/80 transition hover:bg-brand-50 hover:text-brand-700 disabled:cursor-not-allowed disabled:opacity-40"
    >
      {children}
      <span>{label}</span>
    </button>
  );
}
