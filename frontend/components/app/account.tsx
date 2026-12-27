"use client";

import { useState } from "react";
import { toast } from "sonner";

import { Field } from "@/components/field";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogDescription, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Input } from "@/components/ui/input";
import { useSignOut, useUser } from "@/hooks/use-user";
import { api, errorMessage } from "@/lib/api";

export function AccountSection() {
  const [open, setOpen] = useState<"password" | "delete">();
  return (
    <section className="panel grid gap-4 p-6">
      <h2 className="text-lg font-semibold">Password and account</h2>
      <div className="flex flex-wrap gap-2">
        <Button variant="outline" onClick={() => setOpen("password")}>
          Change password
        </Button>
        <Button variant="ghost" className="text-destructive" onClick={() => setOpen("delete")}>
          Delete account
        </Button>
      </div>
      {open === "password" && <PasswordDialog onClose={() => setOpen(undefined)} />}
      {open === "delete" && <DeleteDialog onClose={() => setOpen(undefined)} />}
    </section>
  );
}

function useSending(action: () => Promise<void>) {
  const [error, setError] = useState("");
  const [working, setWorking] = useState(false);
  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    setWorking(true);
    try {
      await action();
    } catch (problem) {
      setError(errorMessage(problem));
      setWorking(false);
    }
  };
  return { error, working, submit };
}

function PasswordDialog({ onClose }: { onClose: () => void }) {
  const { email } = useUser();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const { error, working, submit } = useSending(async () => {
    await api.post("/users/me/password", { current_password: current, new_password: next });
    toast.success("Your password is changed.");
    onClose();
  });
  return (
    <Dialog open onOpenChange={(open) => !open && !working && onClose()}>
      <DialogContent>
        <form onSubmit={submit} className="grid gap-4">
          <DialogHeader>
            <DialogTitle>Change your password</DialogTitle>
            <DialogDescription>You stay signed in here. Your other devices have to sign in again.</DialogDescription>
          </DialogHeader>
          <input type="email" autoComplete="username" value={email} readOnly hidden />
          <Field id="current" label="Current password" error={error}>
            <Input id="current" type="password" autoComplete="current-password" maxLength={128} value={current} onChange={(e) => setCurrent(e.target.value)} />
          </Field>
          <Field id="next" label="New password" hint="At least 10 characters.">
            <Input id="next" type="password" autoComplete="new-password" maxLength={128} value={next} onChange={(e) => setNext(e.target.value)} />
          </Field>
          <DialogFooter>
            <Button type="button" variant="ghost" disabled={working} onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" disabled={working || !current || next.trim().length < 10}>
              Change password
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function DeleteDialog({ onClose }: { onClose: () => void }) {
  const signOut = useSignOut();
  const [password, setPassword] = useState("");
  const { error, working, submit } = useSending(async () => {
    await api.post("/users/me/delete", { password });
    await signOut();
    toast.success("Your account is deleted.");
  });
  return (
    <Dialog open onOpenChange={(open) => !open && !working && onClose()}>
      <DialogContent>
        <form onSubmit={submit} className="grid gap-4">
          <DialogHeader>
            <DialogTitle>Delete your account?</DialogTitle>
            <DialogDescription>
              All your tasks, projects, plans, meetings and conversations are deleted for good, on every device. This can&apos;t be undone. To keep
              a copy, save a backup first.
            </DialogDescription>
          </DialogHeader>
          <Field id="confirm" label="Your password" error={error}>
            <Input id="confirm" type="password" autoComplete="current-password" maxLength={128} value={password} onChange={(e) => setPassword(e.target.value)} />
          </Field>
          <DialogFooter>
            <Button type="button" variant="ghost" disabled={working} onClick={onClose}>
              Keep my account
            </Button>
            <Button type="submit" variant="destructive" disabled={working || !password}>
              {working ? "Deleting…" : "Delete for good"}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}
