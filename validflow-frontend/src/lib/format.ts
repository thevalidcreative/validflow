export function bytes(n: number): string {
  const units = ["bytes", "KB", "MB", "GB", "TB"];
  let i = 0;
  while (n >= 1024 && i < units.length - 1) {
    n /= 1024;
    i++;
  }
  return `${i === 0 || n >= 100 ? Math.round(n) : Number(n.toFixed(1))} ${units[i]}`;
}

export const count = (n: number, one: string, many = `${one}s`) =>
  `${n.toLocaleString()} ${n === 1 ? one : many}`;

const sameDay = (a: Date, b: Date) => a.toDateString() === b.toDateString();

export function dayLabel(iso: string, now = new Date()): string {
  const date = new Date(iso);
  if (sameDay(date, now)) return "Today";
  const yesterday = new Date(now);
  yesterday.setDate(now.getDate() - 1);
  if (sameDay(date, yesterday)) return "Yesterday";
  return date.toLocaleDateString(undefined, {
    weekday: "long", day: "numeric", month: "long",
    ...(date.getFullYear() === now.getFullYear() ? {} : { year: "numeric" }),
  });
}

export const clock = (iso: string) =>
  new Date(iso).toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" });

const split = (path: string) => path.split(/[/\\]/).filter(Boolean);

export const fileName = (path: string) => split(path).at(-1) ?? path;
export const parentPath = (path: string) => path.replace(/[/\\][^/\\]*$/, "") || path;

/** The last parts of a folder path, enough to recognise it. */
export function shortFolder(path: string, parts = 2): string {
  const all = split(path);
  const tail = all.slice(-parts).join(" / ");
  return all.length > parts ? `… / ${tail}` : tail || path;
}
