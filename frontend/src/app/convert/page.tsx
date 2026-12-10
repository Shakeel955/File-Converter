import type { Metadata } from "next";
import { Converter } from "@/components/converter/Converter";
import { AdSlot } from "@/components/layout/AdSlot";
import { PageShell } from "@/components/layout/PageShell";

export const metadata: Metadata = {
  title: "Convert files",
  description: "Upload any supported file and choose the format to convert it to.",
};

export default function ConvertPage() {
  return (
    <PageShell>
      <div className="container-page max-w-4xl pt-8 sm:pt-10">
        <h1 className="text-2xl font-bold text-ink sm:text-3xl">Convert files</h1>
        <p className="mt-2 text-muted">
          Add one or more files. For each file you will only see the output formats this server can produce.
        </p>
        <div className="card mt-6 p-3 sm:p-5">
          <Converter />
        </div>
        <AdSlot placement="banner" className="mt-10" />
      </div>
    </PageShell>
  );
}
