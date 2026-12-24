"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { Shell } from "@/components/app/shell";
import { useUser } from "@/hooks/use-user";

export default function ShellLayout({ children }: { children: React.ReactNode }) {
  const { onboarded } = useUser().preferences;
  const router = useRouter();
  useEffect(() => {
    if (!onboarded) router.replace("/onboarding");
  }, [onboarded, router]);
  return onboarded ? <Shell>{children}</Shell> : null;
}
