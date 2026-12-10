"use client";

import { useEffect, useRef } from "react";
import { ADS, ADS_ENABLED } from "@/lib/config";

export type AdPlacement = "rail" | "banner" | "inline" | "sidebar";

/**
 * Fixed reserved space per placement prevents layout shift (SRS 7.3).
 * Sizes follow the standard IAB units so any ad network can fill them:
 *  - rail     160×600 wide skyscraper, left/right of the page on screens ≥1440px
 *  - banner   728×90 leaderboard (320×50 mobile banner on small screens)
 *  - inline   in-content block between page sections (responsive, max 970×120)
 *  - sidebar  300×250 medium rectangle in a tool page's side column (≥1024px)
 */
const SIZES: Record<AdPlacement, { box: string; label: string }> = {
  rail: { box: "h-[600px] w-[160px]", label: "160 × 600" },
  banner: { box: "mx-auto h-[50px] w-full max-w-[320px] sm:h-[90px] sm:max-w-[728px]", label: "728 × 90 · mobile 320 × 50" },
  inline: { box: "mx-auto h-[100px] w-full max-w-[970px] sm:h-[120px]", label: "Responsive · max 970 × 120" },
  sidebar: { box: "mx-auto h-[250px] w-full max-w-[300px]", label: "300 × 250" },
};

declare global {
  interface Window {
    adsbygoogle?: unknown[];
  }
}

/**
 * Reserved advertising area. Renders nothing unless an ad provider is configured
 * or neutral placeholders are enabled. Never overlays application controls:
 * it is always an in-flow block with fixed dimensions and a visible label.
 */
export function AdSlot({ placement, className = "" }: { placement: AdPlacement; className?: string }) {
  const ref = useRef<HTMLModElement>(null);
  const slotId = ADS.slots[placement];
  const size = SIZES[placement];

  useEffect(() => {
    if (!ADS_ENABLED || !slotId || !ref.current) return;
    try {
      (window.adsbygoogle = window.adsbygoogle || []).push({});
    } catch {
      /* blocked or failed: the page keeps working */
    }
  }, [slotId]);

  if (ADS_ENABLED && slotId) {
    return (
      <aside aria-label="Advertisement" className={className}>
        <p className="mb-1 text-center text-[10px] font-medium uppercase tracking-widest text-muted/80">Advertisement</p>
        <div className={`overflow-hidden ${size.box}`}>
          <ins
            ref={ref}
            className="adsbygoogle block h-full w-full"
            data-ad-client={ADS.adsenseClient}
            data-ad-slot={slotId}
            data-ad-format={placement === "rail" ? "vertical" : placement === "sidebar" ? "rectangle" : "horizontal"}
            data-full-width-responsive={placement === "rail" || placement === "sidebar" ? "false" : "true"}
          />
        </div>
      </aside>
    );
  }
  if (!ADS.placeholders) return null;
  return (
    <aside aria-label="Advertisement placeholder" className={className}>
      <div
        className={`flex flex-col items-center justify-center gap-0.5 rounded-xl border border-dashed border-brand-200 bg-[repeating-linear-gradient(135deg,var(--color-surface)_0_10px,var(--color-brand-50)_10px_20px)] text-center ${size.box}`}
      >
        <span className="text-[11px] font-semibold uppercase tracking-widest text-brand-700/80">Ad space</span>
        <span className="text-[10px] text-muted">{size.label}</span>
      </div>
    </aside>
  );
}
