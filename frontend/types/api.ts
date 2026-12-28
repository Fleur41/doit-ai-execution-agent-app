export type Priority = "low" | "medium" | "high" | "urgent";
export type TaskStatus = "pending" | "in_progress" | "completed" | "cancelled";

export interface Preferences {
  timezone: string;
  language: string;
  work_start: string;
  work_end: string;
  focus_minutes: number;
  break_minutes: number;
  /** After every fourth session. */
  long_break_minutes: number;
  /** Breaks and the next sessions start by themselves. */
  auto_rounds: boolean;
  voice_replies: boolean;
  reminders_enabled: boolean;
  max_daily_reminders: number;
  onboarded: boolean;
}

export interface User {
  id: string;
  email: string;
  full_name: string;
  preferences: Preferences;
}

export interface Step {
  id: string;
  title: string;
  is_done: boolean;
}

export interface Task {
  id: string;
  title: string;
  description: string;
  category: string;
  status: TaskStatus;
  priority: Priority;
  source: string;
  estimated_minutes: number;
  deadline: string | null;
  /** The moment the user asked to be reminded. */
  remind_at: string | null;
  completed_at: string | null;
  created_at: string;
  /** What DOIT wrote for this task, or an empty string. */
  output: string;
  steps: Step[];
  depends_on_ids: string[];
  project_id: string | null;
  /** The web page it is about. */
  link: string | null;
  /** How often it comes back. See lib/repeat.ts. */
  repeat: string | null;
  starred: boolean;
  /** The days on which a repeating task was finished before, oldest first. */
  done_days: string[];
}

export interface TaskCounts {
  open: number;
  in_progress: number;
  completed: number;
}

export type ProjectColor = "violet" | "blue" | "green" | "orange" | "pink" | "red";

/** Tasks that lead to the same goal. */
export interface Project {
  id: string;
  name: string;
  color: ProjectColor;
  deadline: string | null;
  tasks_open: number;
  tasks_done: number;
  minutes_left: number;
}

export interface Page<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

export interface Block {
  id: string | null;
  task_id: string | null;
  kind: "task" | "break";
  status: "scheduled" | "completed" | "missed";
  title: string;
  starts_at: string;
  ends_at: string;
}

export interface Plan {
  id: string;
  plan_date: string;
  status: "proposed" | "active" | "superseded" | "rejected";
  available_minutes: number;
  reason: string;
  warnings: string[];
  blocks: Block[];
}

export interface PlanDay {
  day: string;
  active: Plan | null;
  proposal: Plan | null;
  missed: Block[];
}

/** One column of the week. */
export interface WeekDay {
  day: string;
  blocks: Block[];
  due: (Pick<Task, "id" | "title" | "status" | "priority"> & { deadline: string })[];
}

/** What a calendar shows about one day. Days with nothing on them are left out. */
export interface DayMark {
  day: string;
  planned: number;
  due: number;
}

export interface FocusSession {
  id: string;
  task_id: string | null;
  task_title: string | null;
  status: "active" | "completed" | "abandoned";
  planned_minutes: number;
  break_minutes: number;
  started_at: string;
  paused_at: string | null;
  paused_seconds: number;
  ended_at: string | null;
  focused_seconds: number;
  /** How long the break after it was. */
  break_seconds: number;
  interruptions: { id: string; reason: string; created_at: string }[];
}

export interface DayPoint {
  day: string;
  tasks_completed: number;
  tasks_planned: number;
  completion_rate: number | null;
  focus_minutes: number;
  break_minutes: number;
  focus_sessions: number;
  interruptions: number;
}

/** The last seven days, and a suggested plan for the coming ones. */
export interface Review {
  start: string;
  end: string;
  finished: string[];
  completion_rate: number | null;
  previous_completion_rate: number | null;
  focus_minutes: number;
  best_day: string | null;
  /** `due`: its deadline passed. `planned`: its time in the plan did. */
  slipped: { id: string; title: string; why: "due" | "planned"; at: string }[];
  open: number;
  already_planned: number;
  days: string[];
  task_ids: string[];
  blocks: Block[];
  warnings: string[];
}

export interface Summary {
  days: number;
  today: DayPoint;
  tasks_completed: number;
  tasks_pending: number;
  completion_rate: number | null;
  /** The same number of days before these. Missing on older servers. */
  previous_completion_rate?: number | null;
  focus_minutes: number;
  break_minutes: number;
  focus_sessions: number;
  interruptions: number;
  streak_days: number;
  trend: DayPoint[];
  hours: { hour: number; focus_minutes: number }[];
}

export interface Reminder {
  id: string;
  kind: string;
  title: string;
  body: string;
  created_at: string;
  read_at: string | null;
}

export interface TaskDraft {
  ref: string;
  title: string;
  description: string;
  category: string;
  priority: Priority;
  estimated_minutes: number;
  deadline: string | null;
  /** What was said about the time, such as "before Friday". The deadline was worked out from it. */
  due_words?: string;
  steps: string[];
  depends_on: string[];
}

/** A page that a report is based on. The text refers to it as [1]. */
export interface Source {
  number: number;
  title: string;
  url: string;
}

export interface PromisedDate {
  what: string;
  deadline: string | null;
  due_words: string;
}

export type Preview =
  | {
      type: "drafts";
      tasks: TaskDraft[];
      available_minutes: number;
      days?: number;
      /** The name of the project the tasks go into, or an empty string. */
      project?: string;
      blocks: Block[];
      unscheduled: string[];
      warnings: string[];
    }
  | { type: "plan"; plan: Plan }
  | { type: "days"; blocks: Block[]; warnings: string[] }
  | { type: "task"; task: TaskDraft & { link?: string | null; repeat?: string | null; remind_at?: string | null }; project?: string }
  | { type: "changes"; title: string; before: Record<string, unknown>; after: Record<string, unknown> }
  | { type: "text"; to: string; message: string }
  | {
      type: "app_message";
      app: string;
      to: string;
      group: boolean;
      message: string;
      /** The dates in a message about promises. */
      dates?: PromisedDate[];
      /** A message about promises, whose dates and text can be corrected. */
      editable?: boolean;
    }
  | { type: "open_app"; app: string }
  | { type: "record"; title: string }
  | { type: "email"; to: string; subject: string; body: string; blanks: string[]; google?: boolean }
  | {
      type: "meeting";
      title: string;
      starts_at: string;
      ends_at: string;
      people: string[];
      place: string;
      agenda: string;
      conflicts: string[];
      google?: boolean; // DOIT can add it itself
      guests?: string[]; // invited by Google
    }
  | {
      type: "meeting_move";
      title: string;
      starts_at: string;
      ends_at: string;
      before: { starts_at: string; ends_at: string };
      guests: number;
      conflicts: string[];
    }
  /** `mine` is false when someone else planned it. Then it only leaves the user's own calendar. */
  | { type: "meeting_cancel"; title: string; starts_at: string; ends_at: string; all_day: boolean; mine: boolean; guests: number }
  | { type: "delete"; task: { title: string } };

export interface Execution {
  id: string;
  tool: string;
  summary: string;
  destructive: boolean;
  status: "proposed" | "executed" | "rejected" | "failed";
  preview: Preview | null;
  result: Record<string, unknown> | null;
  error: string | null;
  /** Which list it is on when several suggestions are confirmed together. None when it needs its own button. */
  group?: "add" | "change" | "remove" | null;
}

export interface Message {
  id: string;
  conversation_id: string;
  role: "user" | "assistant";
  content: string;
  engine: string | null;
  executions: Execution[];
}

/** What is loaded of a conversation. `more` says that there are earlier messages. */
export interface Thread {
  messages: Message[];
  more: boolean;
}

export interface Conversation {
  id: string;
  title: string;
  updated_at: string;
}

export interface GoogleStatus {
  available: boolean;
  email: string | null;
  can_send: boolean;
  can_schedule: boolean;
}

export interface CalendarEvent {
  title: string;
  place: string;
  all_day: boolean;
  starts_at: string;
  ends_at: string;
  /** Joins the video call. Empty when there is none. */
  link?: string;
}

/** Something another person promised the user in a meeting. */
export interface Commitment {
  id: string;
  person: string;
  what: string;
  quote: string;
  meeting: string;
  due_at: string | null;
}

export interface Recording {
  id: string;
  title: string;
  started_at: string;
  seconds: number;
  status: "processing" | "ready" | "failed";
  minutes: string;
  error: string | null;
}

/** `said` is something they said, to recognise them by. */
export interface Speaker {
  name: string;
  said: string;
}

export interface RecordingDetail extends Recording {
  transcript: string;
  speakers: Speaker[];
}

export interface Found {
  tasks: Task[];
  projects: Project[];
  meetings: Recording[];
  conversations: Conversation[];
  /** By id, for what was not found by its title. */
  excerpts: Record<string, string>;
  /** By conversation, the message that the excerpt is from. */
  places: Record<string, string>;
  /** There is more than is shown. */
  more: boolean;
}

/** What restoring a backup adds, or would add. */
export interface Restored {
  made_at: string;
  /** Such as "12 tasks". */
  adds: string[];
  /** From the backup, but here already. They stay as they are. */
  kept: number;
}

export interface SystemStatus {
  ai_enabled: boolean;
  models: { chat: string; stt: string; tts: string };
}
