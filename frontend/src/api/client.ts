import createClient, { type Middleware } from "openapi-fetch";
import type { paths } from "./schema";

let tokenPromise: Promise<string> | null = null;

/** Per-launch token required on every non-GET request (plan §9a). */
function appToken(): Promise<string> {
  tokenPromise ??= fetch("/api/session")
    .then((r) => r.json())
    .then((d: { app_token: string }) => d.app_token)
    .catch((e) => {
      tokenPromise = null;
      throw e;
    });
  return tokenPromise;
}

const tokenMiddleware: Middleware = {
  async onRequest({ request }) {
    if (request.method !== "GET") request.headers.set("X-App-Token", await appToken());
    return request;
  },
  async onResponse({ response }) {
    if (response.status === 403) tokenPromise = null; // server restarted: fetch a new token
    return response;
  },
};

export const api = createClient<paths>({ baseUrl: "" });
api.use(tokenMiddleware);

/** For multipart uploads, which openapi-fetch doesn't type well. */
export async function upload<T>(path: string, file: File): Promise<T> {
  const body = new FormData();
  body.append("file", file);
  const r = await fetch(path, { method: "POST", body, headers: { "X-App-Token": await appToken() } });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new ApiError(r.status, errorMessage(data) ?? r.statusText);
  return data as T;
}

/** Unwraps an openapi-fetch result, throwing on HTTP errors so TanStack Query sees them. */
export async function unwrap<T>(
  promise: Promise<{ data?: T; error?: unknown; response: Response }>,
): Promise<T> {
  const { data, error, response } = await promise;
  if (error !== undefined || !response.ok) {
    throw new ApiError(response.status, errorMessage(error) ?? response.statusText);
  }
  return data as T;
}

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

function errorMessage(error: unknown): string | undefined {
  if (error && typeof error === "object" && "detail" in error) {
    const detail = (error as { detail: unknown }).detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) return detail.map((d) => d?.msg ?? String(d)).join("; ");
  }
  return undefined;
}
