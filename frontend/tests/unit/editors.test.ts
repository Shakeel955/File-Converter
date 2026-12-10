import { describe, expect, it } from "vitest";
import { hitTest, layerBox, type Measurer, type TextLayer } from "@/components/editors/imageText";
import { renderZoom, unsupportedPdfChars } from "@/components/editors/pdfText";

const m: Measurer = { measure: (text: string) => text.length * 10 };
const layer: TextLayer = {
  id: "a", text: "Hello\nWorld!", x: 100, y: 100, fontFamily: "Inter", fontSize: 20, color: "#000",
  bold: false, italic: false, align: "center", opacity: 1, rotation: 0,
};

describe("image text layers", () => {
  it("measures multi-line boxes", () => {
    const box = layerBox(layer, m);
    expect(box.lines).toEqual(["Hello", "World!"]);
    expect(box.w).toBe(60);
    expect(box.h).toBeCloseTo(48);
  });
  it("hit-tests with rotation", () => {
    expect(hitTest(layer, 100, 100, m)).toBe(true);
    expect(hitTest(layer, 135, 100, m)).toBe(true);
    expect(hitTest(layer, 100, 135, m)).toBe(false);
    const rotated = { ...layer, rotation: 90 };
    expect(hitTest(rotated, 100, 135, m)).toBe(true);
    expect(hitTest(rotated, 135, 100, m)).toBe(false);
  });
});

describe("pdf text helpers", () => {
  it("accepts WinAnsi text and reports other characters", () => {
    expect(unsupportedPdfChars("Café – “quoted” €5\nok")).toBe("");
    expect(unsupportedPdfChars("Hello 世界 Привет")).toBe("世界Привет".slice(0, 10));
  });
  it("quantises render zoom within bounds", () => {
    expect(renderZoom(612, 612, 1)).toBe(1);
    expect(renderZoom(700, 612, 1)).toBe(1.25);
    expect(renderZoom(100, 612, 1)).toBe(0.5);
    expect(renderZoom(4000, 612, 2)).toBe(3);
  });
});
