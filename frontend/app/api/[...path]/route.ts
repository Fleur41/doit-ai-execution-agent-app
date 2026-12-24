import type { NextRequest } from "next/server";

// Same-origin gateway to FastAPI. Read at request time, so one image works in every environment.
const BACKEND = process.env.BACKEND_INTERNAL_URL ?? "http://localhost:8000";
const FORWARD = ["authorization", "content-type", "cookie", "x-request-id", "accept"];
const RETURN = ["content-type", "x-request-id", "cache-control", "location"];

async function proxy(request: NextRequest) {
  const headers = new Headers();
  for (const name of FORWARD) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }
  const hasBody = request.method !== "GET" && request.method !== "HEAD";
  let upstream: Response;
  try {
    upstream = await fetch(`${BACKEND}${request.nextUrl.pathname}${request.nextUrl.search}`, {
      method: request.method,
      headers,
      body: hasBody ? await request.arrayBuffer() : undefined,
      cache: "no-store",
      redirect: "manual",
    });
  } catch {
    return Response.json(
      { error: { code: "backend_unreachable", message: "DOIT's server is not reachable right now." } },
      { status: 502 },
    );
  }
  const out = new Headers();
  for (const name of RETURN) {
    const value = upstream.headers.get(name);
    if (value) out.set(name, value);
  }
  for (const cookie of upstream.headers.getSetCookie()) out.append("set-cookie", cookie);
  return new Response(upstream.status === 204 ? null : upstream.body, { status: upstream.status, headers: out });
}

export { proxy as DELETE, proxy as GET, proxy as PATCH, proxy as POST };
