import type { NextRequest } from "next/server";

export const dynamic = "force-dynamic";

const API = process.env.API_INTERNAL_URL ?? "http://localhost:8000";
const FORWARD = ["content-type", "content-length", "cookie", "accept", "range", "x-filename"];

/**
 * Passes /api requests to FastAPI, so the browser sees one origin and the session cookie stays
 * first-party. Bodies are streamed both ways, and closing the page cancels the API request.
 */
async function proxy(req: NextRequest) {
  const headers = new Headers();
  for (const name of FORWARD) {
    const value = req.headers.get(name);
    if (value) headers.set(name, value);
  }
  try {
    const res = await fetch(`${API}${req.nextUrl.pathname}${req.nextUrl.search}`, {
      method: req.method,
      headers,
      body: req.body,
      signal: req.signal,
      redirect: "manual",
      cache: "no-store",
      ...(req.body && { duplex: "half" }),
    } as RequestInit);
    const out = new Headers(res.headers);
    for (const name of ["connection", "transfer-encoding", "content-encoding"]) out.delete(name);
    return new Response(res.body, { status: res.status, headers: out });
  } catch {
    return Response.json({ detail: "The NEXUS API is not reachable." }, { status: 502 });
  }
}

export { proxy as GET, proxy as POST, proxy as PUT, proxy as PATCH, proxy as DELETE };
