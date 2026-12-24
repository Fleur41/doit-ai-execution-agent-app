// Carries what the user typed on the dashboard into the assistant. Deliberately not a URL parameter:
// opening a link must never make the agent do something.
let pending: string | null = null;

export const handOff = (text: string) => {
  pending = text;
};

export const takeHandOff = () => {
  const text = pending;
  pending = null;
  return text;
};
