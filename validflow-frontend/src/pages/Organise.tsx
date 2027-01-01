import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { Place, reportOutcome, useUndo } from "@/components/parts";
import { Empty, ErrorNote, Spinner, useFeedback } from "@/components/ui";
import { api } from "@/lib/api";
import { bytes, count } from "@/lib/format";
import type { Outcome, PlannedFile } from "@/lib/types";
import { useJob } from "@/lib/useJob";

const PAGE = 200;

export function Organise() {
  const preview = useJob<{ checked: number; files: PlannedFile[] }>();
  const run = useJob<Outcome>();
  const [skip, setSkip] = useState<Set<string>>(new Set());
  const [shown, setShown] = useState(PAGE);
  const queries = useQueryClient();
  const navigate = useNavigate();
  const { toast } = useFeedback();
  const { undo } = useUndo();
  const { start } = preview;

  useEffect(() => {
    const timer = setTimeout(() => void start(api.organisePreview), 0);
    return () => clearTimeout(timer);
  }, [start]);

  const files = preview.result?.files ?? [];
  const chosen = files.filter((f) => !skip.has(f.path));

  const apply = async () => {
    const items = chosen.map(({ path, folder_id, token }) => ({ path, folder_id, token }));
    const outcome = await run.start(() => api.organiseRun(items));
    void queries.invalidateQueries();
    if (!outcome) return;
    const batch = outcome.batch_id;
    reportOutcome(toast, outcome, "organised", batch ? () => void undo({ batch_id: batch }) : undefined);
    void navigate("/activity");
  };

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1>Organise existing files</h1>
          <p className="mt-1 text-soft">This is a preview. Nothing moves until you say so, and you can undo it all after.</p>
        </div>
        {files.length > 0 && (
          <button type="button" className="btn btn-main" disabled={run.running || !chosen.length} onClick={() => void apply()}>
            Organise {count(chosen.length, "file")}
          </button>
        )}
      </header>
      {(preview.error || run.error) && (
        <ErrorNote message={(preview.error || run.error)!} retry={() => void start(api.organisePreview)} />
      )}
      {run.running && <Spinner label={`Organising: ${run.done} of ${run.total ?? chosen.length}`} />}
      {preview.running && <Spinner label={`Checking files: ${preview.done.toLocaleString()} so far`} />}
      {preview.result && !run.running && (
        <section className="panel">
          {files.length === 0 ? (
            <Empty title="Everything is in its place">
              <p>{count(preview.result.checked, "file")} checked, and no rule wants to change any of them.</p>
              <Link to="/rules" className="btn mt-4">See your rules</Link>
            </Empty>
          ) : (
            <>
              <label className="flex items-center gap-3 border-b border-line px-4 py-3 font-medium">
                <input
                  type="checkbox" checked={chosen.length === files.length}
                  ref={(el) => { if (el) el.indeterminate = chosen.length > 0 && chosen.length < files.length; }}
                  onChange={(e) => setSkip(e.target.checked ? new Set() : new Set(files.map((f) => f.path)))}
                />
                {chosen.length} of {files.length} selected
              </label>
              <ul className="rows">
                {files.slice(0, shown).map((f) => (
                  <li key={f.path}>
                    <label className={`flex items-center gap-3 px-4 py-2.5 ${skip.has(f.path) ? "off" : ""}`}>
                      <input
                        type="checkbox" checked={!skip.has(f.path)}
                        onChange={(e) => {
                          const next = new Set(skip);
                          if (e.target.checked) next.delete(f.path);
                          else next.add(f.path);
                          setSkip(next);
                        }}
                      />
                      <span className="min-w-0 flex-1">
                        <span className="flex items-center gap-2.5">
                          <span className="min-w-16 truncate font-medium" title={f.path}>{f.name}</span>
                          <span className="route" aria-hidden />
                          {f.steps.map((s, i) => <Place key={i} action={s.action} to={s.to} />)}
                        </span>
                        <span className="mt-0.5 block truncate text-soft">
                          {bytes(f.size)} · {f.why.map((w) => `${w.rule}: ${w.why.join(", ")}`).join("; ")}
                        </span>
                      </span>
                    </label>
                  </li>
                ))}
              </ul>
              {files.length > shown && (
                <div className="border-t border-line p-3 text-center">
                  <button type="button" className="btn" onClick={() => setShown(shown + PAGE)}>Show more</button>
                </div>
              )}
            </>
          )}
        </section>
      )}
    </div>
  );
}
