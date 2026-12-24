"use client";

import { cn } from "cn";
import { Mic, Square } from "lucide-react";

interface Props {
  recording: boolean;
  level: number;
  disabled?: boolean;
  onClick: () => void;
  className?: string;
}

/** The microphone button. While recording it swells with the user's voice. */
export function VoiceOrb({ recording, level, disabled, onClick, className }: Props) {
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
        className="orb absolute inset-0 rounded-full transition-transform duration-100 motion-reduce:transform-none!"
      />
      {recording ? <Square className="relative size-1/3 fill-current" /> : <Mic className="relative size-2/5" />}
    </button>
  );
}
