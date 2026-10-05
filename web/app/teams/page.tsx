import type { Metadata } from "next";
import Link from "next/link";
import { getStandings } from "@/lib/data";
import { DIVISIONS, team } from "@/lib/teams";
import { FollowButton } from "@/components/FollowButton";
import { TeamBadge } from "@/components/ui";

export const metadata: Metadata = { title: "Teams", description: "Follow your teams to filter the daily games." };

export default function TeamsPage() {
  const by = new Map((getStandings()?.teams ?? []).map((t) => [t.team, t]));
  return (
    <div>
      <h1 className="text-2xl font-bold tracking-tight">Teams</h1>
      <p className="mt-2 max-w-2xl text-sm leading-6 text-muted">
        Open a team for its ratings, schedule and our predictions. Follow the teams you care about, then use the &quot;Teams I follow&quot; filter on
        the home page. Your choices are saved in this browser only.
      </p>

      <div className="mt-6 grid grid-cols-[minmax(0,1fr)] gap-6 md:grid-cols-2">
        {DIVISIONS.map((d) => (
          <section key={d.name} aria-labelledby={`t-${d.name.replace(" ", "-")}`}>
            <h2 id={`t-${d.name.replace(" ", "-")}`} className="mb-2 text-sm font-bold uppercase tracking-wide text-muted">
              {d.name}
            </h2>
            <ul className="grid gap-2">
              {d.teams.map((code) => {
                const t = team(code);
                const r = by.get(code);
                return (
                  <li key={code} className="flex items-center gap-3 rounded-xl border border-line bg-surface p-3">
                    <Link prefetch={false} href={`/teams/${code}`} className="group flex min-w-0 flex-1 items-center gap-3">
                      <TeamBadge code={code} />
                      <div className="min-w-0 flex-1">
                        <div className="truncate font-medium group-hover:underline">
                          {t.city} {t.nick}
                        </div>
                        <div className="tnum text-xs text-muted">{r ? `${r.w}-${r.l}` : "0-0"}</div>
                      </div>
                    </Link>
                    <FollowButton code={code} name={`${t.city} ${t.nick}`} />
                  </li>
                );
              })}
            </ul>
          </section>
        ))}
      </div>
    </div>
  );
}
