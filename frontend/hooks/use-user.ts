"use client";

import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";

import { refreshSession, signOut } from "@/lib/api";
import type { User } from "@/types/api";

export const USER_KEY = ["user"];

/** Restores the session from the refresh cookie on first load, then serves it from cache. */
export function useSession() {
  return useQuery<User>({
    queryKey: USER_KEY,
    queryFn: async () => (await refreshSession()).user,
    retry: false,
    staleTime: Infinity,
  });
}

/** For components rendered inside the signed-in shell, where the user is always loaded. */
export function useUser(): User {
  const { data } = useSession();
  if (!data) throw new Error("useUser must be used inside the signed-in shell");
  return data;
}

export function useSignOut() {
  const client = useQueryClient();
  const router = useRouter();
  return async () => {
    await signOut().catch(() => undefined);
    router.replace("/login");
    client.clear();
  };
}
