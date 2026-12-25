"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { Field } from "@/components/field";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { useUser } from "@/hooks/use-user";
import { fromLocalInput, toLocalInput } from "@/lib/format";
import { useSaveTask } from "@/services/queries";
import type { Task } from "@/types/api";

const schema = z.object({
  title: z.string().trim().min(1, "Give the task a name.").max(200),
  estimated_minutes: z.number("Enter a number of minutes.").int().min(5, "At least 5 minutes.").max(1440),
  priority: z.enum(["low", "medium", "high", "urgent"]),
  category: z.string().trim().max(40, "Use at most 40 characters."),
  deadline: z.string(),
  steps: z.string(),
});
type Values = z.infer<typeof schema>;

export const SELECT_CLASS =
  "h-10 w-full rounded-lg border border-input bg-background px-3 text-sm outline-none focus-visible:border-ring focus-visible:ring-3 focus-visible:ring-ring/50";

export function TaskDialog({ task, open, onClose }: { task?: Task; open: boolean; onClose: () => void }) {
  return (
    <Dialog open={open} onOpenChange={(next) => !next && onClose()}>
      <DialogContent className="max-h-[90dvh] overflow-y-auto sm:max-w-lg">
        <DialogHeader>
          <DialogTitle>{task ? "Edit task" : "New task"}</DialogTitle>
        </DialogHeader>
        <TaskForm task={task} onClose={onClose} />
      </DialogContent>
    </Dialog>
  );
}

function TaskForm({ task, onClose }: { task?: Task; onClose: () => void }) {
  const { timezone } = useUser().preferences;
  const save = useSaveTask();
  const { register, handleSubmit, formState } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: {
      title: task?.title ?? "",
      estimated_minutes: task?.estimated_minutes ?? 30,
      priority: task?.priority ?? "medium",
      category: task?.category ?? "General",
      deadline: task?.deadline ? toLocalInput(task.deadline, timezone) : "",
      steps: task?.steps.map((s) => s.title).join("\n") ?? "",
    },
  });
  const { errors } = formState;
  const onSubmit = handleSubmit((v) =>
    save.mutate(
      {
        id: task?.id,
        data: {
          ...v,
          category: v.category || "General",
          deadline: v.deadline ? fromLocalInput(v.deadline, timezone) : null,
          steps: v.steps.split("\n").map((s) => s.trim()).filter(Boolean).slice(0, 12),
        },
      },
      { onSuccess: onClose },
    ),
  );
  return (
    <form onSubmit={onSubmit} noValidate className="grid gap-4">
      <Field id="title" label="What needs doing?" error={errors.title?.message}>
        <Input id="title" autoFocus {...register("title")} />
      </Field>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field id="estimated_minutes" label="Minutes" error={errors.estimated_minutes?.message}>
          <Input
            id="estimated_minutes"
            type="number"
            inputMode="numeric"
            step={5}
            {...register("estimated_minutes", { valueAsNumber: true })}
          />
        </Field>
        <Field id="priority" label="Priority">
          <select id="priority" className={SELECT_CLASS} {...register("priority")}>
            <option value="low">Low</option>
            <option value="medium">Medium</option>
            <option value="high">High</option>
            <option value="urgent">Urgent</option>
          </select>
        </Field>
      </div>
      <Field id="category" label="Category" hint="Such as Work, Home or Study." error={errors.category?.message}>
        <Input id="category" {...register("category")} />
      </Field>
      <Field id="deadline" label="Deadline (optional)">
        <Input id="deadline" type="datetime-local" {...register("deadline")} />
      </Field>
      <Field id="steps" label="Steps (optional)" hint="One per line.">
        <Textarea id="steps" rows={4} {...register("steps")} />
      </Field>
      <div className="flex justify-end gap-2">
        <Button type="button" variant="ghost" onClick={onClose}>
          Cancel
        </Button>
        <Button type="submit" disabled={save.isPending}>
          {task ? "Save changes" : "Add task"}
        </Button>
      </div>
    </form>
  );
}
