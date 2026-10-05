"use client";

// Theme choice: "system" (follow the device, the default), "light" or "dark". Stored in localStorage, which can be
// blocked (private mode), so every access is wrapped. The inline script in app/layout.tsx applies the saved choice
// before the first paint so there is no flash of the wrong theme.
import { useSyncExternalStore } from "react";
import { THEME_KEY } from "./site";

export type Theme = "system" | "light" | "dark";

const listeners = new Set<() => void>();

function read(): Theme {
  try {
    const v = localStorage.getItem(THEME_KEY);
    return v === "light" || v === "dark" ? v : "system";
  } catch {
    return "system";
  }
}

function subscribe(cb: () => void) {
  listeners.add(cb);
  window.addEventListener("storage", cb); // another tab changed it
  return () => {
    listeners.delete(cb);
    window.removeEventListener("storage", cb);
  };
}

export function useTheme(): Theme {
  return useSyncExternalStore(subscribe, read, () => "system");
}

export function setTheme(theme: Theme) {
  try {
    if (theme === "system") localStorage.removeItem(THEME_KEY);
    else localStorage.setItem(THEME_KEY, theme);
  } catch {
    /* choice just won't persist */
  }
  const root = document.documentElement;
  if (!matchMedia("(prefers-reduced-motion: reduce)").matches) {
    root.classList.add("theme-fade"); // ease the brightness change (see globals.css)
    window.setTimeout(() => root.classList.remove("theme-fade"), 300);
  }
  if (theme === "system") root.removeAttribute("data-theme");
  else root.setAttribute("data-theme", theme);
  listeners.forEach((l) => l());
}
