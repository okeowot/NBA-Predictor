"use client";

import Link from "next/link";
import { useState } from "react";
import type { GameStatus, PropsDoc } from "@/lib/types";
import { STAT_LABELS } from "@/lib/games";
import { tipoffET } from "@/lib/format";
import { teamName } from "@/lib/teams";
import { PropsTable } from "./PropsTable";
import { TeamBadge } from "./ui";

export interface PropsGame {
  id: string;
  away: string;
  home: string;
  tipoff: string;
  status: GameStatus;
  doc: PropsDoc;
}

const STAT_ORDER = ["min", "pts", "reb", "ast", "pra"];
const STATUS_LABEL: Record<GameStatus, string> = { scheduled: "Not started", live: "In progress", final: "Final" };

/** Every game's player props for a day: one collapsible section per game, with a stat filter. */
export function PropsBrowser({ games }: { games: PropsGame[] }) {
  const [stat, setStat] = useState<string>("all");
  const [booksOnly, setBooksOnly] = useState(false);
  const [open, setOpen] = useState<ReadonlySet<string>>(new Set());

  const present = STAT_ORDER.filter((s) => games.some((g) => g.doc.props.some((p) => p.stat === s)));
  const anyLines = games.some((g) => g.doc.props.some((p) => p.line != null));
  const count = (s: string) => games.reduce((n, g) => n + g.doc.props.filter((p) => s === "all" || p.stat === s).length, 0);

  const shown = games
    .map((g) => ({ ...g, doc: { ...g.doc, props: g.doc.props.filter((p) => (stat === "all" || p.stat === stat) && (!booksOnly || p.line != null)) } }))
    .filter((g) => g.doc.props.length > 0);

  const toggle = (id: string) =>
    setOpen((cur) => {
      const next = new Set(cur);
      if (!next.delete(id)) next.add(id);
      return next;
    });
  const allOpen = shown.length > 0 && shown.every((g) => open.has(g.id));

  return (
    <div>
      <div role="group" aria-label="Filter by stat" className="mb-3 flex flex-wrap gap-2">
        {["all", ...present].map((s) => (
          <button
            key={s}
            aria-pressed={stat === s}
            onClick={() => setStat(s)}
            className={`press min-h-11 rounded-full border px-4 text-sm font-medium ${
              stat === s ? "border-accent bg-accent text-accent-fg" : "border-line bg-surface text-muted hover:bg-surface-2 hover:text-fg"
            }`}
          >
            {s === "all" ? "All stats" : STAT_LABELS[s]}
            <span className="tnum ml-1.5 opacity-80">{count(s)}</span>
          </button>
        ))}
      </div>

      <div className="mb-4 flex flex-wrap items-center justify-between gap-x-6">
        {anyLines ? (
          <label className="flex min-h-11 cursor-pointer items-center gap-2 text-sm text-muted">
            <input type="checkbox" checked={booksOnly} onChange={(e) => setBooksOnly(e.target.checked)} className="size-4 accent-[var(--accent)]" />
            Only props with a DraftKings line
          </label>
        ) : (
          <span />
        )}
        {shown.length > 0 && (
          <button
            type="button"
            onClick={() => setOpen(allOpen ? new Set() : new Set(shown.map((g) => g.id)))}
            className="press min-h-11 rounded-lg px-3 text-sm font-medium text-accent hover:underline"
          >
            {allOpen ? "Collapse all games" : "Expand all games"}
          </button>
        )}
      </div>

      {shown.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-line p-8 text-center text-muted">No props match this filter.</div>
      ) : (
        <div className="grid grid-cols-[minmax(0,1fr)] gap-3">
          {shown.map((g) => (
            <GameSection key={g.id} g={g} open={open.has(g.id)} onToggle={() => toggle(g.id)} />
          ))}
        </div>
      )}
    </div>
  );
}

function GameSection({ g, open, onToggle }: { g: PropsGame; open: boolean; onToggle: () => void }) {
  const graded = g.doc.props.filter((p) => p.grade === "hit" || p.grade === "miss");
  const hits = graded.filter((p) => p.grade === "hit").length;
  return (
    <section id={g.id} className="scroll-mt-24 rounded-xl border border-line bg-surface">
      <h2>
        <button
          type="button"
          aria-expanded={open}
          aria-controls={`panel-${g.id}`}
          onClick={onToggle}
          className="press flex min-h-14 w-full flex-wrap items-center gap-x-3 gap-y-1 rounded-xl px-4 py-3 text-left hover:bg-surface-2"
        >
          <svg
            viewBox="0 0 24 24"
            className={`size-4 shrink-0 text-muted transition-transform ${open ? "rotate-90" : ""}`}
            fill="none"
            stroke="currentColor"
            strokeWidth="2.5"
            strokeLinecap="round"
            strokeLinejoin="round"
            aria-hidden
          >
            <path d="M9 6l6 6-6 6" />
          </svg>
          <span className="flex items-center gap-2 text-base font-bold tracking-[-0.01em]">
            <TeamBadge code={g.away} size="sm" />
            {teamName(g.away)} at {teamName(g.home)}
            <TeamBadge code={g.home} size="sm" />
          </span>
          <span className="text-sm font-normal text-muted">
            {tipoffET(g.tipoff)} · {STATUS_LABEL[g.status]}
            {g.doc.backfill && " · Replay"}
          </span>
          <span className="tnum ml-auto text-sm font-normal text-muted">
            {g.doc.props.length} props{graded.length > 0 && ` · ${hits} of ${graded.length} reached`}
          </span>
        </button>
      </h2>
      {open && (
        <div id={`panel-${g.id}`} className="border-t border-line p-4">
          <PropsTable doc={g.doc} teams={[g.away, g.home]} />
          <p className="mt-3 text-sm">
            <Link prefetch={false} href={`/games/${g.id}`} className="font-medium text-accent hover:underline">
              Game details
            </Link>
          </p>
        </div>
      )}
    </section>
  );
}
