import {
  Banknote, BookOpen, Circle, CodeXml, Dumbbell, Gift, HeartPulse, House, Link2, type LucideIcon, Mail, PenLine, Phone, Plane, ShoppingCart,
  Users, Utensils,
} from "lucide-react";

import { type TaskKind, taskKind } from "@/lib/task-kind";
import type { Task } from "@/types/api";

const ICONS: Record<TaskKind, LucideIcon> = {
  call: Phone, mail: Mail, shop: ShoppingCart, money: Banknote, learn: BookOpen, write: PenLine, sport: Dumbbell, health: HeartPulse,
  home: House, food: Utensils, travel: Plane, people: Users, code: CodeXml, gift: Gift, link: Link2, other: Circle,
};

export function TaskIcon({ task }: { task: Pick<Task, "title" | "category" | "link"> }) {
  const Icon = ICONS[taskKind(task)];
  return <Icon className="size-4.5" />;
}
