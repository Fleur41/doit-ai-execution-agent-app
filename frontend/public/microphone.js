// Turns the microphone into what the server expects: 16 kHz, 16 bits, mono, in pieces of a twentieth of a second.
const SIZE = 800;

class Microphone extends AudioWorkletProcessor {
  constructor() {
    super();
    this.step = sampleRate / 16000;
    this.piece = new Int16Array(SIZE);
    this.filled = 0;
    this.sum = 0;
    this.count = 0;
    this.next = this.step;
  }

  process([[channel]]) {
    for (const sample of channel ?? []) {
      // The average of the samples in between, so that high tones do not turn into noise.
      this.sum += sample;
      this.count += 1;
      if (this.count < this.next) continue;
      const value = Math.max(-1, Math.min(1, this.sum / this.count));
      this.next += this.step - this.count;
      this.sum = this.count = 0;
      this.piece[this.filled++] = value * 32767;
      if (this.filled < SIZE) continue;
      this.port.postMessage(this.piece.buffer, [this.piece.buffer]);
      this.piece = new Int16Array(SIZE);
      this.filled = 0;
    }
    return true;
  }
}

registerProcessor("microphone", Microphone);
