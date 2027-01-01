import { useSyncExternalStore } from "react";

export type Theme = "system" | "light" | "dark";
const KEY = "validflow-theme";
const dark = window.matchMedia("(prefers-color-scheme: dark)");
const listeners = new Set<() => void>();

export const getTheme = (): Theme => (localStorage.getItem(KEY) as Theme | null) ?? "system";

export function applyTheme() {
  const theme = getTheme();
  const on = theme === "dark" || (theme === "system" && dark.matches);
  document.documentElement.dataset.theme = on ? "dark" : "light";
}

export function setTheme(theme: Theme) {
  localStorage.setItem(KEY, theme);
  applyTheme();
  listeners.forEach((l) => l());
}

dark.addEventListener("change", applyTheme);

export const useTheme = () =>
  useSyncExternalStore((l) => {
    listeners.add(l);
    return () => listeners.delete(l);
  }, getTheme);
