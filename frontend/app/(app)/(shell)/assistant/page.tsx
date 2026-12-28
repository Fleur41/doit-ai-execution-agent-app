"use client";

import { useMutation, useQueryClient } from "@tanstack/react-query";
import { cn } from "cn";
import { motion } from "framer-motion";
import { ArrowUp, Camera, Copy, Loader2, Paperclip, Pencil, Plus, Volume2, VolumeX, X } from "lucide-react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { toast } from "sonner";

import { Executions } from "@/components/app/together-card";
import { Marked } from "@/components/app/marked";
import { LivePlan } from "@/components/app/plan-cards";
import { SELECT_CLASS } from "@/components/app/task-dialog";
import { VoiceOrb } from "@/components/app/voice-orb";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { useRecorder } from "@/hooks/use-recorder";
import { useSpeaker } from "@/hooks/use-speaker";
import { useUser } from "@/hooks/use-user";
import { api, errorMessage, request } from "@/lib/api";
import { DOCUMENTS, type HandOff, onHandOff, takeHandOff } from "@/lib/handoff";
import type { Heard } from "@/lib/live-words";
import { smallPhoto } from "@/lib/photo";
import {
  messagesKey,
  useConversations,
  useEarlierMessages,
  useMessages,
  usePlanDay,
  useRefreshWork,
  useSystemStatus,
} from "@/services/queries";
import type { Message, Thread } from "@/types/api";

const EXAMPLES = [
  "I have three hours. Prepare me for an interview, update my CV and learn Python.",
  "What should I do first?",
  "I'm falling behind. Rearrange my day.",
];

/** What people often ask next. Nothing while something waits for a decision, because that comes first. */
function followUps(last?: Message): string[] {
  // Without the AI, none of them would work.
  if (!last || last.role === "user" || last.engine === "error" || last.engine === "basic") return [];
  if (last.executions.some((e) => e.status === "proposed" || e.status === "failed" || (e.result && "questions" in e.result))) return [];
  return [
    ...(last.content.length > 280 ? ["Make it shorter"] : []),
    ...(last.executions.length ? [] : ["Add this to my tasks"]),
    "Draft an email about this",
    "What should I do next?",
  ];
}

interface Outgoing {
  content: string;
  clientId: string;
  /** Set when the message was spoken: the reply is then read out in the same language. */
  spokenIn?: string;
  /** Sent instead of the words. Its tasks arrive in a new conversation. */
  photo?: { file: Blob; url: string };
  /** The same, for a PDF, Word or text file. */
  document?: File;
}

export default function AssistantPage() {
  return (
    <Suspense>
      <Assistant />
    </Suspense>
  );
}

function Assistant() {
  const prefs = useUser().preferences;
  const client = useQueryClient();
  const refresh = useRefreshWork();
  const params = useSearchParams();
  const [conversation, setConversation] = useState<string | null>(params.get("conversation"));
  /** The message that a search found. The conversation opens there, instead of at its end. */
  const [wanted, setWanted] = useState(params.get("message"));
  const words = params.get("q")?.split(/\s+/).filter(Boolean) ?? [];
  const [draft, setDraft] = useState("");
  const [transcribing, setTranscribing] = useState(false);
  /** By conversation, to compare with the tasks that were found. Only until the page is left. */
  const [photos, setPhotos] = useState<Record<string, string>>({});
  const { data: status } = useSystemStatus();
  const { data: thread } = useMessages(conversation);
  const messages = thread?.messages;
  /** How far the bottom of the page was, to stay at the same message when others appear above it. */
  const below = useRef<number | null>(null);
  const earlier = useEarlierMessages(conversation, () => {
    below.current = document.documentElement.scrollHeight - window.scrollY;
  });
  /** Old messages are not news, so a screen reader does not read them all out. */
  const [quiet, setQuiet] = useState(!!wanted);
  const { data: conversations } = useConversations();
  const { data: plan } = usePlanDay();
  const { state: speech, speak, stop: stopSpeaking } = useSpeaker();
  const latest = useRef<HTMLLIElement>(null);
  const found = useRef<HTMLLIElement>(null);
  const picker = useRef<HTMLInputElement>(null);
  const papers = useRef<HTMLInputElement>(null);
  const box = useRef<HTMLTextAreaElement>(null);
  /** The words go into the box, to change them before they are sent. */
  const editing = useRef(false);

  const send = useMutation({
    onMutate: () => {
      setQuiet(false);
      setWanted(null);
    },
    mutationFn: async (m: Outgoing): Promise<Message> => {
      if (!m.photo && !m.document) return api.post("/agent/messages", { content: m.content, conversation_id: conversation, client_id: m.clientId });
      const body = new FormData();
      body.append("client_id", m.clientId);
      if (m.photo) body.append("photo", m.photo.file, "photo.jpg");
      if (m.document) body.append("document", m.document);
      return (await request(m.photo ? "/agent/photo" : "/agent/document", { method: "POST", body })).json();
    },
    onSuccess: (reply, m) => {
      const { photo } = m;
      if (photo) setPhotos((all) => ({ ...all, [reply.conversation_id]: photo.url }));
      const mine: Message = {
        id: m.clientId,
        conversation_id: reply.conversation_id,
        role: "user",
        content: m.content,
        engine: null,
        executions: [],
      };
      client.setQueryData<Thread>(messagesKey(reply.conversation_id), (all) => ({
        messages: [...(all?.messages ?? []), mine, reply],
        more: all?.more ?? false,
      }));
      setConversation(reply.conversation_id);
      void client.invalidateQueries({ queryKey: ["conversations"] });
      void refresh();
      if (m.spokenIn && prefs.voice_replies && reply.engine !== "error") {
        speak(reply.content, m.spokenIn).catch(() => toast("Voice isn't available right now. The reply is on screen."));
      }
    },
  });

  const { mutate } = send;
  const submit = useCallback(
    (content: string, spokenIn?: string) => {
      if (content.trim()) mutate({ content: content.trim(), clientId: crypto.randomUUID(), spokenIn });
    },
    [mutate],
  );

  const onAudio = useCallback(
    async (audio: Blob, live: Promise<Heard | null>) => {
      setTranscribing(true);
      const edit = editing.current;
      const deliver = ({ text, language }: Heard) => {
        if (!edit) return submit(text, language ?? prefs.language);
        setDraft((typed) => [typed.trim(), text].filter(Boolean).join(" ").slice(0, 4000));
        requestAnimationFrame(() => box.current?.focus());
      };
      try {
        const heard = await live;
        if (heard) return deliver(heard);
        const body = new FormData();
        body.append("audio", audio);
        const res = await request("/voice/transcribe", { method: "POST", body });
        deliver(await res.json());
      } catch (e) {
        toast.error(errorMessage(e), { description: "You can type it instead." });
      } finally {
        setTranscribing(false);
      }
    },
    [prefs.language, submit],
  );
  const recorder = useRecorder(onAudio, toast.error);
  const speaking = recorder.recording || transcribing;

  useEffect(() => {
    box.current?.scrollTo({ top: box.current.scrollHeight }); // the newest words are at the end
  }, [recorder.words]);

  const first = messages?.[0]?.id;
  const last = messages?.at(-1)?.id;
  useLayoutEffect(() => {
    if (below.current === null) return;
    window.scrollTo({ top: document.documentElement.scrollHeight - below.current, behavior: "instant" });
    below.current = null;
  }, [first]);
  const showEarlier = () => {
    if (!first) return;
    setQuiet(true);
    earlier.mutate(first);
  };

  const arrived = !!wanted && !!messages?.some((m) => m.id === wanted);
  const seeking = !!wanted && (!messages || arrived || !!thread?.more);
  const { mutate: loadEarlier } = earlier;
  useEffect(() => {
    if (first && seeking && !arrived) loadEarlier(first); // again for each page, until it is there
  }, [first, seeking, arrived, loadEarlier]);
  useEffect(() => {
    if (!arrived || !found.current) return;
    (found.current.querySelector("mark") ?? found.current).scrollIntoView({ behavior: "instant", block: "center" });
    found.current.focus({ preventScroll: true }); // a screen reader goes on from there
  }, [arrived]);

  useEffect(() => {
    if (seeking) return;
    // Bring the newest exchange to the top, so a long proposal is read from its beginning.
    latest.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [last, send.isPending, seeking]);

  const busy = send.isPending || transcribing;
  const voiceReady = !!status?.ai_enabled;
  const blank = !messages?.length && !send.variables;
  const reset = (id: string | null) => {
    stopSpeaking();
    send.reset();
    setWanted(null);
    setConversation(id);
  };
  const sendPhoto = async (file: File) => {
    try {
      const small = await smallPhoto(file);
      reset(null);
      mutate({ content: "Tasks from a photo", clientId: crypto.randomUUID(), photo: { file: small, url: URL.createObjectURL(small) } });
    } catch (e) {
      toast.error(errorMessage(e));
    }
  };
  const sendDocument = (file: File) => {
    if (file.size > 20 * 1024 * 1024) return toast.error("That document is too large. The limit is 20 MB.");
    reset(null);
    mutate({ content: file.name, clientId: crypto.randomUUID(), document: file });
  };
  const toggleMic = () => {
    stopSpeaking();
    editing.current = false;
    if (recorder.recording) recorder.stop();
    else void recorder.start();
  };

  const taken = useRef<(given: HandOff) => void>(() => {});
  useEffect(() => {
    taken.current = ({ text, photo, document, talk }) => {
      if (text) submit(text);
      if (photo) void sendPhoto(photo);
      if (document) sendDocument(document);
      if (talk && voiceReady && !recorder.recording) toggleMic();
    };
  });
  useEffect(() => {
    const take = () => {
      const given = takeHandOff();
      if (given) taken.current(given);
    };
    take();
    return onHandOff(take); // for what is captured while this page is open
  }, []);

  return (
    <div className="grid gap-8 lg:grid-cols-[minmax(0,1fr)_20rem]">
      <div className="flex min-h-[calc(100dvh-12rem)] min-w-0 flex-col lg:min-h-[calc(100dvh-7rem)]">
        {!blank && (
          <div className="flex items-center gap-2 pt-2 pb-6">
            <h1 className="sr-only">Assistant</h1>
            <select
              aria-label="Conversation"
              className={`${SELECT_CLASS} max-w-xs`}
              value={conversation ?? ""}
              onChange={(e) => reset(e.target.value || null)}
            >
              <option value="">New conversation</option>
              {/* The list has only the latest ones. A search also opens others. */}
              {conversation && conversations && !conversations.items.some((c) => c.id === conversation) && (
                <option value={conversation}>Earlier conversation</option>
              )}
              {conversations?.items.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.title}
                </option>
              ))}
            </select>
            <Button variant="ghost" onClick={() => reset(null)} disabled={busy}>
              <Plus /> New
            </Button>
          </div>
        )}

        {blank ? (
          <div className="m-auto grid max-w-xl justify-items-center gap-6 py-8 text-center">
            <VoiceOrb recording={recorder.recording} level={recorder.level} disabled={busy || !voiceReady} onClick={toggleMic} large className="size-48" />
            <div>
              <h1 className="text-3xl font-semibold tracking-tight text-balance">
                {recorder.recording ? "Listening…" : transcribing ? "Writing that down…" : "What do you want to get done?"}
              </h1>
              <p className={cn("mt-2", speaking && recorder.words ? "text-xl font-medium text-pretty wrap-anywhere" : "text-muted-foreground")}>
                {speaking && recorder.words
                  ? recorder.words
                  : recorder.recording
                  ? "Tap again to send, or choose the pencil to change the words first."
                  : `${voiceReady ? "Tap to talk, type below, or add a photo or a document." : "Type it below."} Mention how much time you have.`}
              </p>
            </div>
            <ul className={cn("grid w-full gap-2", recorder.recording && "invisible")}>
              {EXAMPLES.map((text) => (
                <li key={text}>
                  <button
                    disabled={busy}
                    onClick={() => submit(text)}
                    className="w-full rounded-xl bg-secondary px-4 py-3 text-left hover:bg-accent disabled:opacity-50"
                  >
                    {text}
                  </button>
                </li>
              ))}
            </ul>
            {!!conversations?.items.length && (
              <button className="text-sm text-primary hover:underline" onClick={() => reset(conversations.items[0].id)}>
                Continue your last conversation
              </button>
            )}
          </div>
        ) : (
          <ol className="grid flex-1 content-start gap-8 pb-6" aria-live={quiet ? "off" : "polite"}>
            {thread?.more && (
              <li className="justify-self-center">
                <Button variant="outline" size="sm" className="rounded-full" disabled={earlier.isPending} onClick={showEarlier}>
                  {earlier.isPending ? "Loading…" : "Show earlier messages"}
                </Button>
              </li>
            )}
            {messages?.map((m, i) => (
              <motion.li
                key={m.id}
                ref={m.id === wanted ? found : i === messages.length - 2 && !send.isPending ? latest : undefined}
                tabIndex={m.id === wanted ? -1 : undefined}
                initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }}
                className="grid scroll-mt-20 gap-3 outline-none"
              >
                {m.role === "user" ? (
                  i === 0 && photos[m.conversation_id] ? <Shown url={photos[m.conversation_id]} /> : <Said>{m.id === wanted ? <Marked text={m.content} words={words} /> : m.content}</Said>
                ) : (
                  <>
                    <div className="flex items-start gap-3">
                      <span className="fill-accent-gradient mt-0.5 size-6 shrink-0 rounded-full" aria-hidden />
                      <p className="flex-1 whitespace-pre-wrap">{m.id === wanted ? <Marked text={m.content} words={words} /> : m.content}</p>
                      <Button
                        variant="ghost"
                        size="icon-sm"
                        aria-label="Copy"
                        onClick={() =>
                          navigator.clipboard.writeText(m.content).then(
                            () => toast.success("Copied."),
                            () => toast.error("Your browser did not allow copying."),
                          )
                        }
                      >
                        <Copy />
                      </Button>
                      {status?.ai_enabled && (
                        <Button
                          variant="ghost"
                          size="icon-sm"
                          aria-label={speech === "idle" ? "Read aloud" : "Stop reading"}
                          onClick={() =>
                            speech === "idle"
                              ? speak(m.content, prefs.language).catch((e) => toast.error(errorMessage(e)))
                              : stopSpeaking()
                          }
                        >
                          {speech === "idle" ? <Volume2 /> : <VolumeX />}
                        </Button>
                      )}
                    </div>
                    <Executions executions={m.executions} conversationId={m.conversation_id} />
                  </>
                )}
              </motion.li>
            ))}
            {(send.isPending || send.isError) && send.variables && (
              <li ref={send.isPending ? latest : undefined} className="grid scroll-mt-20 gap-3">
                {send.variables.photo ? <Shown url={send.variables.photo.url} /> : <Said>{send.variables.content}</Said>}
                {send.isPending ? (
                  <p className="flex items-center gap-3 text-muted-foreground">
                    <span className="fill-accent-gradient size-6 animate-pulse rounded-full" aria-hidden /> {send.variables.photo ? "Reading your photo…" : send.variables.document ? "Reading your document…" : /^(https?:\/\/|www\.)\S+$/i.test(send.variables.content) ? "Opening the page…" : "Working on it…"}
                  </p>
                ) : (
                  <p role="alert" className="flex items-center gap-3 text-destructive">
                    {errorMessage(send.error)}
                    <Button variant="outline" size="sm" onClick={() => send.variables && mutate(send.variables)}>
                      Try again
                    </Button>
                  </p>
                )}
              </li>
            )}
          </ol>
        )}

        {!blank && !busy && !recorder.recording && !send.isError && (
          <ul className="flex flex-wrap gap-2 pb-3 empty:hidden">
            {followUps(messages?.at(-1)).map((text) => (
              <li key={text}>
                <Button variant="outline" size="sm" className="rounded-full" onClick={() => submit(text)}>
                  {text}
                </Button>
              </li>
            ))}
          </ul>
        )}

        <form
          className="panel sticky bottom-28 flex items-end gap-2 p-2 shadow-lg lg:bottom-6"
          onSubmit={(e) => {
            e.preventDefault();
            if (busy || recorder.recording) return;
            submit(draft);
            setDraft("");
          }}
        >
          {recorder.recording && (
            <Button type="button" variant="ghost" size="icon" aria-label="Cancel" title="Cancel" onClick={() => recorder.stop(true)}>
              <X />
            </Button>
          )}
          {voiceReady && !recorder.recording && (
            <Button
              type="button"
              variant="ghost"
              size="icon"
              aria-label="Find tasks in a photo"
              title="Find tasks in a photo"
              disabled={busy}
              onClick={() => picker.current?.click()}
            >
              <Camera />
            </Button>
          )}
          {voiceReady && !recorder.recording && (
            <Button
              type="button"
              variant="ghost"
              size="icon"
              aria-label="Add a document"
              title="Add a PDF, Word or text file"
              disabled={busy}
              onClick={() => papers.current?.click()}
            >
              <Paperclip />
            </Button>
          )}
          <input
            ref={papers}
            type="file"
            accept={DOCUMENTS}
            className="hidden"
            aria-label="Document"
            onChange={(e) => {
              const file = e.target.files?.[0];
              e.target.value = "";
              if (file) sendDocument(file);
            }}
          />
          <input
            ref={picker}
            type="file"
            accept="image/*"
            className="hidden"
            aria-label="Photo of a list"
            onChange={(e) => {
              const file = e.target.files?.[0];
              e.target.value = ""; // so that the same photo can be chosen again
              if (file) void sendPhoto(file);
            }}
          />
          <Textarea
            ref={box}
            aria-label="Message"
            rows={1}
            maxLength={4000}
            value={speaking ? (blank ? "" : recorder.words) : draft}
            readOnly={speaking}
            placeholder={recorder.recording ? (blank ? "Tap the ring to send, or the pencil to change it" : "Listening…") : transcribing ? "Writing that down…" : "Tell DOIT what you need to do, or paste a link"}
            className="max-h-40 min-h-10 resize-none border-0 bg-transparent! text-base shadow-none focus-visible:ring-0"
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault();
                e.currentTarget.form?.requestSubmit();
              }
            }}
          />
          {recorder.recording && (
            <Button
              type="button"
              variant="ghost"
              size="icon"
              aria-label="Change the words first"
              title="Change the words first"
              onClick={() => {
                editing.current = true;
                recorder.stop();
              }}
            >
              <Pencil />
            </Button>
          )}
          {!blank && (
            <VoiceOrb recording={recorder.recording} level={recorder.level} disabled={busy || !voiceReady} onClick={toggleMic} className="size-10" />
          )}
          {!recorder.recording && (
            <Button type="submit" size="icon" aria-label="Send" disabled={busy || !draft.trim()}>
              {busy ? <Loader2 className="animate-spin" /> : <ArrowUp />}
            </Button>
          )}
        </form>
        {status && !status.ai_enabled && (
          <p className="pt-3 text-center text-sm text-muted-foreground lg:pb-2">
            Sarvam AI isn&apos;t connected, so DOIT is using its basic planner and voice is off.
          </p>
        )}
      </div>

      <aside className="hidden pt-4 lg:block">
        <div className="sticky top-20 grid grid-cols-[minmax(0,1fr)] content-start p-1 max-h-[calc(100dvh-6rem)] gap-4 overflow-y-auto">
          <h2 className="font-semibold">Today&apos;s plan</h2>
          {plan?.active ? (
            <LivePlan plan={plan.active} compact />
          ) : (
            <p className="text-sm text-muted-foreground">
              What you approve here lands in your day.{" "}
              <Link href="/planner" className="text-primary hover:underline">
                Open planner
              </Link>
            </p>
          )}
        </div>
      </aside>
    </div>
  );
}

function Shown({ url }: { url: string }) {
  // eslint-disable-next-line @next/next/no-img-element -- a picture from this computer
  return <img src={url} alt="Your photo" className="ml-auto max-h-72 max-w-[85%] rounded-3xl rounded-br-md" />;
}

function Said({ children }: { children: React.ReactNode }) {
  return (
    <p className="fill-accent-gradient ml-auto max-w-[85%] rounded-3xl rounded-br-md px-5 py-3 font-medium text-pretty wrap-anywhere whitespace-pre-wrap text-white">
      {children}
    </p>
  );
}
