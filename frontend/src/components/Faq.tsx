import { ChevronDown } from "lucide-react";
import { MAX_UPLOAD_MB } from "@/lib/config";

export interface FaqItem {
  q: string;
  a: React.ReactNode;
}

export const HOME_FAQ: FaqItem[] = [
  {
    q: "Is it really free? Do I need an account?",
    a: "Yes. Every tool is free and works without registration, login or any personal details.",
  },
  {
    q: "What happens to my files?",
    a: "Files are uploaded to our server only to be processed. They are stored temporarily in an isolated folder and deleted automatically shortly after you download the result, or at the latest when the job expires (60 minutes by default). We never keep permanent copies.",
  },
  {
    q: "What is the maximum file size?",
    a: `Each file can be up to ${MAX_UPLOAD_MB} MB. Very long videos or very large documents may also hit processing time limits.`,
  },
  {
    q: "Which conversions are supported?",
    a: "Only conversions listed in “All Tools” are offered; they are the combinations this server can actually perform. The list updates automatically when processing engines are installed or unavailable.",
  },
  {
    q: "Will my converted file look exactly like the original?",
    a: "Not always. Converting between very different formats (for example PDF to Word) can change fonts, layout, formulas or animations. We show a warning when that is likely. Always keep your original file.",
  },
  {
    q: "Can I edit existing text in a PDF?",
    a: "You can always add new text boxes. Replacing existing text is offered only for selectable text in standard fonts; scanned pages, outlined or rotated text cannot be edited reliably and are clearly marked.",
  },
];

export function Faq({ items }: { items: FaqItem[] }) {
  return (
    <div className="card divide-y divide-line">
      {items.map((item) => (
        <details key={item.q} className="group px-4 py-1 sm:px-5">
          <summary className="flex cursor-pointer list-none items-center justify-between gap-4 py-3 text-left font-medium text-ink [&::-webkit-details-marker]:hidden">
            {item.q}
            <ChevronDown className="h-4 w-4 shrink-0 text-muted transition group-open:rotate-180" aria-hidden="true" />
          </summary>
          <div className="pb-4 text-sm leading-relaxed text-muted">{item.a}</div>
        </details>
      ))}
    </div>
  );
}
