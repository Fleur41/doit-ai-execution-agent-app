export type Priority = "low" | "medium" | "high" | "urgent";
export type TaskStatus = "pending" | "in_progress" | "completed" | "cancelled";

export interface Preferences {
  timezone: string;
  language: string;
  work_start: string;
  work_end: string;
  focus_minutes: number;
  break_minutes: number;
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
