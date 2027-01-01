import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { Search, Undo2 } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { EntryRow, useUndo } from "@/components/parts";
import { Empty, ErrorNote, Skeleton } from "@/components/ui";
import { api } from "@/lib/api";
import { clock, count, dayLabel } from "@/lib/format";
import type { Entry } from "@/lib/types";

function Problems() {
  const errors = useQuery({ queryKey: ["errors"], queryFn: api.errors });
  if (errors.isPending) return <Skeleton />;
  if (errors.isError) return <div className="p-4"><ErrorNote message={errors.error.message} retry={() => void errors.refetch()} /></div>;
  if (!errors.data.length) return <Empty title="No problems">If a file can’t be sorted, the reason appears here.</Empty>;
  return (
    <ul className="rows">
      {errors.data.map((e) => (
        <li key={e.id} className="px-4 py-3">
          <p className="flex justify-between gap-4">
            <span className="font-medium">{e.title}</span>
            <time dateTime={e.at} className="shrink-0 text-soft">{dayLabel(e.at)}, {clock(e.at)}</time>
          </p>
          {e.message && <p className="break-words">{e.message}</p>}
          {e.path && <p className="break-all text-soft">{e.path}</p>}
        </li>
      ))}
    </ul>
  );
}

function BatchUndo({ entries }: { entries: Entry[] }) {
  const { undo, busy } = useUndo();
  const batches = new Map<string, number>();
  for (const e of entries) if (e.can_undo) batches.set(e.batch_id, (batches.get(e.batch_id) ?? 0) + 1);
  const [batch, size] = [...batches].find(([, n]) => n > 1) ?? [];
  // Only for the newest group, which is the one people want back.
  if (!batch || entries[0]?.batch_id !== batch) return null;
  return (
    <button type="button" className="btn" disabled={busy} onClick={() => void undo({ batch_id: batch })}>
      <Undo2 size={16} aria-hidden /> Undo last {count(size!, "file")}
    </button>
  );
}

export function Activity() {
  const [tab, setTab] = useState<"history" | "problems">("history");
  const [typed, setTyped] = useState("");
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const search = useRef<HTMLInputElement>(null);
  const query = useInfiniteQuery({
    queryKey: ["activity", { q, status }],
    queryFn: ({ pageParam }) => api.activity({ q, status, before: pageParam }),
    initialPageParam: 0,
    getNextPageParam: (last) => last.next ?? undefined,
  });

  useEffect(() => {
    const timer = setTimeout(() => setQ(typed), 250);
    return () => clearTimeout(timer);
  }, [typed]);
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key !== "/" || /INPUT|SELECT|TEXTAREA/.test((e.target as HTMLElement).tagName)) return;
      e.preventDefault();
      search.current?.focus();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const entries = query.data?.pages.flatMap((p) => p.entries) ?? [];
  const days = new Map<string, Entry[]>();
  for (const e of entries) {
    const label = dayLabel(e.at);
    days.set(label, [...(days.get(label) ?? []), e]);
  }

  return (
    <div className="space-y-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1>Activity</h1>
          <p className="mt-1 text-soft">Everything ValidFlow has done to your files.</p>
        </div>
        {!q && !status && <BatchUndo entries={entries} />}
      </header>

      <div className="flex flex-wrap items-center gap-2">
        <div role="group" aria-label="View" className="flex rounded-md border-[1.5px] border-ink">
          {(["history", "problems"] as const).map((t) => (
            <button key={t} type="button" aria-pressed={tab === t} onClick={() => setTab(t)} className={`min-h-8 px-4 font-semibold capitalize ${tab === t ? "bg-ink text-ground" : ""}`}>
              {t}
            </button>
          ))}
        </div>
        {tab === "history" && (
          <>
            <div className="relative min-w-48 flex-1">
              <Search size={16} className="absolute top-1/2 left-3 -translate-y-1/2 text-soft" aria-hidden />
              <input ref={search} type="search" className="field pl-9!" aria-label="Search activity" placeholder="Search by file, folder or rule" value={typed} onChange={(e) => setTyped(e.target.value)} />
            </div>
            <select className="field w-auto!" aria-label="Show" value={status} onChange={(e) => setStatus(e.target.value)}>
              <option value="">All changes</option>
              <option value="done">In effect</option>
              <option value="undone">Undone</option>
              <option value="failed">Failed</option>
            </select>
          </>
        )}
      </div>

      {tab === "problems" ? (
        <section className="panel"><Problems /></section>
      ) : query.isPending ? (
        <section className="panel"><Skeleton rows={6} /></section>
      ) : query.isError ? (
        <ErrorNote message={query.error.message} retry={() => void query.refetch()} />
      ) : entries.length === 0 ? (
        <section className="panel">
          {q || status ? <Empty title="No matches">Try a shorter search, or show all changes.</Empty>
            : <Empty title="Nothing here yet">Each file ValidFlow sorts is listed here, with a button to undo it.</Empty>}
        </section>
      ) : (
        <>
          {[...days].map(([label, list]) => (
            <section key={label} aria-label={label}>
              <h2 className="mb-2">{label}</h2>
              <ul className="panel rows">{list.map((e) => <EntryRow key={e.run_id} entry={e} />)}</ul>
            </section>
          ))}
          {query.hasNextPage && (
            <div className="text-center">
              <button type="button" className="btn" disabled={query.isFetchingNextPage} onClick={() => void query.fetchNextPage()}>Show older</button>
            </div>
          )}
        </>
      )}
    </div>
  );
}
