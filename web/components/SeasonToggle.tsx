import Link from "next/link";
import type { SeasonsDoc } from "@/lib/types";

/** Switch between seasons that have published data. `hrefFor` gives the page for each one. */
export function SeasonToggle({ seasons, current, hrefFor, label = "Season" }: { seasons: SeasonsDoc["seasons"]; current: number; hrefFor: (season: number) => string; label?: string }) {
  if (seasons.length < 2) return null;
  return (
    <nav aria-label={label} className="flex flex-wrap items-center gap-2">
      <span className="text-xs font-medium uppercase tracking-wide text-muted">{label}</span>
      <ul className="flex flex-wrap gap-1">
        {seasons.map((s) => {
          const on = s.season === current;
          return (
            <li key={s.season}>
              <Link
                prefetch={false}
                href={hrefFor(s.season)}
                aria-current={on ? "true" : undefined}
                className={`press tnum inline-flex min-h-11 items-center rounded-full border px-4 text-sm font-medium ${
                  on ? "border-accent bg-accent text-accent-fg" : "border-line bg-surface text-muted hover:bg-surface-2 hover:text-fg"
                }`}
              >
                {s.label}
              </Link>
            </li>
          );
        })}
      </ul>
    </nav>
  );
}
