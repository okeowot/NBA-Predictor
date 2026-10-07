import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { getAllGames, getGame, getProps } from "@/lib/data";
import { dateLabel, line, num, pct, stampET, tipoffET } from "@/lib/format";
import { bookName, differsFromBook, OUT_STATUSES, winnerPick } from "@/lib/games";
import { team, teamName } from "@/lib/teams";
import { GradeChip, SectionTitle, StatusTag, TeamBadge, WinBar } from "@/components/ui";
import { PropsTable } from "@/components/PropsTable";

export const dynamicParams = false;

export function generateStaticParams() {
  return getAllGames().map((g) => ({ id: g.id }));
}

export async function generateMetadata({ params }: { params: Promise<{ id: string }> }): Promise<Metadata> {
  const { id } = await params;
  const g = getGame(id);
  return g ? { title: `${g.away} at ${g.home}, ${dateLabel(g.id.slice(0, 10))}` } : {};
}

function PickCard({
  label,
  pick,
  prob,
  lockedLine,
  grade,
}: {
  label: string;
  pick: string | null;
  prob: string | null;
  lockedLine: string | null;
  grade: React.ComponentProps<typeof GradeChip>["grade"];
}) {
  return (
    <div className="flex flex-col gap-1 rounded-xl border border-line bg-surface p-4">
      <div className="text-xs font-medium uppercase tracking-wide text-muted">{label}</div>
      {pick ? (
        <>
          <div className="tnum text-lg font-bold leading-snug">{pick}</div>
          <div className="tnum text-sm text-muted">{prob}</div>
          {lockedLine && <div className="tnum text-xs text-muted">{lockedLine}</div>}
          <GradeChip grade={grade} className="mt-1 self-start" />
        </>
      ) : (
        <div className="text-sm text-muted">No line was posted, so no pick.</div>
      )}
    </div>
  );
}

export default async function GamePage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const g = getGame(id);
  if (!g) notFound();

  const p = g.prediction;
  const w = winnerPick(g);
  const gr = g.result?.grades;
  const props = getProps(g.id);
  const away = team(g.away);
  const home = team(g.home);
  const bookHome = g.book?.homeWinProb ?? null;
  const book = bookName(g.book);
  const date = g.id.slice(0, 10);
  const injuries = g.injuries ?? [];
  const uncertain = injuries.some((i) => !OUT_STATUSES.includes(i.status));

  return (
    <div className="grid grid-cols-[minmax(0,1fr)] gap-2">
      <p className="text-sm text-muted">
        <Link prefetch={false} href={`/day/${date}`} className="hover:underline">
          ← {dateLabel(date, { year: true })}
        </Link>
      </p>

      <header className="mt-2 flex flex-wrap items-center gap-4">
        <div className="flex items-center -space-x-2">
          <TeamBadge code={g.away} size="lg" />
          <TeamBadge code={g.home} size="lg" />
        </div>
        <div>
          <h1 className="text-2xl font-bold tracking-tight">
            <Link prefetch={false} href={`/teams/${g.away}`} className="hover:underline">
              {away.city} {away.nick}
            </Link>{" "}
            at{" "}
            <Link prefetch={false} href={`/teams/${g.home}`} className="hover:underline">
              {home.city} {home.nick}
            </Link>
          </h1>
          <p className="text-sm text-muted">
            <time dateTime={g.tipoff}>{tipoffET(g.tipoff)}</time> · {g.status === "final" ? "Final" : g.status === "live" ? "Live" : "Upcoming"}
            {g.seasonType === "playoffs" && " · Playoffs"}
            {g.seasonType === "playin" && " · Play-in"}
            {p?.backfill && " · Replay"}
          </p>
        </div>
      </header>

      {g.result && (
        <p className="tnum mt-2 text-3xl font-bold tracking-tight">
          {g.away} {g.result.score.away}
          <span className="mx-2 text-muted">–</span>
          {g.home} {g.result.score.home}
        </p>
      )}

      {!p ? (
        <p className="mt-6 rounded-2xl bg-surface-2 p-4 text-muted">The pipeline did not have a prediction for this game before tip-off, so it isn&apos;t graded.</p>
      ) : (
        <>
          <SectionTitle>Win probability</SectionTitle>
          <div className="rounded-2xl border border-line bg-surface p-4 sm:p-5">
            <WinBar away={g.away} home={g.home} homeProb={p.homeWinProb} bookHomeProb={bookHome} book={book} />
            <table className="tnum mt-3 w-full text-left text-sm">
              <thead className="text-xs uppercase tracking-wide text-muted">
                <tr>
                  <th scope="col" className="py-1 font-medium">
                    <span className="sr-only">Source</span>
                  </th>
                  <th scope="col" className="py-1 text-right font-medium">{g.away}</th>
                  <th scope="col" className="py-1 text-right font-medium">{g.home}</th>
                </tr>
              </thead>
              <tbody>
                <tr className="border-t border-line">
                  <th scope="row" className="py-2 font-medium">Model</th>
                  <td className="py-2 text-right font-semibold">{pct(1 - p.homeWinProb, 1)}</td>
                  <td className="py-2 text-right font-semibold">{pct(p.homeWinProb, 1)}</td>
                </tr>
                {bookHome != null && (
                  <tr className="border-t border-line">
                    <th scope="row" className="py-2 font-medium text-muted">{book}</th>
                    <td className="py-2 text-right text-muted">{pct(1 - bookHome, 1)}</td>
                    <td className="py-2 text-right text-muted">{pct(bookHome, 1)}</td>
                  </tr>
                )}
              </tbody>
            </table>
            {differsFromBook(g) && (
              <p className="mt-2 rounded-lg bg-accent-soft px-3 py-2 text-sm text-accent">The model and {book === "Sportsbook" ? "the sportsbook" : book} disagree here. The model never sees the book&apos;s line.</p>
            )}
            <p className="tnum mt-3 text-sm text-muted">
              Projected score: {g.away} {num(p.projectedScore.away)}, {g.home} {num(p.projectedScore.home)}
            </p>
          </div>

          <SectionTitle>Picks</SectionTitle>
          <div className="grid grid-cols-[minmax(0,1fr)] gap-3 sm:grid-cols-3">
            <PickCard label="Winner" pick={w!.team} prob={`${pct(w!.prob)} chance`} lockedLine={null} grade={gr?.winner} />
            <PickCard
              label="Spread"
              pick={p.spread ? `${p.spread.pick} ${line(p.spread.line)}` : null}
              prob={p.spread ? `${pct(p.spread.prob)} to cover` : null}
              lockedLine={g.book?.spreadHome != null ? `${g.book.provider ? `${g.book.provider} line` : "Line"}: ${g.home} ${line(g.book.spreadHome)}` : null}
              grade={gr?.spread}
            />
            <PickCard
              label="Total"
              pick={p.total ? `${p.total.pick === "over" ? "Over" : "Under"} ${p.total.line}` : null}
              prob={p.total ? `${pct(p.total.prob)} to hit` : null}
              lockedLine={g.book?.total != null ? `${g.book.provider ? `${g.book.provider} line` : "Line"}: ${g.book.total}` : null}
              grade={gr?.total}
            />
          </div>
          <p className="mt-2 text-xs text-muted">
            {p.backfill ? "Replayed" : "Last updated"} {stampET(p.frozenAt)} with model {p.modelVersion}. Predictions are refreshed until tip-off and then
            locked. Grades use the line that was locked with the prediction.
          </p>
        </>
      )}

      {p && !p.backfill && (
        <>
          <SectionTitle>Injury report</SectionTitle>
          {injuries.length ? (
            <div className="rounded-2xl border border-line bg-surface p-4 sm:p-5">
              <p className="mb-3 text-sm leading-6 text-muted">
                Rotation players on the injury report when this prediction was {g.status === "scheduled" ? "last updated" : "locked"}. The model
                counts Out as not playing and discounts Questionable and Day-To-Day players by how often they usually suit up.
                {g.status === "scheduled" && uncertain && " A player whose status is still uncertain can move the pick before tip-off."}
              </p>
              <div className="grid grid-cols-[minmax(0,1fr)] gap-4 sm:grid-cols-2">
                {[g.away, g.home].map((code) => {
                  const list = injuries.filter((i) => i.team === code);
                  return (
                    <div key={code}>
                      <h3 className="mb-2 flex items-center gap-2 text-sm font-semibold">
                        <TeamBadge code={code} size="sm" />
                        {teamName(code)}
                      </h3>
                      {list.length ? (
                        <ul className="grid gap-1.5 text-sm">
                          {list.map((i) => (
                            <li key={i.player} className="flex items-center justify-between gap-3">
                              <span>{i.player}</span>
                              <StatusTag status={i.status} />
                            </li>
                          ))}
                        </ul>
                      ) : (
                        <p className="text-sm text-muted">No rotation players listed.</p>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          ) : (
            <p className="rounded-2xl bg-surface-2 p-4 text-sm text-muted">No rotation players were on the injury report for this game.</p>
          )}
        </>
      )}

      {props && props.props.length > 0 && (
        <>
          <SectionTitle>Player projections</SectionTitle>
          <p className="mb-4 text-sm leading-6 text-muted">
            Expected stat lines for key players, assuming they play. A projection is a <strong className="text-fg">hit when the player reaches it</strong>: his
            actual is equal to or higher than the projection. Falling short is a miss, and a player who doesn&apos;t play is void. Because a projection is an
            expected value and big games are rarer than quiet ones, players reach theirs a bit less than half the time. PRA is points plus rebounds plus
            assists. There are no market prop lines here.
            {props.backfill && (
              <>
                {" "}
                <strong className="text-fg">Replay.</strong> This game was played before these projections existed. They were made afterward by a model
                trained only on earlier seasons, using what was known before the game, for the top rotation players who played. That is a fair test, not a live
                record.
              </>
            )}
          </p>
          {props.props.some((p) => p.line != null) && (
            <p className="-mt-2 mb-4 text-sm leading-6 text-muted">
              &quot;DraftKings&quot; is the over/under line DraftKings posted for that player and stat (via ESPN). A line is the sportsbook&apos;s own forecast, set so
              the over and under are about equally likely, so it is a tougher yardstick than the player&apos;s average. Where the model and the line disagree
              is summarized on the Model page.
            </p>
          )}
          {props.props.some((p) => p.basis === "position average") && (
            <p className="-mt-2 mb-4 text-sm leading-6 text-muted">
              Rookies and new players with no usable history are shown at the average for their position (guard, forward or center) and are marked
              &quot;position average&quot;. They are graded the same way.
            </p>
          )}
          <PropsTable doc={props} teams={[g.away, g.home]} />
        </>
      )}
    </div>
  );
}
