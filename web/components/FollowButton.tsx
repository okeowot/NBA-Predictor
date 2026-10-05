"use client";

import { toggleFollow, useFollowed } from "@/lib/follow";

export function FollowButton({ code, name }: { code: string; name: string }) {
  const followed = useFollowed().includes(code);
  return (
    <button
      type="button"
      onClick={() => toggleFollow(code)}
      aria-pressed={followed}
      aria-label={`${followed ? "Unfollow" : "Follow"} ${name}`}
      className={`press hit-area inline-flex items-center gap-1 rounded-full border px-3 py-1.5 text-xs font-medium ${
        followed ? "border-accent bg-accent-soft text-accent" : "border-line text-muted hover:bg-surface-2 hover:text-fg"
      }`}
    >
      <svg viewBox="0 0 24 24" className="size-3.5" fill={followed ? "currentColor" : "none"} stroke="currentColor" strokeWidth="2" aria-hidden>
        <path d="M12 3l2.7 5.6 6.1.9-4.4 4.3 1 6.1L12 17l-5.4 2.9 1-6.1L3.2 9.5l6.1-.9z" />
      </svg>
      {followed ? "Following" : "Follow"}
    </button>
  );
}
