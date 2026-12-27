import { cn } from "cn";

import { SELECT_CLASS } from "@/components/app/task-dialog";
import { DAYS, dayName, repeatLabel, WEEKDAYS } from "@/lib/repeat";

interface Props {
  value: string;
  /** The day to begin with when someone chooses days. */
  day: string;
  onChange: (value: string) => void;
}

export function RepeatField({ value, day, onChange }: Props) {
  const weeks = value.startsWith("weeks") ? value : "weeks:2"; // the assistant can also set other numbers
  const kind = value.startsWith("monthly") ? "monthly" : ["", "daily", WEEKDAYS, weeks].includes(value) ? value : "days";
  const chosen = value.split(",");
  return (
    <div className="grid gap-2">
      <select id="repeat" className={SELECT_CLASS} value={kind} onChange={(e) => onChange(e.target.value === "days" ? day : e.target.value)}>
        <option value="">Does not repeat</option>
        <option value="daily">Every day</option>
        <option value={WEEKDAYS}>Weekdays</option>
        <option value="days">On chosen days</option>
        <option value={weeks}>{repeatLabel(weeks)}</option>
        <option value="monthly">Every month</option>
      </select>
      {kind === "days" && (
        <div className="flex flex-wrap gap-1.5" role="group" aria-label="Days">
          {DAYS.map((d) => {
            const on = chosen.includes(d);
            const next = DAYS.filter((x) => (x === d ? !on : chosen.includes(x))).join(",");
            return (
              <button
                key={d}
                type="button"
                aria-pressed={on}
                aria-label={dayName(d, "long")}
                onClick={() => next && onChange(next)}
                className={cn(
                  "h-9 min-w-11 rounded-full border px-2.5 text-sm outline-none focus-visible:ring-3 focus-visible:ring-ring/50",
                  on ? "border-primary bg-primary text-primary-foreground" : "hover:bg-accent",
                )}
              >
                {dayName(d, "short")}
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}
