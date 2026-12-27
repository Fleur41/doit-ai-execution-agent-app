import { NextResponse, type NextRequest } from "next/server";

/** Live words travel over a WebSocket, which a route handler cannot pass on. This sends that one address to FastAPI. */
export function proxy(request: NextRequest) {
  const backend = process.env.BACKEND_INTERNAL_URL ?? "http://localhost:8000";
  return NextResponse.rewrite(new URL(request.nextUrl.pathname, backend));
}

export const config = { matcher: "/api/v1/voice/live" };
