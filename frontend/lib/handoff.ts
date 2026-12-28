// Carries what the user typed or chose elsewhere into the assistant. Deliberately not a URL parameter:
// opening a link must never make the agent do something.
export interface HandOff {
  text?: string;
  photo?: File;
  document?: File;
  /** Start listening at once. */
  talk?: boolean;
}

export const DOCUMENTS = ".pdf,.docx,.txt,.md";

let pending: HandOff | null = null;
const listeners = new Set<() => void>();

export const handOff = (given: HandOff) => {
  pending = given;
  listeners.forEach((take) => take());
};

export const takeHandOff = () => {
  const given = pending;
  pending = null;
  return given;
};

export const onHandOff = (take: () => void) => {
  listeners.add(take);
  return () => {
    listeners.delete(take);
  };
};
