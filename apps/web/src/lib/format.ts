// Anzeigeformate gemäss Vorgabe: Datum dd.MM.yyyy, Zeit HH:mm (24 h), Zahlen nach Schweizer Konvention.
const pad = (n: number) => String(n).padStart(2, "0");

function parts(date: Date, timeZone: string) {
  const f = new Intl.DateTimeFormat("en-GB", {
    timeZone, year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", hour12: false,
  });
  const o: Record<string, string> = {};
  for (const p of f.formatToParts(date)) o[p.type] = p.value;
  return { d: o.day, m: o.month, y: o.year, h: o.hour === "24" ? "00" : o.hour, min: o.minute };
}

export function formatDate(input: string | Date, timeZone = "Europe/Zurich"): string {
  const { d, m, y } = parts(new Date(input), timeZone);
  return `${d}.${m}.${y}`;
}
export function formatTime(input: string | Date, timeZone = "Europe/Zurich"): string {
  const { h, min } = parts(new Date(input), timeZone);
  return `${h}:${min}`;
}
export function formatDateTime(input: string | Date, timeZone = "Europe/Zurich"): string {
  return `${formatDate(input, timeZone)} ${formatTime(input, timeZone)}`;
}
/** "2026-03-02" (Kalendertag ohne Zeitzone) -> "02.03.2026" */
export function formatDay(day: string): string {
  const [y, m, d] = day.split("-");
  return `${d}.${m}.${y}`;
}
/** Tag als ISO ("yyyy-MM-dd") aus lokalem Datum */
export function isoDay(d: Date): string {
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`;
}

const nf = new Map<string, Intl.NumberFormat>();
export function formatNumber(v: number, digits = 1): string {
  const key = String(digits);
  if (!nf.has(key)) nf.set(key, new Intl.NumberFormat("de-CH", { maximumFractionDigits: digits }));
  return nf.get(key)!.format(v);
}

export function formatDuration(seconds: number): string {
  const m = Math.round(seconds / 60);
  return m >= 60 ? `${Math.floor(m / 60)} h ${pad(m % 60)} min` : `${m} min`;
}
