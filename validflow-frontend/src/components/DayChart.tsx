import { useState } from "react";
import { count } from "@/lib/format";
import type { Stats } from "@/lib/types";

const day = (iso: string, style: Intl.DateTimeFormatOptions) =>
  new Date(`${iso}T12:00:00`).toLocaleDateString(undefined, style);

/** Files sorted per day. Each bar answers to hover and focus; a table sits behind it. */
export function DayChart({ days }: { days: Stats["days"] }) {
  const [active, setActive] = useState<number | null>(null);
  const top = Math.max(...days.map((d) => d.files), 1);
  const shown = active === null ? null : days[active];
  const total = days.reduce((n, d) => n + d.files, 0);

  return (
    <figure className="p-4">
      <figcaption className="flex items-baseline justify-between gap-3">
        <h2>Last 14 days</h2>
        <p className="text-soft tabular-nums" aria-live="polite">
          {shown ? (
            <>
              <strong className="text-ink">{count(shown.files, "file")}</strong>{" "}
              {day(shown.day, { weekday: "short", day: "numeric", month: "short" })}
            </>
          ) : (
            <><strong className="text-ink">{count(total, "file")}</strong> in total</>
          )}
        </p>
      </figcaption>
      <ul className="mt-4 flex h-28 items-end border-b border-edge" onPointerLeave={() => setActive(null)}>
        {days.map((d, i) => (
          <li key={d.day} className="h-full flex-1">
            <button
              type="button" className="flex h-full w-full cursor-default items-end justify-center px-px"
              aria-label={`${day(d.day, { weekday: "long", day: "numeric", month: "long" })}: ${count(d.files, "file")}`}
              onPointerEnter={() => setActive(i)} onFocus={() => setActive(i)} onBlur={() => setActive(null)}
            >
              <span
                className={`w-full max-w-6 rounded-t ${active === i ? "bg-ink" : "bg-route"}`}
                style={{ height: d.files ? `max(4px, ${(d.files / top) * 100}%)` : 0 }}
              />
            </button>
          </li>
        ))}
      </ul>
      <div className="mt-1.5 flex justify-between text-xs text-soft" aria-hidden>
        <span>{day(days[0].day, { day: "numeric", month: "short" })}</span>
        <span>Today</span>
      </div>
    </figure>
  );
}
