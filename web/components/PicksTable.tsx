import Link from "next/link";
import type { Game } from "@/lib/types";
import { clockET, dateLabel, line, pct } from "@/lib/format";
import { winnerPick } from "@/lib/games";
import { GradeChip } from "./ui";

/** A compact table of games with the model's three picks and the result, for windows too long to show as cards. */
export function PicksTable({ games, byDate = false }: { games: Game[]; byDate?: boolean }) {
  return (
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
          {games.map((g, i) => {
            const p = g.prediction;
            const w = winnerPick(g);
            const gr = g.result?.grades;
            const date = g.id.slice(0, 10);
            const newDay = byDate && (i === 0 || games[i - 1].id.slice(0, 10) !== date);
            return [
              newDay && (
                <tr key={`h${date}`} className="border-t border-line bg-surface-2">
                  <th colSpan={5} scope="colgroup" className="px-3 py-1.5 text-left text-xs font-bold uppercase tracking-wide text-muted">
                    <Link prefetch={false} href={`/day/${date}`} className="hover:underline">
                      {dateLabel(date, { year: true })}
                    </Link>
                  </th>
                </tr>
              ),
              (
              <tr key={g.id} className="border-t border-line align-top">
                <th scope="row" className="px-3 py-2.5 font-medium">
                  <Link prefetch={false} href={`/games/${g.id}`} className="hover:underline">
                    {g.away} @ {g.home}
                  </Link>
                  <div className="text-xs font-normal text-muted">
                    {clockET(g.tipoff)}
                    {g.seasonType === "playoffs" && " · Playoffs"}
                    {g.seasonType === "playin" && " · Play-in"}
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
              ),
            ];
          })}
        </tbody>
      </table>
    </div>
  );
}
