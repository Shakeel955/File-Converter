import type { Metadata } from "next";
import Link from "next/link";
import { MAX_UPLOAD_MB, SITE_NAME } from "@/lib/config";

export const metadata: Metadata = {
  title: "Terms of use",
  description: "Acceptable use, your responsibilities and service limitations.",
};

export default function TermsPage() {
  return (
    <article className="container-page max-w-3xl pt-8 sm:pt-10">
      <h1 className="text-2xl font-bold text-ink sm:text-3xl">Terms of use</h1>
      <div className="mt-6 space-y-6 text-sm leading-relaxed text-muted [&_h2]:mb-2 [&_h2]:text-base [&_h2]:font-semibold [&_h2]:text-ink">
        <section>
          <h2>The service</h2>
          <p>
            {SITE_NAME} provides free online file conversion and basic image/PDF text editing without an account. The
            service is provided “as is”, without warranty, and may change or be unavailable at any time.
          </p>
        </section>
        <section>
          <h2>Acceptable use</h2>
          <ul className="list-disc space-y-1 pl-5">
            <li>Only upload files you own or are authorised to process.</li>
            <li>Do not upload malware, illegal content, or content that infringes the rights of others.</li>
            <li>Do not attempt to overload, probe, or bypass the limits and security controls of the service.</li>
            <li>Executable programs and scripts are not accepted.</li>
          </ul>
          <p className="mt-2">We may refuse or stop processing that violates these rules.</p>
        </section>
        <section>
          <h2>Your content and responsibility</h2>
          <p>
            You remain responsible for the files you upload and for how you use the results. Keep your original files:
            uploads and results are temporary and are deleted automatically (see the{" "}
            <Link className="text-brand-700 underline" href="/privacy">privacy notice</Link>).
          </p>
        </section>
        <section>
          <h2>Limitations</h2>
          <ul className="list-disc space-y-1 pl-5">
            <li>
              Availability of each conversion depends on the processing engines installed on the server. Only tools
              shown in “All Tools” are offered.
            </li>
            <li>
              Conversions are not guaranteed to be lossless: fonts, layout, formulas, animations, metadata or embedded
              media may change. PDF text replacement and OCR are best-effort features with documented limits.
            </li>
            <li>Files are limited to {MAX_UPLOAD_MB} MB each, and processing time, pages and media duration are limited.</li>
          </ul>
        </section>
        <section>
          <h2>Liability</h2>
          <p>
            To the extent permitted by law, we are not liable for loss of data, incorrect conversion results, or
            indirect damages arising from use of the service.
          </p>
        </section>
      </div>
    </article>
  );
}
