import Link from "next/link";
import { DayView } from "@/components/DayView";
import { IntroTrigger } from "@/components/IntroTrigger";
import { TeamBadge } from "@/components/ui";
import { currentSeason, getFocusDate, getModel, getNextScheduled, getSeasons, listGameDates } from "@/lib/data";
import { pct, tipoffET } from "@/lib/format";
import { SITE_TAGLINE } from "@/lib/site";
import { teamName } from "@/lib/teams";

export default function Home() {
  const focus = getFocusDate();
  if (focus) return <DayView date={focus} hero />;

  // Before the season (or before the first pipeline run) there is nothing to grade: say so, and show what is coming.
  const next = getNextScheduled();
  const bt = getModel()?.backtest;
  const cur = currentSeason();
  const past = (getSeasons()?.seasons ?? []).filter((x) => x.season !== cur && listGameDates(x.season).length > 0);
  return (
    <div className="grid gap-6">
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

      {past.length > 0 && (
        <section aria-labelledby="past" className="rounded-2xl border border-line bg-surface p-5">
          <h2 id="past" className="text-lg font-bold tracking-[-0.01em]">
            Browse last season
          </h2>
          <p className="mt-1 text-sm text-muted">
            Every {past[0].label} game with the model&apos;s replayed picks: predicted after the fact by a model trained only on earlier seasons, and labeled as
            replays. Switch between a day, a few days, a week, a month or the whole season.
          </p>
          <div className="mt-3 flex flex-wrap gap-2">
            {past.map((x) => (
              <Link key={x.season} prefetch={false} href={`/picks/${x.season}`} className="press inline-flex min-h-11 items-center rounded-lg bg-accent px-4 text-sm font-semibold text-accent-fg hover:opacity-90">
                Picks, {x.label}
              </Link>
            ))}
            {past.map((x) => (
              <Link key={`s${x.season}`} prefetch={false} href={`/standings/${x.season}`} className="press inline-flex min-h-11 items-center rounded-lg border border-line bg-surface px-4 text-sm font-medium hover:bg-surface-2">
                Standings, {x.label}
              </Link>
            ))}
          </div>
        </section>
      )}

      <section aria-labelledby="soon" className="rounded-2xl border border-line bg-surface p-5 shadow-[var(--shadow)]">
        <h2 id="soon" className="text-lg font-bold tracking-[-0.01em]">
          {next ? "The season starts soon" : "No predictions yet"}
        </h2>
        {next ? (
          <>
            <p className="mt-1 text-sm text-muted">The first game on the schedule is below. Predictions appear here a day ahead and lock at tip-off.</p>
            <div className="mt-4 flex flex-wrap items-center gap-4">
              <div className="flex items-center -space-x-2">
                <TeamBadge code={next.away} size="lg" />
                <TeamBadge code={next.home} size="lg" />
              </div>
              <div>
                <div className="font-semibold">
                  {teamName(next.away)} at {teamName(next.home)}
                </div>
                <time dateTime={next.tipoff} className="tnum text-sm text-muted">
                  {tipoffET(next.tipoff)}
                </time>
              </div>
            </div>
          </>
        ) : (
          <p className="mt-1 text-sm text-muted">Check back once the first games are on the schedule.</p>
        )}
      </section>
    </div>
  );
}
