export function duration(minutes: number): string {
  const h = Math.floor(minutes / 60);
  const m = Math.round(minutes % 60);
  if (!h) return `${m} min`;
  return m ? `${h}h ${m}m` : `${h}h`;
}

export const minutesBetween = (a: string, b: string) => Math.round((Date.parse(b) - Date.parse(a)) / 60_000);

export const time = (iso: string, timeZone: string) =>
  new Intl.DateTimeFormat(undefined, { hour: "numeric", minute: "2-digit", timeZone }).format(new Date(iso));

export const dayKey = (date: Date, timeZone: string) => new Intl.DateTimeFormat("en-CA", { timeZone }).format(date);

/** "Today 5:00 PM", "Tomorrow 9:00 AM" or "12 Jan, 9:00 AM". */
export function dueLabel(iso: string, timeZone: string, now = Date.now()): string {
  const key = dayKey(new Date(iso), timeZone);
  if (key === dayKey(new Date(now), timeZone)) return `Today ${time(iso, timeZone)}`;
  if (key === dayKey(new Date(now + 86_400_000), timeZone)) return `Tomorrow ${time(iso, timeZone)}`;
  const date = new Intl.DateTimeFormat(undefined, { day: "numeric", month: "short", timeZone }).format(new Date(iso));
  return `${date}, ${time(iso, timeZone)}`;
}

/** Calendar dates such as "2027-01-04" have no timezone, so they are formatted in UTC. */
export const calendarDay = (day: string, options: Intl.DateTimeFormatOptions) =>
  new Intl.DateTimeFormat(undefined, { ...options, timeZone: "UTC" }).format(new Date(`${day}T00:00:00Z`));

export function shiftDay(day: string, by: number): string {
  const date = new Date(`${day}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + by);
  return date.toISOString().slice(0, 10);
}

/** ISO instant to the value of a datetime-local input, in the user's timezone. */
export function toLocalInput(iso: string, timeZone: string): string {
  return new Intl.DateTimeFormat("sv-SE", { dateStyle: "short", timeStyle: "short", timeZone })
    .format(new Date(iso))
    .replace(" ", "T");
}

/** The reverse. The second pass corrects the offset near daylight-saving changes. */
export function fromLocalInput(value: string, timeZone: string): string {
  const target = Date.parse(`${value}:00Z`);
  let instant = target;
  for (let i = 0; i < 2; i++) {
    const shown = Date.parse(`${toLocalInput(new Date(instant).toISOString(), timeZone)}:00Z`);
    instant += target - shown;
  }
  return new Date(instant).toISOString();
}

export const clock = (seconds: number) => {
  const s = Math.max(0, Math.ceil(seconds));
  return `${String(Math.floor(s / 60)).padStart(2, "0")}:${String(s % 60).padStart(2, "0")}`;
};
