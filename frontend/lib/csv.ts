import type { DayPoint } from "@/types/api";

/** The statistics of each day, for a spreadsheet. */
export function downloadDays(days: DayPoint[]) {
  const rows = [
    ["Day", "Tasks completed", "Tasks planned", "Focus minutes", "Break minutes", "Focus sessions", "Interruptions"],
    ...days.map((d) => [d.day, d.tasks_completed, d.tasks_planned, d.focus_minutes, d.break_minutes, d.focus_sessions, d.interruptions]),
  ];
  const url = URL.createObjectURL(new Blob([rows.map((r) => r.join(",")).join("\r\n")], { type: "text/csv" }));
  const link = document.createElement("a");
  link.href = url;
  link.download = `doit-progress-${days.at(-1)?.day ?? "empty"}.csv`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
