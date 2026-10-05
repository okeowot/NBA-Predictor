import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { getAllGames, getSchedule, getStandings, getTeams } from "@/lib/data";
import { ordinal, signed, tallyText } from "@/lib/format";
import { TEAMS, team, teamName } from "@/lib/teams";
import type { Game, TeamLeader, TeamSeason } from "@/lib/types";
import { FollowButton } from "@/components/FollowButton";
import { TeamSchedule } from "@/components/TeamSchedule";
import { GradeChip, SectionTitle, TeamBadge } from "@/components/ui";

export const dynamicParams = false;

export function generateStaticParams() {
  return Object.keys(TEAMS).map((code) => ({ code }));
}

export async function generateMetadata({ params }: { params: Promise<{ code: string }> }): Promise<Metadata> {
  const { code } = await params;
  const t = TEAMS[code];
  return t ? { title: `${t.city} ${t.nick}`, description: `${t.city} ${t.nick} ratings, schedule and our predictions.` } : {};
}

function rankTone(rank: number | undefined): string {
  if (rank == null) return "bg-surface-2 text-muted";
  return rank <= 8 ? "bg-hit-soft text-hit" : rank >= 23 ? "bg-miss-soft text-miss" : "bg-surface-2 text-muted";
}

function StatCard({ label, value, rank, note }: { label: string; value: string; rank?: number; note?: string }) {
  return (
    <div className="flex flex-col gap-1 rounded-xl border border-line bg-surface p-4">
      <div className="text-xs font-medium uppercase tracking-wide text-muted">{label}</div>
      <div className="tnum text-2xl font-bold tracking-tight">{value}</div>
      {rank != null && <span className={`tnum w-fit rounded-full px-2 py-0.5 text-xs font-semibold ${rankTone(rank)}`}>{ordinal(rank)} of 30</span>}
      {note && <div className="tnum text-xs text-muted">{note}</div>}
    </div>
  );
}

function Leaders({ title, list }: { title: string; list?: TeamLeader[] }) {
  return (
    <div className="rounded-xl border border-line bg-surface p-4">
      <h3 className="text-xs font-medium uppercase tracking-wide text-muted">{title}</h3>
      {list && list.length ? (
        <ol className="tnum mt-2 grid gap-1.5 text-sm">
          {list.map((l, i) => (
            <li key={l.playerId} className="flex items-baseline justify-between gap-3">
              <span className={i === 0 ? "font-semibold" : ""}>{l.player}</span>
              <span className={i === 0 ? "font-semibold" : "text-muted"}>{l.value.toFixed(1)}</span>
            </li>
          ))}
        </ol>
      ) : (
        <p className="mt-2 text-sm text-muted">No data yet.</p>
      )}
    </div>
  );
}

const pct1 = (v: number) => `${(v * 100).toFixed(1)}%`;

function FactorsTable({ s }: { s: TeamSeason }) {
  const rows: { label: string; off: string; offRank?: number; def: string; defRank?: number }[] = [
    { label: "Shooting (effective FG%)", off: pct1(s.efg), offRank: s.ranks.efg, def: pct1(s.d_efg), defRank: s.ranks.d_efg },
    { label: "Turnovers (per play)", off: pct1(s.tov), offRank: s.ranks.tov, def: pct1(s.d_tov), defRank: s.ranks.d_tov },
    { label: "Offensive rebounding", off: pct1(s.orb), offRank: s.ranks.orb, def: pct1(s.d_orb), defRank: s.ranks.d_orb },
    { label: "Free-throw rate", off: s.ftr.toFixed(3), offRank: s.ranks.ftr, def: s.d_ftr.toFixed(3), defRank: s.ranks.d_ftr },
    { label: "3-point %", off: pct1(s.fg3p), offRank: s.ranks.fg3p, def: pct1(s.d_fg3p), defRank: s.ranks.d_fg3p },
    { label: "3-point attempt rate", off: pct1(s.fg3r), def: pct1(s.d_fg3r) },
  ];
  const cell = (v: string, r?: number) => (
    <td className="px-3 py-2 text-right">
      <span className="font-semibold">{v}</span>
      {r != null && <span className={`ml-2 rounded-full px-1.5 py-0.5 text-xs ${rankTone(r)}`}>{ordinal(r)}</span>}
    </td>
  );
  return (
    <div className="overflow-x-auto rounded-xl border border-line bg-surface">
      <table className="tnum w-full min-w-[30rem] text-left text-sm">
        <thead className="bg-surface-2 text-xs uppercase tracking-wide text-muted">
          <tr>
            <th scope="col" className="px-3 py-2 font-medium">Four factors and threes</th>
            <th scope="col" className="px-3 py-2 text-right font-medium">Offense</th>
            <th scope="col" className="px-3 py-2 text-right font-medium">Defense (allowed)</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.label} className="border-t border-line">
              <th scope="row" className="px-3 py-2 font-medium">{r.label}</th>
              {cell(r.off, r.offRank)}
              {cell(r.def, r.defRank)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default async function TeamPage({ params }: { params: Promise<{ code: string }> }) {
  const { code } = await params;
  if (!TEAMS[code]) notFound();
  const t = team(code);
  const season = getTeams();
  const s = season?.teams[code];
  const standingsDoc = getStandings();
  const standing = standingsDoc?.teams.find((x) => x.team === code);
  const standingsSeason = standingsDoc?.season ?? null;
  const schedule = getSchedule();
  const published = new Map<string, Game>(getAllGames().map((g) => [g.id, g]));

  // How the model has done on this team's games this season (live and replayed picks).
  const mine = [...published.values()].filter((g) => (g.home === code || g.away === code) && g.result?.grades && g.seasonType === "regular");
  const wins = mine.reduce((a, g) => a + (g.result!.grades!.winner === "hit" ? 1 : 0), 0);
  const losses = mine.reduce((a, g) => a + (g.result!.grades!.winner === "miss" ? 1 : 0), 0);

  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-2">
      <p className="text-sm text-muted">
        <Link prefetch={false} href="/teams" className="hover:underline">← All teams</Link>
      </p>
      <header className="mt-2 flex flex-wrap items-center gap-4">
        <TeamBadge code={code} size="xl" />
        <div className="min-w-0 flex-1">
          <h1 className="text-3xl font-bold tracking-tight">{teamName(code)}</h1>
          <p className="tnum text-sm text-muted">
            {t.conf}ern Conference, {t.div} Division
            {standing && ` · ${standing.w}-${standing.l}`}
          </p>
        </div>
        <FollowButton code={code} name={teamName(code)} />
      </header>

      {s ? (
        <>
          <SectionTitle>
            Ratings, {season!.season - 1}-{String(season!.season).slice(2)}
          </SectionTitle>
          {standingsSeason != null && season!.season < standingsSeason && (
            <p className="-mt-1 mb-3 text-sm text-muted">
              These are last season&apos;s ratings. The {standingsSeason - 1}-{String(standingsSeason).slice(2)} season hasn&apos;t started; this section
              switches to the new season once games have been played.
            </p>
          )}
          <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
            <StatCard label="Net rating" value={signed(s.net)} rank={s.ranks.net} note={`${s.w}-${s.l} in ${s.gp} games`} />
            <StatCard label="Offensive rating" value={s.ortg.toFixed(1)} rank={s.ranks.ortg} note="points per 100 possessions" />
            <StatCard label="Defensive rating" value={s.drtg.toFixed(1)} rank={s.ranks.drtg} note="allowed per 100 possessions" />
            <StatCard label="Pace" value={s.pace.toFixed(1)} note="possessions per game" />
          </div>
          <div className="mt-4">
            <FactorsTable s={s} />
          </div>

          <SectionTitle>
            Leaders per game, {season!.season - 1}-{String(season!.season).slice(2)}
          </SectionTitle>
          <div className="grid grid-cols-[minmax(0,1fr)] gap-3 sm:grid-cols-3">
            <Leaders title="Points" list={s.leaders.pts} />
            <Leaders title="Rebounds" list={s.leaders.reb} />
            <Leaders title="Assists" list={s.leaders.ast} />
          </div>
        </>
      ) : (
        <p className="mt-6 rounded-2xl bg-surface-2 p-4 text-muted">Season stats aren&apos;t published yet.</p>
      )}

      <SectionTitle>Schedule and our picks</SectionTitle>
      {schedule ? (
        <TeamSchedule code={code} games={schedule.games} published={published} />
      ) : (
        <p className="text-muted">The schedule isn&apos;t published yet.</p>
      )}
      {mine.length > 0 && (
        <p className="tnum mt-4 flex flex-wrap items-center gap-2 text-sm text-muted">
          Model winner picks on {t.nick} games: <span className="font-semibold text-fg">{tallyText({ hit: wins, miss: losses, push: 0 })}</span>
          <GradeChip grade="neutral" label={`${((wins / Math.max(wins + losses, 1)) * 100).toFixed(0)}%`} />
        </p>
      )}
    </div>
  );
}
