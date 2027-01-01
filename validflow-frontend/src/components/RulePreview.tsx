import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { count } from "@/lib/format";
import type { PlannedFile, RuleInput } from "@/lib/types";
import { useJob } from "@/lib/useJob";
import { Place } from "./parts";
import { Spinner } from "./ui";

const SHOWN = 50;

/** What the unsaved rule would do to the files there now. Nothing on disk changes. */
export function RulePreview({ rule }: { rule: RuleInput }) {
  const { start, running, result, error } = useJob<{ checked: number; matched: number; files: PlannedFile[] }>();
  // A name isn't needed to try a rule out.
  const draft = JSON.stringify({ ...rule, name: rule.name.trim() || "New rule" });
  const [tried, setTried] = useState("");

  useEffect(() => {
    const timer = setTimeout(() => {
      setTried(draft);
      void start(() => api.previewRule(JSON.parse(draft) as RuleInput), true);
    }, 450);
    return () => clearTimeout(timer);
  }, [draft, start]);

  const current = tried === draft;
  return (
    <section aria-label="Preview" className="panel lg:sticky lg:top-8">
      <div className="p-4 pb-3">
        <h2>Preview</h2>
        <p className="text-soft">What this rule would do right now. Nothing is changed.</p>
      </div>
      <div className="border-t border-line p-4" aria-live="polite">
        {current && error ? (
          <p><strong>Not ready yet.</strong> {error}.</p>
        ) : !result ? (
          <Spinner label="Checking your files" />
        ) : (
          <div className={running || !current ? "opacity-60" : ""}>
            <p>
              <strong>{count(result.matched, "file matches", "files match")}</strong>{" "}
              <span className="text-soft">out of {result.checked.toLocaleString()} checked</span>
            </p>
            {result.matched === 0 && (
              <p className="mt-1 text-soft">New files that match will still be sorted when they arrive.</p>
            )}
            <ul className="mt-3 max-h-[26rem] space-y-3 overflow-y-auto" tabIndex={result.files.length ? 0 : undefined} aria-label="Matching files">
              {result.files.slice(0, SHOWN).map((f) => (
                <li key={f.path}>
                  <p className="truncate font-medium" title={f.path}>{f.name}</p>
                  <div className="mt-1 space-y-1.5">
                    {f.steps.map((s, i) => (
                      <div key={i} className="flex items-center gap-2">
                        <span className="route" aria-hidden />
                        <Place action={s.action} to={s.to} />
                      </div>
                    ))}
                    {!f.steps.length && <span className="text-soft">{f.ignored ? "Left alone" : "Already in the right place"}</span>}
                  </div>
                  <p className="mt-1 text-xs text-soft">Because {f.why.flatMap((w) => w.why).join(", ")}</p>
                </li>
              ))}
            </ul>
            {result.matched > SHOWN && <p className="mt-3 text-soft">And {(result.matched - SHOWN).toLocaleString()} more.</p>}
          </div>
        )}
      </div>
    </section>
  );
}
