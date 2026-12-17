/**
 * Public runtime configuration (inlined at build time from NEXT_PUBLIC_* env vars).
 * No secrets belong here.
 */

const trimSlash = (s: string) => s.replace(/\/+$/, "");

export const SITE_NAME = process.env.NEXT_PUBLIC_SITE_NAME || "File Converter";

/** Base URL of the FastAPI backend. Empty string = same origin (behind a reverse proxy). */
export const API_BASE = trimSlash(process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000");

/** Per-file limit shown in help texts; keep in sync with the backend FC_MAX_UPLOAD_MB. */
export const MAX_UPLOAD_MB = Number(process.env.NEXT_PUBLIC_MAX_UPLOAD_MB) || 100;

/** Files converted at the same time per visitor. Use 1 where parallel jobs may reach different backend instances (Vercel). */
export const CLIENT_CONCURRENCY = Number(process.env.NEXT_PUBLIC_CLIENT_CONCURRENCY) || 2;

export type AdsProvider = "none" | "adsense";

const provider = (process.env.NEXT_PUBLIC_ADS_PROVIDER || "none").toLowerCase();
const adsenseClient = process.env.NEXT_PUBLIC_ADSENSE_CLIENT || "";

export const ADS = {
  provider: (provider === "adsense" ? "adsense" : "none") as AdsProvider,
  adsenseClient,
  slots: {
    rail: process.env.NEXT_PUBLIC_AD_SLOT_RAIL || "",
    banner: process.env.NEXT_PUBLIC_AD_SLOT_BANNER || "",
    inline: process.env.NEXT_PUBLIC_AD_SLOT_INLINE || "",
    sidebar: process.env.NEXT_PUBLIC_AD_SLOT_SIDEBAR || "",
  },
  /** Show neutral "Advertisement" placeholders when no provider is configured. */
  placeholders: (process.env.NEXT_PUBLIC_ADS_PLACEHOLDERS || "false") === "true",
};

/** Third-party ad scripts load only when a valid publisher id is configured (SRS FR-18). */
export const ADS_ENABLED = ADS.provider === "adsense" && /^ca-pub-\d{10,20}$/.test(ADS.adsenseClient);
