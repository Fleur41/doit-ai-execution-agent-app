/** Where the sentence with the most of the words is, or null when it has none of them. */
export function sentenceWith(text: string, words: string[]): [start: number, end: number] | null {
  let best: [number, number] | null = null;
  let most = 0;
  for (const m of text.matchAll(/\S[^\n]*?(?:[.!?।]+(?=\s|$)|(?=\n|$))/g)) {
    const sentence = m[0].toLowerCase();
    const count = words.filter((w) => sentence.includes(w.toLowerCase())).length;
    if (count > most) [best, most] = [[m.index, m.index + m[0].length], count];
  }
  return best;
}
