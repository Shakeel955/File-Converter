import type { Metadata } from "next";
import { Suspense } from "react";
import { AdSlot } from "@/components/layout/AdSlot";
import { PageShell } from "@/components/layout/PageShell";
import { ToolDirectory } from "@/components/tools/ToolViews";

export const metadata: Metadata = {
  title: "All tools",
  description: "Search every supported conversion and editing tool by category and format.",
};

const CATEGORY_IDS = ["documents", "images", "audio", "video", "spreadsheets", "presentations", "archives", "ebooks"];

async function DirectoryFromParams({ searchParams }: { searchParams: PageProps<"/tools">["searchParams"] }) {
  const sp = await searchParams;
  const raw = typeof sp.category === "string" ? sp.category : "all";
  const category = CATEGORY_IDS.includes(raw) ? raw : "all";
  return <ToolDirectory key={category} initialCategory={category} />;
}

export default function ToolsPage({ searchParams }: PageProps<"/tools">) {
  return (
    <PageShell>
      <div className="container-page pt-8 sm:pt-10">
        <h1 className="text-2xl font-bold text-ink sm:text-3xl">All tools</h1>
        <p className="mt-2 max-w-2xl text-muted">
          Search by name or filter by category and format to find the converter you need. Every tool listed here works
          right now.
        </p>
        <div className="mt-6">
          <Suspense fallback={<ToolDirectory />}>
            <DirectoryFromParams searchParams={searchParams} />
          </Suspense>
        </div>
        <AdSlot placement="banner" className="mt-10" />
      </div>
    </PageShell>
  );
}
