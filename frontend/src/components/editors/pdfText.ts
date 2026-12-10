/** Helpers for the PDF editor (unit-tested). */

// Windows-1252 (WinAnsi) is what the standard 14 PDF fonts can render.
const CP1252_EXTRA = "€‚ƒ„…†‡ˆ‰Š‹ŒŽ‘’“”•–—˜™š›œžŸ";

export function unsupportedPdfChars(text: string): string {
  const bad = new Set<string>();
  for (const ch of text) {
    const c = ch.codePointAt(0)!;
    if (ch === "\n" || ch === "\r" || ch === "\t") continue;
    if ((c >= 0x20 && c <= 0x7e) || (c >= 0xa0 && c <= 0xff) || CP1252_EXTRA.includes(ch)) continue;
    bad.add(ch);
    if (bad.size >= 10) break;
  }
  return [...bad].join("");
}

export type PdfFamily = "helvetica" | "times" | "courier";

export const PDF_FAMILIES: { id: PdfFamily; label: string; css: string }[] = [
  { id: "helvetica", label: "Helvetica (sans-serif)", css: "Helvetica, Arial, sans-serif" },
  { id: "times", label: "Times (serif)", css: "'Times New Roman', Times, serif" },
  { id: "courier", label: "Courier (monospace)", css: "'Courier New', Courier, monospace" },
];

/** Render zoom requested from the server for a given on-screen width (quantised to 0.25). */
export function renderZoom(displayPx: number, pageWidthPt: number, dpr: number): number {
  const raw = (displayPx * dpr) / Math.max(1, pageWidthPt);
  return Math.max(0.5, Math.min(3, Math.ceil(raw * 4) / 4));
}
