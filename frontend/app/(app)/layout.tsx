"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

import { useSession } from "@/hooks/use-user";

export default function AppLayout({ children }: { children: React.ReactNode }) {
  const { data, isError } = useSession();
  const router = useRouter();
  useEffect(() => {
    if (isError) router.replace("/login");
  }, [isError, router]);
  if (!data) return <p className="m-auto text-muted-foreground">Loading your workspace…</p>;
  return children;
}
