import Link from "next/link";
import { notFound } from "next/navigation";
import { getGamesForDate, getModel, getRecord, getSchedule, listGameDates } from "@/lib/data";
import { dateLabel, pct } from "@/lib/format";
import { emptyTallies } from "@/lib/games";
import type { Game, Tallies } from "@/lib/types";
import { DateStrip } from "./DateStrip";
import { GameCard } from "./GameCard";
import { GamesBrowser } from "./GamesBrowser";
import { IntroTrigger } from "./IntroTrigger";
import { RecordTiles } from "./RecordTiles";
import { SITE_TAGLINE } from "@/lib/site";

function tallyDay(games: Game[]): Tallies {
  const t = emptyTallies();
  for (const g of games) {
    const gr = g.result?.grades;
    if (!gr) continue;
    for (const k of ["winner", "spread", "total"] as const) if (gr[k]) t[k][gr[k]!] += 1;
  }
  return t;
}

export function DayView({ date, hero = false }: { date: string; hero?: boolean }) {
  const doc = getGamesForDate(date);
  if (!doc) notFound();

  // Everything on the page belongs to the date's own season (a replayed 2025-26 day is not shown beside 2026-27 dates).
  const record = getRecord(doc.season);
  const model = getModel();
  const published = listGameDates(doc.season);
  const seasonSchedule = getSchedule(doc.season);
  const scheduled = [...new Set((seasonSchedule?.games ?? []).map((g) => g.date))];

  const games = [...doc.games].sort((a, b) => a.tipoff.localeCompare(b.tipoff) || a.id.localeCompare(b.id));
  const next = games.find((g) => g.status === "scheduled" && g.prediction);
  const finals = games.filter((g) => g.status === "final").length;
  const allFinal = finals === games.length;
  const bt = model?.backtest;

  // The first two weeks of a regular season lean on last season's ratings: totals run low and picks differ from the book more.
  const regular = (seasonSchedule?.games ?? []).filter((g) => g.seasonType === "regular").map((g) => g.date).sort();
  const opener = regular[0];
  const early = opener != null && date >= opener && (Date.parse(date) - Date.parse(opener)) / 86_400_000 < 14;

  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-6">
      {hero && (
        <section className="grid gap-4 pt-2">
          <h1 className="max-w-3xl text-3xl font-bold leading-tight tracking-tight sm:text-4xl">{SITE_TAGLINE}.</h1>
          <p className="max-w-2xl text-base leading-7 text-muted">
            Every game gets a win probability, a projected score, and spread and total picks before tip-off, plus projections for key players. Each
            one is graded against the final score.
            {bt?.bookWinnerAccuracy != null && (
              <>
                {" "}
                Over {bt.seasons.replace("-", " to ")} of testing, the model picked {pct(bt.winnerAccuracy, 1)} of winners; the sportsbook picked{" "}
                {pct(bt.bookWinnerAccuracy, 1)} on the games it has lines for. It has no edge on spreads or totals, so read it as analysis, not betting advice.
              </>
            )}
          </p>
          <div className="flex flex-wrap gap-2">
            <IntroTrigger className="press min-h-11 rounded-lg bg-accent px-4 text-sm font-semibold text-accent-fg hover:opacity-90" />
            <Link prefetch={false} href="/model" className="press inline-flex min-h-11 items-center rounded-lg border border-line bg-surface px-4 text-sm font-medium hover:bg-surface-2">
              See the record
            </Link>
          </div>
        </section>
      )}

      <DateStrip current={date} published={published} scheduled={scheduled} />

      {early && (
        <p role="note" className="rounded-xl border border-line bg-push-soft px-4 py-3 text-sm leading-6 text-push">
          <strong>Early-season note.</strong> In the first two weeks the model leans on last season&apos;s ratings, so over/under projections run low and
          picks can differ from the sportsbook more than usual. It settles as teams play.
        </p>
      )}

      {!hero && <h1 className="text-2xl font-bold tracking-tight">{dateLabel(date, { year: true })}</h1>}
      {hero && <h2 className="-mb-2 text-xl font-bold tracking-tight">{dateLabel(date, { year: true })}</h2>}

      <RecordTiles
        title={`${allFinal ? "Day's results" : "Today so far"}`}
        subtitle={`${finals} of ${games.length} games final`}
        day={tallyDay(games)}
        season={record?.overall ?? null}
      />
      {record && record.backfilledGames > 0 && (
        <p className="-mt-3 text-xs text-muted">
          {record.backfilledGames} games in the record are replays: predicted after the fact by a model trained only on earlier seasons and labeled
          &quot;Replay&quot;. Live predictions start from the first day the pipeline ran.
        </p>
      )}

      {next && (
        <section aria-labelledby="next-tipoff">
          <h2 id="next-tipoff" className="mb-3 text-lg font-bold tracking-[-0.01em]">
            Next tip-off
          </h2>
          <GameCard game={next} />
        </section>
      )}

      <section aria-labelledby="all-games">
        <h2 id="all-games" className="mb-3 text-lg font-bold tracking-[-0.01em]">
          {games.length} {games.length === 1 ? "game" : "games"}
        </h2>
        <GamesBrowser games={games} />
      </section>
    </div>
  );
}
