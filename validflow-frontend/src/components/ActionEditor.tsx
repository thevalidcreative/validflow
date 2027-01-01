import { Plus, X } from "lucide-react";
import { ACTIONS, PLACEHOLDERS } from "@/lib/rules";
import type { Action, ActionType } from "@/lib/types";
import { FolderInput } from "./FolderInput";

const make = (type: ActionType): Action =>
  type === "move" || type === "copy" ? { type, to: "" }
    : type === "rename" ? { type, template: "{modified:%Y-%m-%d} {name}{ext}" }
      : type === "zip" ? { type, to: "" }
        : { type };

function Placeholders({ onPick }: { onPick: (token: string) => void }) {
  return (
    <details className="mt-2">
      <summary className="cursor-pointer text-soft">Insert a date, kind or other detail</summary>
      <div className="mt-2 flex flex-wrap gap-1.5">
        {PLACEHOLDERS.map(({ token, about }) => (
          <button key={token} type="button" className="rounded-md border border-edge px-2 py-1 hover:bg-sunk" title={token} onClick={() => onPick(token)}>
            {about}
          </button>
        ))}
      </div>
    </details>
  );
}

function Step({ action, index, types, onChange, onRemove }: {
  action: Action; index: number; types: ActionType[]; onChange: (a: Action) => void; onRemove?: () => void;
}) {
  return (
    <li className="py-2">
      <div className="flex flex-wrap items-center gap-2">
        <select aria-label={`Step ${index + 1}`} className="field w-40!" value={action.type} onChange={(e) => onChange(make(e.target.value as ActionType))}>
          {types.map((t) => <option key={t} value={t}>{ACTIONS[t].label}</option>)}
        </select>
        {"template" in action && (
          <input className="field min-w-40 flex-1" aria-label="New name" value={action.template} spellCheck={false} onChange={(e) => onChange({ ...action, template: e.target.value })} />
        )}
        {(action.type === "move" || action.type === "copy") && (
          <FolderInput label="Destination folder" value={action.to} onChange={(to) => onChange({ ...action, to })} />
        )}
        {action.type === "zip" && (
          <FolderInput label="Folder for the zip" placeholder="Same folder as the file" value={action.to ?? ""} onChange={(to) => onChange({ ...action, to })} />
        )}
        {action.type === "bin" && <p className="flex-1 text-soft">You can undo this until the bin is emptied.</p>}
        {action.type === "ignore" && <p className="flex-1 text-soft">Protects these files from the rules below.</p>}
        {onRemove && (
          <button type="button" className="icon-btn" aria-label={`Remove step ${index + 1}`} title="Remove" onClick={onRemove}><X size={17} aria-hidden /></button>
        )}
      </div>
      {"template" in action && <Placeholders onPick={(t) => onChange({ ...action, template: action.template + t })} />}
      {(action.type === "move" || action.type === "copy") && (
        <>
          <Placeholders onPick={(t) => onChange({ ...action, to: `${action.to.replace(/[/\\]$/, "")}/${t}` })} />
          <label className="mt-2 flex flex-wrap items-center gap-2 text-soft">
            If the name is taken
            <select className="field w-auto! text-ink" value={action.on_conflict ?? "keep_both"} onChange={(e) => onChange({ ...action, on_conflict: e.target.value as "keep_both" | "skip" })}>
              <option value="keep_both">keep both files</option>
              <option value="skip">leave the new file where it is</option>
            </select>
          </label>
        </>
      )}
    </li>
  );
}

export function ActionEditor({ value, onChange }: { value: Action[]; onChange: (a: Action[]) => void }) {
  const used = value.map((a) => a.type);
  /** Only offer steps the engine accepts here, so an impossible rule can't be built. */
  const allowed = (i: number) =>
    (Object.keys(ACTIONS) as ActionType[]).filter((t) => {
      if (ACTIONS[t].last && i < value.length - 1) return false;
      if (t === "ignore" && value.length > 1) return false;
      return (t !== "move" && t !== "rename") || !used.some((u, n) => u === t && n !== i);
    });
  const ended = ACTIONS[value.at(-1)!.type].last;
  const next = (["move", "rename", "copy"] as const).find((t) => t === "copy" || !used.includes(t))!;
  return (
    <div>
      <ol>
        {value.map((action, i) => (
          <Step
            key={`${i}-${value.length}`} index={i} action={action} types={allowed(i)}
            onChange={(a) => onChange(value.map((x, n) => (n === i ? a : x)))}
            onRemove={value.length > 1 ? () => onChange(value.filter((_, n) => n !== i)) : undefined}
          />
        ))}
      </ol>
      {!ended && value.length < 10 && (
        <button type="button" className="btn mt-2" onClick={() => onChange([...value, make(next)])}><Plus size={16} aria-hidden /> Add step</button>
      )}
    </div>
  );
}
