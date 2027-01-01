import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useId, useRef, useState } from "react";
import { useBlocker, useLocation, useNavigate, useParams } from "react-router-dom";
import { ActionEditor } from "@/components/ActionEditor";
import { ConditionEditor } from "@/components/ConditionEditor";
import { RulePreview } from "@/components/RulePreview";
import { Dialog, ErrorNote, Skeleton, Switch, useFeedback } from "@/components/ui";
import { api } from "@/lib/api";
import { emptyRule } from "@/lib/rules";
import type { RuleInput } from "@/lib/types";

export function RuleEditor() {
  const { id } = useParams();
  const location = useLocation();
  const rules = useQuery({ queryKey: ["rules"], queryFn: api.rules, enabled: Boolean(id) });
  if (!id) {
    // The key restarts the form when another ready-made rule is opened.
    return <Editor key={location.key} initial={(location.state as RuleInput | null) ?? emptyRule()} />;
  }
  if (rules.isPending) return <Skeleton rows={6} />;
  const rule = rules.data?.find((r) => String(r.id) === id);
  if (!rule) return <ErrorNote message={rules.error?.message ?? "That rule no longer exists"} />;
  const { name, enabled, stop_on_match, folder_ids, conditions, actions } = rule;
  return <Editor key={id} id={rule.id} initial={{ name, enabled, stop_on_match, folder_ids, conditions, actions }} />;
}

function Editor({ id, initial }: { id?: number; initial: RuleInput }) {
  const [start] = useState(initial);
  const [rule, setRule] = useState(start);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const saved = useRef(false);
  const navigate = useNavigate();
  const queries = useQueryClient();
  const { toast } = useFeedback();
  const nameId = useId();
  const nameInput = useRef<HTMLInputElement>(null);
  const folders = useQuery({ queryKey: ["folders"], queryFn: api.folders });
  const change = (part: Partial<RuleInput>) => setRule((r) => ({ ...r, ...part }));
  const dirty = JSON.stringify(rule) !== JSON.stringify(start);
  const blocker = useBlocker(() => dirty && !saved.current);

  const save = async () => {
    if (!rule.name.trim()) {
      setError("Give the rule a name");
      nameInput.current?.focus();
      return;
    }
    setSaving(true);
    setError(null);
    try {
      await (id ? api.saveRule(id, rule) : api.addRule(rule));
      saved.current = true;
      await queries.invalidateQueries({ queryKey: ["rules"] });
      void queries.invalidateQueries({ queryKey: ["suggestions"] });
      toast(
        rule.enabled ? `“${rule.name.trim()}” is on for new files.` : `“${rule.name.trim()}” saved, switched off.`,
        rule.enabled ? { action: { label: "Organise existing files", run: () => void navigate("/organise") } } : undefined,
      );
      void navigate("/rules");
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setSaving(false);
    }
  };

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") {
        e.preventDefault();
        void save();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const chosen = rule.folder_ids;
  return (
    <form className="space-y-6" noValidate onSubmit={(e) => { e.preventDefault(); void save(); }}>
      <header className="flex flex-wrap items-end justify-between gap-4">
        <h1>{id ? "Edit rule" : "New rule"}</h1>
        <div className="flex gap-2">
          <button type="button" className="btn" onClick={() => void navigate("/rules")}>Cancel</button>
          <button type="submit" className="btn btn-main" disabled={saving}>Save rule</button>
        </div>
      </header>
      {error && <ErrorNote message={error} />}

      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_20rem]">
        <div className="space-y-4">
          <section className="panel p-4">
            <label htmlFor={nameId} className="font-semibold">Name</label>
            <input
              id={nameId} ref={nameInput} className="field mt-1.5" placeholder="Invoices" maxLength={120} value={rule.name}
              aria-invalid={Boolean(error) && !rule.name.trim()} onChange={(e) => change({ name: e.target.value })}
            />
          </section>
          <section className="panel p-4" aria-labelledby="when">
            <h2 id="when" className="mb-2">When a file matches</h2>
            <ConditionEditor value={rule.conditions} onChange={(conditions) => change({ conditions })} />
          </section>
          <section className="panel p-4" aria-labelledby="then">
            <h2 id="then">Do this, in order</h2>
            <ActionEditor value={rule.actions} onChange={(actions) => change({ actions })} />
          </section>
          <section className="panel rows" aria-label="Options">
            {(folders.data?.length ?? 0) > 1 && (
              <fieldset className="p-4">
                <legend className="float-left w-full font-medium">Folders</legend>
                <label className="clear-both flex items-center gap-2 pt-2">
                  <input type="checkbox" checked={chosen === null} onChange={(e) => change({ folder_ids: e.target.checked ? null : folders.data!.map((f) => f.id) })} />
                  All watched folders
                </label>
                {chosen !== null && folders.data!.map((f) => (
                  <label key={f.id} className="mt-1.5 ml-6 flex items-center gap-2">
                    <input
                      type="checkbox" checked={chosen.includes(f.id)}
                      onChange={(e) => change({ folder_ids: e.target.checked ? [...chosen, f.id] : chosen.filter((x) => x !== f.id) })}
                    />
                    <span className="truncate">{f.path}</span>
                  </label>
                ))}
                {chosen?.length === 0 && <p className="mt-2 text-bad">Choose at least one folder, or the rule won’t do anything.</p>}
              </fieldset>
            )}
            <div className="flex items-center justify-between gap-4 p-4">
              <div>
                <p className="font-medium">Stop after this rule</p>
                <p className="text-soft">Switch off to let the rules below it act on the same file.</p>
              </div>
              <Switch label="Stop after this rule" checked={rule.stop_on_match} onChange={(stop_on_match) => change({ stop_on_match })} />
            </div>
            <div className="flex items-center justify-between gap-4 p-4">
              <p className="font-medium">Rule is on</p>
              <Switch label="Rule is on" checked={rule.enabled} onChange={(enabled) => change({ enabled })} />
            </div>
          </section>
        </div>
        <RulePreview rule={rule} />
      </div>

      {blocker.state === "blocked" && (
        <Dialog
          title="Leave without saving?" onClose={() => blocker.reset()}
          actions={
            <>
              <button type="button" className="btn btn-danger" onClick={() => blocker.proceed()}>Discard changes</button>
              <button type="button" className="btn btn-main" onClick={() => blocker.reset()}>Keep editing</button>
            </>
          }
        >
          <p>Your changes to this rule will be lost.</p>
        </Dialog>
      )}
    </form>
  );
}
