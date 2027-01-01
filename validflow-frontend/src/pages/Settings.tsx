import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Trash2 } from "lucide-react";
import { useState } from "react";
import { FolderInput } from "@/components/FolderInput";
import { ErrorNote, SettingRow, Skeleton, Switch, useFeedback } from "@/components/ui";
import { api } from "@/lib/api";
import { appVersion, getStartAtLogin, inDesktop, setStartAtLogin } from "@/lib/desktop";
import { setTheme, type Theme, useTheme } from "@/lib/theme";
import type { Folder, FolderInput as FolderBody, Preferences } from "@/lib/types";

function Folders() {
  const queries = useQueryClient();
  const { toast, confirm } = useFeedback();
  const folders = useQuery({ queryKey: ["folders"], queryFn: api.folders });
  const [path, setPath] = useState("");
  const refresh = () => {
    for (const key of ["folders", "state", "suggestions"]) void queries.invalidateQueries({ queryKey: [key] });
  };
  const fail = (e: Error) => toast(e.message, { bad: true });
  const add = useMutation({
    mutationFn: () => api.addFolder({ path, recursive: false, enabled: true, sweep_minutes: 0 }),
    onSuccess: () => { setPath(""); refresh(); }, onError: fail,
  });
  const save = (f: Folder, part: Partial<FolderBody>) => {
    const { path, recursive, enabled, sweep_minutes } = { ...f, ...part };
    void api.saveFolder(f.id, { path, recursive, enabled, sweep_minutes }).then(refresh, fail);
  };
  const remove = async (f: Folder) => {
    const yes = await confirm({ title: `Stop watching ${f.name}?`, yes: "Stop watching", body: <p>The folder and its files stay as they are.</p> });
    if (yes) await api.removeFolder(f.id).then(refresh, fail);
  };
  return (
    <section className="panel" aria-labelledby="folders">
      <div className="p-4 pb-3">
        <h2 id="folders">Watched folders</h2>
        <p className="text-soft">Rules run on new files in these folders.</p>
      </div>
      {folders.isPending && <Skeleton rows={2} />}
      {folders.isError && <div className="p-4"><ErrorNote message={folders.error.message} /></div>}
      <ul className="rows border-t border-line">
        {folders.data?.map((f) => (
          <li key={f.id} className="p-4">
            <div className="flex items-center gap-3">
              <Switch label={`Watch ${f.path}`} checked={f.enabled} onChange={(enabled) => save(f, { enabled })} />
              <p className="min-w-0 flex-1 truncate font-medium" title={f.path}>{f.path}</p>
              {!f.exists && <span className="font-medium text-bad">Not found</span>}
              <button type="button" className="icon-btn" aria-label={`Stop watching ${f.path}`} title="Stop watching" onClick={() => void remove(f)}><Trash2 size={17} aria-hidden /></button>
            </div>
            <div className="mt-2 flex flex-wrap items-center gap-x-6 gap-y-2 pl-13">
              <label className="flex items-center gap-2"><input type="checkbox" checked={f.recursive} onChange={(e) => save(f, { recursive: e.target.checked })} /> Include subfolders</label>
              <label className="flex items-center gap-2">
                Also check existing files
                <select className="field w-auto!" value={f.sweep_minutes} onChange={(e) => save(f, { sweep_minutes: Number(e.target.value) })}>
                  <option value={0}>never</option><option value={60}>every hour</option><option value={1440}>every day</option>
                </select>
              </label>
            </div>
          </li>
        ))}
      </ul>
      <form className="border-t border-line p-4" onSubmit={(e) => { e.preventDefault(); add.mutate(); }}>
        <div className="flex flex-wrap gap-2">
          <FolderInput label="Folder to watch" placeholder="~/Desktop" value={path} onChange={setPath} />
          <button type="submit" className="btn" disabled={!path.trim() || add.isPending}>Add folder</button>
        </div>
        <p className="mt-2 text-xs text-soft">Rules about age need a regular check, because an old file isn’t a new one.</p>
      </form>
    </section>
  );
}

function StartAtLogin() {
  const queries = useQueryClient();
  const { toast } = useFeedback();
  const on = useQuery({ queryKey: ["autostart"], queryFn: getStartAtLogin });
  return (
    <SettingRow title="Start when I log in" about="Opens quietly in the tray.">
      <Switch
        label="Start when I log in" checked={on.data ?? false} disabled={on.data === undefined}
        onChange={(v) => void setStartAtLogin(v)
          .catch((e) => toast(`That didn’t work: ${e}`, { bad: true }))
          .then(() => queries.invalidateQueries({ queryKey: ["autostart"] }))}
      />
    </SettingRow>
  );
}

export function Settings() {
  const queries = useQueryClient();
  const { toast } = useFeedback();
  const theme = useTheme();
  const settings = useQuery({ queryKey: ["settings"], queryFn: api.settings });
  const version = useQuery({ queryKey: ["version"], queryFn: appVersion, staleTime: Infinity });
  const save = useMutation({
    mutationFn: (p: Preferences) => api.saveSettings(p),
    onSuccess: (data) => queries.setQueryData(["settings"], data),
    onError: (e) => toast(e.message, { bad: true }),
  });
  const s = settings.data;
  const set = (part: Partial<Preferences>) => s && save.mutate({ ...s, ...part });

  return (
    <div className="space-y-6">
      <h1>Settings</h1>
      <Folders />
      {settings.isError && <ErrorNote message={settings.error.message} retry={() => void settings.refetch()} />}
      {settings.isPending && <section className="panel"><Skeleton rows={4} /></section>}
      {s && (
        <>
          <section className="panel rows" aria-label="Sorting">
            <SettingRow title="Quiet hours" about="New files wait, and are sorted when quiet hours end.">
              <div className="flex items-center gap-2">
                {s.quiet_hours.enabled && (
                  <>
                    <input type="time" aria-label="Quiet hours start" className="field w-auto!" value={s.quiet_hours.start} onChange={(e) => e.target.value && set({ quiet_hours: { ...s.quiet_hours, start: e.target.value } })} />
                    to
                    <input type="time" aria-label="Quiet hours end" className="field w-auto!" value={s.quiet_hours.end} onChange={(e) => e.target.value && set({ quiet_hours: { ...s.quiet_hours, end: e.target.value } })} />
                  </>
                )}
                <Switch label="Quiet hours" checked={s.quiet_hours.enabled} onChange={(enabled) => set({ quiet_hours: { ...s.quiet_hours, enabled } })} />
              </div>
            </SettingRow>
            <SettingRow title="Wait before sorting" about="How long a file must stay unchanged. Raise it if a program saves slowly.">
              <select aria-label="Wait before sorting" className="field w-auto!" value={s.settle_seconds} onChange={(e) => set({ settle_seconds: Number(e.target.value) })}>
                {[...new Set([1, 3, 10, 30, 60, s.settle_seconds])].sort((a, b) => a - b).map((n) => <option key={n} value={n}>{n === 1 ? "1 second" : `${n} seconds`}</option>)}
              </select>
            </SettingRow>
            <SettingRow title="Keep binned files" about="After this they go to your system recycle bin.">
              <select aria-label="Keep binned files" className="field w-auto!" value={s.bin_days} onChange={(e) => set({ bin_days: Number(e.target.value) })}>
                <option value={7}>7 days</option><option value={30}>30 days</option><option value={90}>90 days</option><option value={0}>Until I empty it</option>
              </select>
            </SettingRow>
          </section>
          <section className="panel rows" aria-label="App">
            <SettingRow title="Theme">
              <select aria-label="Theme" className="field w-auto!" value={theme} onChange={(e) => setTheme(e.target.value as Theme)}>
                <option value="system">Same as system</option><option value="light">Light</option><option value="dark">Dark</option>
              </select>
            </SettingRow>
            {inDesktop && (
              <>
                <SettingRow title="Notifications" about="When files are sorted while you’re in another window.">
                  <Switch label="Notifications" checked={s.notifications} onChange={(notifications) => set({ notifications })} />
                </SettingRow>
                <SettingRow title="Keep running when I close the window" about="ValidFlow stays in the tray. Switch off to quit instead.">
                  <Switch label="Keep running when I close the window" checked={s.keep_in_tray} onChange={(keep_in_tray) => set({ keep_in_tray })} />
                </SettingRow>
                <StartAtLogin />
              </>
            )}
          </section>
          <section className="panel p-4">
            <h2>Keyboard shortcuts</h2>
            <dl className="mt-2 grid grid-cols-[auto_1fr] gap-x-6 gap-y-1.5">
              {[["Ctrl or ⌘ + 1 to 5", "Go to a page"], ["Ctrl or ⌘ + N", "New rule"], ["Ctrl or ⌘ + S", "Save the rule you’re editing"], ["/", "Search activity"]].map(([keys, what]) => (
                <div key={keys} className="contents"><dt className="font-medium">{keys}</dt><dd className="text-soft">{what}</dd></div>
              ))}
            </dl>
          </section>
          <p className="text-soft">
            {version.data && `Version ${version.data}. `}Your rules and history are stored in <span className="break-all">{s.data_dir}</span>. Nothing leaves this computer.
          </p>
        </>
      )}
    </div>
  );
}
