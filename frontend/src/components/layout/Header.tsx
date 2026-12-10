"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { Menu, X, Zap } from "lucide-react";
import { SITE_NAME } from "@/lib/config";
import { ThemeToggle } from "./ThemeToggle";

const NAV = [
  { href: "/", label: "Home" },
  { href: "/tools", label: "All Tools" },
  { href: "/image-editor", label: "Image Editor" },
  { href: "/pdf-editor", label: "PDF Editor" },
  { href: "/help", label: "Help" },
];

export function Logo() {
  return (
    <Link href="/" className="flex items-center gap-2.5 rounded-lg" aria-label={`${SITE_NAME} home`}>
      <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-brand-500 to-brand-700 text-white shadow-sm">
        <Zap className="h-5 w-5" fill="currentColor" aria-hidden="true" />
      </span>
      <span className="text-[15px] font-bold text-ink">{SITE_NAME}</span>
    </Link>
  );
}

function linkClass(active: boolean, mobile: boolean) {
  const base = mobile
    ? "block rounded-xl px-3 py-3 text-base font-medium"
    : "rounded-lg px-3 py-2 text-sm font-medium transition";
  return `${base} ${active ? "bg-brand-50 text-brand-700" : "text-ink/80 hover:bg-brand-50 hover:text-brand-700"}`;
}

function NavLinks({ mobile, onNavigate }: { mobile: boolean; onNavigate?: () => void }) {
  const pathname = usePathname();
  return <NavList mobile={mobile} onNavigate={onNavigate} pathname={pathname} />;
}

function NavList({ mobile, onNavigate, pathname }: { mobile: boolean; onNavigate?: () => void; pathname: string | null }) {
  return (
    <ul className={mobile ? "space-y-1" : "flex items-center gap-1"}>
      {NAV.map((item) => {
        const active =
          pathname !== null && (item.href === "/" ? pathname === "/" : pathname.startsWith(item.href));
        return (
          <li key={item.href}>
            <Link
              href={item.href}
              onClick={onNavigate}
              aria-current={active ? "page" : undefined}
              className={linkClass(active, mobile)}
            >
              {item.label}
            </Link>
          </li>
        );
      })}
    </ul>
  );
}

export function Header() {
  const [open, setOpen] = useState(false);

  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && setOpen(false);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open]);

  return (
    <header className="sticky top-0 z-40 border-b border-line/70 bg-surface/90 backdrop-blur">
      <div className="container-page flex h-16 items-center justify-between gap-4">
        <Logo />
        <nav aria-label="Main" className="hidden md:block">
          <Suspense fallback={<NavList mobile={false} pathname={null} />}>
            <NavLinks mobile={false} />
          </Suspense>
        </nav>
        <div className="flex items-center gap-1 sm:gap-2">
          <ThemeToggle />
          <Link href="/convert" className="btn-primary hidden px-3.5 py-2 md:inline-flex">
            Convert a file
          </Link>
          <button
            type="button"
            className="btn-ghost px-2.5 md:hidden"
            aria-expanded={open}
            aria-controls="mobile-nav"
            aria-label={open ? "Close menu" : "Open menu"}
            onClick={() => setOpen((v) => !v)}
          >
            {open ? <X className="h-5 w-5" aria-hidden="true" /> : <Menu className="h-5 w-5" aria-hidden="true" />}
          </button>
        </div>
      </div>
      {open && (
        <nav id="mobile-nav" aria-label="Main" className="border-t border-line bg-surface px-4 pb-4 pt-2 md:hidden">
          <Suspense fallback={<NavList mobile pathname={null} onNavigate={() => setOpen(false)} />}>
            <NavLinks mobile onNavigate={() => setOpen(false)} />
          </Suspense>
        </nav>
      )}
    </header>
  );
}
