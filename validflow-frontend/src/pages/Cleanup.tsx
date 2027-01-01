import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { FolderInput } from "@/components/FolderInput";
import { reportOutcome } from "@/components/parts";
import { Empty, ErrorNote, Spinner, useFeedback } from "@/components/ui";
import { api } from "@/lib/api";
import { bytes, count, shortFolder } from "@/lib/format";
import type { DuplicateResult, LargeResult, Outcome } from "@/lib/types";
import { useJob } from "@/lib/useJob";

const date = (ms: number) => new Date(ms).toLocaleDateString(undefined, { day: "numeric", month: "short", year: "numeric" });
const LIMIT = 100;

function Duplicates({ folder }: { folder: string }) {
  const scan = useJob<DuplicateResult>();
  const bin = useJob<Outcome>();
  const queries = useQueryClient();
  const { toast } = useFeedback();
  /** Which files to remove. The oldest copy of each group is kept to begin with. */
  const [remove, setRemove] = useState<Set<string>>(new Set());
  const run = async () => {
    const result = await scan.start(() => api.scanDuplicates(folder, 1));
    // Only what is on screen is ever ticked.
    setRemove(new Set(result?.groups.slice(0, LIMIT).flatMap((g) => g.files.slice(1).map((f) => f.path))));
  };
  const groups = scan.result?.groups.slice(0, LIMIT) ?? [];
  const freed = groups.reduce((n, g) => n + g.size * g.files.filter((f) => remove.has(f.path)).length, 0);

  const apply = async () => {
    const chosen = groups
      .map((g) => ({
        keep: g.files.find((f) => !remove.has(f.path))!.path,
        remove: g.files.filter((f) => remove.has(f.path)).map((f) => f.path),
      }))
      .filter((g) => g.remove.length);
    const outcome = await bin.start(() => api.binDuplicates(chosen));
    void queries.invalidateQueries();
    if (!outcome) return;
    reportOutcome(toast, outcome, "put in the bin");
    void run();
  };

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3">
        <button type="button" className="btn btn-main" disabled={!folder.trim() || scan.running || bin.running} onClick={() => void run()}>Find duplicates</button>
        {scan.running && <Spinner label={scan.total ? `Comparing ${scan.done} of ${scan.total}` : `${scan.done.toLocaleString()} files found`} />}
        {bin.running && <Spinner label="Comparing once more, then moving to the bin" />}
      </div>
      {(scan.error ?? bin.error) && <ErrorNote message={(scan.error ?? bin.error)!} />}
      {scan.result && !scan.running && (groups.length === 0 ? (
        <section className="panel"><Empty title="No duplicates">Every file in this folder is different.</Empty></section>
      ) : (
        <section className="panel">
          <div className="flex flex-wrap items-center justify-between gap-3 p-4">
            <p><strong>{bytes(scan.result.wasted)}</strong> is used by extra copies, in {count(scan.result.groups.length, "group")}.
              {scan.result.groups.length > LIMIT && ` Showing the largest ${LIMIT}.`}
              {scan.result.skipped > 0 && ` ${count(scan.result.skipped, "file")} couldn’t be read.`}</p>
            <button type="button" className="btn" disabled={!remove.size || bin.running} onClick={() => void apply()}>
              Bin {count(remove.size, "copy", "copies")} ({bytes(freed)})
            </button>
          </div>
          <ul className="rows border-t border-line">
            {groups.map((g) => (
              <li key={g.files[0].path} className="px-4 py-3">
                <p className="font-medium">{count(g.files.length, "identical file")}, {bytes(g.size)} each</p>
                <ul className="mt-1.5 space-y-1">
                  {g.files.map((f) => {
                    const gone = remove.has(f.path);
                    const lastKept = !gone && g.files.filter((x) => !remove.has(x.path)).length === 1;
                    return (
                      <li key={f.path}>
                        <label className="flex items-center gap-2.5" title={f.path}>
                          <input
                            type="checkbox" checked={gone} disabled={lastKept} aria-label={`Bin ${f.path}`}
                            onChange={(e) => {
                              const next = new Set(remove);
                              if (e.target.checked) next.add(f.path);
                              else next.delete(f.path);
                              setRemove(next);
                            }}
                          />
                          <span className={`min-w-0 flex-1 truncate ${gone ? "text-soft line-through" : ""}`}>{f.name} <span className="text-soft">in {shortFolder(f.folder)}</span></span>
                          <span className="shrink-0 text-soft">{gone ? date(f.modified) : "Keep"}</span>
                        </label>
                      </li>
                    );
                  })}
                </ul>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}

function LargeFiles({ folder }: { folder: string }) {
  const scan = useJob<LargeResult>();
  const bin = useJob<Outcome>();
  const queries = useQueryClient();
  const { toast } = useFeedback();
  const [minMb, setMinMb] = useState("100");
  const [days, setDays] = useState("0");
  const [chosen, setChosen] = useState<Set<string>>(new Set());
  const run = () => {
    setChosen(new Set());
    return scan.start(() => api.scanLarge(folder, Number(minMb), Number(days)));
  };
  const files = scan.result?.files.slice(0, LIMIT) ?? [];
  const selected = files.filter((f) => chosen.has(f.path));
  const apply = async () => {
    const outcome = await bin.start(() => api.binFiles(selected.map(({ path, size, mtime_ns }) => ({ path, size, mtime_ns }))));
    void queries.invalidateQueries();
    if (!outcome) return;
    reportOutcome(toast, outcome, "put in the bin");
    void run();
  };
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end gap-3">
        <label>Larger than
          <select className="field mt-1" value={minMb} onChange={(e) => setMinMb(e.target.value)}>
            <option value="0">Any size</option><option value="10">10 MB</option><option value="100">100 MB</option><option value="500">500 MB</option><option value="1024">1 GB</option>
          </select>
        </label>
        <label>Not changed for
          <select className="field mt-1" value={days} onChange={(e) => setDays(e.target.value)}>
            <option value="0">Any time</option><option value="30">30 days</option><option value="180">6 months</option><option value="365">1 year</option><option value="730">2 years</option>
          </select>
        </label>
        <button type="button" className="btn btn-main" disabled={!folder.trim() || scan.running || bin.running} onClick={() => void run()}>Find files</button>
        {scan.running && <Spinner label={`${scan.done.toLocaleString()} files checked`} />}
      </div>
      {(scan.error ?? bin.error) && <ErrorNote message={(scan.error ?? bin.error)!} />}
      {scan.result && !scan.running && (files.length === 0 ? (
        <section className="panel"><Empty title="Nothing that large or old">Try a smaller size or a shorter time.</Empty></section>
      ) : (
        <section className="panel">
          <div className="flex flex-wrap items-center justify-between gap-3 p-4">
            <p><strong>{count(scan.result.total, "file")}</strong>, {bytes(scan.result.bytes)} together.{scan.result.total > files.length && ` Showing the largest ${files.length}.`}</p>
            <button type="button" className="btn" disabled={!selected.length || bin.running} onClick={() => void apply()}>
              Bin {count(selected.length, "file")} ({bytes(selected.reduce((n, f) => n + f.size, 0))})
            </button>
          </div>
          <ul className="rows border-t border-line">
            {files.map((f) => (
              <li key={f.path}>
                <label className="flex items-center gap-3 px-4 py-2.5" title={f.path}>
                  <input
                    type="checkbox" checked={chosen.has(f.path)}
                    onChange={(e) => {
                      const next = new Set(chosen);
                      if (e.target.checked) next.add(f.path);
                      else next.delete(f.path);
                      setChosen(next);
                    }}
                  />
                  <span className="min-w-0 flex-1">
                    <span className="block truncate font-medium">{f.name}</span>
                    <span className="block truncate text-soft">{shortFolder(f.folder)} · changed {date(f.modified)}</span>
                  </span>
                  <span className="shrink-0 tabular-nums">{bytes(f.size)}</span>
                </label>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}

export function Cleanup() {
  const [tab, setTab] = useState<"duplicates" | "large">("duplicates");
  const folders = useQuery({ queryKey: ["folders"], queryFn: api.folders });
  const bin = useQuery({ queryKey: ["bin"], queryFn: api.bin });
  const settings = useQuery({ queryKey: ["settings"], queryFn: api.settings });
  const empty = useJob<Outcome>();
  const queries = useQueryClient();
  const { toast, confirm } = useFeedback();
  const [typed, setTyped] = useState<string | null>(null);
  const folder = typed ?? folders.data?.[0]?.path ?? "";

  const emptyBin = async () => {
    const yes = await confirm({
      title: "Empty ValidFlow’s bin?", yes: "Empty bin", danger: true,
      body: <p>{count(bin.data!.files, "file")} will go to your system recycle bin. You won’t be able to undo them from ValidFlow any more.</p>,
    });
    if (!yes) return;
    const outcome = await empty.start(api.emptyBin);
    void queries.invalidateQueries();
    if (outcome) reportOutcome(toast, outcome, "sent to the system recycle bin");
  };

  return (
    <div className="space-y-6">
      <header>
        <h1>Clean up</h1>
        <p className="mt-1 text-soft">Find files you may not need. What you choose goes to ValidFlow’s bin, and you can undo it from Activity.</p>
      </header>
      <section className="panel flex flex-wrap items-center justify-between gap-3 p-4">
        <div>
          <h2>ValidFlow’s bin</h2>
          <p className="text-soft">
            {bin.data?.files
              ? `${count(bin.data.files, "file")}, ${bytes(bin.data.bytes)}. ${settings.data?.bin_days ? `Each goes to your system recycle bin after ${count(settings.data.bin_days, "day")}.` : "Kept until you empty it."}`
              : "Empty."}
          </p>
        </div>
        <div className="flex gap-2">
          <Link to="/activity" className="btn">See activity</Link>
          <button type="button" className="btn" disabled={!bin.data?.files || empty.running} onClick={() => void emptyBin()}>Empty bin</button>
        </div>
      </section>
      {empty.error && <ErrorNote message={empty.error} />}
      <div>
        <p className="mb-1.5 font-semibold">Folder to check</p>
        <FolderInput label="Folder to check" value={folder} onChange={setTyped} />
        <p className="mt-1 text-xs text-soft">Includes subfolders. Hidden files, apps and code projects are skipped.</p>
      </div>
      <div role="group" aria-label="What to find" className="inline-flex rounded-md border-[1.5px] border-ink">
        {([["duplicates", "Duplicates"], ["large", "Large and old files"]] as const).map(([key, label]) => (
          <button key={key} type="button" aria-pressed={tab === key} onClick={() => setTab(key)} className={`min-h-8 px-4 font-semibold ${tab === key ? "bg-ink text-ground" : ""}`}>{label}</button>
        ))}
      </div>
      {tab === "duplicates" ? <Duplicates key={folder} folder={folder} /> : <LargeFiles key={folder} folder={folder} />}
    </div>
  );
}
