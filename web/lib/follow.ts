"use client";

// "Teams I follow", kept in localStorage. Wrapped in try/catch because storage can be blocked.
import { useMemo, useSyncExternalStore } from "react";

const KEY = "ballknowledge-follow";
const listeners = new Set<() => void>();

function raw(): string {
  try {
    return localStorage.getItem(KEY) ?? "[]";
  } catch {
    return "[]";
  }
}

function subscribe(cb: () => void) {
  listeners.add(cb);
  window.addEventListener("storage", cb);
  return () => {
    listeners.delete(cb);
    window.removeEventListener("storage", cb);
  };
}

export function useFollowed(): string[] {
  const s = useSyncExternalStore(subscribe, raw, () => "[]");
  return useMemo(() => {
    try {
      const v = JSON.parse(s);
      return Array.isArray(v) ? (v as string[]) : [];
    } catch {
      return [];
    }
  }, [s]);
}

export function toggleFollow(code: string) {
  let list: string[] = [];
  try {
    list = JSON.parse(raw());
  } catch {
    /* start fresh */
  }
  const next = list.includes(code) ? list.filter((c) => c !== code) : [...list, code];
  try {
    localStorage.setItem(KEY, JSON.stringify(next));
  } catch {
    /* ignore */
  }
  listeners.forEach((l) => l());
}
