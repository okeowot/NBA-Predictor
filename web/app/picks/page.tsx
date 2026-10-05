import type { Metadata } from "next";
import Link from "next/link";
import { getGamesForDate, listGameDates } from "@/lib/data";
import { clockET, dateLabel, line, monthLabel, pct } from "@/lib/format";
import { winnerPick } from "@/lib/games";
import { GradeChip } from "@/components/ui";

export const metadata: Metadata = { title: "Picks", description: "Every prediction, day by day, with results." };

const RECENT_DAYS = 10;

export default function PicksPage() {
  const dates = listGameDates();
  const recent = dates.slice(-RECENT_DAYS).reverse();
  const older = dates.slice(0, -RECENT_DAYS);
  const months = [...new Set(older.map((d) => d.slice(0, 7)))].sort().reverse();

  return (
    <div>
      <h1 className="text-2xl font-bold tracking-tight">Picks</h1>
      <p className="mt-2 max-w-2xl text-sm leading-6 text-muted">
        Every prediction the model has made, newest day first. Games marked &quot;Replay&quot; were predicted after the fact by a model trained only
        on earlier seasons.
      </p>

      {recent.length === 0 && <p className="mt-8 rounded-2xl border border-dashed border-line p-8 text-center text-muted">No predictions have been published yet.</p>}

      {recent.map((date) => {
        const games = [...(getGamesForDate(date)?.games ?? [])].sort((a, b) => a.tipoff.localeCompare(b.tipoff));
        return (
          <section key={date} aria-labelledby={`d${date}`} className="mt-8">
            <h2 id={`d${date}`} className="mb-3 text-lg font-bold tracking-[-0.01em]">
              <Link prefetch={false} href={`/day/${date}`} className="hover:underline">
                {dateLabel(date, { year: true })}
              </Link>
            </h2>
            <div className="overflow-x-auto rounded-xl border border-line bg-surface">
              <table className="tnum w-full min-w-[44rem] text-left text-sm">
                <thead className="bg-surface-2 text-xs uppercase tracking-wide text-muted">
                  <tr>
                    <th scope="col" className="px-3 py-2 font-medium">Game</th>
                    <th scope="col" className="px-3 py-2 font-medium">Winner</th>
                    <th scope="col" className="px-3 py-2 font-medium">Spread</th>
                    <th scope="col" className="px-3 py-2 font-medium">Total</th>
                    <th scope="col" className="px-3 py-2 font-medium">Final</th>
                  </tr>
                </thead>
                <tbody>
                  {games.map((g) => {
                    const p = g.prediction;
                    const w = winnerPick(g);
                    const gr = g.result?.grades;
                    return (
                      <tr key={g.id} className="border-t border-line align-top">
                        <th scope="row" className="px-3 py-2.5 font-medium">
                          <Link prefetch={false} href={`/games/${g.id}`} className="hover:underline">
                            {g.away} @ {g.home}
                          </Link>
                          <div className="text-xs font-normal text-muted">
                            {clockET(g.tipoff)}
                            {p?.backfill && " · Replay"}
                          </div>
                        </th>
                        {p && w ? (
                          <>
                            <td className="px-3 py-2.5">
                              <div className="font-semibold">{w.team}</div>
                              <div className="text-xs text-muted">{pct(w.prob)}</div>
                              <GradeChip grade={gr?.winner} className="mt-1" />
                            </td>
                            <td className="px-3 py-2.5">
                              {p.spread ? (
                                <>
                                  <div className="font-semibold">
                                    {p.spread.pick} {line(p.spread.line)}
                                  </div>
                                  <div className="text-xs text-muted">{pct(p.spread.prob)}</div>
                                  <GradeChip grade={gr?.spread} className="mt-1" />
                                </>
                              ) : (
                                <span className="text-muted">-</span>
                              )}
                            </td>
                            <td className="px-3 py-2.5">
                              {p.total ? (
                                <>
                                  <div className="font-semibold">
                                    {p.total.pick === "over" ? "Over" : "Under"} {p.total.line}
                                  </div>
                                  <div className="text-xs text-muted">{pct(p.total.prob)}</div>
                                  <GradeChip grade={gr?.total} className="mt-1" />
                                </>
                              ) : (
                                <span className="text-muted">-</span>
                              )}
                            </td>
                          </>
                        ) : (
                          <td colSpan={3} className="px-3 py-2.5 text-muted">
                            No prediction before tip-off
                          </td>
                        )}
                        <td className="px-3 py-2.5">
                          {g.result ? (
                            <span className="font-semibold">
                              {g.away} {g.result.score.away}, {g.home} {g.result.score.home}
                            </span>
                          ) : (
                            <span className="text-muted">{g.status === "live" ? "Live" : "Upcoming"}</span>
                          )}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>
        );
      })}

      {months.length > 0 && (
        <section aria-labelledby="archive" className="mt-12">
          <h2 id="archive" className="mb-3 text-lg font-bold tracking-[-0.01em]">
            Earlier days
          </h2>
          {months.map((m) => (
            <div key={m} className="mb-4">
              <h3 className="mb-2 text-sm font-bold uppercase tracking-wide text-muted">{monthLabel(m)}</h3>
              <ul className="flex flex-wrap gap-2">
                {older
                  .filter((d) => d.startsWith(m))
                  .map((d) => (
                    <li key={d}>
                      <Link prefetch={false} href={`/day/${d}`} className="tnum press inline-flex min-h-11 items-center rounded-lg border border-line bg-surface px-3 text-sm text-muted hover:bg-surface-2 hover:text-fg">
                        {dateLabel(d)}
                      </Link>
                    </li>
                  ))}
              </ul>
            </div>
          ))}
        </section>
      )}
    </div>
  );
}
