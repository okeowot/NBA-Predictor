import { getGamesForDate, getModel, getRecord, listGameDates } from "@/lib/data";
import { SITE_NAME, SITE_TAGLINE } from "@/lib/site";

function pct(x: number | undefined | null) {
  return x == null ? "n/a" : `${(x * 100).toFixed(1)}%`;
}

export default function Home() {
  const dates = listGameDates();
  const latest = dates.length ? getGamesForDate(dates[dates.length - 1]) : null;
  const record = getRecord();
  const model = getModel();
  const graded = record ? record.overall.winner.hit + record.overall.winner.miss : 0;

  return (
    <div className="space-y-6">
      <section className="rounded-xl border border-line bg-surface p-6 shadow-[var(--shadow)]">
        <h1 className="text-3xl font-bold tracking-tight text-accent">{SITE_NAME}</h1>
        <p className="mt-1 text-muted">{SITE_TAGLINE}</p>
        <p className="mt-4 text-sm">
          {latest
            ? `Latest games: ${latest.date} (${latest.games.length} games).`
            : "The 2026-27 season has not started yet. Predictions appear here before each tip-off."}
        </p>
      </section>

      {model && (
        <section aria-labelledby="model" className="rounded-xl border border-line bg-surface p-6">
          <h2 id="model" className="text-lg font-semibold">
            The model
          </h2>
          <p className="mt-1 text-sm text-muted">
            Backtest {model.backtest.seasons}, {model.backtest.games.toLocaleString()} regular-season games: picks{" "}
            {pct(model.backtest.winnerAccuracy)} of winners, log loss {model.backtest.logLoss.toFixed(4)}.
          </p>
          {graded > 0 && record && (
            <p className="mt-2 text-sm tnum">
              {record.season} record, winners: {record.overall.winner.hit}-{record.overall.winner.miss}
            </p>
          )}
        </section>
      )}

      {latest && (
        <section aria-labelledby="games" className="rounded-xl border border-line bg-surface p-6">
          <h2 id="games" className="text-lg font-semibold">
            Games on {latest.date}
          </h2>
          <ul className="mt-3 space-y-1 text-sm">
            {latest.games.map((g) => (
              <li key={g.id} className="tnum">
                {g.away} at {g.home}
                {g.prediction ? `: home win ${pct(g.prediction.homeWinProb)}` : ""}
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
