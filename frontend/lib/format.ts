import type { CalendarEvent } from "@/types/api";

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

/** A suggested deadline next to the words it was worked out from, so that a wrong one stands out. */
export function draftDue(deadline: string | null, words: string | undefined, timeZone: string): string {
  if (!words) return deadline ? `Due ${dueLabel(deadline, timeZone)}` : "";
  if (!deadline) return `No deadline, from “${words}”`;
  // Always with the weekday, and never "tomorrow": people compare it with what was said.
  const day = new Intl.DateTimeFormat(undefined, { weekday: "short", timeZone }).format(new Date(deadline));
  return `Due ${day} ${dueLabel(deadline, timeZone, 0)}, from “${words}”`;
}

/** The heading an open task belongs under. The server sorts by deadline, so each heading comes up once. */
export function dueGroup(deadline: string | null, timeZone: string, now: number): string {
  if (!deadline) return "No deadline";
  if (Date.parse(deadline) < now) return "Overdue";
  const today = dayKey(new Date(now), timeZone);
  const day = dayKey(new Date(deadline), timeZone);
  return day === today ? "Today" : day === shiftDay(today, 1) ? "Tomorrow" : "Later";
}

/** Calendar dates such as "2027-01-04" have no timezone, so they are formatted in UTC. */
export const calendarDay = (day: string, options: Intl.DateTimeFormatOptions) =>
  new Intl.DateTimeFormat(undefined, { ...options, timeZone: "UTC" }).format(new Date(`${day}T00:00:00Z`));

export function shiftDay(day: string, by: number): string {
  const date = new Date(`${day}T00:00:00Z`);
  date.setUTCDate(date.getUTCDate() + by);
  return date.toISOString().slice(0, 10);
}

/** Months are written as "2027-01". */
export const shiftMonth = (month: string, by: number) => {
  const date = new Date(`${month}-01T00:00:00Z`);
  date.setUTCMonth(date.getUTCMonth() + by);
  return date.toISOString().slice(0, 7);
};

type WeekInfo = { firstDay: number };

/** 1 is Monday and 7 is Sunday. Some browsers don't know this, and then it is Monday. */
function firstWeekday(): number {
  const locale = new Intl.Locale(navigator.language) as Intl.Locale & { getWeekInfo?: () => WeekInfo; weekInfo?: WeekInfo };
  return (locale.getWeekInfo?.() ?? locale.weekInfo)?.firstDay ?? 1;
}

/** The first day of the week that a day is in. */
export const weekStart = (day: string, first = firstWeekday()) =>
  shiftDay(day, -((new Date(`${day}T00:00:00Z`).getUTCDay() - first + 7) % 7));

/** The whole weeks that cover a month, so the first and last row may show days of its neighbours. */
export function monthGrid(month: string, startsOn = firstWeekday()): string[] {
  const first = `${month}-01`;
  const next = `${shiftMonth(month, 1)}-01`;
  const before = (new Date(`${first}T00:00:00Z`).getUTCDay() - startsOn + 7) % 7;
  const days: string[] = [];
  for (let d = shiftDay(first, -before); d < next || days.length % 7; d = shiftDay(d, 1)) days.push(d);
  return days;
}

/** An event that ends at midnight still belongs only to the day before. */
export const eventsOn = (events: CalendarEvent[], day: string, timeZone: string) =>
  events.filter(
    (e) => dayKey(new Date(e.starts_at), timeZone) <= day && dayKey(new Date(Date.parse(e.ends_at) - 1), timeZone) >= day,
  );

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
