"use client";

import { useEffect, useRef } from "react";

import { sentenceWith } from "@/lib/sentence";

/** The text with the sentence that a search found. With `jump`, it scrolls there when it appears. */
export function Marked({ text, words, jump = false }: { text: string; words: string[]; jump?: boolean }) {
  const [start, end] = sentenceWith(text, words) ?? [0, 0];
  const mark = useRef<HTMLElement>(null);
  useEffect(() => {
    if (jump) mark.current?.scrollIntoView({ behavior: "instant", block: "center" });
  }, [jump]);
  return (
    <>
      {text.slice(0, start)}
      {end > 0 && (
        <mark ref={mark} className="rounded-sm bg-amber-200 px-0.5 text-neutral-900">
          {text.slice(start, end)}
        </mark>
      )}
      {text.slice(end)}
    </>
  );
}
