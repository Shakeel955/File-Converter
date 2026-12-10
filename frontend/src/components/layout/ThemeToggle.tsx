"use client";

import { Moon, Sun } from "lucide-react";

/**
 * Optional dark mode. Light is the default; the choice is saved in localStorage
 * and applied before paint by the inline script in the root layout. The icon is
 * switched with CSS (dark: variant), so server and client markup always match.
 */
export function ThemeToggle() {
  const toggle = () => {
    const root = document.documentElement;
    const next = root.getAttribute("data-theme") === "dark" ? "light" : "dark";
    root.setAttribute("data-theme", next);
    try {
      localStorage.setItem("theme", next);
    } catch {
      /* private mode: the choice just isn't remembered */
    }
  };
  return (
    <button
      type="button"
      onClick={toggle}
      className="btn-ghost px-2.5"
      aria-label="Switch between light and dark mode"
      title="Light / dark mode"
    >
      <Moon className="h-5 w-5 dark:hidden" aria-hidden="true" />
      <Sun className="hidden h-5 w-5 dark:block" aria-hidden="true" />
    </button>
  );
}
