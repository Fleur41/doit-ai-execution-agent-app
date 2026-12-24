"use client";

import { useRouter } from "next/navigation";

import { PreferencesForm } from "@/components/app/preferences-form";
import { useUser } from "@/hooks/use-user";

export default function OnboardingPage() {
  const user = useUser();
  const router = useRouter();
  return (
    <main className="m-auto w-full max-w-xl px-6 py-12">
      <div className="orb size-16 rounded-full" aria-hidden />
      <h1 className="mt-6 text-3xl font-semibold tracking-tight">Hi {user.full_name.split(" ")[0]}, how does your day run?</h1>
      <p className="mt-2 mb-8 text-muted-foreground">DOIT uses this to build plans you can keep. You can change it any time.</p>
      <PreferencesForm short submitLabel="Make my first plan" onSaved={() => router.replace("/assistant")} />
    </main>
  );
}
