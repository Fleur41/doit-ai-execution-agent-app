"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { api, request } from "@/lib/api";
import { LANGUAGES } from "@/lib/languages";

/** Plays text with Bulbul. Rejects when voice is unavailable; the text itself is always on screen. */
export function useSpeaker() {
  const [state, setState] = useState<"idle" | "loading" | "playing">("idle");
  const audio = useRef<HTMLAudioElement | null>(null);
  const run = useRef(0);

  const stop = useCallback(() => {
    run.current += 1;
    audio.current?.pause();
    audio.current = null;
    setState("idle");
  }, []);

  const speak = useCallback(
    async (text: string, language: string) => {
      stop();
      const id = run.current;
      setState("loading");
      try {
        const body = JSON.stringify({ text, language: language in LANGUAGES ? language : "en-IN" });
        const blob = await (await request("/voice/speak", { method: "POST", body })).blob();
        if (id !== run.current) return;
        const url = URL.createObjectURL(blob);
        const player = new Audio(url);
        audio.current = player;
        player.onended = () => {
          URL.revokeObjectURL(url);
          if (id === run.current) setState("idle");
        };
        await player.play();
        if (id === run.current) setState("playing");
      } catch (e) {
        if (id === run.current) setState("idle");
        throw e;
      }
    },
    [stop],
  );

  useEffect(() => stop, [stop]);
  return { state, speak, stop };
}

export const fetchBriefing = () => api.get<{ text: string; language: string }>("/voice/briefing");
