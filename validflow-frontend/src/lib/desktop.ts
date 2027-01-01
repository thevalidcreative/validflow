/** Everything that only works inside the desktop app. In a browser these do nothing. */

import { invoke, isTauri } from "@tauri-apps/api/core";
import { listen } from "@tauri-apps/api/event";

export const inDesktop = isTauri();

export type EngineStatus =
  | { state: "starting" }
  | { state: "ready"; url: string; token: string }
  | { state: "failed"; message: string };

export async function engineStatus(): Promise<EngineStatus> {
  if (inDesktop) return invoke<EngineStatus>("engine_status");
  // `npm run dev` in a browser, for working on the interface.
  const token = import.meta.env.VITE_VALIDFLOW_TOKEN as string | undefined;
  const url = (import.meta.env.VITE_BACKEND_URL as string | undefined) ?? "http://127.0.0.1:4427";
  return token
    ? { state: "ready", url, token }
    : { state: "failed", message: "Set VITE_VALIDFLOW_TOKEN to use ValidFlow in a browser" };
}

export const restartEngine = () => (inDesktop ? invoke<void>("restart_engine") : Promise.resolve());

export async function pickFolder(start?: string): Promise<string | null> {
  const { open } = await import("@tauri-apps/plugin-dialog");
  const picked = await open({
    directory: true,
    multiple: false,
    defaultPath: start && !/[~{]/.test(start) ? start : undefined,
  });
  return typeof picked === "string" ? picked : null;
}

export async function reveal(path: string): Promise<void> {
  const { revealItemInDir } = await import("@tauri-apps/plugin-opener");
  await revealItemInDir(path);
}

export async function saveRulesFile(contents: string): Promise<boolean> {
  if (inDesktop) return invoke<boolean>("save_rules_file", { contents });
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([contents], { type: "application/json" }));
  link.download = "validflow-rules.json";
  link.click();
  URL.revokeObjectURL(link.href);
  return true;
}

export async function notify(title: string, body: string): Promise<void> {
  if (!inDesktop) return;
  const n = await import("@tauri-apps/plugin-notification");
  const allowed = (await n.isPermissionGranted()) || (await n.requestPermission()) === "granted";
  if (allowed) n.sendNotification({ title, body });
}

export async function getStartAtLogin(): Promise<boolean> {
  const { isEnabled } = await import("@tauri-apps/plugin-autostart");
  return isEnabled();
}

export async function setStartAtLogin(on: boolean): Promise<void> {
  const { enable, disable } = await import("@tauri-apps/plugin-autostart");
  await (on ? enable() : disable());
}

export const setKeepInTray = (keep: boolean) =>
  inDesktop ? invoke<void>("set_keep_in_tray", { keep }) : Promise.resolve();

export const setTrayPaused = (paused: boolean) =>
  inDesktop ? invoke<void>("set_tray_paused", { paused }) : Promise.resolve();

/** Listen for an event from the app shell. Returns a function that stops listening. */
export function onShellEvent(name: string, handler: () => void): () => void {
  if (!inDesktop) return () => {};
  const stop = listen(name, handler);
  return () => void stop.then((off) => off());
}

export async function appVersion(): Promise<string | null> {
  if (!inDesktop) return null;
  const { getVersion } = await import("@tauri-apps/api/app");
  return getVersion();
}
