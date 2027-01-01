import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowDown, ArrowUp, Download, Plus, Trash2, Upload } from "lucide-react";
import { useRef } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ActionIcon } from "@/components/parts";
import { Empty, ErrorNote, Skeleton, Switch, useFeedback } from "@/components/ui";
import { api } from "@/lib/api";
import { saveRulesFile } from "@/lib/desktop";
import { count } from "@/lib/format";
import { describeAction, describeConditions } from "@/lib/rules";
import type { Rule } from "@/lib/types";

export function Rules() {
  const queries = useQueryClient();
  const navigate = useNavigate();
  const { toast, confirm } = useFeedback();
  const fileInput = useRef<HTMLInputElement>(null);
  const rules = useQuery({ queryKey: ["rules"], queryFn: api.rules });
  const starters = useQuery({ queryKey: ["starters"], queryFn: api.starters, staleTime: Infinity });
  const refresh = () => queries.invalidateQueries({ queryKey: ["rules"] });
  const failed = (e: Error) => {
    toast(e.message, { bad: true });
    void refresh();
  };

  const toggle = useMutation({
    mutationFn: ({ rule, on }: { rule: Rule; on: boolean }) => api.switchRule(rule.id, on),
    onSuccess: refresh, onError: failed,
  });
  const order = useMutation({
    mutationFn: api.orderRules, onError: failed,
    onSuccess: (next) => queries.setQueryData(["rules"], next),
  });

  const swap = (index: number, by: number) => {
    const ids = rules.data!.map((r) => r.id);
    [ids[index], ids[index + by]] = [ids[index + by], ids[index]];
    order.mutate(ids);
  };
  const remove = async (rule: Rule) => {
    const yes = await confirm({
      title: `Delete “${rule.name}”?`, yes: "Delete rule", danger: true,
      body: <p>Files it has already moved stay where they are, and you can still undo them.</p>,
    });
    if (yes) await api.removeRule(rule.id).then(refresh, failed);
  };
  const save = async () => {
    try {
      const data = await api.exportRules();
      if (await saveRulesFile(JSON.stringify(data, null, 2))) toast("Rules saved to a file.");
    } catch (e) {
      toast(`The rules weren’t saved: ${(e as Error).message ?? e}`, { bad: true });
    }
  };
  const load = async (file: File) => {
    let data: unknown;
    try {
      data = JSON.parse(await file.text());
    } catch {
      toast("That file isn’t a ValidFlow rules file", { bad: true });
      return;
    }
    await api.importRules(data).then(({ added }) => {
      toast(`${count(added, "rule")} added, switched off. Check each one, then switch it on.`);
      void refresh();
    }, failed);
  };

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1>Rules</h1>
          <p className="mt-1 text-soft">Checked from top to bottom for every new file.</p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button type="button" className="btn" onClick={() => fileInput.current?.click()}><Upload size={16} aria-hidden /> Import</button>
          <input
            ref={fileInput} type="file" accept=".json,application/json" className="hidden" aria-label="Rules file"
            onChange={(e) => {
              const file = e.target.files?.[0];
              e.target.value = "";
              if (file) void load(file);
            }}
          />
          <button type="button" className="btn" disabled={!rules.data?.length} onClick={() => void save()}><Download size={16} aria-hidden /> Export</button>
          <Link to="/rules/new" className="btn btn-main"><Plus size={16} aria-hidden /> New rule</Link>
        </div>
      </header>

      <section className="panel">
        {rules.isPending && <Skeleton rows={4} />}
        {rules.isError && <div className="p-4"><ErrorNote message={rules.error.message} retry={() => void rules.refetch()} /></div>}
        {rules.data?.length === 0 && (
          <Empty title="No rules yet">
            <p>A rule says which files to look for and where they should go.</p>
            <Link to="/rules/new" className="btn btn-main mt-4">Build a rule</Link>
          </Empty>
        )}
        <ol className="rows">
          {rules.data?.map((rule, i) => (
            <li key={rule.id} className={`flex items-center gap-3 px-4 py-3 ${rule.enabled ? "" : "off"}`}>
              <Switch label={`${rule.name}, on or off`} checked={rule.enabled} onChange={(on) => toggle.mutate({ rule, on })} />
              <div className="min-w-0 flex-1">
                <Link to={`/rules/${rule.id}`} className="font-semibold hover:underline">{rule.name}</Link>
                <div className="mt-1 flex items-center gap-2.5">
                  <span className="min-w-0 text-soft">
                    If {describeConditions(rule.conditions)}
                  </span>
                  <span className="route" aria-hidden />
                  <span className="flex max-w-[55%] shrink-0 gap-1.5">
                    {rule.actions.map((a, n) => (
                      <span key={n} className="place min-w-0" title={"to" in a && a.to ? a.to : "template" in a ? a.template : undefined}>
                        <ActionIcon type={a.type} />
                        <span className="truncate">{describeAction(a)}</span>
                      </span>
                    ))}
                  </span>
                </div>
                <p className="mt-1 text-xs text-soft">
                  {rule.match_count ? `${count(rule.match_count, "file")} handled` : "No files handled yet"}
                  {!rule.stop_on_match && " · later rules also run"}
                </p>
              </div>
              <div className="flex">
                <button type="button" className="icon-btn" aria-label={`Move ${rule.name} up`} title="Move up" disabled={i === 0 || order.isPending} onClick={() => swap(i, -1)}><ArrowUp size={17} aria-hidden /></button>
                <button type="button" className="icon-btn" aria-label={`Move ${rule.name} down`} title="Move down" disabled={i === rules.data.length - 1 || order.isPending} onClick={() => swap(i, 1)}><ArrowDown size={17} aria-hidden /></button>
                <button type="button" className="icon-btn" aria-label={`Delete ${rule.name}`} title="Delete" onClick={() => void remove(rule)}><Trash2 size={17} aria-hidden /></button>
              </div>
            </li>
          ))}
        </ol>
      </section>

      <section>
        <h2>Ready-made rules</h2>
        <p className="text-soft">Each opens in the builder, so you can change it and see what it matches first.</p>
        <ul className="mt-3 grid gap-2 sm:grid-cols-2">
          {starters.data?.map((s) => (
            <li key={s.key}>
              <button type="button" className="panel h-full w-full px-4 py-3 text-left hover:border-ink" onClick={() => navigate("/rules/new", { state: s.rule })}>
                <span className="block font-semibold">{s.rule.name}</span>
                <span className="text-soft">{s.about}</span>
              </button>
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}
