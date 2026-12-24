/** Progress ring. `value` runs from 0 to 1. */
export function Ring({ value, className, children }: { value: number; className?: string; children?: React.ReactNode }) {
  const r = 46;
  const length = 2 * Math.PI * r;
  return (
    <div className={`relative grid place-items-center ${className ?? ""}`}>
      <svg viewBox="0 0 100 100" className="absolute inset-0 -rotate-90" aria-hidden>
        <circle cx="50" cy="50" r={r} fill="none" strokeWidth="5" className="stroke-muted" />
        <circle
          cx="50"
          cy="50"
          r={r}
          fill="none"
          strokeWidth="5"
          strokeLinecap="round"
          strokeDasharray={length}
          strokeDashoffset={length * (1 - Math.min(1, Math.max(0, value)))}
          className={value > 0 ? "stroke-primary transition-[stroke-dashoffset] duration-700" : "stroke-transparent"}
        />
      </svg>
      <div className="relative text-center">{children}</div>
    </div>
  );
}
