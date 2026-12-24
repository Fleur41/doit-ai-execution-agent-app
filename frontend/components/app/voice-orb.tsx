"use client";

import { cn } from "cn";
import { Mic, Square } from "lucide-react";

const BARS = [0.45, 0.8, 1, 0.65, 0.4];

interface Props {
  recording: boolean;
  level: number;
  disabled?: boolean;
  onClick: () => void;
  className?: string;
  /** The large ring shows sound bars. The small one is a plain microphone button. */
  large?: boolean;
}

/** The microphone button. While recording it swells with the user's voice. */
export function VoiceOrb({ recording, level, disabled, onClick, className, large }: Props) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      aria-label={recording ? "Stop and send" : "Speak to DOIT"}
      className={cn(
        "relative grid shrink-0 place-items-center rounded-full text-white outline-none focus-visible:ring-4 focus-visible:ring-ring/60 disabled:opacity-50",
        className,
      )}
    >
      {/* Only the orb moves; the button itself stays put so it is easy to hit. */}
      <span
        aria-hidden
        style={{ transform: `scale(${1 + level * 0.22})` }}
        className={cn(
          "absolute inset-0 rounded-full transition-transform duration-100 motion-reduce:transform-none!",
          large ? "orb" : "fill-accent-gradient",
        )}
      />
      {large ? (
        <span aria-hidden className="relative flex h-1/4 items-center gap-1.5">
          {BARS.map((height, i) => (
            <span
              key={i}
              style={{ height: `${recording ? Math.min(160, 25 + height * level * 220) : height * 100}%` }}
              className="w-1.5 rounded-full bg-[oklch(0.86_0.12_318)] transition-[height] duration-100"
            />
          ))}
        </span>
      ) : recording ? (
        <Square className="relative size-1/3 fill-current" />
      ) : (
        <Mic className="relative size-2/5" />
      )}
    </button>
  );
}
