"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { ApiError, getCapabilities, type Capabilities, type Operation } from "@/lib/api";

interface CapState {
  data: Capabilities | null;
  error: string | null;
  loading: boolean;
  reload: () => void;
  /** Operations the backend can perform right now (excludes unavailable ones). */
  available: Operation[];
}

const Ctx = createContext<CapState | null>(null);

export function CapabilitiesProvider({ children }: { children: React.ReactNode }) {
  const [data, setData] = useState<Capabilities | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let cancelled = false;
    getCapabilities()
      .then((d) => {
        if (!cancelled) {
          setData(d);
          setError(null);
        }
      })
      .catch((e: unknown) => {
        if (!cancelled) setError(e instanceof ApiError ? e.message : "Could not load the list of tools.");
      })
      .finally(() => !cancelled && setLoading(false));
    return () => {
      cancelled = true;
    };
  }, [attempt]);

  const reload = useCallback(() => {
    setLoading(true);
    setError(null);
    setAttempt((a) => a + 1);
  }, []);

  const value = useMemo<CapState>(
    () => ({ data, error, loading, reload, available: data?.operations.filter((o) => o.available) ?? [] }),
    [data, error, loading, reload],
  );
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useCapabilities(): CapState {
  const v = useContext(Ctx);
  if (!v) throw new Error("useCapabilities must be used inside CapabilitiesProvider");
  return v;
}
