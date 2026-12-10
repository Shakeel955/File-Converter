import type { Metadata } from "next";
import { PdfEditor } from "@/components/editors/PdfEditor";
import { AdSlot } from "@/components/layout/AdSlot";

export const metadata: Metadata = {
  title: "PDF Text Editor",
  description: "Add text boxes to PDF pages and replace selectable text where it can be edited reliably.",
};

export default function PdfEditorPage() {
  return (
    <div className="mx-auto w-full max-w-[1400px] px-4 pt-6 sm:px-6 sm:pt-8">
      <h1 className="text-2xl font-bold text-ink sm:text-3xl">PDF Text Editor</h1>
      <p className="mt-1 text-muted">
        Add text boxes to any page. Existing text can be replaced only where the PDF stores it as selectable text in a
        standard layout — scanned or outlined text is clearly marked as not editable.
      </p>
      <div className="mt-5">
        <PdfEditor />
      </div>
      <AdSlot placement="banner" className="mt-10" />
    </div>
  );
}
