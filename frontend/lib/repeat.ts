/** How often a task comes back: "daily", "weeks:2", "monthly:31" or days such as "mon,thu". The Android app shows the same words. */
export const DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"] as const;
export const WEEKDAYS = "mon,tue,wed,thu,fri";

/** 4 January 2027 was a Monday. */
export const dayName = (day: string, style: "short" | "long") =>
  new Intl.DateTimeFormat(undefined, { weekday: style, timeZone: "UTC" }).format(Date.UTC(2027, 0, 4 + DAYS.indexOf(day as (typeof DAYS)[number])));

export function repeatLabel(rule: string): string {
  if (rule === "daily") return "Every day";
  if (rule.startsWith("weeks")) return `Every ${rule.slice(6)} weeks`;
  if (rule.startsWith("monthly")) return "Every month";
  if (rule === WEEKDAYS) return "Weekdays";
  const days = rule.split(",");
  return `Every ${days.map((d) => dayName(d, days.length === 1 ? "long" : "short")).join(", ")}`;
}
