/** Two soft notes when a timer ends. Browsers keep it quiet until the page was used, and then nothing happens. */
export function chime() {
  try {
    const audio = new AudioContext();
    [660, 880].forEach((pitch, i) => {
      const note = audio.createOscillator();
      const volume = audio.createGain();
      const from = audio.currentTime + i * 0.25;
      note.frequency.value = pitch;
      volume.gain.setValueAtTime(0.15, from);
      volume.gain.exponentialRampToValueAtTime(0.001, from + 0.6);
      note.connect(volume).connect(audio.destination);
      note.start(from);
      note.stop(from + 0.6);
      if (i) note.onended = () => void audio.close();
    });
  } catch {
    // no sound on this device
  }
}
