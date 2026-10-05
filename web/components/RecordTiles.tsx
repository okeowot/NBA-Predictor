import type { Tallies } from "@/lib/types";
import { KINDS } from "@/lib/games";
import { tallyPct, tallyText, pct } from "@/lib/format";

function graded(t: Tallies) {
  return t.winner.hit + t.winner.miss + t.winner.push;
}

/** Winners / spread / over-under record tiles, with the season underneath. */
export function RecordTiles({ title, subtitle, day, season }: { title: string; subtitle: string; day: Tallies | null; season: Tallies | null }) {
  const has = day && graded(day) > 0;
  return (
    <section aria-label={title} className="rounded-2xl border border-line bg-surface p-4 shadow-[var(--shadow)] sm:p-5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-lg font-bold tracking-[-0.01em]">{title}</h2>
        <p className="text-sm text-muted">{subtitle}</p>
      </div>
      {has ? (
        <dl className="mt-3 grid grid-cols-3 gap-2 sm:gap-3">
          {KINDS.map((k) => {
            const t = day![k.key];
            const p = tallyPct(t);
            return (
              <div key={k.key} className="rounded-xl bg-surface-2 p-3">
                <dt className="text-xs font-medium uppercase tracking-wide text-muted">{k.label}</dt>
                <dd className="tnum mt-1 text-xl font-bold sm:text-2xl">{tallyText(t)}</dd>
                <dd className="tnum text-sm text-muted">{p == null ? "-" : pct(p)}</dd>
              </div>
            );
          })}
        </dl>
      ) : (
        <p className="mt-3 rounded-xl bg-surface-2 p-3 text-sm text-muted">No graded games yet.</p>
      )}
      {season && graded(season) > 0 && (
        <p className="tnum mt-3 text-sm text-muted">
          Season so far:{" "}
          {KINDS.map((k, i) => (
            <span key={k.key}>
              {i > 0 && " · "}
              {k.label.toLowerCase()} <span className="font-semibold text-fg">{tallyText(season[k.key])}</span>
            </span>
          ))}
          . Spread and totals need 52.4% to break even.
        </p>
      )}
    </section>
  );
}
