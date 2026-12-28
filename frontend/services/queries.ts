"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";

import { USER_KEY } from "@/hooks/use-user";
import { api, errorMessage } from "@/lib/api";
import type {
  Commitment, CalendarEvent,
  Conversation,
  DayMark,
  Execution,
  FocusSession,
  Found,
  GoogleStatus,
  Message,
  Page,
  Plan,
  PlanDay,
  Priority,
  Project,
  Recording,
  RecordingDetail,
  Reminder,
  Review,
  Summary,
  SystemStatus,
  Task,
  TaskCounts,
  TaskDraft,
  Thread,
  User,
  WeekDay,
} from "@/types/api";

export interface TaskFilter {
  q?: string;
  priority?: Priority;
  category?: string;
  project?: string;
  starred?: boolean;
}

export type TaskList = "open" | "in_progress" | "completed";

export const useTasks = (status: TaskList | "all", { q, priority, category, project, starred }: TaskFilter = {}) =>
  useQuery({
    queryKey: ["tasks", status, q, priority, category, project, starred],
    queryFn: () =>
      api.get<Page<Task>>(
        `/tasks?${new URLSearchParams({ status, limit: "100", ...(q && { q }), ...(priority && { priority }), ...(category && { category }), ...(project && { project_id: project }), ...(starred && { starred: "true" }) })}`,
      ),
    placeholderData: (previous) => previous,
  });

/** Starts with "tasks", so the results follow every change. */
export const useSearch = (q: string) =>
  useQuery({
    queryKey: ["tasks", "search", q],
    queryFn: () => api.get<Found>(`/search?${new URLSearchParams({ q })}`),
    enabled: q !== "",
    placeholderData: (previous) => (q ? previous : undefined),
  });

/** Starts with "tasks", so the counts are refreshed together with the tasks. */
export const useProjects = () => useQuery({ queryKey: ["tasks", "projects"], queryFn: () => api.get<Project[]>("/projects") });

/** The categories in use, in lower case and most used first. */
export const useCategories = (status: TaskList) =>
  useQuery({
    queryKey: ["tasks", "categories", status],
    queryFn: () => api.get<string[]>(`/tasks/categories?status=${status}`),
    placeholderData: (previous) => previous,
  });

/** For the tabs above the tasks. What is in progress is also open. */
export const useTaskCounts = (project?: string) =>
  useQuery({
    queryKey: ["tasks", "counts", project],
    queryFn: () => api.get<TaskCounts>(`/tasks/counts${project ? `?project_id=${project}` : ""}`),
  });

/** The most important open task, by the same order that DOIT plans with. */
export const useNextTask = () =>
  useQuery({
    queryKey: ["tasks", "next"],
    queryFn: () => api.get<Task[]>("/tasks/prioritized"),
    select: (tasks): Task | undefined => tasks[0],
  });

export const usePlanDay = (day?: string) =>
  useQuery({
    queryKey: ["plan", day ?? "today"],
    queryFn: () => api.get<PlanDay>(`/planner/day${day ? `?day=${day}` : ""}`),
    refetchInterval: 60_000,
  });

/** Starts with "plan", so it is refreshed together with the plans. */
export const useDayMarks = (start: string, end: string) =>
  useQuery({
    queryKey: ["plan", "days", start, end],
    queryFn: () => api.get<DayMark[]>(`/planner/days?start=${start}&end=${end}`),
    placeholderData: (previous) => previous,
  });

/** Seven days from `start`. Starts with "plan", so it is refreshed together with the plans. */
export const usePlannerWeek = (start: string) =>
  useQuery({
    queryKey: ["plan", "week", start],
    queryFn: () => api.get<WeekDay[]>(`/planner/week?start=${start}`),
    placeholderData: (previous) => previous,
  });

/** Starts with "tasks", so it follows every change. */
export const useTask = (id: string | null) =>
  useQuery({ queryKey: ["tasks", "one", id], queryFn: () => api.get<Task>(`/tasks/${id}`), enabled: id !== null });

export const useActiveFocus = () =>
  useQuery({
    queryKey: ["focus", "active"],
    queryFn: () => api.get<FocusSession | null>("/focus/active"),
    refetchInterval: 60_000,
  });

export const useFocusHistory = () =>
  useQuery({
    queryKey: ["focus", "history"],
    queryFn: () => api.get<Page<FocusSession>>("/focus/sessions?limit=10"),
  });

export const useSummary = (days: number) =>
  useQuery({
    queryKey: ["summary", days],
    queryFn: () => api.get<Summary>(`/analytics/summary?days=${days}`),
    placeholderData: (previous) => previous,
  });

/** Looks back and suggests a plan. Part of "plan", so it follows every change to tasks. */
export const useReview = (weekend: boolean, leaveOut: string[]) =>
  useQuery({
    queryKey: ["plan", "review", weekend, leaveOut],
    queryFn: () => api.post<Review>("/planner/review", { weekend, leave_out: leaveOut }),
    placeholderData: (previous) => previous,
  });

export const useReminders = () =>
  useQuery({
    queryKey: ["reminders"],
    queryFn: () => api.get<Page<Reminder> & { unread: number }>("/reminders"),
    refetchInterval: 60_000,
  });

export const useConversations = () =>
  useQuery({
    queryKey: ["conversations"],
    queryFn: () => api.get<Page<Conversation>>("/agent/conversations"),
  });

export const messagesKey = (id: string | null) => ["messages", id];
const messagePage = async (id: string | null, before?: string): Promise<Thread> => {
  const messages = await api.get<Message[]>(`/agent/conversations/${id}/messages${before ? `?before=${before}` : ""}`);
  return { messages, more: messages.length === 100 };
};

export const useMessages = (id: string | null) =>
  useQuery({
    queryKey: messagesKey(id),
    queryFn: () => messagePage(id),
    enabled: id !== null,
    staleTime: Infinity,
  });

/** Puts the messages from before the first one in front of it. `onArrive` runs just before they are drawn. */
export function useEarlierMessages(id: string | null, onArrive: () => void) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (before: string) => messagePage(id, before),
    onSuccess: (page, before) => {
      const all = client.getQueryData<Thread>(messagesKey(id));
      if (all?.messages[0]?.id !== before) return;
      if (page.messages.length) onArrive();
      client.setQueryData<Thread>(messagesKey(id), { messages: [...page.messages, ...all.messages], more: page.more });
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
}

export const useSystemStatus = () =>
  useQuery({
    queryKey: ["system"],
    queryFn: () => api.get<SystemStatus>("/system/status"),
    staleTime: Infinity,
  });

/** Turns the promises made in a meeting into suggestions, in a new conversation. */
export function useFollowUp() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api.post<Message>(`/recordings/${id}/follow-up`),
    onSuccess: () => client.invalidateQueries({ queryKey: ["conversations"] }),
  });
}

export const useCommitments = () =>
  useQuery({
    queryKey: ["commitments"],
    queryFn: () => api.get<Commitment[]>("/commitments"),
  });

export const useTickOff = () =>
  useWork(({ id, done }: { id: string; done: boolean }) => api.patch<Commitment>(`/commitments/${id}`, { done }));

/** Writes a reminder to the person who made the promise, as a suggestion in a new conversation. */
export function useNudge() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api.post<Message>(`/commitments/${id}/nudge`),
    onSuccess: () => client.invalidateQueries({ queryKey: ["conversations"] }),
    onError: (e) => toast.error(errorMessage(e)),
  });
}

export const useRecordings = () =>
  useQuery({
    queryKey: ["recordings"],
    queryFn: () => api.get<Recording[]>("/recordings"),
    refetchInterval: ({ state }) => (state.data?.some((r) => r.status === "processing") ? 5_000 : false),
  });

/** Everything that was said in a meeting. It can be long, so it is only loaded when someone wants to read it. */
export const useTranscript = (id: string, enabled: boolean) =>
  useQuery({
    queryKey: ["transcript", id],
    queryFn: () => api.get<RecordingDetail>(`/recordings/${id}`),
    enabled,
    staleTime: Infinity,
  });

export function useEditRecording(id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: { title?: string; minutes?: string }) => api.patch<Recording>(`/recordings/${id}`, body),
    onSuccess: () =>
      Promise.all([
        client.invalidateQueries({ queryKey: ["tasks", "search"] }),
        client.invalidateQueries({ queryKey: ["recordings"] }),
      ]),
  });
}

/** The name is also put into the minutes. */
export function useNameSpeaker(id: string) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: { speaker: string; name: string }) => api.post<RecordingDetail>(`/recordings/${id}/speakers`, body),
    onSuccess: (detail) => {
      client.setQueryData(["transcript", id], detail);
      void client.invalidateQueries({ queryKey: ["tasks", "search"] });
      return client.invalidateQueries({ queryKey: ["recordings"] });
    },
  });
}

export function useDeleteRecording() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api.delete<void>(`/recordings/${id}`),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ["tasks", "search"] });
      return client.invalidateQueries({ queryKey: ["recordings"] });
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
}

export const useGoogle = () =>
  useQuery({ queryKey: ["google", "status"], queryFn: () => api.get<GoogleStatus>("/google") });

export const useMeetings = () => {
  const connected = useGoogle().data?.can_schedule ?? false;
  return useQuery({
    queryKey: ["google", "events"],
    queryFn: () => api.get<CalendarEvent[]>("/google/events"),
    enabled: connected,
    refetchInterval: 5 * 60_000,
  });
};

/** Leaves for Google's own page, which returns to Settings. */
export const useConnectGoogle = () =>
  useMutation({
    mutationFn: () => api.post<{ url: string }>("/google/connect"),
    onSuccess: ({ url }) => window.location.assign(url),
    onError: (e) => toast.error(errorMessage(e)),
  });

export function useDisconnectGoogle() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => api.delete<void>("/google"),
    onSuccess: () => {
      client.removeQueries({ queryKey: ["google", "events"] });
      return client.invalidateQueries({ queryKey: ["google"] });
    },
    onError: (e) => toast.error(errorMessage(e)),
  });
}

/** Tasks, plans, focus and statistics all influence each other, so one change refreshes them together. */
export function useRefreshWork() {
  const client = useQueryClient();
  return () =>
    client.invalidateQueries({
      predicate: ({ queryKey }) => ["tasks", "plan", "focus", "summary", "reminders", "commitments"].includes(String(queryKey[0])),
    });
}

function useWork<V, R>(mutationFn: (variables: V) => Promise<R>) {
  const refresh = useRefreshWork();
  return useMutation({
    mutationFn,
    // Not awaited: the caller's onSuccess must run before refreshed data can unmount the calling component.
    onSettled: () => void refresh(),
    onError: (e) => toast.error(errorMessage(e)),
  });
}

export type TaskInput = Partial<
  Pick<Task, "title" | "description" | "category" | "priority" | "estimated_minutes" | "deadline" | "remind_at" | "status" | "project_id" | "link" | "repeat" | "starred">
> & { steps?: string[] };

export const useSaveTask = () =>
  useWork(({ id, data }: { id?: string; data: TaskInput }) =>
    id ? api.patch<Task>(`/tasks/${id}`, data) : api.post<Task>("/tasks", data),
  );
export const usePlanWeek = () => useWork((data: Pick<Review, "days" | "task_ids">) => api.post<Plan[]>("/planner/week", data));
export const useSkipTask = () => useWork((id: string) => api.post<Task>(`/tasks/${id}/skip`));
export const useDoTask = () =>
  useWork(({ id, ...body }: { id: string; instructions: string; may_ask?: boolean }) =>
    api.post<Task & { questions: string[] }>(`/tasks/${id}/do`, body),
  );
export const useDeleteTask = () => useWork((id: string) => api.delete<void>(`/tasks/${id}`));
export const useSaveProject = () =>
  useWork(({ id, data }: { id?: string; data: Pick<Project, "name" | "deadline"> & { color?: Project["color"] } }) =>
    id ? api.patch<Project>(`/projects/${id}`, data) : api.post<Project>("/projects", data),
  );
export const useDeleteProject = () => useWork((id: string) => api.delete<void>(`/projects/${id}`));
export const useToggleStep = () =>
  useWork(({ task, step, done }: { task: string; step: string; done: boolean }) =>
    api.patch<Task>(`/tasks/${task}/steps/${step}`, { is_done: done }),
  );

export const useProposePlan = () =>
  useWork((body: { available_minutes?: number; start_at?: string }) => api.post<Plan>("/planner/proposals", body));
export const useRecover = () =>
  useWork((minutes?: number) => api.post<Plan>("/planner/recover", { available_minutes: minutes ?? null }));
export const useDecidePlan = () =>
  useWork(({ id, action }: { id: string; action: "approve" | "reject" }) =>
    api.post<Plan>(`/planner/plans/${id}/${action}`),
  );
export const useMarkMissed = () => useWork((id: string) => api.post<void>(`/planner/blocks/${id}/missed`));

export const useStartFocus = () =>
  useWork((body: { task_id?: string | null; minutes?: number; break_minutes?: number }) =>
    api.post<FocusSession>("/focus/sessions", body),
  );
export const useFocusAction = () =>
  useWork(({ id, action, body }: { id: string; action: "pause" | "resume" | "restart" | "interruptions" | "finish" | "break"; body?: object }) =>
    api.post<FocusSession>(`/focus/sessions/${id}/${action}`, body),
  );

export const useSnooze = () =>
  useWork(({ id, until }: { id: string; until: string }) => api.post<void>(`/reminders/${id}/snooze`, { until }));
export const useRemoveReminder = () => useWork((id: string) => api.delete<void>(`/reminders/${id}`));
export const useMarkRemindersRead = () => useWork(() => api.post<void>("/reminders/read"));

export function useSavePreferences() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: Partial<User["preferences"]>) => api.patch<User>("/users/me/preferences", body),
    onSuccess: (user) => client.setQueryData(USER_KEY, user),
  });
}

/** Puts suggestions that changed into the cached conversation, and refreshes what they changed. */
function usePutBack(conversationId: string) {
  const client = useQueryClient();
  const refresh = useRefreshWork();
  return (updated: Execution[]) => {
    const now = new Map(updated.map((e) => [e.id, e]));
    client.setQueryData<Thread>(
      messagesKey(conversationId),
      (all) =>
        all && { ...all, messages: all.messages.map((m) => ({ ...m, executions: m.executions.map((e) => now.get(e.id) ?? e) })) },
    );
    void refresh();
    void client.invalidateQueries({ queryKey: ["google"] });
  };
}

/** One confirmation for several suggestions. Those without a tick are declined. */
export function useDecideTogether(conversationId: string) {
  const putBack = usePutBack(conversationId);
  return useMutation({
    mutationFn: (body: { approve: string[]; reject: string[] }) => api.post<Execution[]>("/agent/executions/decide", body),
    onSuccess: putBack,
    onError: (e) => toast.error(errorMessage(e)),
  });
}

/** Approve, reject or edit a suggestion. */
export function useExecution(conversationId: string) {
  const putBack = usePutBack(conversationId);
  return useMutation({
    mutationFn: ({ id, ...change }: { id: string } & (
      | { action: "approve"; google?: boolean; to?: string }
      | { action: "reject" }
      | { action: "edit-message"; dates: (string | null)[]; message: string | null }
      | { action: "edit"; tasks: TaskDraft[]; available_minutes: number; project: string }
    )) => {
      const path = `/agent/executions/${id}`;
      if (change.action === "reject") return api.post<Execution>(`${path}/reject`);
      if (change.action === "approve") {
        return api.post<Execution>(`${path}/approve`, change.google ? { google: true, to: change.to ?? "" } : undefined);
      }
      if (change.action === "edit-message") {
        return api.patch<Execution>(`${path}/message`, { dates: change.dates, message: change.message });
      }
      return api.patch<Execution>(path, {
        tasks: change.tasks,
        available_minutes: change.available_minutes,
        project: change.project,
      });
    },
    onSuccess: (updated) => putBack([updated]),
    onError: (e) => toast.error(errorMessage(e)),
  });
}
