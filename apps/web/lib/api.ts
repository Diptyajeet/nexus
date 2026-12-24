export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

/** Turns FastAPI's error bodies into one sentence a person can act on. */
export async function readError(res: Response): Promise<ApiError> {
  const body: unknown = await res.json().catch(() => null);
  const detail = body && typeof body === "object" && "detail" in body ? body.detail : null;
  if (typeof detail === "string") return new ApiError(res.status, detail);
  if (Array.isArray(detail)) {
    const first = detail[0] as { msg?: string; loc?: string[] } | undefined;
    return new ApiError(res.status, `${first?.loc?.at(-1) ?? "Input"}: ${first?.msg ?? "not valid"}`);
  }
  return new ApiError(res.status, "The server could not be reached. Try again in a moment.");
}

export async function api<T>(path: string, init?: RequestInit & { json?: unknown }): Promise<T> {
  const { json, ...rest } = init ?? {};
  const res = await fetch(`/api${path}`, {
    ...rest,
    ...(json !== undefined && {
      method: rest.method ?? "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(json),
    }),
  });
  if (!res.ok) throw await readError(res);
  return (res.status === 204 ? undefined : await res.json()) as T;
}
