"use client";

import { useQueryClient } from "@tanstack/react-query";
import { useTheme } from "next-themes";
import { useState } from "react";
import { toast } from "sonner";

import { PageHeader } from "@/components/app/page-header";
import { GoogleSection } from "@/components/app/google";
import { PreferencesForm } from "@/components/app/preferences-form";
import { Field } from "@/components/field";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { USER_KEY, useSignOut, useUser } from "@/hooks/use-user";
import { api, errorMessage } from "@/lib/api";
import type { User } from "@/types/api";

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
        <Button variant="outline" className="justify-self-start" onClick={signOut}>
          Sign out
        </Button>
      </div>
    </div>
  );
}
