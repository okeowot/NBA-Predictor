import Link from "next/link";
import { currentSeason, getSeasons, getStandings } from "@/lib/data";
import { team } from "@/lib/teams";
import { TeamBadge } from "./ui";
import { SeasonToggle } from "./SeasonToggle";

type Row = { team: string; w: number; l: number; pf: number; pa: number };

function Conference({ name, rows, started }: { name: "East" | "West"; rows: Row[]; started: boolean }) {
  // Before the first game every team is 0-0, so list them alphabetically and don't number seeds.
  const sorted = [...rows].sort((a, b) => {
    if (!started) return team(a.team).nick.localeCompare(team(b.team).nick);
    const pa = a.w / Math.max(a.w + a.l, 1);
    const pb = b.w / Math.max(b.w + b.l, 1);
    return pb - pa || b.pf - b.pa - (a.pf - a.pa);
  });
  const lead = sorted[0];
  return (
    <section aria-labelledby={`c-${name}`} className="overflow-hidden rounded-xl border border-line bg-surface">
      <h2 id={`c-${name}`} className="bg-surface-2 px-4 py-2 text-sm font-bold">
        {name}ern Conference
      </h2>
      <div className="overflow-x-auto">
        <table className="tnum w-full min-w-[26rem] text-left text-sm">
          <thead className="text-xs uppercase tracking-wide text-muted">
            <tr>
              <th scope="col" className="w-8 py-2 pl-4 pr-1 font-medium">#</th>
              <th scope="col" className="px-2 py-2 font-medium">Team</th>
              <th scope="col" className="px-2 py-2 text-right font-medium">W</th>
              <th scope="col" className="px-2 py-2 text-right font-medium">L</th>
              <th scope="col" className="px-2 py-2 text-right font-medium">Pct</th>
              <th scope="col" className="px-2 py-2 text-right font-medium">GB</th>
              <th scope="col" className="px-4 py-2 text-right font-medium">Diff</th>
            </tr>
          </thead>
          <tbody>
            {sorted.map((r, i) => {
              const gp = r.w + r.l;
              const gb = lead ? (lead.w - r.w + (r.l - lead.l)) / 2 : 0;
              const diff = gp ? (r.pf - r.pa) / gp : 0;
              // Seeds 7-10 play in; the cut line under 6 and under 10 is drawn so the format is visible.
              const cut = started && (i === 5 || i === 9) ? "border-b-2 border-b-line" : "";
              return (
                <tr key={r.team} className={`border-t border-line ${cut}`}>
                  <td className="py-2 pl-4 pr-1 text-muted">{started ? i + 1 : "-"}</td>
                  <th scope="row" className="px-2 py-2 font-medium">
                    <Link prefetch={false} href={`/teams/${r.team}`} className="flex items-center gap-2 hover:underline">
                      <TeamBadge code={r.team} size="sm" />
                      {team(r.team).nick}
                    </Link>
                  </th>
                  <td className="px-2 py-2 text-right">{r.w}</td>
                  <td className="px-2 py-2 text-right">{r.l}</td>
                  <td className="px-2 py-2 text-right">{gp ? (r.w / gp).toFixed(3).replace(/^0/, "") : "-"}</td>
                  <td className="px-2 py-2 text-right">{!started || i === 0 ? "-" : gb.toFixed(1)}</td>
                  <td className="px-4 py-2 text-right">{diff > 0 ? `+${diff.toFixed(1)}` : diff.toFixed(1)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}

export function StandingsView({ season }: { season: number }) {
  const s = getStandings(season);
  const seasons = getSeasons();
  const cur = currentSeason();
  const started = (s?.teams ?? []).some((t) => t.w + t.l > 0);
  const rows = (conf: "East" | "West"): Row[] => {
    const have = new Map((s?.teams ?? []).filter((t) => t.conference === conf).map((t) => [t.team, t]));
    return [...have.values()];
  };

  return (
    <div>
      <h1 className="text-2xl font-bold tracking-tight">Standings{s ? `, ${s.season - 1}-${String(s.season).slice(2)}` : ""}</h1>
      {seasons && (
        <div className="mt-3">
          <SeasonToggle seasons={seasons.seasons} current={season} hrefFor={(x) => (x === cur ? "/standings" : `/standings/${x}`)} />
        </div>
      )}
      <p className="mt-2 max-w-2xl text-sm leading-6 text-muted">
        Regular-season results from completed games{season !== cur ? " (final standings)" : ""}. The top six in each conference make the playoffs; seventh through tenth play in for the last two
        spots (the lines mark the cuts). Diff is average point margin per game.
      </p>

      {!s || s.teams.length === 0 ? (
        <p className="mt-6 rounded-2xl border border-dashed border-line p-8 text-center text-muted">Standings aren&apos;t published yet.</p>
      ) : (
        <>
          {!started && (
            <p role="note" className="mt-4 rounded-xl border border-line bg-surface-2 px-4 py-3 text-sm text-muted">
              The {s.season - 1}-{String(s.season).slice(2)} season hasn&apos;t started, so every team is 0-0. These standings fill in after the first games.
            </p>
          )}
          <div className="mt-6 grid grid-cols-[minmax(0,1fr)] gap-6 lg:grid-cols-2">
            <Conference name="East" rows={rows("East")} started={started} />
            <Conference name="West" rows={rows("West")} started={started} />
          </div>
        </>
      )}
    </div>
  );
}
