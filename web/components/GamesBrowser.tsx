"use client";

import Link from "next/link";
import { useState } from "react";
import type { Game } from "@/lib/types";
import { differsFromBook } from "@/lib/games";
import { useFollowed } from "@/lib/follow";
import { GameCard } from "./GameCard";

type Tab = "all" | "follow" | "differs";

export function GamesBrowser({ games }: { games: Game[] }) {
  const [tab, setTab] = useState<Tab>("all");
  const followed = useFollowed();

  const mine = games.filter((g) => followed.includes(g.home) || followed.includes(g.away));
  const differs = games.filter(differsFromBook);
  const shown = tab === "all" ? games : tab === "follow" ? mine : differs;

  const tabs: { id: Tab; label: string; count?: number }[] = [
    { id: "all", label: "All games", count: games.length },
    { id: "follow", label: "Teams I follow", count: mine.length },
    { id: "differs", label: "Model differs from book", count: differs.length },
  ];

  return (
    <div>
      <div role="tablist" aria-label="Filter games" className="mb-4 flex flex-wrap gap-2">
        {tabs.map((t) => (
          <button
            key={t.id}
            role="tab"
            aria-selected={tab === t.id}
            onClick={() => setTab(t.id)}
            className={`press min-h-11 rounded-full border px-4 text-sm font-medium ${
              tab === t.id ? "border-accent bg-accent text-accent-fg" : "border-line bg-surface text-muted hover:bg-surface-2 hover:text-fg"
            }`}
          >
            {t.label}
            <span className="tnum ml-1.5 opacity-80">{t.count}</span>
          </button>
        ))}
      </div>

      {tab === "differs" && (
        <p className="mb-4 text-sm text-muted">
          Games where the model and the sportsbook disagree on the favorite, or differ by 12 or more points of win probability. The model
          never sees the book&apos;s line, so this is real disagreement, not an echo.
        </p>
      )}

      {shown.length === 0 ? (
        <div className="rounded-2xl border border-dashed border-line p-8 text-center text-muted">
          {tab === "follow" && followed.length === 0 ? (
            <>
              You aren&apos;t following any teams yet. Pick some on the{" "}
              <Link prefetch={false} href="/teams" className="font-medium text-accent underline">
                Teams page
              </Link>
              .
            </>
          ) : tab === "follow" ? (
            "None of your teams play on this date."
          ) : (
            "No games match this filter."
          )}
        </div>
      ) : (
        <div className="grid grid-cols-[minmax(0,1fr)] gap-4 md:grid-cols-2">
          {shown.map((g) => (
            <GameCard key={g.id} game={g} />
          ))}
        </div>
      )}
    </div>
  );
}
