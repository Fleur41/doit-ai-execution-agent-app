"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { type Heard, LiveWords } from "@/lib/live-words";

const MAX_MS = 28_000; // Saaras accepts up to 30 seconds per request
const TYPES = ["audio/webm;codecs=opus", "audio/mp4", "audio/ogg;codecs=opus"];

/**
 * Records the microphone. `level` (0 to 1) follows the voice, so the user can see they are heard, and `words` is what
 * was understood so far. `live` gives the final words, or null when the recording has to be sent instead.
 */
export function useRecorder(onAudio: (audio: Blob, live: Promise<Heard | null>) => void, onError: (message: string) => void) {
  const [recording, setRecording] = useState(false);
  const [level, setLevel] = useState(0);
  const [words, setWords] = useState("");
  const recorder = useRef<MediaRecorder | null>(null);
  const cancelled = useRef(false);
  const starting = useRef(false);

  const start = useCallback(async () => {
    if (starting.current || recorder.current) return;
    if (!navigator.mediaDevices || typeof MediaRecorder === "undefined") {
      onError("This browser can't record audio. You can type instead.");
      return;
    }
    starting.current = true;
    let stream: MediaStream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
    } catch {
      onError("Microphone access is blocked. Allow it in your browser, or type instead.");
      return;
    } finally {
      starting.current = false;
    }
    const mimeType = TYPES.find((t) => MediaRecorder.isTypeSupported(t));
    const rec = new MediaRecorder(stream, mimeType ? { mimeType } : undefined);
    const chunks: Blob[] = [];
    const context = new AudioContext();
    const analyser = context.createAnalyser();
    analyser.fftSize = 512;
    const source = context.createMediaStreamSource(stream);
    source.connect(analyser);
    const live = new LiveWords(setWords);
    setWords("");
    void live.start(context, source);
    const samples = new Uint8Array(analyser.fftSize);
    let frame = 0;
    const measure = () => {
      analyser.getByteTimeDomainData(samples);
      const peak = samples.reduce((max, v) => Math.max(max, Math.abs(v - 128)), 0) / 128;
      setLevel((previous) => previous * 0.7 + Math.min(1, peak * 2) * 0.3);
      frame = requestAnimationFrame(measure);
    };
    const timeout = setTimeout(() => rec.state === "recording" && rec.stop(), MAX_MS);

    rec.ondataavailable = (e) => e.data.size && chunks.push(e.data);
    rec.onstop = () => {
      clearTimeout(timeout);
      cancelAnimationFrame(frame);
      stream.getTracks().forEach((t) => t.stop());
      void context.close();
      recorder.current = null;
      setRecording(false);
      setLevel(0);
      if (!cancelled.current && chunks.length) onAudio(new Blob(chunks, { type: rec.mimeType }), live.finish());
      else live.cancel();
    };
    cancelled.current = false;
    recorder.current = rec;
    rec.start();
    measure();
    setRecording(true);
  }, [onAudio, onError]);

  const stop = useCallback((discard = false) => {
    cancelled.current = discard;
    if (recorder.current?.state === "recording") recorder.current.stop();
  }, []);

  useEffect(() => () => stop(true), [stop]);
  return { recording, level, words, start, stop };
}
