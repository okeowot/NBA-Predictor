import type { Grade, PropGrade } from "@/lib/types";
import { TeamLogo } from "./TeamLogo";
import { pct } from "@/lib/format";

const LOGO_SIZE = { sm: 35, md: 45, lg: 60, xl: 105 } as const;

/** A team's badge: its logo if logo files were added, otherwise a colored disc with the team code. */
export function TeamBadge({ code, size = "md" }: { code: string; size?: keyof typeof LOGO_SIZE }) {
  return <TeamLogo code={code} size={LOGO_SIZE[size]} />;
}

const CHIPS = {
  hit: { label: "Hit", cls: "bg-hit-soft text-hit", d: "M5 13l4 4L19 7" },
  miss: { label: "Miss", cls: "bg-miss-soft text-miss", d: "M6 6l12 12M18 6L6 18" },
  push: { label: "Push", cls: "bg-push-soft text-push", d: "M6 12h12" },
  void: { label: "Void", cls: "bg-surface-2 text-muted", d: "M6 12h12" },
  neutral: { label: "", cls: "bg-surface-2 text-fg", d: "M6 12h12" },
} as const;

/** Result chip. Never color alone: always an icon and a word. `label` overrides the default Hit/Miss/Push text. */
export function GradeChip({
  grade,
  label,
  className = "",
  compact = false,
}: {
  grade: Grade | PropGrade | "neutral" | null | undefined;
  label?: string;
  className?: string;
  compact?: boolean;
}) {
  if (!grade) return null;
  const c = CHIPS[grade];
  const text = label ?? c.label;
  return (
    <span className={`inline-flex items-center gap-1 rounded-full ${compact ? "px-1.5 py-0.5" : "px-2 py-0.5"} text-xs font-semibold ${c.cls} ${className}`}>
      <svg viewBox="0 0 24 24" className="size-3" fill="none" stroke="currentColor" strokeWidth="3.2" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
        <path d={c.d} />
      </svg>
      {compact ? <span className="sr-only">{text}</span> : text}
    </span>
  );
}

/** Two-tone probability bar; the tick marks where the sportsbook has it. */
export function WinBar({ away, home, homeProb, bookHomeProb, book = "Sportsbook" }: { away: string; home: string; homeProb: number; bookHomeProb?: number | null; book?: string }) {
  const awayProb = 1 - homeProb;
  const label =
    `Model: ${away} ${pct(awayProb)}, ${home} ${pct(homeProb)}.` +
    (bookHomeProb != null ? ` ${book}: ${away} ${pct(1 - bookHomeProb)}, ${home} ${pct(bookHomeProb)}.` : "");
  return (
    <div role="img" aria-label={label} className="relative py-1">
      <div className="flex h-3 overflow-hidden rounded-full bg-surface-2">
        <div className="bar-fill bg-bar-away" style={{ width: `${awayProb * 100}%` }} />
        <div className="flex-1 bg-bar-home" />
      </div>
      {bookHomeProb != null && (
        <span
          className="absolute inset-y-0 w-0.5 rounded bg-fg"
          style={{ left: `calc(${(1 - bookHomeProb) * 100}% - 1px)` }}
          title={`${book}: ${away} ${pct(1 - bookHomeProb)}`}
        />
      )}
    </div>
  );
}

export function Stat({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className="rounded-xl border border-line bg-surface p-4">
      <div className="text-xs font-medium uppercase tracking-wide text-muted">{label}</div>
      <div className="tnum mt-1 text-2xl font-bold tracking-tight">{value}</div>
      {sub && <div className="tnum mt-0.5 text-sm text-muted">{sub}</div>}
    </div>
  );
}

export function SectionTitle({ children, id }: { children: React.ReactNode; id?: string }) {
  return (
    <h2 id={id} className="mb-3 mt-10 text-xl font-bold tracking-[-0.01em]">
      {children}
    </h2>
  );
}

const STATUS_TONE: Record<string, string> = {
  Out: "bg-miss-soft text-miss",
  Suspension: "bg-miss-soft text-miss",
  Doubtful: "bg-miss-soft text-miss",
  Questionable: "bg-push-soft text-push",
  "Day-To-Day": "bg-push-soft text-push",
  Probable: "bg-surface-2 text-muted",
};

/** An injury status tag, always with the word, never color alone. */
export function StatusTag({ status }: { status: string }) {
  return <span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${STATUS_TONE[status] ?? "bg-surface-2 text-muted"}`}>{status}</span>;
}
