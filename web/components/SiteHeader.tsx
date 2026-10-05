import Link from "next/link";
import { NavLinks } from "./NavLinks";
import { ThemeToggle } from "./ThemeToggle";
import { SITE_NAME } from "@/lib/site";

export function SiteHeader() {
  return (
    <header className="site-header sticky top-0 z-30 border-b border-line bg-bg/90 backdrop-blur">
      <div className="mx-auto flex w-full max-w-5xl flex-wrap items-center gap-x-4 px-4 sm:px-6">
        <Link prefetch={false} href="/" className="flex items-center gap-2 py-3 text-lg font-bold tracking-[-0.01em]">
          <span aria-hidden className="grid size-7 place-items-center rounded-full bg-brand-red text-white">
            <svg viewBox="0 0 24 24" className="size-5" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round">
              <circle cx="12" cy="12" r="9" />
              <path d="M12 3v18M3 12h18M5.6 5.6c3 2.6 3 10.2 0 12.8M18.4 5.6c-3 2.6-3 10.2 0 12.8" />
            </svg>
          </span>
          {SITE_NAME}
        </Link>
        {/* On phones the switch sits beside the name and the nav gets its own scrolling row; on wider screens it's one row. */}
        <div className="order-2 ml-auto sm:order-3">
          <ThemeToggle />
        </div>
        <nav aria-label="Main" className="order-3 w-full min-w-0 sm:order-2 sm:w-auto sm:flex-1">
          <NavLinks />
        </nav>
      </div>
    </header>
  );
}
