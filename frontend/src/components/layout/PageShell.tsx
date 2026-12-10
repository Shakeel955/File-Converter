import { AdSlot } from "./AdSlot";

/**
 * Main content with optional vertical ad rails. Rails only appear on very wide
 * screens (≥1440px) so the working area never shrinks below a usable width;
 * on tablet/mobile they collapse entirely (SRS 7.3 / D.4).
 */
export function PageShell({ children, rails = true }: { children: React.ReactNode; rails?: boolean }) {
  if (!rails) return <>{children}</>;
  return (
    <div className="mx-auto w-full min-[1440px]:grid min-[1440px]:max-w-[1600px] min-[1440px]:grid-cols-[160px_minmax(0,1fr)_160px] min-[1440px]:gap-6 min-[1440px]:px-6">
      <div className="hidden min-[1440px]:block">
        <div className="sticky top-24 pt-8">
          <AdSlot placement="rail" />
        </div>
      </div>
      <div className="min-w-0">{children}</div>
      <div className="hidden min-[1440px]:block">
        <div className="sticky top-24 pt-8">
          <AdSlot placement="rail" />
        </div>
      </div>
    </div>
  );
}
