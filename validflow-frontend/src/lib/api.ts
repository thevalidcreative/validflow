import type {
  DuplicateResult, Entry, EngineState, Folder, FolderInput, Job, LargeResult, Outcome,
  PlannedFile, Preferences, Problem, Rule, RuleInput, Starter, Stats, Suggestion,
} from "./types";

let connection = { url: "", token: "" };
export const connect = (url: string, token: string) => {
  connection = { url, token };
};

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

async function call<T>(method: string, path: string, body?: unknown, signal?: AbortSignal): Promise<T> {
  let response: Response;
  try {
    response = await fetch(connection.url + path, {
      method,
      signal,
      headers: {
        Authorization: `Bearer ${connection.token}`,
        ...(body === undefined ? {} : { "Content-Type": "application/json" }),
      },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch (e) {
    if (signal?.aborted) throw e;
    throw new ApiError("ValidFlow's engine isn't answering", 0);
  }
  if (response.status === 204) return undefined as T;
  const data: unknown = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = (data as { detail?: unknown } | null)?.detail;
    throw new ApiError(
      typeof detail === "string" ? detail : "Something went wrong",
      response.status,
    );
  }
  return data as T;
}

const get = <T>(path: string) => call<T>("GET", path);
const post = <T>(path: string, body: unknown = {}) => call<T>("POST", path, body);

export interface ActivityQuery {
  q?: string;
  status?: string;
  action?: string;
  before?: number;
  limit?: number;
}

export const api = {
  state: () => get<EngineState>("/state"),
  pause: (minutes: number | null) => post<void>("/pause", { minutes }),
  resume: () => post<void>("/resume"),
  upgradeSeen: () => post<void>("/upgrade-seen"),

  settings: () => get<Preferences & { data_dir: string }>("/settings"),
  saveSettings: (p: Preferences) => call<Preferences>("PUT", "/settings", p),

  rules: () => get<Rule[]>("/rules"),
  addRule: (r: RuleInput) => post<Rule>("/rules", r),
  saveRule: (id: number, r: RuleInput) => call<Rule>("PUT", `/rules/${id}`, r),
  switchRule: (id: number, enabled: boolean) => call<Rule>("PATCH", `/rules/${id}`, { enabled }),
  removeRule: (id: number) => call<void>("DELETE", `/rules/${id}`),
  orderRules: (ids: number[]) => post<Rule[]>("/rules/order", { ids }),
  previewRule: (rule: RuleInput) =>
    post<Job<{ checked: number; matched: number; files: PlannedFile[] }>>("/rules/preview", { rule }),
  starters: () => get<Starter[]>("/rules/starters"),
  exportRules: () => get<unknown>("/rules/export"),
  importRules: (data: unknown) => post<{ added: number }>("/rules/import", data),
  suggestions: () => get<Suggestion[]>("/suggestions"),
  dismissSuggestion: (key: string) => post<void>("/suggestions/dismiss", { key }),

  folders: () => get<Folder[]>("/folders"),
  addFolder: (f: FolderInput) => post<Folder>("/folders", f),
  saveFolder: (id: number, f: FolderInput) => call<Folder>("PUT", `/folders/${id}`, f),
  removeFolder: (id: number) => call<void>("DELETE", `/folders/${id}`),

  activity: (query: ActivityQuery) => {
    const params = new URLSearchParams();
    for (const [k, v] of Object.entries(query)) if (v) params.set(k, String(v));
    return get<{ entries: Entry[]; next: number | null }>(`/activity?${params}`);
  },
  undo: (target: { run_id: string } | { batch_id: string }) => post<Outcome>("/activity/undo", target),
  stats: () => get<Stats>(`/stats?offset_minutes=${-new Date().getTimezoneOffset()}`),
  errors: () => get<Problem[]>("/errors"),

  organisePreview: () => post<Job<{ checked: number; files: PlannedFile[] }>>("/organise/preview"),
  organiseRun: (items: Pick<PlannedFile, "path" | "folder_id" | "token">[]) =>
    post<Job<Outcome>>("/organise/run", { items }),

  scanDuplicates: (folder: string, min_kb: number) =>
    post<Job<DuplicateResult>>("/scan/duplicates", { folder, min_kb }),
  scanLarge: (folder: string, min_mb: number, older_days: number) =>
    post<Job<LargeResult>>("/scan/large", { folder, min_mb, older_days }),
  binDuplicates: (groups: { keep: string; remove: string[] }[]) =>
    post<Job<Outcome>>("/bin/duplicates", { groups }),
  binFiles: (items: { path: string; size: number; mtime_ns: string }[]) =>
    post<Job<Outcome>>("/bin/files", { items }),
  bin: () => get<{ files: number; bytes: number }>("/bin"),
  emptyBin: () => post<Job<Outcome>>("/bin/empty"),

  job: <T>(id: string) => get<Job<T>>(`/jobs/${id}`),
  cancelJob: (id: string) => post<void>(`/jobs/${id}/cancel`),
};
