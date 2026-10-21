import Link from "next/link";
import { dateLabel } from "@/lib/format";

const WINDOW = 4; // game days shown on each side of the current one

/** A strip of game days around `current`. Days with published predictions are links; days that only exist on the schedule
 *  are shown dimmed. Prev and next jump to the nearest day outside the strip. */
export function DateStrip({ current, published, scheduled, basePath = "/day" }: { current: string; published: string[]; scheduled: string[]; basePath?: string }) {
  const days = [...new Set([...published, ...scheduled, current])].sort();
  const i = days.indexOf(current);
  const from = Math.max(0, i - WINDOW);
  const to = Math.min(days.length, i + WINDOW + 1);
  const shown = days.slice(from, to);
  const pub = new Set(published);
  const prev = from > 0 ? days[from - 1] : null;
  const next = to < days.length ? days[to] : null;

  const base = "tnum grid h-16 min-w-12 place-items-center rounded-lg px-2 text-center text-sm leading-tight";
  return (
    <nav aria-label="Game days" className="-mx-1 flex items-center gap-1 overflow-x-auto pb-1 [scrollbar-width:none]">
      {prev && pub.has(prev) && (
        <Link prefetch={false} href={`${basePath}/${prev}`} aria-label={`Earlier: ${dateLabel(prev)}`} className="press grid h-16 min-w-11 place-items-center rounded-lg border border-line bg-surface text-muted hover:bg-surface-2 hover:text-fg">
          <span aria-hidden>‹</span>
        </Link>
      )}
      <ol className="flex gap-1 px-1">
        {shown.map((d) => {
          const on = d === current;
          const [wd, md] = dateLabel(d).split(", ");
          const [mon, dayNum] = md.split(" ");
          const inner = (
            <>
              <span className="text-xs uppercase tracking-wide opacity-80">{wd}</span>
              <span className="font-semibold">{dayNum}</span>
              <span className="text-[0.65rem] uppercase tracking-wide opacity-70">{mon}</span>
            </>
          );
          return (
            <li key={d}>
              {pub.has(d) ? (
                <Link prefetch={false}
                  href={`${basePath}/${d}`}
                  aria-current={on ? "date" : undefined}
                  aria-label={dateLabel(d)}
                  className={`press ${base} ${on ? "bg-accent text-accent-fg" : "border border-line bg-surface text-muted hover:bg-surface-2 hover:text-fg"}`}
                >
                  {inner}
                </Link>
              ) : (
                <span aria-label={`${dateLabel(d)}, predictions not published yet`} className={`${base} border border-dashed border-line text-muted/50`}>
                  {inner}
                </span>
              )}
            </li>
          );
        })}
      </ol>
      {next && pub.has(next) && (
        <Link prefetch={false} href={`${basePath}/${next}`} aria-label={`Later: ${dateLabel(next)}`} className="press grid h-16 min-w-11 place-items-center rounded-lg border border-line bg-surface text-muted hover:bg-surface-2 hover:text-fg">
          <span aria-hidden>›</span>
        </Link>
      )}
    </nav>
  );
}
