"use client";

import { Button } from "@/components/ui/button";
import { useSignOut, useUser } from "@/hooks/use-user";

export default function DashboardPage() {
  const user = useUser();
  const signOut = useSignOut();
  return (
    <main className="m-auto grid gap-4 p-6 text-center">
      <h1 className="text-3xl font-semibold">Hello, {user.full_name}</h1>
      <Button variant="outline" onClick={signOut}>
        Sign out
      </Button>
    </main>
  );
}
