import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Eye, FolderCog, Pause, Play, X } from "lucide-react";
import { Link, useNavigate } from "react-router-dom";
import { DayChart } from "@/components/DayChart";
import { EntryRow } from "@/components/parts";
import { useEngineState } from "@/components/Shell";
import { Empty, ErrorNote, Skeleton, useFeedback } from "@/components/ui";
import { api } from "@/lib/api";
import { clock, count, shortFolder } from "@/lib/format";

function Status() {
  const queries = useQueryClient();
  const { toast } = useFeedback();
  const { data: state } = useEngineState();
  const folders = useQuery({ queryKey: ["folders"], queryFn: api.folders });
  const rules = useQuery({ queryKey: ["rules"], queryFn: api.rules });
  const set = useMutation({
    mutationFn: (minutes: number | null | "resume") => (minutes === "resume" ? api.resume() : api.pause(minutes)),
    onSuccess: () => queries.invalidateQueries({ queryKey: ["state"] }),
    onError: (e) => toast(e.message, { bad: true }),
  });
  if (!state || !folders.data || !rules.data) return <Skeleton rows={2} />;

  const on = folders.data.filter((f) => f.enabled);
  const live = rules.data.filter((r) => r.enabled).length;
  const title = state.paused
    ? state.paused.until ? `Paused until ${clock(state.paused.until)}` : "Paused"
    : state.quiet ? "Quiet hours" : on.length ? `Watching ${on.length === 1 ? on[0].name : count(on.length, "folder")}` : "No folders watched";
  const held = state.paused || state.quiet;

  return (
    <header className="flex flex-wrap items-end justify-between gap-4">
      <div>
        <h1>{title}</h1>
        <p className="mt-1 text-soft">
          {held
            ? state.waiting_count ? `${count(state.waiting_count, "new file")} waiting to be sorted.` : "New files will wait until sorting starts again."
            : live ? `${count(live, "rule")} switched on.${state.waiting_count ? ` Waiting for ${count(state.waiting_count, "file")} to finish.` : ""}`
            : "No rules are switched on, so nothing will be moved."}
        </p>
      </div>
      <div className="flex flex-wrap gap-2">
        {state.paused ? (
          <button type="button" className="btn" onClick={() => set.mutate("resume")}>
            <Play size={16} aria-hidden /> Resume
          </button>
        ) : (
          <label className="btn relative">
            <Pause size={16} aria-hidden /> Pause
            <select
              aria-label="Pause sorting" className="absolute inset-0 w-full cursor-pointer opacity-0" value=""
              onChange={(e) => set.mutate(e.target.value === "0" ? null : Number(e.target.value))}
            >
              <option value="" disabled>Pause for…</option>
              <option value="30">30 minutes</option>
              <option value="60">1 hour</option>
              <option value="480">8 hours</option>
              <option value="0">Until I resume</option>
            </select>
          </label>
        )}
        <Link to="/organise" className="btn btn-main">Organise existing files</Link>
      </div>
    </header>
  );
}

function Notices() {
  const queries = useQueryClient();
  const { data: state } = useEngineState();
  const folders = useQuery({ queryKey: ["folders"], queryFn: api.folders });
  if (!state) return null;
  const broken = folders.data?.filter((f) => state.folder_problems[f.id]) ?? [];
  return (
    <>
      {state.old_engine_running && (
        <ErrorNote message="An older ValidFlow is still running in the background and sorting files with your old rules. Restart your computer to stop it." />
      )}
      {broken.map((f) => (
        <ErrorNote key={f.id} message={`${f.path}: ${state.folder_problems[f.id]}`} />
      ))}
      {state.upgraded_from_v1 && (
        <div className="flex items-start gap-3 rounded-lg bg-note-wash p-3">
          <p className="flex-1">
            <strong>Your rules from the previous version are here.</strong> Rules that deleted files now
            put them in ValidFlow’s bin, where you can undo it. <Link to="/rules" className="font-semibold underline">Check your rules</Link>
          </p>
          <button
            type="button" aria-label="Close this message" className="icon-btn"
            onClick={() => void api.upgradeSeen().then(() => queries.invalidateQueries({ queryKey: ["state"] }))}
          >
            <X size={16} aria-hidden />
          </button>
        </div>
      )}
    </>
  );
}

function Starters() {
  const navigate = useNavigate();
  const starters = useQuery({ queryKey: ["starters"], queryFn: api.starters, staleTime: Infinity });
  return (
    <section className="panel">
      <div className="p-4 pb-2">
        <h2>Start with a ready-made rule</h2>
        <p className="text-soft">You’ll see which of your files it matches before you save it.</p>
      </div>
      <ul className="grid sm:grid-cols-2">
        {starters.data?.slice(0, 6).map((s) => (
          <li key={s.key} className="border-t border-line sm:odd:border-r">
            <button type="button" className="h-full w-full px-4 py-3 text-left hover:bg-sunk" onClick={() => navigate("/rules/new", { state: s.rule })}>
              <span className="block font-semibold">{s.rule.name}</span>
              <span className="text-soft">{s.about}</span>
            </button>
          </li>
        ))}
      </ul>
      <p className="border-t border-line p-4">
        <Link to="/rules/new" className="font-semibold underline">Or build your own</Link>
      </p>
    </section>
  );
}

function Suggestions() {
  const navigate = useNavigate();
  const queries = useQueryClient();
  const { data } = useQuery({ queryKey: ["suggestions"], queryFn: api.suggestions, staleTime: 30_000 });
  if (!data?.length) return null;
  return (
    <section className="panel">
      <div className="p-4 pb-3">
        <h2>Suggested rules</h2>
        <p className="text-soft">Worked out on this computer from file names and types.</p>
      </div>
      <ul className="rows border-t border-line">
        {data.slice(0, 4).map((s) => {
          const move = s.rule.actions[0];
          return (
            <li key={s.key} className="px-4 py-3">
              <div className="flex items-start gap-2">
                <div className="min-w-0 flex-1">
                  <p className="font-semibold">{s.title}</p>
                  <p className="text-soft">{s.why}.</p>
                  {move.type === "move" && <p className="truncate text-soft" title={move.to}>Goes to {shortFolder(move.to)}</p>}
                </div>
                <button
                  type="button" className="icon-btn" aria-label={`Dismiss ${s.title}`} title="Dismiss"
                  onClick={() => void api.dismissSuggestion(s.key).then(() => queries.invalidateQueries({ queryKey: ["suggestions"] }))}
                >
                  <X size={16} aria-hidden />
                </button>
              </div>
              <button type="button" className="btn mt-2" onClick={() => navigate("/rules/new", { state: s.rule })}>
                <Eye size={16} aria-hidden /> Review rule
              </button>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

export function Overview() {
  const activity = useQuery({ queryKey: ["activity", "recent"], queryFn: () => api.activity({ limit: 6 }) });
  const stats = useQuery({ queryKey: ["stats"], queryFn: api.stats });
  const rules = useQuery({ queryKey: ["rules"], queryFn: api.rules });
  const folders = useQuery({ queryKey: ["folders"], queryFn: api.folders });
  const fresh = rules.data?.length === 0;

  return (
    <div className="space-y-6">
      <Status />
      <Notices />
      {fresh && <Starters />}
      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_19rem]">
        <div className="space-y-6">
          <section className="panel">
            <div className="flex items-center justify-between p-4 pb-3">
              <h2>Recent activity</h2>
              <Link to="/activity" className="font-semibold underline">See all</Link>
            </div>
            <div className="border-t border-line">
              {activity.isPending && <Skeleton rows={4} />}
              {activity.isError && <div className="p-4"><ErrorNote message={activity.error.message} retry={() => void activity.refetch()} /></div>}
              {activity.data?.entries.length === 0 && (
                <Empty title="Nothing sorted yet">Files appear here as soon as a rule handles them.</Empty>
              )}
              <ul className="rows">
                {activity.data?.entries.map((e) => <EntryRow key={e.run_id} entry={e} compact />)}
              </ul>
            </div>
          </section>
          {stats.data && stats.data.total > 0 && (
            <section className="panel"><DayChart days={stats.data.days} /></section>
          )}
        </div>
        <div className="space-y-6">
          <Suggestions />
          <section className="panel">
            <div className="flex items-center justify-between p-4 pb-3">
              <h2>Watched folders</h2>
              <Link to="/settings" className="icon-btn" aria-label="Change watched folders" title="Change"><FolderCog size={17} aria-hidden /></Link>
            </div>
            <ul className="rows border-t border-line">
              {folders.data?.map((f) => (
                <li key={f.id} className="px-4 py-2.5">
                  <p className="truncate font-medium" title={f.path}>{f.name}</p>
                  <p className="text-soft">{!f.enabled ? "Switched off" : !f.exists ? "Not found" : f.recursive ? "Includes subfolders" : "Top level only"}</p>
                </li>
              ))}
              {folders.data?.length === 0 && <li className="px-4 py-3 text-soft">Add a folder in Settings to start.</li>}
            </ul>
          </section>
        </div>
      </div>
    </div>
  );
}
