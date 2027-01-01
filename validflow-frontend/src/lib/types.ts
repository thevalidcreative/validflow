export type Field =
  | "name" | "extension" | "kind" | "size" | "age" | "folder" | "site" | "content";

export interface Condition {
  field: Field;
  op: string;
  value: string | string[] | number;
  case_sensitive?: boolean;
}

export interface Group {
  match: "all" | "any";
  items: Condition[];
}

export interface Conditions {
  match: "all" | "any";
  items: (Condition | Group)[];
}

export type Action =
  | { type: "move" | "copy"; to: string; on_conflict?: "keep_both" | "skip" }
  | { type: "rename"; template: string }
  | { type: "zip"; to?: string | null }
  | { type: "bin" | "ignore" };

export interface RuleInput {
  name: string;
  enabled: boolean;
  stop_on_match: boolean;
  folder_ids: number[] | null;
  conditions: Conditions;
  actions: Action[];
}

export interface Rule extends RuleInput {
  id: number;
  priority: number;
  match_count: number;
  last_matched_at: string | null;
}

export interface Starter {
  key: string;
  about: string;
  rule: RuleInput;
}

export interface Suggestion {
  key: string;
  title: string;
  why: string;
  count: number;
  examples: string[];
  rule: RuleInput;
}

export interface Folder {
  id: number;
  path: string;
  name: string;
  recursive: boolean;
  enabled: boolean;
  sweep_minutes: number;
  exists: boolean;
}

export type FolderInput = Pick<Folder, "path" | "recursive" | "enabled" | "sweep_minutes">;

export interface EngineState {
  paused: { until: string | null } | null;
  quiet: boolean;
  waiting: string[];
  waiting_count: number;
  folder_problems: Record<string, string>;
  latest_activity: number;
  upgraded_from_v1: boolean;
  old_engine_running: boolean;
}

export interface Preferences {
  settle_seconds: number;
  bin_days: number;
  notifications: boolean;
  keep_in_tray: boolean;
  quiet_hours: { enabled: boolean; start: string; end: string };
}

export type ActionType = Action["type"];
export type StepStatus = "pending" | "done" | "undone" | "failed" | "expired";

export interface Step {
  id: number;
  action: ActionType;
  src: string;
  dst: string | null;
  status: StepStatus;
  detail: string | null;
  rule: string | null;
}

export interface Entry {
  run_id: string;
  batch_id: string;
  at: string;
  trigger: "watch" | "manual" | "cleanup" | "duplicates" | "undo";
  name: string;
  size: number;
  can_undo: boolean;
  steps: Step[];
}

export interface PlannedFile {
  path: string;
  name: string;
  size: number;
  folder_id: number;
  token: string;
  why: { rule: string; why: string[] }[];
  steps: { action: ActionType; rule: string | null; to: string | null }[];
  ignored?: boolean;
}

export interface Stats {
  days: { day: string; files: number }[];
  kinds: { kind: string; files: number }[];
  total: number;
}

export interface Problem {
  id: number;
  title: string;
  message: string | null;
  path: string | null;
  at: string;
}

export interface FoundFile {
  path: string;
  name: string;
  folder: string;
  size: number;
  mtime_ns: string;
  modified: number;
}

export interface DuplicateResult {
  groups: { size: number; files: FoundFile[] }[];
  wasted: number;
  skipped: number;
}

export interface LargeResult {
  files: (FoundFile & { kind: string })[];
  total: number;
  bytes: number;
}

export interface Outcome {
  done: number;
  failed: number;
  messages: string[];
  batch_id?: string;
}

export interface Job<T> {
  id: string;
  status: "running" | "done" | "failed" | "cancelled";
  done: number;
  total: number | null;
  result: T | null;
  error: string | null;
}
