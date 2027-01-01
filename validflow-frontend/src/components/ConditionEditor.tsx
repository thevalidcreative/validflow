import { Plus, X } from "lucide-react";
import { useId, useState } from "react";
import { defaultCondition, FIELDS, isGroup, KINDS } from "@/lib/rules";
import type { Condition, Conditions, Field, Group } from "@/lib/types";

const UNITS = { KB: 1, MB: 1024, GB: 1024 * 1024 };
type Unit = keyof typeof UNITS;

function SizeInput({ value, onChange }: { value: number; onChange: (kb: number) => void }) {
  const [unit, setUnit] = useState<Unit>(() =>
    value && value % UNITS.GB === 0 ? "GB" : value && value % UNITS.MB === 0 ? "MB" : "KB",
  );
  const [text, setText] = useState(() => String(value / UNITS[unit]));
  const send = (t: string, u: Unit) => onChange(t.trim() === "" ? NaN : Number(t) * UNITS[u]);
  return (
    <div className="flex flex-1 gap-2">
      <input
        type="number" min={0} step="any" aria-label="Size" className="field min-w-16 flex-1" value={text}
        onChange={(e) => { setText(e.target.value); send(e.target.value, unit); }}
      />
      <select
        aria-label="Unit" className="field w-19!" value={unit}
        onChange={(e) => { const u = e.target.value as Unit; setUnit(u); send(text, u); }}
      >
        {Object.keys(UNITS).map((u) => <option key={u}>{u}</option>)}
      </select>
    </div>
  );
}

function ExtensionInput({ value, onChange }: { value: string[]; onChange: (v: string[]) => void }) {
  const [text, setText] = useState(value.join(", "));
  return (
    <input
      className="field min-w-24 flex-1" aria-label="File types" placeholder="pdf, docx" value={text} spellCheck={false}
      onChange={(e) => {
        setText(e.target.value);
        onChange(e.target.value.split(/[\s,;]+/).filter(Boolean));
      }}
    />
  );
}

function ValueInput({ item, onChange }: { item: Condition; onChange: (c: Condition) => void }) {
  const set = (value: Condition["value"]) => onChange({ ...item, value });
  switch (FIELDS[item.field].value) {
    case "extensions":
      return <ExtensionInput value={item.value as string[]} onChange={set} />;
    case "size":
      return <SizeInput value={item.value as number} onChange={set} />;
    case "days":
      return (
        <div className="flex flex-1 items-center gap-2">
          <input
            type="number" min={0} aria-label="Days" className="field min-w-14 flex-1"
            value={Number.isNaN(item.value) ? "" : (item.value as number)}
            onChange={(e) => set(e.target.value === "" ? NaN : Number(e.target.value))}
          />
          <span className="whitespace-nowrap">days ago</span>
        </div>
      );
    case "kinds": {
      const chosen = item.value as string[];
      return (
        <div role="group" aria-label="Kinds" className="flex basis-full flex-wrap gap-1.5">
          {KINDS.map((kind) => {
            const on = chosen.includes(kind);
            return (
              <button
                key={kind} type="button" aria-pressed={on}
                className={`rounded-full border-[1.5px] px-3 py-1 capitalize ${on ? "border-[#15171a] bg-signal font-semibold text-[#15171a]" : "border-edge"}`}
                onClick={() => set(on ? chosen.filter((k) => k !== kind) : [...chosen, kind])}
              >
                {kind}
              </button>
            );
          })}
        </div>
      );
    }
    default:
      return (
        <input
          className="field min-w-24 flex-1" aria-label="Text" value={item.value as string} spellCheck={false}
          placeholder={item.op === "matches" ? "^IMG_\\d+" : item.field === "site" ? "example.com" : "Text to look for"}
          onChange={(e) => set(e.target.value)}
        />
      );
  }
}

function Row({ item, onChange, onRemove }: { item: Condition; onChange: (c: Condition) => void; onRemove: () => void }) {
  const field = FIELDS[item.field];
  const isText = field.value === "text";
  return (
    <div className="py-2">
      <div className="flex flex-wrap items-center gap-2">
        <select
          aria-label="What to check" className="field w-34!" value={item.field}
          onChange={(e) => onChange(defaultCondition(e.target.value as Field))}
        >
          {Object.entries(FIELDS).map(([key, f]) => <option key={key} value={key}>{f.label}</option>)}
        </select>
        <select aria-label="How to compare" className="field w-34!" value={item.op} onChange={(e) => onChange({ ...item, op: e.target.value })}>
          {Object.entries(field.ops).map(([op, label]) => <option key={op} value={op}>{label}</option>)}
        </select>
        {/* The key resets half-typed text when the field changes. */}
        <ValueInput key={item.field} item={item} onChange={onChange} />
        <button type="button" className="icon-btn" aria-label={`Remove this ${field.label.toLowerCase()} condition`} title="Remove" onClick={onRemove}>
          <X size={17} aria-hidden />
        </button>
      </div>
      {(field.hint || isText) && (
        <div className="mt-1 flex flex-wrap gap-x-4 text-xs text-soft">
          {isText && (
            <label className="flex items-center gap-1.5">
              <input
                type="checkbox" className="size-3.5!" checked={Boolean(item.case_sensitive)}
                onChange={(e) => onChange({ ...item, case_sensitive: e.target.checked })}
              />
              Match capitals exactly
            </label>
          )}
          {field.hint && <span>{field.hint}</span>}
        </div>
      )}
    </div>
  );
}

function MatchSelect({ value, onChange }: { value: "all" | "any"; onChange: (v: "all" | "any") => void }) {
  return (
    <select aria-label="How many conditions must be true" className="field w-24!" value={value} onChange={(e) => onChange(e.target.value as "all" | "any")}>
      <option value="all">all</option>
      <option value="any">any</option>
    </select>
  );
}

/** Stable keys for rows, kept outside the rule so they are never saved. */
function useKeys(length: number) {
  const prefix = useId();
  const [keys, setKeys] = useState(() => Array.from({ length }, (_, i) => i));
  return {
    key: (i: number) => `${prefix}${keys[i] ?? `x${i}`}`,
    add: () => setKeys((k) => [...k, Math.max(-1, ...k) + 1]),
    remove: (i: number) => setKeys((k) => k.filter((_, n) => n !== i)),
  };
}

function GroupEditor({ group, onChange, onRemove }: { group: Group; onChange: (g: Group) => void; onRemove: () => void }) {
  const keys = useKeys(group.items.length);
  return (
    <fieldset className="my-2 rounded-lg border-[1.5px] border-dashed border-edge p-3">
      <legend className="sr-only">Group of conditions</legend>
      <div className="flex items-center gap-2">
        <MatchSelect value={group.match} onChange={(match) => onChange({ ...group, match })} />
        <span className="flex-1">of this group</span>
        <button type="button" className="btn btn-plain" onClick={onRemove}>Remove group</button>
      </div>
      {group.items.map((item, i) => (
        <Row
          key={keys.key(i)} item={item}
          onChange={(c) => onChange({ ...group, items: group.items.map((x, n) => (n === i ? c : x)) })}
          onRemove={() => {
            if (group.items.length === 1) return onRemove();
            keys.remove(i);
            onChange({ ...group, items: group.items.filter((_, n) => n !== i) });
          }}
        />
      ))}
      <button
        type="button" className="btn btn-plain"
        onClick={() => { keys.add(); onChange({ ...group, items: [...group.items, defaultCondition("name")] }); }}
      >
        <Plus size={16} aria-hidden /> Add to group
      </button>
    </fieldset>
  );
}

export function ConditionEditor({ value, onChange }: { value: Conditions; onChange: (c: Conditions) => void }) {
  const keys = useKeys(value.items.length);
  const replace = (i: number, item: Condition | Group) =>
    onChange({ ...value, items: value.items.map((x, n) => (n === i ? item : x)) });
  const remove = (i: number) => {
    keys.remove(i);
    onChange({ ...value, items: value.items.filter((_, n) => n !== i) });
  };
  const add = (item: Condition | Group) => {
    keys.add();
    onChange({ ...value, items: [...value.items, item] });
  };
  return (
    <div>
      {value.items.length > 0 ? (
        <div className="flex items-center gap-2">
          <MatchSelect value={value.match} onChange={(match) => onChange({ ...value, match })} />
          <span>of these are true</span>
        </div>
      ) : (
        <p className="rounded-md bg-note-wash p-3">With no conditions, this rule applies to <strong>every file</strong> in its folders.</p>
      )}
      <div className="mt-1">
        {value.items.map((item, i) =>
          isGroup(item) ? (
            <GroupEditor key={keys.key(i)} group={item} onChange={(g) => replace(i, g)} onRemove={() => remove(i)} />
          ) : (
            <Row key={keys.key(i)} item={item} onChange={(c) => replace(i, c)} onRemove={() => remove(i)} />
          ),
        )}
      </div>
      <div className="mt-2 flex flex-wrap gap-2">
        <button type="button" className="btn" onClick={() => add(defaultCondition("name"))}><Plus size={16} aria-hidden /> Add condition</button>
        <button
          type="button" className="btn btn-plain"
          onClick={() => add({ match: value.match === "all" ? "any" : "all", items: [defaultCondition("name"), defaultCondition("name")] })}
        >
          <Plus size={16} aria-hidden /> Add group
        </button>
      </div>
    </div>
  );
}
