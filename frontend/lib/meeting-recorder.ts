"use client";

import { useSyncExternalStore } from "react";

import { errorMessage, request } from "@/lib/api";
import type { Recording } from "@/types/api";

const MAX_MS = 115 * 60_000; // Sarvam accepts up to two hours in one file
const TYPES = ["audio/webm;codecs=opus", "audio/mp4", "audio/ogg;codecs=opus"];

type State =
  | { step: "idle" }
  | { step: "recording"; title: string; startedAt: number; online: boolean; silent: boolean }
  | { step: "uploading" }
  | { step: "unsent"; error: string };

// Lives outside React, so that moving between pages does not stop the recording.
let state: State = { step: "idle" };
let recorder: MediaRecorder | null = null;
let unsent: FormData | null = null;
let onSaved: () => void = () => {};
const listeners = new Set<() => void>();
const idle: State = { step: "idle" };

function set(next: State) {
  state = next;
  window[next.step === "idle" ? "removeEventListener" : "addEventListener"]("beforeunload", warn);
  listeners.forEach((l) => l());
}
const warn = (e: BeforeUnloadEvent) => e.preventDefault();

export const useMeetingRecorder = () =>
  useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => state,
    () => idle,
  );

/** Records the microphone and, for an online meeting, also the sound of the tab it runs in. Throws a readable error. */
export async function startMeeting(title: string, online: boolean, saved: () => void) {
  if (state.step !== "idle") return;
  if (!navigator.mediaDevices || typeof MediaRecorder === "undefined") throw new Error("This browser can't record audio.");
  const streams: MediaStream[] = [];
  const close = () => streams.forEach((s) => s.getTracks().forEach((t) => t.stop()));
  try {
    if (online) {
      if (!navigator.mediaDevices.getDisplayMedia) throw new Error("This browser can't record a tab. Use Chrome or Edge on a computer.");
      // Browsers only share a tab's sound together with its picture. The picture is not recorded.
      const tab = await navigator.mediaDevices.getDisplayMedia({ video: true, audio: true });
      streams.push(tab);
      if (!tab.getAudioTracks().length) throw new Error("No sound was shared. Choose the meeting's tab and turn on “Also share tab audio”.");
    }
    streams.push(await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } }));
  } catch (e) {
    close();
    throw e instanceof DOMException ? new Error("Recording was not allowed. Allow it in your browser and try again.") : e;
  }
  const context = new AudioContext();
  const mixed = context.createMediaStreamDestination();
  for (const s of streams) if (s.getAudioTracks().length) context.createMediaStreamSource(new MediaStream(s.getAudioTracks())).connect(mixed);
  // Sharing a window or the whole screen often gives no sound at all, and nobody would notice until the end.
  const ear = context.createAnalyser();
  if (online) context.createMediaStreamSource(new MediaStream(streams[0].getAudioTracks())).connect(ear);
  const wave = new Uint8Array(ear.fftSize);
  let heard = !online;
  const listening = setInterval(() => {
    ear.getByteTimeDomainData(wave);
    heard ||= wave.some((v) => Math.abs(v - 128) > 2);
    const silent = !heard && Date.now() - startedAt > 10_000;
    if (state.step === "recording" && state.silent !== silent) set({ ...state, silent });
  }, 200);
  const mimeType = TYPES.find((t) => MediaRecorder.isTypeSupported(t));
  const rec = new MediaRecorder(mixed.stream, { mimeType, audioBitsPerSecond: 48_000 });
  const chunks: Blob[] = [];
  const startedAt = Date.now();
  const limit = setTimeout(stopMeeting, MAX_MS);
  rec.ondataavailable = (e) => e.data.size && chunks.push(e.data);
  rec.onstop = () => {
    clearTimeout(limit);
    clearInterval(listening);
    close();
    void context.close();
    recorder = null;
    const form = new FormData();
    form.set("audio", new Blob(chunks, { type: rec.mimeType }), "meeting");
    form.set("client_id", crypto.randomUUID());
    form.set("title", title.trim());
    form.set("started_at", new Date(startedAt).toISOString());
    form.set("seconds", String(Math.max(1, Math.round((Date.now() - startedAt) / 1000))));
    unsent = form;
    void sendMeeting();
  };
  // "Stop sharing" in the browser's own bar ends the recording too.
  streams[0].getTracks().forEach((t) => t.addEventListener("ended", stopMeeting));
  onSaved = saved;
  recorder = rec;
  rec.start(5_000);
  set({ step: "recording", title: title.trim(), startedAt, online, silent: false });
}

export function stopMeeting() {
  if (recorder?.state === "recording") recorder.stop();
}

/** Also used to try again: the recording is kept until the server has it. */
export async function sendMeeting() {
  if (!unsent) return;
  set({ step: "uploading" });
  try {
    const res = await request("/recordings", { method: "POST", body: unsent });
    (await res.json()) as Recording;
    unsent = null;
    set({ step: "idle" });
    onSaved();
  } catch (e) {
    set({ step: "unsent", error: errorMessage(e) });
  }
}

export function discardMeeting() {
  unsent = null;
  set({ step: "idle" });
}
