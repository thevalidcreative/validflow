import { bytes, shortFolder } from "./format";
import type { Action, Condition, Conditions, Field, Group, RuleInput } from "./types";

type ValueType = "text" | "extensions" | "kinds" | "size" | "days";

const text = { contains: "contains", not_contains: "doesn’t contain" };
const list = { in: "is", not_in: "isn’t" };

export const FIELDS: Record<Field, { label: string; ops: Record<string, string>; value: ValueType; hint?: string }> = {
  name: {
    label: "Name", value: "text",
    ops: { ...text, is: "is", starts_with: "starts with", ends_with: "ends with", matches: "matches regex" },
  },
  extension: { label: "File type", ops: list, value: "extensions", hint: "Separate types with commas" },
  kind: { label: "Kind", ops: list, value: "kinds" },
  size: { label: "Size", ops: { at_least: "is at least", at_most: "is at most" }, value: "size" },
  age: {
    label: "Last changed", ops: { at_least: "at least", at_most: "at most" }, value: "days",
  },
  content: {
    label: "Contents", ops: { ...text, matches: "matches regex" }, value: "text",
    hint: "Reads text, PDF and Office files on this computer. Scanned pages have no text to read",
  },
  folder: { label: "Folder path", ops: text, value: "text" },
  site: {
    label: "Downloaded from", ops: text, value: "text",
    hint: "Uses the web address some browsers save with a download",
  },
};

export const KINDS = [
  "image", "video", "audio", "document", "spreadsheet", "presentation", "archive", "installer",
  "code", "font", "other",
];

export const ACTIONS: Record<Action["type"], { label: string; last?: boolean }> = {
  move: { label: "Move to" },
  copy: { label: "Copy to" },
  rename: { label: "Rename to" },
  zip: { label: "Zip into", last: true },
  bin: { label: "Put in the bin", last: true },
  ignore: { label: "Leave it alone", last: true },
};

export const PLACEHOLDERS: { token: string; about: string }[] = [
  { token: "{name}", about: "Name without the type" },
  { token: "{ext}", about: "Type, with its dot" },
  { token: "{modified:%Y-%m-%d}", about: "Date last changed" },
  { token: "{date:%Y-%m-%d}", about: "Today’s date" },
  { token: "{kind}", about: "Kind, such as Image" },
  { token: "{folder}", about: "Folder it was in" },
  { token: "{site}", about: "Website it came from" },
];

export const isGroup = (item: Condition | Group): item is Group => "items" in item;

export function defaultCondition(field: Field): Condition {
  const { ops, value } = FIELDS[field];
  const start = { text: "", extensions: [], kinds: [], size: 1024, days: 30 }[value];
  return { field, op: Object.keys(ops)[0], value: start };
}

export const emptyRule = (): RuleInput => ({
  name: "",
  enabled: true,
  stop_on_match: true,
  folder_ids: null,
  conditions: { match: "all", items: [defaultCondition("extension")] },
  actions: [{ type: "move", to: "" }],
});

export function describeCondition(c: Condition): string {
  const { label, ops, value } = FIELDS[c.field];
  const shown = Array.isArray(c.value)
    ? c.value.join(" or ")
    : value === "size"
      ? bytes(Number(c.value) * 1024)
      : value === "days"
        ? `${c.value} ${Number(c.value) === 1 ? "day" : "days"} ago`
        : `“${c.value}”`;
  return `${label.toLowerCase()} ${ops[c.op]} ${shown}`;
}

export function describeConditions(c: Conditions | Group): string {
  if (!c.items.length) return "any file";
  const parts = c.items.map((i) => (isGroup(i) ? `(${describeConditions(i)})` : describeCondition(i)));
  return parts.join(c.match === "all" ? " and " : " or ");
}

const SPOKEN: Record<string, string> = {
  name: "name", ext: "", date: "today", modified: "date", kind: "kind", folder: "folder", site: "website",
};
/** `Invoices/{modified:%Y}` is precise but hard to read in a list. */
const spoken = (pattern: string) =>
  pattern.replace(/\{(\w+)(?::[^{}]*)?\}/g, (_, t: string) => (SPOKEN[t] ? `(${SPOKEN[t]})` : ""));

export function describeAction(a: Action): string {
  switch (a.type) {
    case "move":
      return shortFolder(spoken(a.to));
    case "copy":
      return `Copy to ${shortFolder(spoken(a.to))}`;
    case "rename":
      return `Rename: ${spoken(a.template)}`;
    case "zip":
      return a.to ? `Zip into ${shortFolder(spoken(a.to))}` : "Zip in place";
    case "bin":
      return "Bin";
    case "ignore":
      return "Left alone";
  }
}

export const PAST: Record<Action["type"], string> = {
  move: "Moved", copy: "Copied", rename: "Renamed", zip: "Zipped", bin: "Binned", ignore: "Left alone",
};
