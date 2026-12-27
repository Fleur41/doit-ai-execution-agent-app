import type { User } from "@/types/api";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly code: string,
    readonly details?: unknown,
  ) {
    super(message);
  }
}

interface Session {
  access_token: string;
  user: User;
}

// Kept in memory only. The refresh token is an HttpOnly cookie that scripts cannot read.
let accessToken: string | null = null;
let refreshing: Promise<Session> | null = null;

async function send(path: string, init: RequestInit): Promise<Response> {
  const headers = new Headers(init.headers);
  if (accessToken) headers.set("Authorization", `Bearer ${accessToken}`);
  if (typeof init.body === "string") headers.set("Content-Type", "application/json");
  return fetch(`/api/v1${path}`, { ...init, headers });
}

async function check(res: Response): Promise<Response> {
  if (res.ok) return res;
  const error = (await res.json().catch(() => null))?.error;
  throw new ApiError(error?.message ?? "Something went wrong.", res.status, error?.code ?? "unknown", error?.details);
}

export function refreshSession(): Promise<Session> {
  refreshing ??= send("/auth/refresh", { method: "POST" })
    .then(check)
    .then(async (res) => {
      const session: Session = await res.json();
      accessToken = session.access_token;
      return session;
    })
    .finally(() => {
      refreshing = null;
    });
  return refreshing;
}

export async function request(path: string, init: RequestInit = {}): Promise<Response> {
  const res = await send(path, init);
  if (res.status !== 401 || path.startsWith("/auth/")) return check(res);
  await refreshSession();
  return check(await send(path, init));
}

/** For the one connection that cannot repeat itself after a 401. */
export async function freshToken(): Promise<string> {
  const payload = accessToken?.split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
  const expires = payload ? (JSON.parse(atob(payload)) as { exp: number }).exp * 1000 : 0;
  if (expires < Date.now() + 30_000) await refreshSession();
  return accessToken ?? "";
}

async function json<T>(method: string, path: string, body?: unknown): Promise<T> {
  const res = await request(path, { method, body: body === undefined ? undefined : JSON.stringify(body) });
  return res.status === 204 ? (undefined as T) : res.json();
}

export const api = {
  get: <T>(path: string) => json<T>("GET", path),
  post: <T>(path: string, body?: unknown) => json<T>("POST", path, body),
  patch: <T>(path: string, body: unknown) => json<T>("PATCH", path, body),
  delete: <T>(path: string) => json<T>("DELETE", path),
};

export async function signIn(path: "/auth/login" | "/auth/register", body: unknown): Promise<User> {
  const session = await api.post<Session>(path, body);
  accessToken = session.access_token;
  return session.user;
}

export async function signOut(): Promise<void> {
  await api.post("/auth/logout").finally(() => {
    accessToken = null;
  });
}

export const errorMessage = (e: unknown) => (e instanceof Error ? e.message : "Something went wrong.");
