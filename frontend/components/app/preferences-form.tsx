"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { useForm } from "react-hook-form";
import { toast } from "sonner";
import { z } from "zod";

import { SELECT_CLASS } from "@/components/app/task-dialog";
import { Field } from "@/components/field";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { useUser } from "@/hooks/use-user";
import { errorMessage } from "@/lib/api";
import { LANGUAGES } from "@/lib/languages";
import { useSavePreferences } from "@/services/queries";

const schema = z
  .object({
    timezone: z.string(),
    language: z.string(),
    work_start: z.string().min(1, "Choose a time."),
    work_end: z.string().min(1, "Choose a time."),
    focus_minutes: z.number("Enter a number.").int().min(5, "5 to 180 minutes.").max(180, "5 to 180 minutes."),
    break_minutes: z.number("Enter a number.").int().min(0, "0 to 60 minutes.").max(60, "0 to 60 minutes."),
    long_break_minutes: z.number("Enter a number.").int().min(0, "0 to 60 minutes.").max(60, "0 to 60 minutes."),
    auto_rounds: z.boolean(),
    max_daily_reminders: z.number("Enter a number.").int().min(0).max(50, "At most 50."),
    voice_replies: z.boolean(),
    reminders_enabled: z.boolean(),
  })
  .refine((v) => v.work_start < v.work_end, { path: ["work_end"], message: "Must be after the start." });
type Values = z.infer<typeof schema>;

interface Props {
  /** Onboarding shows only what the first plan needs. */
  short?: boolean;
  submitLabel: string;
  onSaved?: () => void;
}

export function PreferencesForm({ short, submitLabel, onSaved }: Props) {
  const p = useUser().preferences;
  const save = useSavePreferences();
  const { register, handleSubmit, formState } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { ...p, work_start: p.work_start.slice(0, 5), work_end: p.work_end.slice(0, 5) },
  });
  const { errors } = formState;
  const zones = Intl.supportedValuesOf("timeZone");
  if (!zones.includes(p.timezone)) zones.unshift(p.timezone);

  const onSubmit = handleSubmit((values) =>
    save.mutate(
      { ...values, onboarded: true },
      {
        onSuccess: () => {
          if (!short) toast.success("Settings saved.");
          onSaved?.();
        },
        onError: (e) => toast.error(errorMessage(e)),
      },
    ),
  );
  return (
    <form onSubmit={onSubmit} noValidate className="grid gap-5 sm:grid-cols-2">
      <Field id="work_start" label="Your day starts" error={errors.work_start?.message}>
        <Input id="work_start" type="time" {...register("work_start")} />
      </Field>
      <Field id="work_end" label="Your day ends" error={errors.work_end?.message}>
        <Input id="work_end" type="time" {...register("work_end")} />
      </Field>
      <Field id="focus_minutes" label="Focus for (minutes)" error={errors.focus_minutes?.message}>
        <Input id="focus_minutes" type="number" step={5} {...register("focus_minutes", { valueAsNumber: true })} />
      </Field>
      <Field id="break_minutes" label="Then rest for (minutes)" error={errors.break_minutes?.message}>
        <Input id="break_minutes" type="number" {...register("break_minutes", { valueAsNumber: true })} />
      </Field>
      <Field id="language" label="Spoken updates in">
        <select id="language" className={SELECT_CLASS} {...register("language")}>
          {Object.entries(LANGUAGES).map(([code, name]) => (
            <option key={code} value={code}>
              {name}
            </option>
          ))}
        </select>
      </Field>
      <Field id="timezone" label="Timezone">
        <select id="timezone" className={SELECT_CLASS} {...register("timezone")}>
          {zones.map((z) => (
            <option key={z}>{z}</option>
          ))}
        </select>
      </Field>
      {!short && (
        <>
          <Field
            id="long_break_minutes"
            label="Long break (minutes)"
            hint="After every fourth session."
            error={errors.long_break_minutes?.message}
          >
            <Input id="long_break_minutes" type="number" {...register("long_break_minutes", { valueAsNumber: true })} />
          </Field>
          <Field
            id="max_daily_reminders"
            label="Most reminders per day"
            hint="Deadlines are always sent."
            error={errors.max_daily_reminders?.message}
          >
            <Input
              id="max_daily_reminders"
              type="number"
              {...register("max_daily_reminders", { valueAsNumber: true })}
            />
          </Field>
          <div className="grid content-center gap-3 sm:col-span-2">
            <label className="flex items-center gap-3">
              <input type="checkbox" className="size-4 accent-primary" {...register("auto_rounds")} /> Start breaks and the next focus session by themselves
            </label>
            <label className="flex items-center gap-3">
              <input type="checkbox" className="size-4 accent-primary" {...register("reminders_enabled")} /> Send me reminders
            </label>
            <label className="flex items-center gap-3">
              <input type="checkbox" className="size-4 accent-primary" {...register("voice_replies")} /> Read replies aloud when I speak
            </label>
          </div>
        </>
      )}
      <Button type="submit" className="justify-self-start" disabled={save.isPending}>
        {save.isPending ? "Saving…" : submitLabel}
      </Button>
    </form>
  );
}
