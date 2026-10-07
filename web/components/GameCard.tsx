import Link from "next/link";
import type { Game } from "@/lib/types";
import { bookName, differsFromBook, winnerPick } from "@/lib/games";
import { line, num, pct, tipoffET } from "@/lib/format";
import { team } from "@/lib/teams";
import { GradeChip, TeamBadge, WinBar } from "./ui";

function PickCell({ label, main, sub, grade }: { label: string; main: string; sub: string; grade?: React.ComponentProps<typeof GradeChip>["grade"] }) {
  return (
    <div className="flex min-w-0 flex-col gap-0.5 rounded-xl bg-surface-2 p-3">
      <div className="text-xs font-medium uppercase tracking-wide text-muted">{label}</div>
      <div className="tnum break-words font-semibold leading-snug">{main}</div>
      <div className="tnum text-xs text-muted">{sub}</div>
      {grade && <GradeChip grade={grade} className="mt-1 self-start" />}
    </div>
  );
}

function TeamRow({ code, prob, score, won }: { code: string; prob: number | null; score: number | null; won: boolean }) {
  const t = team(code);
  return (
    <div className="flex items-center gap-3">
      <Link prefetch={false} href={`/teams/${code}`} className="press group flex min-h-11 min-w-0 flex-1 items-center gap-3" aria-label={`${t.city} ${t.nick} team page`}>
        <TeamBadge code={code} />
        <div className="min-w-0 flex-1">
          <div className={`truncate group-hover:underline ${won ? "font-bold" : "font-medium"}`}>{t.nick}</div>
          <div className="text-xs text-muted">{t.city}</div>
        </div>
      </Link>
      {score != null && <div className={`tnum text-2xl ${won ? "font-bold" : "text-muted"}`}>{score}</div>}
      {prob != null && <div className="tnum w-12 text-right text-lg font-semibold">{pct(prob)}</div>}
    </div>
  );
}

const STAGE: Record<string, string> = { playin: "Play-in", playoffs: "Playoffs" };

export function GameCard({ game }: { game: Game }) {
  const p = game.prediction;
  const win = winnerPick(game);
  const r = game.result;
  const grades = r?.grades;
  const awayWon = r ? r.score.away > r.score.home : false;
  const homeWon = r ? r.score.home > r.score.away : false;
  const bookFav = game.book?.homeWinProb != null ? (game.book.homeWinProb >= 0.5 ? game.home : game.away) : null;
  const bookFavProb = game.book?.homeWinProb != null ? Math.max(game.book.homeWinProb, 1 - game.book.homeWinProb) : null;
  const hurt = (game.injuries ?? []).length;

  return (
    <article className="grid grid-cols-[minmax(0,1fr)] gap-4 rounded-2xl border border-line bg-surface p-4 shadow-[var(--shadow)] sm:p-5">
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted">
        <time dateTime={game.tipoff}>{tipoffET(game.tipoff)}</time>
        <div className="flex flex-wrap items-center gap-2">
          {STAGE[game.seasonType] && <span className="rounded-full bg-brand-red-soft px-2 py-0.5 font-medium text-brand-red">{STAGE[game.seasonType]}</span>}
          {differsFromBook(game) && <span className="rounded-full bg-accent-soft px-2 py-0.5 font-medium text-accent">Differs from book</span>}
          <span
            title={p?.backfill ? "Replayed after the game with a model trained only on earlier seasons" : undefined}
            className={`rounded-full px-2 py-0.5 font-semibold ${game.status === "live" ? "bg-miss-soft text-miss" : "bg-surface-2"}`}
          >
            {game.status === "final" ? "Final" : game.status === "live" ? "Live" : "Upcoming"}
            {p?.backfill && " · Replay"}
          </span>
        </div>
      </div>

      <div className="grid gap-3">
        <TeamRow code={game.away} prob={p ? 1 - p.homeWinProb : null} score={r?.score.away ?? null} won={awayWon} />
        <TeamRow code={game.home} prob={p ? p.homeWinProb : null} score={r?.score.home ?? null} won={homeWon} />
      </div>

      {p ? (
        <>
          <div>
            <WinBar away={game.away} home={game.home} homeProb={p.homeWinProb} bookHomeProb={game.book?.homeWinProb} book={bookName(game.book)} />
            <div className="mt-1 flex flex-wrap items-center justify-between gap-x-4 text-[0.8125rem] text-muted">
              <span className="tnum">
                Projected {game.away} {num(p.projectedScore.away)}, {game.home} {num(p.projectedScore.home)}
              </span>
              {bookFav && bookFavProb != null && (
                <span className="tnum">
                  {bookName(game.book)}: {bookFav} {pct(bookFavProb)}
                </span>
              )}
            </div>
          </div>

          <div className="grid grid-cols-1 gap-2 min-[420px]:grid-cols-3">
            <PickCell label="Winner" main={win!.team} sub={pct(win!.prob)} grade={grades?.winner} />
            {p.spread ? (
              <PickCell label="Spread" main={`${p.spread.pick} ${line(p.spread.line)}`} sub={`${pct(p.spread.prob)} to cover`} grade={grades?.spread} />
            ) : (
              <PickCell label="Spread" main="No line yet" sub="Picks need a posted line" />
            )}
            {p.total ? (
              <PickCell label="Total" main={`${p.total.pick === "over" ? "Over" : "Under"} ${p.total.line}`} sub={`${pct(p.total.prob)} to hit`} grade={grades?.total} />
            ) : (
              <PickCell label="Total" main="No line yet" sub="Picks need a posted line" />
            )}
          </div>
        </>
      ) : (
        <p className="rounded-xl bg-surface-2 p-3 text-sm text-muted">No prediction was made before tip-off, so this game isn&apos;t graded.</p>
      )}

      <div className="flex flex-wrap items-center justify-between gap-x-4">
        <Link prefetch={false} href={`/games/${game.id}`} className="press inline-flex min-h-11 items-center text-sm font-medium text-accent hover:underline">
          Game details<span aria-hidden> →</span>
        </Link>
        {game.status === "scheduled" && hurt > 0 && (
          <span className="text-xs text-muted">
            {hurt} rotation {hurt === 1 ? "player" : "players"} on the injury report
          </span>
        )}
      </div>
    </article>
  );
}
