"use client";

import { useQueryClient } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { useTheme } from "next-themes";
import { useRef, useState } from "react";
import { toast } from "sonner";

import { PageHeader } from "@/components/app/page-header";
import { AccountSection } from "@/components/app/account";
import { GoogleSection } from "@/components/app/google";
import { PreferencesForm } from "@/components/app/preferences-form";
import { Field } from "@/components/field";
import { Button } from "@/components/ui/button";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { USER_KEY, useSignOut, useUser } from "@/hooks/use-user";
import { api, errorMessage, request } from "@/lib/api";
import { dayKey, dueLabel } from "@/lib/format";
import type { Restored, User } from "@/types/api";

export default function SettingsPage() {
  const user = useUser();
  const client = useQueryClient();
  const signOut = useSignOut();
  const { theme, setTheme } = useTheme();
  const [name, setName] = useState(user.full_name);
  const saveName = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      client.setQueryData(USER_KEY, await api.patch<User>("/users/me", { full_name: name }));
      toast.success("Name updated.");
    } catch (error) {
      toast.error(errorMessage(error));
    }
  };
  return (
    <div className="max-w-2xl">
      <PageHeader title="Settings" />
      <div className="grid gap-6">
        <section className="panel p-6">
          <h2 className="mb-4 text-lg font-semibold">Profile</h2>
          <form onSubmit={saveName} className="flex flex-wrap items-end gap-3">
            <div className="min-w-56 flex-1">
              <Field id="name" label="Name">
                <Input id="name" maxLength={100} value={name} onChange={(e) => setName(e.target.value)} />
              </Field>
            </div>
            <Button type="submit" variant="outline" disabled={!name.trim() || name === user.full_name}>
              Save name
            </Button>
          </form>
        </section>
        <section className="panel p-6">
          <h2 className="mb-4 text-lg font-semibold">Planning, voice and reminders</h2>
          <PreferencesForm submitLabel="Save settings" />
        </section>
        <GoogleSection />
        <section className="panel flex flex-wrap items-center justify-between gap-4 p-6">
          <h2 className="text-lg font-semibold">Appearance</h2>
          <Tabs value={theme} onValueChange={setTheme}>
            <TabsList>
              <TabsTrigger value="light">Light</TabsTrigger>
              <TabsTrigger value="dark">Dark</TabsTrigger>
              <TabsTrigger value="system">Automatic</TabsTrigger>
            </TabsList>
          </Tabs>
        </section>
        <BackupSection />
        <AccountSection />
        <Button variant="outline" className="justify-self-start" onClick={signOut}>
          Sign out
        </Button>
      </div>
    </div>
  );
}

function BackupSection() {
  const { timezone } = useUser().preferences;
  const [working, setWorking] = useState<"saving" | "restoring">();
  const [found, setFound] = useState<{ file: File; result: Restored }>();
  const picker = useRef<HTMLInputElement>(null);
  const client = useQueryClient();
  const send = async (file: File, how: "check" | "restore"): Promise<Restored> => {
    const body = new FormData();
    body.append("backup", file);
    return (await request(`/backup/${how}`, { method: "POST", body })).json();
  };
  const run = async (step: "saving" | "restoring", action: () => Promise<void>) => {
    setWorking(step);
    try {
      await action();
    } catch (error) {
      toast.error(errorMessage(error));
    }
    setWorking(undefined);
  };
  const save = () =>
    run("saving", async () => {
      const url = URL.createObjectURL(await (await request("/backup", { method: "POST" })).blob());
      const link = document.createElement("a");
      link.href = url;
      link.download = `DOIT backup ${dayKey(new Date(), timezone)}.zip`;
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 60_000); // some browsers are still reading it right after the click
    });
  const restore = (file: File) =>
    run("restoring", async () => {
      await send(file, "restore");
      setFound(undefined);
      toast.success("Your backup is restored.");
      await client.invalidateQueries();
    });
  return (
    <section className="panel grid gap-4 p-6">
      <div>
        <h2 className="text-lg font-semibold">Your data</h2>
        <p className="mt-1 text-sm text-muted-foreground">
          Save a copy of all your tasks, projects, plans, meetings and conversations as one zip file. Your tasks open in Excel. Keep the file in a safe place: anyone who has it can read it.
        </p>
      </div>
      <div className="flex flex-wrap gap-2">
        <Button variant="outline" disabled={!!working} onClick={save}>
          {working === "saving" ? "Collecting your data…" : "Save a backup"}
        </Button>
        <Button variant="ghost" disabled={!!working} onClick={() => picker.current?.click()}>
          {working === "restoring" ? "Reading the backup…" : "Restore a backup"}
        </Button>
        <input
          ref={picker}
          type="file"
          accept=".zip,.json,application/zip,application/json"
          aria-label="Backup to restore"
          hidden
          onChange={(e) => {
            const file = e.target.files?.[0];
            e.target.value = ""; // so that the same file can be chosen again
            if (file) void run("restoring", async () => setFound({ file, result: await send(file, "check") }));
          }}
        />
      </div>
      <Dialog open={!!found} onOpenChange={(open) => !open && !working && setFound(undefined)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>{found?.result.adds.length ? "Restore this backup?" : "Everything is here already"}</DialogTitle>
            <DialogDescription>
              {found && `Made: ${dueLabel(found.result.made_at, timezone)}. `}
              {found?.result.adds.length ? "DOIT adds what is missing. What you have now is not changed or removed." : "This backup has nothing that is missing."}
            </DialogDescription>
          </DialogHeader>
          {!!found?.result.adds.length && (
            <ul className="grid gap-1.5">
              {found.result.adds.map((what) => (
                <li key={what} className="flex items-center gap-2.5">
                  <Plus className="size-4 text-success" aria-hidden /> {what}
                </li>
              ))}
            </ul>
          )}
          {!!found?.result.adds.length && found.result.kept > 0 && (
            <p className="text-sm text-muted-foreground">
              {found.result.kept} {found.result.kept === 1 ? "thing from the backup stays as it is" : "things from the backup stay as they are"} here.
            </p>
          )}
          <DialogFooter>
            <Button variant="ghost" disabled={!!working} onClick={() => setFound(undefined)}>
              {found?.result.adds.length ? "Cancel" : "Close"}
            </Button>
            {!!found?.result.adds.length && (
              <Button disabled={!!working} onClick={() => restore(found.file)}>
                {working ? "Restoring…" : "Restore"}
              </Button>
            )}
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </section>
  );
}
