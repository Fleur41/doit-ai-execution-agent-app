import { freshToken } from "@/lib/api";

export interface Heard {
  text: string;
  language: string | null;
}

const PATIENCE_MS = 7_000;

/**
 * The words while someone speaks. Nothing here is allowed to get in the way of recording: when anything goes wrong,
 * `finish` answers null and the recording is sent instead.
 */
export class LiveWords {
  private socket: WebSocket | null = null;
  private waiting: ArrayBuffer[] = [];
  private over = false;
  private settle!: (heard: Heard | null) => void;
  private readonly result = new Promise<Heard | null>((resolve) => (this.settle = resolve));

  constructor(private readonly onWords: (text: string) => void) {}

  async start(context: AudioContext, source: AudioNode) {
    try {
      const connecting = this.connect();
      await context.audioWorklet.addModule("/microphone.js");
      const microphone = new AudioWorkletNode(context, "microphone", { numberOfOutputs: 0, channelCount: 1, channelCountMode: "explicit" });
      microphone.port.onmessage = (e: MessageEvent<ArrayBuffer>) => this.send(e.data);
      source.connect(microphone);
      await connecting;
    } catch {
      this.cancel();
    }
  }

  private async connect() {
    const token = await freshToken();
    if (this.over) return;
    const socket = new WebSocket(`${location.origin.replace(/^http/, "ws")}/api/v1/voice/live`);
    socket.onopen = () => {
      socket.send(token);
      this.socket = socket;
      this.waiting.splice(0).forEach((piece) => socket.send(piece));
    };
    socket.onmessage = (e: MessageEvent<string>) => {
      const { text, language, done } = JSON.parse(e.data) as Heard & { done: boolean };
      if (!this.over) this.onWords(text);
      if (done) this.settle({ text, language });
    };
    socket.onclose = () => this.settle(null);
    void this.result.then(() => socket.close());
  }

  private send(piece: ArrayBuffer) {
    if (this.over) return;
    if (this.socket) {
      if (this.socket.readyState === WebSocket.OPEN) this.socket.send(piece);
    } else this.waiting.push(piece);
  }

  /** Everything that was said, or null when that is not certain. */
  finish(): Promise<Heard | null> {
    this.over = true;
    if (this.socket?.readyState === WebSocket.OPEN) this.socket.send("end");
    else this.settle(null);
    setTimeout(() => this.settle(null), PATIENCE_MS);
    return this.result;
  }

  cancel() {
    this.over = true;
    this.settle(null);
  }
}
