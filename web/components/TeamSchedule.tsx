import Link from "next/link";
import type { Game, ScheduleGame } from "@/lib/types";
import { winnerPick } from "@/lib/games";
import { clockET, dateLabel, pct } from "@/lib/format";
import { team } from "@/lib/teams";
import { GradeChip, TeamBadge } from "./ui";

const STAGE: Record<string, string> = { playin: "Play-in", playoffs: "Playoffs" };

function Row({ code, g, doc }: { code: string; g: ScheduleGame; doc?: Game }) {
  const home = g.home === code;
  const opp = home ? g.away : g.home;
  const mine = g.score ? (home ? g.score.home : g.score.away) : null;
  const theirs = g.score ? (home ? g.score.away : g.score.home) : null;
  const won = mine != null && theirs != null ? mine > theirs : null;
  const pick = doc ? winnerPick(doc) : null;
  const grade = doc?.result?.grades?.winner;

  return (
    <li className="flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-line px-3 py-2.5 first:border-t-0">
      <div className="tnum w-24 shrink-0 text-sm text-muted">{dateLabel(g.date)}</div>
      <div className="flex min-w-0 flex-1 items-center gap-2">
        <span className="w-5 text-xs text-muted">{home ? "vs" : "@"}</span>
        <TeamBadge code={opp} size="sm" />
        <Link prefetch={false} href={`/teams/${opp}`} className="truncate font-medium hover:underline">
          {team(opp).nick}
        </Link>
        {STAGE[g.seasonType] && <span className="rounded-full bg-brand-red-soft px-2 py-0.5 text-xs font-medium text-brand-red">{STAGE[g.seasonType]}</span>}
      </div>
      <div className="tnum flex items-center gap-2 text-sm">
        {won != null ? (
          <span className={`font-semibold ${won ? "text-hit" : "text-miss"}`}>
            {won ? "W" : "L"} {mine}-{theirs}
          </span>
        ) : (
          <span className="text-muted">{clockET(g.tipoff)}</span>
        )}
        {pick && (
          <span className="text-xs text-muted">
            Pick {pick.team} {pct(pick.prob)}
          </span>
        )}
        <GradeChip grade={grade} compact />
        {doc && (
          <Link prefetch={false} href={`/games/${g.id}`} className="text-xs font-medium text-accent hover:underline">
            Details<span className="sr-only"> for {g.away} at {g.home}</span>
          </Link>
        )}
      </div>
    </li>
  );
}

/** Recent results and upcoming games for one team, with our pick and grade where a prediction was published. */
export function TeamSchedule({ code, games, published }: { code: string; games: ScheduleGame[]; published: Map<string, Game> }) {
  const mine = games.filter((g) => g.home === code || g.away === code);
  const played = mine.filter((g) => g.status === "final").slice(-10).reverse();
  const upcoming = mine.filter((g) => g.status !== "final").slice(0, 10);
  const box = "overflow-hidden rounded-xl border border-line bg-surface";
  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-6 md:grid-cols-2">
      <section aria-labelledby="results">
        <h3 id="results" className="mb-2 text-sm font-bold uppercase tracking-wide text-muted">
          Recent results
        </h3>
        {played.length ? (
          <ul className={box}>
            {played.map((g) => (
              <Row key={g.id} code={code} g={g} doc={published.get(g.id)} />
            ))}
          </ul>
        ) : (
          <p className="rounded-xl border border-dashed border-line p-4 text-sm text-muted">No games played yet this season.</p>
        )}
      </section>
      <section aria-labelledby="upcoming">
        <h3 id="upcoming" className="mb-2 text-sm font-bold uppercase tracking-wide text-muted">
          Upcoming
        </h3>
        {upcoming.length ? (
          <ul className={box}>
            {upcoming.map((g) => (
              <Row key={g.id} code={code} g={g} doc={published.get(g.id)} />
            ))}
          </ul>
        ) : (
          <p className="rounded-xl border border-dashed border-line p-4 text-sm text-muted">No upcoming games on the schedule.</p>
        )}
      </section>
    </div>
  );
}
