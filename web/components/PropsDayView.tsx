import { notFound } from "next/navigation";
import { getGamesForDate, getProps, getSchedule, listGameDates } from "@/lib/data";
import { dateLabel } from "@/lib/format";
import { DateStrip } from "./DateStrip";
import { PropsBrowser, type PropsGame } from "./PropsBrowser";

export function PropsDayView({ date }: { date: string }) {
  const doc = getGamesForDate(date);
  if (!doc) notFound();

  const published = listGameDates(doc.season);
  const scheduled = [...new Set((getSchedule(doc.season)?.games ?? []).map((g) => g.date))];

  const games: PropsGame[] = [...doc.games]
    .sort((a, b) => a.tipoff.localeCompare(b.tipoff) || a.id.localeCompare(b.id))
    .flatMap((g) => {
      const p = getProps(g.id);
      return p && p.props.length ? [{ id: g.id, away: g.away, home: g.home, tipoff: g.tipoff, status: g.status, doc: p }] : [];
    });

  const all = games.flatMap((g) => g.doc.props);
  const graded = all.filter((p) => p.grade === "hit" || p.grade === "miss");
  const hits = graded.filter((p) => p.grade === "hit").length;
  const voids = all.filter((p) => p.grade === "void").length;
  const withLines = all.filter((p) => p.line != null).length;
  const replay = games.some((g) => g.doc.backfill);
  const rookies = all.some((p) => p.basis === "position average");

  const tiles: [string, string][] = [
    ["Props", String(all.length)],
    ["With a DraftKings line", String(withLines)],
    ["Graded", graded.length ? `${hits} reached, ${graded.length - hits} missed${voids ? `, ${voids} void` : ""}` : "None yet"],
    ["Reach rate", graded.length ? `${Math.round((hits / graded.length) * 100)}%` : "-"],
  ];

  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-6">
      <DateStrip current={date} published={published} scheduled={scheduled} basePath="/props" />
      <div>
        <h1 className="text-2xl font-bold tracking-tight">Player props for {dateLabel(date, { year: true })}</h1>
        <p className="mt-2 max-w-2xl text-sm leading-6 text-muted">
          Expected stat lines for key players (minutes, points, rebounds, assists and their total), assuming they play. Projections are refreshed until tip-off
          and then locked.
        </p>
      </div>

      {all.length > 0 && (
        <dl className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          {tiles.map(([k, v]) => (
            <div key={k} className="rounded-xl border border-line bg-surface p-3">
              <dt className="text-xs uppercase tracking-wide text-muted">{k}</dt>
              <dd className="tnum mt-1 text-lg font-semibold">{v}</dd>
            </div>
          ))}
        </dl>
      )}

      <details className="group rounded-xl border border-line bg-surface">
        <summary className="press flex min-h-11 cursor-pointer list-none items-center gap-2 rounded-xl px-4 py-2 text-sm font-semibold hover:bg-surface-2 [&::-webkit-details-marker]:hidden">
          <svg viewBox="0 0 24 24" className="size-4 shrink-0 text-muted transition-transform group-open:rotate-90" fill="none" stroke="currentColor" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
            <path d="M9 6l6 6-6 6" />
          </svg>
          How to read this
        </summary>
        <dl className="grid gap-3 border-t border-line px-4 py-4 text-sm leading-6 text-muted">
          <div>
            <dt className="font-semibold text-fg">The number</dt>
            <dd>The model&apos;s projection for that stat. PRA is points plus rebounds plus assists.</dd>
          </div>
          <div>
            <dt className="font-semibold text-fg">DraftKings line</dt>
            <dd>
              The over/under DraftKings posted for that player and stat (via ESPN), shown under the projection when there is one. A line is the sportsbook&apos;s own
              forecast, set so the over and under are about equally likely, so it is a tougher yardstick than a player&apos;s average. The model never sees it. Not
              every prop has one.
            </dd>
          </div>
          <div>
            <dt className="font-semibold text-fg">Reached or missed</dt>
            <dd>
              Filled in after the game: a projection is reached when the player&apos;s actual is equal to or higher than it, and missed when he falls short. A player who
              doesn&apos;t play is void. Because a projection is an expected value and big games are rarer than quiet ones, over many games players reach theirs a bit less than
              half the time. There are no over/under picks here.
            </dd>
          </div>
          {rookies && (
            <div>
              <dt className="font-semibold text-fg">Position average</dt>
              <dd>Rookies and new players with no usable history are shown at the average for their position (guard, forward or center) and graded the same way.</dd>
            </div>
          )}
        </dl>
      </details>

      {replay && (
        <p className="rounded-xl bg-surface-2 p-3 text-sm leading-6 text-muted">
          <strong className="text-fg">Replay.</strong> These games were played before projections existed. The projections were made afterward by a model trained only on
          earlier seasons, using what was known before each game: a fair test, not a live record.
        </p>
      )}

      {games.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-line p-10 text-center text-muted">
          No player props for this day yet. They appear once the day&apos;s games are projected, and are locked at tip-off.
        </div>
      ) : (
        <PropsBrowser games={games} />
      )}
    </div>
  );
}
