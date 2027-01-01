import { useQueryClient } from "@tanstack/react-query";
import { Archive, CircleSlash, Copy, Folder, FolderOpen, Pencil, Trash2, Undo2 } from "lucide-react";
import { useState } from "react";
import { api } from "@/lib/api";
import { inDesktop, reveal } from "@/lib/desktop";
import { bytes, clock, count, fileName, parentPath, shortFolder } from "@/lib/format";
import { PAST } from "@/lib/rules";
import type { ActionType, Entry, Outcome, Step } from "@/lib/types";
import { useFeedback } from "./ui";

const ICONS: Record<ActionType, typeof Folder> = {
  move: Folder, copy: Copy, rename: Pencil, zip: Archive, bin: Trash2, ignore: CircleSlash,
};

export function ActionIcon({ type, size = 15 }: { type: ActionType; size?: number }) {
  const Icon = ICONS[type];
  return <Icon size={size} className="shrink-0" aria-hidden />;
}

/** Where one step takes a file, drawn as a folder tab. */
export function Place({ action, to }: { action: ActionType; to: string | null }) {
  const label =
    action === "bin" ? "Bin" : !to ? "Left alone" : action === "rename" ? fileName(to)
      : action === "zip" ? fileName(to) : shortFolder(parentPath(to));
  return (
    <span className="place" title={to ?? undefined}>
      <ActionIcon type={action} />
      <span className="truncate">{label}</span>
    </span>
  );
}

export function reportOutcome(
  toast: ReturnType<typeof useFeedback>["toast"], o: Outcome, done: string,
  undo?: () => void,
) {
  const problem = o.messages[0] ? ` ${o.messages[0]}.` : "";
  if (o.failed) {
    toast(`${o.done ? `${count(o.done, "file")} ${done}. ` : ""}${count(o.failed, "file")} not changed.${problem}`, { bad: true });
  } else {
    toast(`${count(o.done, "file")} ${done}.${problem}`, undo && { action: { label: "Undo", run: undo } });
  }
}

export function useUndo() {
  const queries = useQueryClient();
  const { toast } = useFeedback();
  const [busy, setBusy] = useState(false);
  const undo = async (target: { run_id: string } | { batch_id: string }) => {
    setBusy(true);
    try {
      reportOutcome(toast, await api.undo(target), "put back");
    } catch (e) {
      toast((e as Error).message, { bad: true });
    } finally {
      setBusy(false);
      for (const key of ["activity", "stats", "bin", "state"]) {
        void queries.invalidateQueries({ queryKey: [key] });
      }
    }
  };
  return { undo, busy };
}

const TRIGGERS: Record<Entry["trigger"], string> = {
  watch: "Sorted automatically", manual: "Organised by you", cleanup: "Cleaned up by you",
  duplicates: "Duplicate removed by you", undo: "Tidied after an undo",
};

function outcomeOf(steps: Step[]): { text: string; bad: boolean } | null {
  const failed = steps.find((s) => s.status === "failed");
  if (failed) return { text: failed.detail ?? "Failed", bad: true };
  if (steps.every((s) => s.status === "undone")) {
    return { text: steps.find((s) => s.detail)?.detail ?? "Undone", bad: false };
  }
  if (steps.some((s) => s.status === "expired")) return { text: "In the system recycle bin", bad: false };
  return null;
}

/** One file's journey, with a way back. */
export function EntryRow({ entry, compact }: { entry: Entry; compact?: boolean }) {
  const { undo, busy } = useUndo();
  const { toast } = useFeedback();
  const last = entry.steps.filter((s) => s.status !== "failed").at(-1) ?? entry.steps.at(-1)!;
  const outcome = outcomeOf(entry.steps);
  const undone = entry.steps.every((s) => s.status === "undone");
  const rule = entry.steps.find((s) => s.rule)?.rule;
  const where = last.status === "done" ? last.dst : undone ? last.src : null;

  return (
    <li className={`flex items-center gap-3 px-4 py-2.5 ${undone || outcome?.bad ? "off" : ""}`}>
      <time dateTime={entry.at} className="w-17 shrink-0 whitespace-nowrap text-soft tabular-nums">{clock(entry.at)}</time>
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2.5">
          <span className={`min-w-16 truncate font-medium ${undone ? "line-through decoration-edge" : ""}`} title={entry.steps[0].src}>
            {entry.name}
          </span>
          <span className="route" aria-hidden />
          <span className="sr-only">{PAST[last.action]} to</span>
          <Place action={last.action} to={last.dst} />
        </div>
        <p className="mt-0.5 truncate text-soft">
          {outcome && <span className={outcome.bad ? "font-medium text-bad" : "font-medium"}>{outcome.text}. </span>}
          {rule ? `Rule: ${rule}` : TRIGGERS[entry.trigger]}
          {!compact && ` · ${bytes(entry.size)}`}
          {!compact && entry.steps.length > 1 && ` · ${entry.steps.map((s) => PAST[s.action].toLowerCase()).join(", then ")}`}
        </p>
      </div>
      {inDesktop && where && (
        <button
          type="button" className="icon-btn" aria-label={`Show ${entry.name} in its folder`} title="Show in folder"
          onClick={() => void reveal(where).catch(() => toast("That file has moved or been deleted", { bad: true }))}
        >
          <FolderOpen size={17} aria-hidden />
        </button>
      )}
      {entry.can_undo ? (
        <button type="button" className="btn btn-plain" disabled={busy} onClick={() => void undo({ run_id: entry.run_id })} aria-label={`Undo ${entry.name}`}>
          <Undo2 size={16} aria-hidden /> Undo
        </button>
      ) : (
        <span className="w-20 shrink-0" />
      )}
    </li>
  );
}
