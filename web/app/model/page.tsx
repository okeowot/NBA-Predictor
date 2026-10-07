import type { Metadata } from "next";
import { getModel, getPropsModel, getPropsRecord, getPropsVsBook, getRecord, getSeasons } from "@/lib/data";
import { KINDS, STAT_LABELS } from "@/lib/games";
import { pct, tallyPct, tallyText } from "@/lib/format";
import { CalibrationChart } from "@/components/CalibrationChart";
import { SectionTitle } from "@/components/ui";

export const metadata: Metadata = { title: "Model", description: "How accurate the model is, tested honestly against the sportsbook." };

function Row({ label, model, same, book, note }: { label: string; model: string; same?: string; book: string; note?: string }) {
  return (
    <tr className="border-t border-line">
      <th scope="row" className="px-3 py-2.5 font-medium">
        {label}
        {note && <div className="text-xs font-normal text-muted">{note}</div>}
      </th>
      <td className="px-3 py-2.5 text-right font-semibold">{model}</td>
      <td className="px-3 py-2.5 text-right">{same ?? "-"}</td>
      <td className="px-3 py-2.5 text-right text-muted">{book}</td>
    </tr>
  );
}

const PROP_ORDER = ["min", "pts", "reb", "ast", "pra", "fg3m"];

export default function ModelPage() {
  const m = getModel();
  const rec = getRecord();
  const pm = getPropsModel();
  const pr = getPropsRecord();
  const seasonsDoc = getSeasons();
  const lastSeason = seasonsDoc?.seasons.find((x) => x.season !== seasonsDoc.current && x.gameDays > 0);
  const replay = lastSeason ? getPropsRecord(lastSeason.season) : null;
  const vsBook = lastSeason ? getPropsVsBook(lastSeason.season) : null;
  if (!m) return <p className="text-muted">Model details aren&apos;t published yet.</p>;
  const bt = m.backtest;
  const bookYears = "2020 on";

  return (
    <div>
      <h1 className="text-2xl font-bold tracking-tight">Model</h1>
      <p className="mt-2 max-w-2xl leading-7 text-muted">
        How good are these predictions? To find out, every regular season from {bt.seasons.replace("-", " to ")} (named by the year it ends) was
        predicted by a model trained only on earlier seasons, the same way a live pick is made. That is {bt.games.toLocaleString()} games of
        out-of-sample results. The sportsbook&apos;s closing lines only go back to {bookYears}, so the comparison with the book uses{" "}
        {bt.bookGames?.toLocaleString() ?? "those"} games.
      </p>

      <SectionTitle>Backtest against the sportsbook</SectionTitle>
      <div className="overflow-x-auto rounded-xl border border-line bg-surface">
        <table className="tnum w-full min-w-[34rem] text-left text-sm">
          <thead className="bg-surface-2 text-xs uppercase tracking-wide text-muted">
            <tr>
              <th scope="col" className="px-3 py-2 font-medium">Measure</th>
              <th scope="col" className="px-3 py-2 text-right font-medium">Model, all games</th>
              <th scope="col" className="px-3 py-2 text-right font-medium">Model, book games</th>
              <th scope="col" className="px-3 py-2 text-right font-medium">Sportsbook</th>
            </tr>
          </thead>
          <tbody>
            <Row label="Winner accuracy" model={pct(bt.winnerAccuracy, 1)} same={pct(bt.modelAccuracyOnBookGames, 1)} book={pct(bt.bookWinnerAccuracy, 1)} note="Higher is better" />
            <Row
              label="Log loss"
              model={bt.logLoss.toFixed(4)}
              same={bt.modelLogLossOnBookGames?.toFixed(4)}
              book={bt.bookLogLoss?.toFixed(4) ?? "n/a"}
              note="Lower is better; scores the probabilities, not just the pick"
            />
            <Row label="Margin error (RMSE, points)" model={bt.marginRmse.toFixed(2)} same={bt.modelSpreadRmseOnBookGames?.toFixed(2)} book={bt.bookSpreadRmse?.toFixed(2) ?? "n/a"} note="Lower is better" />
            <Row label="Total error (RMSE, points)" model={bt.totalRmse.toFixed(2)} same={bt.modelTotalRmseOnBookGames?.toFixed(2)} book={bt.bookTotalRmse?.toFixed(2) ?? "n/a"} note="Lower is better" />
            <Row label="Spread picks won" model="-" same={pct(bt.atsWinRate, 1)} book={`${pct(bt.breakEven, 1)} to break even`} />
            <Row label="Over/under picks won" model="-" same={pct(bt.ouWinRate, 1)} book={`${pct(bt.breakEven, 1)} to break even`} />
          </tbody>
        </table>
      </div>
      <p className="mt-3 max-w-2xl text-sm leading-6 text-muted">
        Plainly: the model picks winners nearly as often as the sportsbook, but the sportsbook is better, and the model has no edge on spreads or
        totals (both are below the break-even rate). That is expected: the model never sees the book&apos;s line, so the comparison is between two
        independent estimates. Use it as analysis, not betting advice.
        {bt.postseason && ` Playoff games are harder: ${pct(bt.postseason.winnerAccuracy, 1)} of winners over ${bt.postseason.games.toLocaleString()} postseason games, and they are scored separately.`}
      </p>

      <SectionTitle>Live record</SectionTitle>
      {rec && rec.overall.winner.hit + rec.overall.winner.miss > 0 ? (
        <>
          <dl className="grid gap-3 sm:grid-cols-3">
            {KINDS.map((k) => {
              const t = rec.overall[k.key];
              const p = tallyPct(t);
              return (
                <div key={k.key} className="rounded-xl border border-line bg-surface p-4">
                  <dt className="text-xs font-medium uppercase tracking-wide text-muted">{k.label}</dt>
                  <dd className="tnum mt-1 text-2xl font-bold">{tallyText(t)}</dd>
                  <dd className="tnum text-sm text-muted">{p == null ? "-" : pct(p, 1)}</dd>
                </div>
              );
            })}
          </dl>
          <p className="mt-2 text-sm text-muted">
            {rec.season - 1}-{String(rec.season).slice(2)} regular season. {rec.backfilledGames} of these games are replays (predicted after the fact by a
            model trained only on earlier seasons). Small samples swing a lot; the backtest above is the better guide.
          </p>
        </>
      ) : (
        <p className="rounded-2xl border border-dashed border-line p-6 text-muted">No graded games yet. The 2026-27 season has not started, so the live record begins at the first tip-off.</p>
      )}

      <SectionTitle>Calibration</SectionTitle>
      <div className="grid gap-6 md:grid-cols-[minmax(0,26rem)_1fr]">
        <CalibrationChart bins={bt.calibration} />
        <div className="self-start overflow-x-auto rounded-xl border border-line bg-surface">
          <table className="tnum w-full text-left text-sm">
            <caption className="sr-only">Predicted versus actual home win rate by probability group</caption>
            <thead className="bg-surface-2 text-xs uppercase tracking-wide text-muted">
              <tr>
                <th scope="col" className="px-3 py-2 font-medium">Group</th>
                <th scope="col" className="px-3 py-2 text-right font-medium">Predicted</th>
                <th scope="col" className="px-3 py-2 text-right font-medium">Actual</th>
                <th scope="col" className="px-3 py-2 text-right font-medium">Games</th>
              </tr>
            </thead>
            <tbody>
              {bt.calibration.map((c) => (
                <tr key={c.bin} className="border-t border-line">
                  <th scope="row" className="px-3 py-2 font-medium">{c.bin}</th>
                  <td className="px-3 py-2 text-right">{pct(c.predicted, 1)}</td>
                  <td className="px-3 py-2 text-right">{pct(c.actual, 1)}</td>
                  <td className="px-3 py-2 text-right text-muted">{c.n}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <SectionTitle>By season</SectionTitle>
      <div className="overflow-x-auto rounded-xl border border-line bg-surface">
        <table className="tnum w-full min-w-[30rem] text-left text-sm">
          <thead className="bg-surface-2 text-xs uppercase tracking-wide text-muted">
            <tr>
              <th scope="col" className="px-3 py-2 font-medium">Season</th>
              <th scope="col" className="px-3 py-2 text-right font-medium">Games</th>
              <th scope="col" className="px-3 py-2 text-right font-medium">Model winners</th>
              <th scope="col" className="px-3 py-2 text-right font-medium">Sportsbook winners</th>
              <th scope="col" className="px-3 py-2 text-right font-medium">Spread picks</th>
            </tr>
          </thead>
          <tbody>
            {bt.bySeason.map((s) => (
              <tr key={s.season} className="border-t border-line">
                <th scope="row" className="px-3 py-2 font-medium">{s.season - 1}-{String(s.season).slice(2)}</th>
                <td className="px-3 py-2 text-right text-muted">{s.games}</td>
                <td className="px-3 py-2 text-right">{pct(s.winnerAccuracy, 1)}</td>
                <td className="px-3 py-2 text-right text-muted">{s.bookWinnerAccuracy != null ? pct(s.bookWinnerAccuracy, 1) : "no lines"}</td>
                <td className="px-3 py-2 text-right">{s.atsWinRate != null ? pct(s.atsWinRate, 1) : "-"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {pm && (
        <>
          <SectionTitle>Player projections</SectionTitle>
          <p className="mb-3 max-w-2xl text-sm leading-6 text-muted">
            Each stat is tested the same way and only shown if it beats a naive baseline (the player&apos;s own recent average) over the same games.
            Error is the average miss in the stat&apos;s own units; lower is better. Pts + reb + ast is the sum of the three projections, never modeled
            on its own.
          </p>
          <div className="overflow-x-auto rounded-xl border border-line bg-surface">
            <table className="tnum w-full min-w-[34rem] text-left text-sm">
              <thead className="bg-surface-2 text-xs uppercase tracking-wide text-muted">
                <tr>
                  <th scope="col" className="px-3 py-2 font-medium">Stat</th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">Model error</th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">Baseline error</th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">Improvement</th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">Reached in testing</th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">Live</th>
                  {lastSeason && <th scope="col" className="px-3 py-2 text-right font-medium">Replay {lastSeason.label}</th>}
                </tr>
              </thead>
              <tbody>
                {PROP_ORDER.filter((k) => pm.stats[k]).map((stat) => {
                  const s = pm.stats[stat];
                  const live = pr?.byStat[stat];
                  const rep = replay?.byStat[stat];
                  return (
                    <tr key={stat} className="border-t border-line">
                      <th scope="row" className="px-3 py-2 font-medium">
                        {STAT_LABELS[stat] ?? stat}
                        {!s.publish && <div className="text-xs font-normal text-muted">Not shown: it does not beat the baseline</div>}
                      </th>
                      <td className="px-3 py-2 text-right font-semibold">{s.model.mae.toFixed(2)}</td>
                      <td className="px-3 py-2 text-right text-muted">{s.baseline.mae.toFixed(2)}</td>
                      <td className="px-3 py-2 text-right">{s.maeGain >= 0 ? `${(s.maeGain * 100).toFixed(1)}% better` : `${(-s.maeGain * 100).toFixed(1)}% worse`}</td>
                      <td className="px-3 py-2 text-right">{s.publish ? pct(s.reachRate) : "-"}</td>
                      <td className="px-3 py-2 text-right text-muted">
                        {live && live.hitRate != null ? `${pct(live.hitRate)} (${live.hit + live.miss})` : "not graded yet"}
                      </td>
                      {lastSeason && (
                        <td className="px-3 py-2 text-right text-muted">{rep && rep.hitRate != null ? `${pct(rep.hitRate)} (${(rep.hit + rep.miss).toLocaleString()})` : "-"}</td>
                      )}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <p className="mt-2 text-xs text-muted">
            The gains are modest. A projection is a hit when the player&apos;s actual is equal to or higher than it. The projection is an expected value
            and stat lines are skewed (a few big games pull the average up), so players reach their projection less than half the time: that is the
            &quot;reached in testing&quot; rate, measured across the same walk-forward games. The live and replay hit rates should land near it. Counts are in
            brackets. Replay covers last season: projected after the fact by a model trained only on earlier seasons, for the top rotation players who played.
          </p>
          {pm.rookie && (
            <div className="mt-4 max-w-2xl text-sm leading-6 text-muted">
              <strong className="text-fg">Rookies and new players.</strong> With no history to learn from, a rookie or new player (fewer than five
              games) is shown at the average line of rookies in their first five games at his position, among those who played rotation minutes. Tested
              on {pm.rookie.n.toLocaleString()} rookie games, that beats using the average of all rotation players at the position: minutes miss{" "}
              {pm.rookie.mae.min.toFixed(1)} vs {pm.rookie.baselineMae.min.toFixed(1)}, points {pm.rookie.mae.pts.toFixed(1)} vs{" "}
              {pm.rookie.baselineMae.pts.toFixed(1)}, rebounds {pm.rookie.mae.reb.toFixed(1)} vs {pm.rookie.baselineMae.reb.toFixed(1)}, assists{" "}
              {pm.rookie.mae.ast.toFixed(1)} vs {pm.rookie.baselineMae.ast.toFixed(1)}. They only appear when a team has fewer than five proven
              rotation players, and they are graded the same way but counted separately
              {pr?.byStatNew && Object.keys(pr.byStatNew).length > 0 ? "" : " (none graded yet)"}. In testing they reached the position average{" "}
              {pm.rookie.reachRate?.pts != null ? `${pct(pm.rookie.reachRate.pts)} of the time for points` : ""}.
            </div>
          )}
        </>
      )}

      {vsBook && lastSeason && (
        <>
          <SectionTitle>Player projections against DraftKings&apos; lines</SectionTitle>
          <p className="mb-3 max-w-2xl text-sm leading-6 text-muted">
            ESPN publishes DraftKings&apos; player over/under lines for last season&apos;s playoffs and almost none for the regular season, so this compares the
            replayed {lastSeason.label} projections with {vsBook.lines.toLocaleString()} real lines from {vsBook.games} games. A line is DraftKings&apos; own
            forecast, set so the over and under are about equally likely. Two questions: is our projection closer to what happened than the line is, and
            when we disagree with the line, does the side we favor win?
          </p>
          <div className="overflow-x-auto rounded-xl border border-line bg-surface">
            <table className="tnum w-full min-w-[38rem] text-left text-sm">
              <thead className="bg-surface-2 text-xs uppercase tracking-wide text-muted">
                <tr>
                  <th scope="col" className="px-3 py-2 font-medium">Stat</th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">Lines</th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">Our miss</th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">DraftKings&apos; miss</th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">Our side wins</th>
                  <th scope="col" className="px-3 py-2 text-right font-medium">Big disagreements</th>
                </tr>
              </thead>
              <tbody>
                {(["pts", "reb", "ast", "pra"] as const)
                  .filter((k) => vsBook.stats[k])
                  .map((k) => {
                    const v = vsBook.stats[k];
                    return (
                      <tr key={k} className="border-t border-line">
                        <th scope="row" className="px-3 py-2 font-medium">{STAT_LABELS[k]}</th>
                        <td className="px-3 py-2 text-right text-muted">{v.n.toLocaleString()}</td>
                        <td className="px-3 py-2 text-right font-semibold">{v.maeModel.toFixed(2)}</td>
                        <td className="px-3 py-2 text-right">{v.maeBook.toFixed(2)}</td>
                        <td className="px-3 py-2 text-right">{v.sideAccuracy != null ? `${pct(v.sideAccuracy, 1)} (${v.sideGames.toLocaleString()})` : "-"}</td>
                        <td className="px-3 py-2 text-right">{v.bigGapAccuracy != null ? `${pct(v.bigGapAccuracy, 1)} (${v.bigGapGames.toLocaleString()})` : "-"}</td>
                      </tr>
                    );
                  })}
              </tbody>
            </table>
          </div>
          <p className="mt-2 max-w-2xl text-xs leading-5 text-muted">
            Miss is the average gap between the projection (or line) and the player&apos;s actual stat; lower is better. &quot;Our side&quot; is over when our
            projection is above the line and under when it is below; pushes are left out. A big disagreement is a gap of at least 10% of the line. Sportsbooks
            need about 52.4% to break even at standard prices, so anything near 50% is no edge. Lines are one DraftKings snapshot per game, the sample is
            one playoff run, and the model never sees the lines.
            {vsBook.stats.pts && ` Our projection is an average while a line sits closer to a typical game, and big nights pull an average up, so we lean over more often than DraftKings does: on ${pct(vsBook.stats.pts.modelLeansOver)} of points lines, while only ${pct(vsBook.stats.pts.bookOverRate)} of them actually went over.`}
            {vsBook.stats.all?.sideAccuracy != null && ` Across all four stats our side won ${pct(vsBook.stats.all.sideAccuracy, 1)} of ${vsBook.stats.all.sideGames.toLocaleString()} decided lines.`}
          </p>
        </>
      )}

      <SectionTitle>What to keep in mind</SectionTitle>
      <ul className="grid max-w-2xl list-disc gap-2 pl-5 text-sm leading-6 text-muted">
        <li>
          <strong className="text-fg">Injuries drive the picks and cannot be fully backtested.</strong> The backtest knows who actually sat, minus healthy
          scratches. Live, a player listed Questionable might play or not, so live accuracy will be a little lower than the backtest.
        </li>
        <li>
          <strong className="text-fg">Early in a season totals run low.</strong> League scoring keeps rising and the model carries last season&apos;s
          ratings forward, so over/under projections lean under for the first couple of weeks.
        </li>
        <li>
          <strong className="text-fg">The league changes.</strong> Three-point attempts, rebounding and turnover rates have shifted over the last few
          seasons, which is why the model is retrained every week.
        </li>
      </ul>

      <SectionTitle>Model details</SectionTitle>
      <dl className="tnum grid gap-x-8 gap-y-2 text-sm sm:grid-cols-2">
        <div className="flex justify-between gap-4 border-b border-line py-1.5">
          <dt className="text-muted">Version</dt>
          <dd className="font-medium">{m.champion}</dd>
        </div>
        <div className="flex justify-between gap-4 border-b border-line py-1.5">
          <dt className="text-muted">Trained on</dt>
          <dd className="font-medium">{m.trainedOnGames.toLocaleString()} games</dd>
        </div>
        <div className="flex justify-between gap-4 border-b border-line py-1.5">
          <dt className="text-muted">Inputs</dt>
          <dd className="font-medium">{m.featureCount} features</dd>
        </div>
        <div className="flex justify-between gap-4 border-b border-line py-1.5">
          <dt className="text-muted">Inputs that shifted recently</dt>
          <dd className="font-medium">{m.drift.flagged.length}</dd>
        </div>
      </dl>
      <p className="mt-2 text-xs text-muted">
        A retrained model only replaces this one if its backtest log loss is not meaningfully worse. &quot;Shifted&quot; inputs are ones whose recent
        values moved noticeably from the previous five seasons at the same point of the year (for example, three-point attempt rate).
      </p>
    </div>
  );
}
