import Link from "next/link";
import { notFound } from "next/navigation";
import { getGamesForDate, getRecord, getSeasons, listGameDates } from "@/lib/data";
import { dateLabel } from "@/lib/format";
import { tallyGames } from "@/lib/games";
import { buildWindows, CARD_VIEWS, VIEWS, windowFor, windowLabel, type View } from "@/lib/windows";
import { GameCard } from "./GameCard";
import { PicksTable } from "./PicksTable";
import { RecordTiles } from "./RecordTiles";
import { SeasonToggle } from "./SeasonToggle";

const href = (season: number, view: View, start: string) => `/picks/${season}/${view}/${start}`;

/** Browse one season's games in a time window: a day, 2 days, 3 days, a week, a month or the whole season. Short windows show
 *  full game cards; longer ones show a compact table so a month or a whole season stays readable. */
export function BrowseView({ season, view, start }: { season: number; view: View; start: string }) {
  const seasons = getSeasons();
  const info = seasons?.seasons.find((s) => s.season === season);
  const dates = listGameDates(season);
  if (!seasons || !info) notFound();

  const wins = buildWindows(dates, view);
  const i = wins.findIndex((w) => w.start === start);
  if (dates.length && i < 0) notFound();
  const win = wins[i];

  const toggle = <SeasonToggle seasons={seasons.seasons} current={season} hrefFor={(s) => `/picks/${s}`} />;
  if (!win) {
    return (
      <div className="grid gap-4">
        <h1 className="text-2xl font-bold tracking-tight">Picks</h1>
        {toggle}
        <p className="rounded-2xl border border-dashed border-line p-8 text-center text-muted">
          No games have been published for {info.label} yet. They appear a day ahead of tip-off.
        </p>
      </div>
    );
  }

  const games = win.dates.flatMap((d) => (getGamesForDate(d)?.games ?? []).sort((a, b) => a.tipoff.localeCompare(b.tipoff) || a.id.localeCompare(b.id)));
  const record = getRecord(season);
  const prev = wins[i - 1];
  const next = wins[i + 1];
  const replays = games.filter((g) => g.prediction?.backfill).length;
  const finals = games.filter((g) => g.status === "final").length;
  const nav = "press tnum inline-flex min-h-11 min-w-11 items-center justify-center rounded-lg border border-line bg-surface px-3 text-sm font-medium hover:bg-surface-2";

  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-5">
      <h1 className="text-2xl font-bold tracking-tight">Picks</h1>
      {toggle}

      <nav aria-label="Time window" className="flex flex-wrap items-center gap-2">
        <span className="text-xs font-medium uppercase tracking-wide text-muted">View</span>
        <ul className="flex flex-wrap gap-1">
          {VIEWS.map((v) => {
            const target = windowFor(buildWindows(dates, v.id), win.dates[0]);
            const on = v.id === view;
            return (
              <li key={v.id}>
                <Link
                  prefetch={false}
                  href={target ? href(season, v.id, target.start) : "#"}
                  aria-current={on ? "true" : undefined}
                  className={`press inline-flex min-h-11 items-center rounded-full border px-4 text-sm font-medium ${
                    on ? "border-accent bg-accent text-accent-fg" : "border-line bg-surface text-muted hover:bg-surface-2 hover:text-fg"
                  }`}
                >
                  {v.label}
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0">
          <h2 className="text-lg font-bold tracking-[-0.01em]">{windowLabel(win, info.label)}</h2>
          <p className="tnum text-sm text-muted">
            {games.length} {games.length === 1 ? "game" : "games"} on {win.dates.length} {win.dates.length === 1 ? "day" : "days"}, {finals} final
          </p>
        </div>
        {view !== "season" && (
          <div className="flex items-center gap-2">
            {prev ? (
              <Link prefetch={false} href={href(season, view, prev.start)} className={nav} aria-label={`Earlier: ${windowLabel(prev, info.label)}`}>
                ‹ Earlier
              </Link>
            ) : (
              <span className={`${nav} opacity-40`} aria-hidden>
                ‹ Earlier
              </span>
            )}
            {next ? (
              <Link prefetch={false} href={href(season, view, next.start)} className={nav} aria-label={`Later: ${windowLabel(next, info.label)}`}>
                Later ›
              </Link>
            ) : (
              <span className={`${nav} opacity-40`} aria-hidden>
                Later ›
              </span>
            )}
          </div>
        )}
      </div>

      <RecordTiles title={`Record for this ${view === "season" ? "season" : "window"}`} subtitle={`${finals} of ${games.length} games final`} day={tallyGames(games)} season={view === "season" ? null : (record?.overall ?? null)} />
      {replays > 0 && (
        <p className="-mt-3 text-xs text-muted">
          {replays === games.length ? "Every game here is a replay" : `${replays} games here are replays`}: predicted after the fact by a model trained only on earlier seasons and labeled
          &quot;Replay&quot;. They are a fair test, not a live record.
        </p>
      )}

      {CARD_VIEWS.includes(view) ? (
        win.dates.map((d) => (
          <section key={d} aria-labelledby={`d${d}`}>
            <h3 id={`d${d}`} className="mb-3 text-base font-bold tracking-[-0.01em]">
              <Link prefetch={false} href={`/day/${d}`} className="hover:underline">
                {dateLabel(d, { year: true })}
              </Link>
            </h3>
            <div className="grid grid-cols-[minmax(0,1fr)] gap-4 md:grid-cols-2">
              {(getGamesForDate(d)?.games ?? []).map((g) => (
                <GameCard key={g.id} game={g} />
              ))}
            </div>
          </section>
        ))
      ) : (
        <PicksTable games={games} byDate />
      )}
    </div>
  );
}
