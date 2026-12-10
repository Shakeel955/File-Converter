import Link from "next/link";
import { ShieldCheck } from "lucide-react";
import { SITE_NAME } from "@/lib/config";

const LINKS = [
  ["/tools", "All tools"],
  ["/image-editor", "Image Editor"],
  ["/pdf-editor", "PDF Editor"],
  ["/help", "Help & FAQ"],
  ["/privacy", "Privacy"],
  ["/terms", "Terms"],
] as const;

export function Footer() {
  return (
    <footer className="mt-16 border-t border-line bg-surface">
      <div className="container-page flex flex-col gap-6 py-8 md:flex-row md:items-start md:justify-between">
        <div className="max-w-md">
          <p className="text-base font-bold text-ink">{SITE_NAME}</p>
          <p className="mt-2 flex gap-2 text-sm text-muted">
            <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-success" aria-hidden="true" />
            <span>Free, no account needed. Your files are deleted automatically after download.</span>
          </p>
        </div>
        <nav aria-label="Footer">
          <ul className="flex flex-wrap gap-x-5 gap-y-2 text-sm">
            {LINKS.map(([href, label]) => (
              <li key={href}>
                <Link className="text-muted hover:text-brand-700" href={href}>
                  {label}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
      </div>
      <div className="border-t border-line py-4 text-center text-xs text-muted">
        © {SITE_NAME}. Converted files may look slightly different from the original — keep your originals.
      </div>
    </footer>
  );
}
