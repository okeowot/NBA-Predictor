import { getGamesForDate } from "@/lib/data";
import { SITE_NAME, SITE_TAGLINE } from "@/lib/site";

export default function Home() {
  const doc = getGamesForDate("2026-10-22");
  return (
    <div className="space-y-6">
      <section className="rounded-xl border border-line bg-surface p-6 shadow-[var(--shadow)]">
        <h1 className="text-3xl font-bold tracking-tight text-accent">{SITE_NAME}</h1>
        <p className="mt-1 text-muted">{SITE_TAGLINE}</p>
        <p className="mt-4 text-sm">
          Phase 0 hello-world. Predictions go live once the data pipeline and model are built.
        </p>
      </section>
      {doc && (
        <section aria-labelledby="sample" className="rounded-xl border border-line bg-surface p-6">
          <h2 id="sample" className="text-lg font-semibold">
            Data contract check
          </h2>
          <p className="mt-1 text-sm text-muted">
            Read {doc.games.length} game from <code>data/games/{doc.date}.json</code>
            {doc.sample ? " (placeholder, not a real prediction)" : ""}.
          </p>
          <ul className="mt-3 space-y-1 text-sm">
            {doc.games.map((g) => (
              <li key={g.id} className="tnum">
                {g.away} at {g.home}
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
