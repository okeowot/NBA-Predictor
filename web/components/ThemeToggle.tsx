"use client";

import { setTheme, useTheme, type Theme } from "@/lib/theme";

const ICON = {
  light: "M12 3v2M12 19v2M4.2 4.2l1.4 1.4M18.4 18.4l1.4 1.4M3 12h2M19 12h2M4.2 19.8l1.4-1.4M18.4 5.6l1.4-1.4M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8z",
  system: "M4 5h16v11H4zM9 20h6M12 16v4",
  dark: "M20 14.5A8 8 0 0 1 9.5 4 8 8 0 1 0 20 14.5z",
} as const;

const OPTIONS: { value: Theme; label: string }[] = [
  { value: "light", label: "Light" },
  { value: "system", label: "Match my device" },
  { value: "dark", label: "Dark" },
];

/** Three-way color theme switch: light, match the device (default), dark. */
export function ThemeToggle() {
  const current = useTheme();
  return (
    <div role="group" aria-label="Color theme" className="inline-flex rounded-full border border-line bg-surface p-0.5">
      {OPTIONS.map((o) => {
        const on = current === o.value;
        return (
          <button
            key={o.value}
            type="button"
            onClick={() => setTheme(o.value)}
            aria-pressed={on}
            aria-label={`${o.label} theme`}
            title={o.label}
            className={`press hit-area grid size-7 place-items-center rounded-full ${
              on ? "bg-accent text-accent-fg" : "text-muted hover:bg-surface-2 hover:text-fg"
            }`}
          >
            <svg viewBox="0 0 24 24" className="size-4" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden>
              <path d={ICON[o.value]} />
            </svg>
          </button>
        );
      })}
    </div>
  );
}
