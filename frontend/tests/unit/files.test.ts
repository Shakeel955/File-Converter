import { describe, expect, it } from "vitest";
import type { Capabilities } from "@/lib/api";
import { acceptAttr, formatBytes, formatFromName, isDangerousName, sniffHeader } from "@/lib/files";

const formats = {
  pdf: { label: "PDF", extensions: [".pdf"] },
  gz: { label: "GZ", extensions: [".gz"] },
  tgz: { label: "TAR.GZ", extensions: [".tar.gz", ".tgz"] },
  jpg: { label: "JPG", extensions: [".jpg", ".jpeg"] },
  docx: { label: "DOCX", extensions: [".docx"] },
} as unknown as Capabilities["formats"];

const bytes = (...parts: (string | number[])[]) =>
  new Uint8Array(parts.flatMap((p) => (typeof p === "string" ? [...p].map((c) => c.charCodeAt(0)) : p)));

describe("formatBytes", () => {
  it("formats sizes", () => {
    expect(formatBytes(0)).toBe("0 B");
    expect(formatBytes(1536)).toBe("1.5 KB");
    expect(formatBytes(100 * 1024 * 1024)).toBe("100 MB");
    expect(formatBytes(-1)).toBe("—");
  });
});

describe("formatFromName", () => {
  it("prefers the longest matching extension", () => {
    expect(formatFromName("backup.tar.gz", formats)).toBe("tgz");
    expect(formatFromName("notes.gz", formats)).toBe("gz");
    expect(formatFromName("PHOTO.JPEG", formats)).toBe("jpg");
    expect(formatFromName("unknown.xyz", formats)).toBeNull();
  });
});

describe("isDangerousName", () => {
  it("flags executables and scripts", () => {
    expect(isDangerousName("setup.EXE")).toBe(true);
    expect(isDangerousName("run.ps1")).toBe(true);
    expect(isDangerousName("report.pdf")).toBe(false);
    expect(isDangerousName("README")).toBe(false);
  });
});

describe("sniffHeader", () => {
  it("detects common signatures", () => {
    expect(sniffHeader(bytes("%PDF-1.7"), "pdf")).toBe("pdf");
    expect(sniffHeader(bytes([0x89], "PNG\r\n"), "png")).toBe("png");
    expect(sniffHeader(bytes([0xff, 0xd8, 0xff, 0xe0]), "jpg")).toBe("jpg");
    expect(sniffHeader(bytes("RIFF", [0, 0, 0, 0], "WEBP"), null)).toBe("webp");
    expect(sniffHeader(bytes("MZ", [0x90, 0]), "pdf")).toBe("executable");
  });
  it("keeps the extension for zip-based office formats", () => {
    expect(sniffHeader(bytes("PK", [3, 4]), "docx")).toBe("docx");
    expect(sniffHeader(bytes("PK", [3, 4]), "pdf")).toBe("zip");
  });
  it("returns null for short or unknown headers", () => {
    expect(sniffHeader(bytes("ab"), null)).toBeNull();
    expect(sniffHeader(bytes("hello world"), "txt")).toBeNull();
  });
});

describe("acceptAttr", () => {
  it("joins extensions", () => {
    expect(acceptAttr(["pdf", "jpg", "missing"], formats)).toBe(".pdf,.jpg,.jpeg");
  });
});
