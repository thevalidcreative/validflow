import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Activity, Gauge, Settings, Sparkles, Workflow } from "lucide-react";
import { useEffect, useRef } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { api } from "@/lib/api";
import { notify, onShellEvent, setKeepInTray, setTrayPaused } from "@/lib/desktop";
import { count, fileName, shortFolder } from "@/lib/format";
import type { Entry } from "@/lib/types";

const PAGES = [
  { to: "/", label: "Overview", icon: Gauge },
  { to: "/rules", label: "Rules", icon: Workflow },
  { to: "/activity", label: "Activity", icon: Activity },
  { to: "/cleanup", label: "Clean up", icon: Sparkles },
  { to: "/settings", label: "Settings", icon: Settings },
];

export const useEngineState = () =>
  useQuery({
    queryKey: ["state"], queryFn: api.state, refetchInterval: 2000, refetchIntervalInBackground: true,
  });

export function summarise(entries: Entry[]): { title: string; body: string } | null {
  const automatic = entries.filter((e) => e.trigger === "watch");
  const failed = automatic.filter((e) => e.steps.some((s) => s.status === "failed"));
  const sorted = automatic.filter((e) => !failed.includes(e));
  if (sorted.length) {
    const last = sorted[0].steps.at(-1)!;
    const where = last.action === "bin" ? "Bin" : last.dst ? shortFolder(last.dst.replace(/[/\\][^/\\]*$/, "")) : "";
    return {
      title: `${count(sorted.length, "file")} sorted${failed.length ? `, ${failed.length} failed` : ""}`,
      body: sorted.length === 1 ? `${sorted[0].name} → ${where}` : sorted.slice(0, 3).map((e) => e.name).join(", "),
    };
  }
  if (failed.length) {
    return { title: `${count(failed.length, "file")} couldn’t be sorted`, body: fileName(failed[0].steps[0].src) };
  }
  return null;
}

/** Things that must keep working while the window is hidden in the tray. */
function useBackgroundWork() {
  const queries = useQueryClient();
  const state = useEngineState();
  const settings = useQuery({ queryKey: ["settings"], queryFn: api.settings });
  const latest = state.data?.latest_activity;
  const seen = useRef<number | null>(null);
  const paused = Boolean(state.data?.paused);

  useEffect(() => {
    if (latest === undefined) return;
    const before = seen.current;
    seen.current = latest;
    if (before === null || latest <= before) return;
    for (const key of ["activity", "stats", "rules", "bin", "suggestions", "errors"]) {
      void queries.invalidateQueries({ queryKey: [key] });
    }
    if (settings.data?.notifications && !document.hasFocus()) {
      void api.activity({ limit: 50 }).then(({ entries }) => {
        const message = summarise(entries.filter((e) => e.steps.some((s) => s.id > before)));
        if (message) void notify(message.title, message.body).catch(() => {});
      }, () => {});
    }
  }, [latest, queries, settings.data?.notifications]);

  useEffect(() => {
    void setTrayPaused(paused).catch(() => {});
  }, [paused]);
  const keep = settings.data?.keep_in_tray;
  useEffect(() => {
    if (keep !== undefined) void setKeepInTray(keep).catch(() => {});
  }, [keep]);

  useEffect(
    () =>
      onShellEvent("tray-toggle-pause", () => {
        void (paused ? api.resume() : api.pause(null)).then(() =>
          queries.invalidateQueries({ queryKey: ["state"] }),
        );
      }),
    [paused, queries],
  );
  useEffect(
    () =>
      onShellEvent("hidden-to-tray", () => {
        if (localStorage.getItem("validflow-tray-told")) return;
        localStorage.setItem("validflow-tray-told", "1");
        void notify("ValidFlow is still sorting", "Use its tray icon to open or quit it.").catch(() => {});
      }),
    [],
  );
}

export function Shell() {
  useBackgroundWork();
  const navigate = useNavigate();
  const { pathname } = useLocation();
  const main = useRef<HTMLElement>(null);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!(e.ctrlKey || e.metaKey) || e.altKey || document.querySelector("dialog[open]")) return;
      const page = PAGES[Number(e.key) - 1];
      if (page) void navigate(page.to);
      else if (e.key.toLowerCase() === "n" && !e.shiftKey) void navigate("/rules/new");
      else return;
      e.preventDefault();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [navigate]);

  useEffect(() => {
    // Braces matter: newer browsers return a promise here, which React would call as clean-up.
    main.current?.scrollTo(0, 0);
  }, [pathname]);

  return (
    <div className="flex h-full">
      <a
        href="#main" onClick={(e) => { e.preventDefault(); main.current?.focus(); }}
        className="btn btn-main fixed top-2 left-2 z-50 -translate-y-20 focus:translate-y-0"
      >
        Skip to content
      </a>
      <nav aria-label="Main" className="flex w-16 shrink-0 flex-col gap-1 bg-rail p-2 text-[#eceee9] lg:w-52 lg:p-3">
        <div className="mb-4 flex items-center gap-2.5 p-1 text-base font-bold">
          <img src="/mark.svg" alt="" className="size-9 rounded-md bg-white p-0.5" />
          <span className="max-lg:sr-only">ValidFlow</span>
        </div>
        {PAGES.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to} to={to} end={to === "/"} title={label}
            className={({ isActive }) =>
              `flex min-h-10 items-center gap-3 rounded-md px-3 font-medium max-lg:justify-center ${isActive ? "bg-signal text-[#15171a]" : "hover:bg-white/10"}`
            }
          >
            <Icon size={18} aria-hidden className="shrink-0" />
            <span className="max-lg:sr-only">{label}</span>
          </NavLink>
        ))}
      </nav>
      <main id="main" ref={main} tabIndex={-1} className="min-w-0 flex-1 overflow-y-auto outline-none">
        <div className="mx-auto max-w-5xl p-5 pb-16 lg:p-8">
          <Outlet />
        </div>
      </main>
    </div>
  );
}
