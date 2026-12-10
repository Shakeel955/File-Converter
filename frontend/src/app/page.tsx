import Link from "next/link";
import { CheckCircle2, ShieldCheck, Sparkles, UserX } from "lucide-react";
import { Converter } from "@/components/converter/Converter";
import { Faq, HOME_FAQ } from "@/components/Faq";
import { AdSlot } from "@/components/layout/AdSlot";
import { PageShell } from "@/components/layout/PageShell";
import { CategoryGrid, EditorCards, PopularTools } from "@/components/tools/ToolViews";
import { StatsStrip } from "@/components/visuals";

export default function HomePage() {
  return (
    <PageShell>
      <section className="relative overflow-hidden">
        <div
          className="pointer-events-none absolute inset-x-0 top-0 -z-10 h-[420px] bg-[radial-gradient(60%_60%_at_50%_0%,var(--color-hero)_0%,transparent_70%)]"
          aria-hidden="true"
        />
        <div className="container-page pt-10 text-center sm:pt-14">
          <h1 className="text-3xl font-extrabold tracking-tight text-ink sm:text-5xl">
            Fast & Easy <span className="text-brand-600">File Converter</span>
          </h1>
          <p className="mx-auto mt-4 max-w-2xl text-base text-muted sm:text-lg">
            Convert documents, images, audio, video and more online — 100% free, no registration. Edit text on images
            and PDFs right in your browser.
          </p>
          <ul className="mt-5 flex flex-wrap justify-center gap-x-5 gap-y-2 text-sm text-ink/80">
            <li className="flex items-center gap-1.5">
              <CheckCircle2 className="h-4 w-4 text-success" aria-hidden="true" /> Free to use
            </li>
            <li className="flex items-center gap-1.5">
              <UserX className="h-4 w-4 text-success" aria-hidden="true" /> No account needed
            </li>
            <li className="flex items-center gap-1.5">
              <ShieldCheck className="h-4 w-4 text-success" aria-hidden="true" /> Files auto-deleted
            </li>
          </ul>
        </div>
        <div className="container-page mt-8 max-w-4xl">
          <div className="card p-3 shadow-[var(--shadow-lift)] sm:p-5">
            <Converter />
          </div>
          <div className="mt-6">
            <StatsStrip />
          </div>
        </div>
      </section>

      <div className="container-page mt-10">
        <AdSlot placement="banner" />
      </div>

      <section className="container-page mt-12" aria-labelledby="popular-h">
        <div className="mb-4 flex items-end justify-between gap-4">
          <h2 id="popular-h" className="flex items-center gap-2 text-xl font-bold text-ink sm:text-2xl">
            <Sparkles className="h-5 w-5 text-brand-600" aria-hidden="true" /> Popular tools
          </h2>
          <Link href="/tools" className="text-sm font-semibold text-brand-700 hover:underline">
            View all tools
          </Link>
        </div>
        <PopularTools />
      </section>

      <section className="container-page mt-12" aria-labelledby="cat-h">
        <h2 id="cat-h" className="text-xl font-bold text-ink sm:text-2xl">
          Our conversion tools
        </h2>
        <p className="mb-4 mt-1 text-sm text-muted">
          Choose a category to get started. Bars show how many tools each category offers.
        </p>
        <CategoryGrid />
      </section>

      <div className="container-page mt-12">
        <AdSlot placement="inline" />
      </div>

      <section className="container-page mt-12" aria-labelledby="edit-h">
        <h2 id="edit-h" className="mb-4 text-xl font-bold text-ink sm:text-2xl">
          Edit text on images and PDFs
        </h2>
        <EditorCards />
      </section>

      <section className="container-page mt-12 max-w-4xl" aria-labelledby="faq-h">
        <h2 id="faq-h" className="mb-4 text-xl font-bold text-ink sm:text-2xl">
          Frequently asked questions
        </h2>
        <Faq items={HOME_FAQ} />
      </section>
    </PageShell>
  );
}
