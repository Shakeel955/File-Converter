import type { Metadata } from "next";
import Link from "next/link";
import { Faq, type FaqItem } from "@/components/Faq";
import { AdSlot } from "@/components/layout/AdSlot";
import { PageShell } from "@/components/layout/PageShell";
import { MAX_UPLOAD_MB } from "@/lib/config";
import { RetentionFacts, SupportedMatrix } from "@/components/SupportedMatrix";

export const metadata: Metadata = {
  title: "Help & FAQ",
  description: "How to upload, convert, edit and download files, supported formats, limits and common errors.",
};

const HOW_TO: FaqItem[] = [
  {
    q: "How do I convert a file?",
    a: (
      <ol className="list-decimal space-y-1 pl-5">
        <li>Drop your file on the upload area or press “Choose Files” (works on phones and tablets too).</li>
        <li>Check the detected file type, then pick the output format. Only formats this server can produce are listed.</li>
        <li>Adjust options if offered (quality, resolution…), then press “Convert”.</li>
        <li>Watch the status: Uploading → Queued → Processing → Preparing download → Completed.</li>
        <li>Press “Download”. Multi-file results can be downloaded individually or together as a ZIP.</li>
      </ol>
    ),
  },
  {
    q: "How do I add text to an image?",
    a: "Open the Image Editor, choose an image, press “Add text”, type your text and style it (font, size, colour, alignment, opacity, rotation). Drag the text or use the arrow keys to position it, then choose a format and press “Export & download”. The exported image keeps the original dimensions.",
  },
  {
    q: "How do I edit a PDF?",
    a: "Open the PDF Editor and choose a PDF. In “Add text” mode click on the page to place a text box, then style and move it. In “Edit existing” mode, selectable text in standard fonts is highlighted and can be replaced. Press “Export edited PDF” to download a new file.",
  },
  {
    q: "Why does the progress bar sometimes move back and forth instead of showing a percentage?",
    a: "We only show percentages when the processing engine reports real progress (for example audio/video conversion and multi-page PDFs). Otherwise you see an animated bar, which means the file is being processed but the exact progress is not known.",
  },
];

const ERRORS: FaqItem[] = [
  { q: `“This file is larger than the ${MAX_UPLOAD_MB} MB limit”`, a: `Each file can be at most ${MAX_UPLOAD_MB} MB. Compress or split the file, or choose a shorter video.` },
  { q: "“The selected input/output combination is not currently supported”", a: "Only the pairs listed below are supported. Try a different target format, or convert in two steps (e.g. XLS → XLSX → CSV)." },
  { q: "“The file content does not match its extension”", a: "The file was probably renamed. Give it the extension matching its real type (shown as “detected”) or export it again from the original program." },
  { q: "“The file could not be read” / “appears to be damaged”", a: "The file may be corrupt, truncated, password-protected or use an unusual variant. Open it in its original program and save/export it again." },
  { q: "“This tool is temporarily unavailable”", a: "A processing engine needed for this conversion is not available on the server right now. No conversion was performed; other tools keep working." },
  { q: "“The file exceeded the processing time limit”", a: "Very long videos or very large documents can take too long. Try a smaller or shorter file, or a lower output resolution." },
  { q: "“This temporary download has expired”", a: "Results are deleted automatically for your privacy. Upload the file again to convert it." },
];

const LIMITS: FaqItem[] = [
  { q: "Will the converted file look exactly like the original?", a: "Not always. Fonts, page layout, formulas, macros, charts, animations and metadata can change when converting between different formats. Warnings are shown before you convert when losses are likely." },
  { q: "Why can’t I edit some PDF text?", a: "Many PDFs store text as positioned glyphs, outlines or images (scans). Replacing text is offered only for selectable, horizontal text in fonts that can be reproduced; replacement uses a standard font of the same size. Adding new text boxes works on every page." },
  { q: "Which characters can I use in the PDF editor?", a: "The standard PDF fonts cover Western European characters (Windows-1252). Other scripts are rejected with a clear message instead of producing broken text." },
  { q: "Is OCR (text recognition) accurate?", a: "OCR output is machine recognition and is not guaranteed to be accurate. Quality depends on the scan. OCR is offered only when the OCR engine is configured on the server." },
];

export default function HelpPage() {
  return (
    <PageShell>
      <div className="container-page max-w-4xl space-y-12 pt-8 sm:pt-10">
        <header>
          <h1 className="text-2xl font-bold text-ink sm:text-3xl">Help & FAQ</h1>
          <p className="mt-2 text-muted">
            Everything you need to know about converting and editing files. No account is ever required.
          </p>
        </header>
        <section aria-labelledby="h-how">
          <h2 id="h-how" className="mb-3 text-xl font-semibold text-ink">How it works</h2>
          <Faq items={HOW_TO} />
        </section>
        <section aria-labelledby="h-files">
          <h2 id="h-files" className="mb-3 text-xl font-semibold text-ink">Limits, privacy and retention</h2>
          <div className="card p-5 text-sm leading-relaxed text-muted">
            <RetentionFacts />
            <p className="mt-3">
              Read the full <Link className="text-brand-700 underline" href="/privacy">privacy notice</Link>.
            </p>
          </div>
        </section>
        <section aria-labelledby="h-errors">
          <h2 id="h-errors" className="mb-3 text-xl font-semibold text-ink">Common errors</h2>
          <Faq items={ERRORS} />
        </section>
        <AdSlot placement="inline" />
        <section aria-labelledby="h-limits">
          <h2 id="h-limits" className="mb-3 text-xl font-semibold text-ink">Conversion limitations</h2>
          <Faq items={LIMITS} />
        </section>
        <section aria-labelledby="h-formats">
          <h2 id="h-formats" className="mb-1 text-xl font-semibold text-ink">Supported conversions</h2>
          <p className="mb-4 text-sm text-muted">This list is generated live from the server&apos;s capability registry.</p>
          <SupportedMatrix />
        </section>
        <AdSlot placement="banner" />
      </div>
    </PageShell>
  );
}
