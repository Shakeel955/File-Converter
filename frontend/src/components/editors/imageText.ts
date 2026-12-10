/** Pure canvas helpers for the image text editor (unit-tested without a DOM). */

export interface TextLayer {
  id: string;
  text: string;
  /** Centre of the text box in image pixels. */
  x: number;
  y: number;
  fontFamily: string;
  fontSize: number;
  color: string;
  bold: boolean;
  italic: boolean;
  align: "left" | "center" | "right";
  opacity: number;
  rotation: number; // degrees
}

export const FONT_FAMILIES = [
  { label: "Arial", css: "Arial, Helvetica, sans-serif" },
  { label: "Verdana", css: "Verdana, Geneva, sans-serif" },
  { label: "Trebuchet MS", css: "'Trebuchet MS', Arial, sans-serif" },
  { label: "Georgia", css: "Georgia, 'Times New Roman', serif" },
  { label: "Times New Roman", css: "'Times New Roman', Times, serif" },
  { label: "Courier New", css: "'Courier New', Courier, monospace" },
  { label: "Impact", css: "Impact, 'Arial Black', sans-serif" },
];

export const LINE_HEIGHT = 1.2;

export function fontString(l: Pick<TextLayer, "bold" | "italic" | "fontSize" | "fontFamily">, scale = 1): string {
  const family = FONT_FAMILIES.find((f) => f.label === l.fontFamily)?.css ?? FONT_FAMILIES[0].css;
  return `${l.italic ? "italic " : ""}${l.bold ? "700 " : "400 "}${Math.max(1, l.fontSize * scale)}px ${family}`;
}

export interface Measurer {
  measure(text: string, font: string): number;
}

export function layerBox(l: TextLayer, m: Measurer): { w: number; h: number; lines: string[] } {
  const lines = l.text.split("\n");
  const font = fontString(l);
  const w = Math.max(1, ...lines.map((ln) => m.measure(ln, font)));
  const h = lines.length * l.fontSize * LINE_HEIGHT;
  return { w, h, lines };
}

/** Is image-space point (px, py) inside the (possibly rotated) layer box? */
export function hitTest(l: TextLayer, px: number, py: number, m: Measurer, pad = 6): boolean {
  const { w, h } = layerBox(l, m);
  const rad = (-l.rotation * Math.PI) / 180;
  const dx = px - l.x;
  const dy = py - l.y;
  const lx = dx * Math.cos(rad) - dy * Math.sin(rad);
  const ly = dx * Math.sin(rad) + dy * Math.cos(rad);
  return Math.abs(lx) <= w / 2 + pad && Math.abs(ly) <= h / 2 + pad;
}

export function drawLayers(
  ctx: CanvasRenderingContext2D,
  layers: TextLayer[],
  scale: number,
  selectedId: string | null,
  m: Measurer,
) {
  for (const l of layers) {
    if (!l.text) continue;
    const { w, h, lines } = layerBox(l, m);
    ctx.save();
    ctx.translate(l.x * scale, l.y * scale);
    ctx.rotate((l.rotation * Math.PI) / 180);
    ctx.globalAlpha = l.opacity;
    ctx.fillStyle = l.color;
    ctx.font = fontString(l, scale);
    ctx.textAlign = l.align;
    ctx.textBaseline = "middle";
    const x = l.align === "left" ? (-w / 2) * scale : l.align === "right" ? (w / 2) * scale : 0;
    const lh = l.fontSize * LINE_HEIGHT * scale;
    lines.forEach((line, i) => ctx.fillText(line, x, (-h / 2) * scale + lh * (i + 0.5)));
    if (l.id === selectedId) {
      ctx.globalAlpha = 1;
      ctx.setLineDash([6, 4]);
      ctx.lineWidth = 1.5;
      ctx.strokeStyle = "#5B35E8";
      ctx.strokeRect((-w / 2) * scale - 6, (-h / 2) * scale - 6, w * scale + 12, h * scale + 12);
    }
    ctx.restore();
  }
}
