import Link from "next/link";
import type { PropRow, PropStat, PropsDoc } from "@/lib/types";
import { STAT_LABELS } from "@/lib/games";
import { teamName } from "@/lib/teams";
import { GradeChip, TeamBadge } from "./ui";

const ORDER: PropStat[] = ["min", "pts", "reb", "ast", "pra"];
const fmt = (v: number) => v.toFixed(1);

function Cell({ row }: { row?: PropRow }) {
  if (!row) return <td className="px-3 py-2 text-right text-muted">-</td>;
  return (
    <td className="px-3 py-2 text-right">
      <div className="font-semibold">{fmt(row.projection)}</div>
      {row.line != null && <div className="text-xs text-muted">DraftKings {fmt(row.line)}</div>}
      {row.grade && (
        <div className="mt-0.5 flex items-center justify-end gap-1 text-xs text-muted">
          {row.actual != null && <span>{fmt(row.actual)}</span>}
          <GradeChip grade={row.grade} compact />
        </div>
      )}
    </td>
  );
}

/** Projections for key players, one table per team. Each cell is the projection; once graded, the actual and a hit/miss mark. */
export function PropsTable({ doc, teams }: { doc: PropsDoc; teams: string[] }) {
  const stats = ORDER.filter((s) => doc.props.some((p) => p.stat === s));
  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-6">
      {teams.map((code) => {
        const rows = doc.props.filter((p) => p.team === code);
        if (!rows.length) return null;
        const players = [...new Map(rows.map((r) => [r.playerId, r])).values()];
        return (
          <div key={code}>
            <h3 className="mb-2 font-semibold">
              <Link prefetch={false} href={`/teams/${code}`} className="inline-flex items-center gap-2 hover:underline">
                <TeamBadge code={code} size="sm" />
                {teamName(code)}
              </Link>
            </h3>
            <div className="relative overflow-x-auto rounded-xl border border-line">
              <table className="tnum w-full min-w-[30rem] text-left text-sm">
                <thead className="bg-surface-2 text-xs uppercase tracking-wide text-muted">
                  <tr>
                    <th scope="col" className="px-3 py-2 font-medium">Player</th>
                    {stats.map((s) => (
                      <th key={s} scope="col" className="px-3 py-2 text-right font-medium">
                        {s === "pra" ? "PRA" : STAT_LABELS[s]}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {players.map((pl) => (
                    <tr key={pl.playerId} className="border-t border-line align-top">
                      <th scope="row" className="px-3 py-2 font-medium">
                        {pl.player} {pl.position && <span className="text-xs font-normal text-muted">{pl.position}</span>}
                        {rows.some((r) => r.playerId === pl.playerId && r.basis === "position average") && (
                          <div className="mt-0.5 text-xs font-normal text-muted">Rookie or new: position average</div>
                        )}
                      </th>
                      {stats.map((s) => (
                        <Cell key={s} row={rows.find((r) => r.playerId === pl.playerId && r.stat === s)} />
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        );
      })}
    </div>
  );
}
