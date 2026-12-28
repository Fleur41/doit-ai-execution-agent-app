import type { Task } from "@/types/api";

export type TaskKind =
  | "call" | "mail" | "shop" | "money" | "learn" | "write" | "sport" | "health" | "home" | "food" | "travel" | "people" | "code" | "gift" | "link" | "other";

/** The first word that is known decides. The Android app has the same words, in TaskKind.kt. */
const WORDS: Partial<Record<TaskKind, string>> = {
  call: "call phone ring",
  mail: "email emails mail reply send",
  shop: "buy shop shopping groceries order",
  money: "pay rent invoice invoices bill bills tax taxes bank budget finance",
  learn: "learn read study course exam practise practice revise",
  write: "write draft report cv resume essay blog edit notes presentation slides",
  sport: "gym run workout yoga walk exercise swim",
  health: "doctor dentist medicine pills health appointment",
  home: "clean laundry wash kitchen home garden repair",
  food: "cook dinner lunch breakfast recipe bake",
  travel: "travel flight flights trip hotel pack train passport visa",
  people: "meet meeting interview talk team",
  code: "code bug deploy website app software test",
  gift: "birthday gift present party",
};
const KIND = new Map(Object.entries(WORDS).flatMap(([kind, words]) => words.split(" ").map((w) => [w, kind as TaskKind])));

export function taskKind({ title, category, link }: Pick<Task, "title" | "category" | "link">): TaskKind {
  const words = `${title} ${category}`.toLowerCase().split(/[^\p{L}]+/u);
  return words.map((w) => KIND.get(w)).find(Boolean) ?? (link ? "link" : "other");
}
