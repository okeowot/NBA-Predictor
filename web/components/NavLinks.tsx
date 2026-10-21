"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

export const NAV = [
  { href: "/", label: "Today" },
  { href: "/picks", label: "Picks" },
  { href: "/props", label: "Props" },
  { href: "/standings", label: "Standings" },
  { href: "/teams", label: "Teams" },
  { href: "/model", label: "Model" },
  { href: "/about", label: "About" },
];

export function NavLinks() {
  const path = usePathname();
  return (
    <ul className="flex gap-1 overflow-x-auto py-2 text-sm [scrollbar-width:none]">
      {NAV.map((n) => {
        const active = n.href === "/" ? path === "/" || path.startsWith("/day") || path.startsWith("/games") : path.startsWith(n.href);
        return (
          <li key={n.href}>
            <Link prefetch={false}
              href={n.href}
              aria-current={active ? "page" : undefined}
              className={`press flex min-h-11 items-center whitespace-nowrap rounded-md px-3 font-medium ${
                active ? "bg-accent-soft text-accent" : "text-muted hover:bg-surface-2 hover:text-fg"
              }`}
            >
              {n.label}
            </Link>
          </li>
        );
      })}
    </ul>
  );
}
