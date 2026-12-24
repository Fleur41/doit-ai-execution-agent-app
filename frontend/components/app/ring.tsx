import { useId } from "react";

/** Progress ring. `value` runs from 0 to 1. */
export function Ring({ value, className, children }: { value: number; className?: string; children?: React.ReactNode }) {
  const id = useId();
  const r = 46;
  const length = 2 * Math.PI * r;
  return (
    <div className={`relative grid place-items-center ${className ?? ""}`}>
      <svg viewBox="0 0 100 100" className="absolute inset-0 -rotate-90" aria-hidden>
        <defs>
          <linearGradient id={id} x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor="oklch(0.72 0.13 250)" />
            <stop offset="0.5" stopColor="oklch(0.66 0.24 312)" />
            <stop offset="1" stopColor="oklch(0.52 0.25 290)" />
          </linearGradient>
        </defs>
        <circle cx="50" cy="50" r={r} fill="none" strokeWidth="7" className="stroke-muted" />
        <circle
          cx="50"
          cy="50"
          r={r}
          fill="none"
          strokeWidth="7"
          stroke={value > 0 ? `url(#${id})` : "transparent"}
          strokeLinecap="round"
          strokeDasharray={length}
          strokeDashoffset={length * (1 - Math.min(1, Math.max(0, value)))}
          className="transition-[stroke-dashoffset] duration-700"
        />
      </svg>
      <div className="relative text-center">{children}</div>
    </div>
  );
}
