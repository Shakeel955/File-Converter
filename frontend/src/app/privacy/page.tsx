import type { Metadata } from "next";
import Link from "next/link";
import { RetentionFacts } from "@/components/SupportedMatrix";
import { SITE_NAME } from "@/lib/config";

export const metadata: Metadata = {
  title: "Privacy notice",
  description: "How uploaded files are processed, stored temporarily and deleted.",
};

export default function PrivacyPage() {
  return (
    <article className="container-page max-w-3xl pt-8 sm:pt-10">
      <h1 className="text-2xl font-bold text-ink sm:text-3xl">Privacy notice</h1>
      <div className="mt-6 space-y-6 text-sm leading-relaxed text-muted [&_h2]:mb-2 [&_h2]:text-base [&_h2]:font-semibold [&_h2]:text-ink">
        <section>
          <h2>No account, no profile</h2>
          <p>
            {SITE_NAME} can be used without registration or login. We do not ask for your name, e-mail address or any
            other profile information, and we keep no conversion history.
          </p>
        </section>
        <section>
          <h2>Your files are temporary</h2>
          <p>
            Files you upload are sent to our processing server only to perform the conversion or edit you request. Each
            job is stored in its own isolated temporary folder that is not publicly listed; download links use long
            random identifiers.
          </p>
          <div className="mt-2">
            <RetentionFacts />
          </div>
          <p className="mt-2">
            Source files, intermediate files and results are all removed by an automatic cleanup process, including
            when a conversion fails or is abandoned. Image Text Editor edits are made in your browser; only the final
            rendered image is uploaded for export.
          </p>
          <p className="mt-2">
            Deletion means removal from our server&apos;s temporary storage. Hosting providers may have their own
            storage, caching or backup behaviour, so we do not claim forensic (unrecoverable) erasure.
          </p>
        </section>
        <section>
          <h2>What we log</h2>
          <p>
            For reliability and abuse prevention the server records technical events such as a random job reference,
            the operation, its duration, the outcome and a safe error code. We do not log file contents. IP addresses
            may be processed briefly in memory to apply rate limits.
          </p>
        </section>
        <section>
          <h2>Advertising and cookies</h2>
          <p>
            The site is free and may display advertisements in clearly marked areas. Advertising scripts are only
            loaded when an advertising provider has been configured. If enabled, that provider may use cookies or
            similar technologies according to its own policy, and where required by law you will be asked for consent.
            The site itself works without advertising and with ad blockers.
          </p>
        </section>
        <section>
          <h2>Your responsibility</h2>
          <p>
            Please do not upload files you are not allowed to share or process. See the{" "}
            <Link className="text-brand-700 underline" href="/terms">terms of use</Link>.
          </p>
        </section>
      </div>
    </article>
  );
}
