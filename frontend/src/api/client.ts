// Centralised HTTP client: base URL, bearer token, JSON/multipart bodies and error mapping.
// Presentation components never call fetch directly; they use the functions in ./endpoints.

const BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "") + "/api/v1";
// The slowest normal request (first recommendations call, which embeds every job) takes ~1 s;
// anything near these limits means the API is stuck, and the user gets a clear error instead.
const REQUEST_TIMEOUT_MS = 30_000;
const UPLOAD_TIMEOUT_MS = 120_000;

type Query = Record<string, string | number | boolean | (string | number)[] | null | undefined>;

export interface FieldError {
  field: string;
  message: string;
}

/** Any non-2xx response, with the backend's `{detail, code}` body decoded. */
export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly fieldErrors: FieldError[];

  constructor(status: number, code: string, message: string, fieldErrors: FieldError[] = []) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.fieldErrors = fieldErrors;
  }
}

let getToken: () => string | null = () => null;
let onUnauthorized: () => void = () => {};

/** Wired up once by the AuthProvider. */
export function configureAuth(options: { getToken: () => string | null; onUnauthorized: () => void }) {
  getToken = options.getToken;
  onUnauthorized = options.onUnauthorized;
}

export function buildUrl(path: string, query?: Query): string {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query ?? {})) {
    if (value === undefined || value === null || value === "") continue;
    for (const item of Array.isArray(value) ? value : [value]) params.append(key, String(item));
  }
  const qs = params.toString();
  return `${BASE_URL}${path}${qs ? `?${qs}` : ""}`;
}

function humanField(loc: unknown[]): string {
  const parts = loc.filter((p) => p !== "body" && p !== "query" && p !== "path");
  return parts.map(String).join(".") || "request";
}

export async function toApiError(response: Response): Promise<ApiError> {
  let body: { detail?: unknown; code?: string } = {};
  try {
    body = await response.json();
  } catch {
    // Non-JSON error (e.g. proxy failure): fall through to a generic message.
  }
  const code = body.code ?? `http_${response.status}`;
  if (Array.isArray(body.detail)) {
    const fieldErrors = body.detail.map((e: { loc?: unknown[]; msg?: string }) => ({
      field: humanField(e.loc ?? []),
      message: (e.msg ?? "Invalid value").replace(/^Value error, /, ""),
    }));
    const message = fieldErrors.map((e) => `${e.field}: ${e.message}`).join("; ");
    return new ApiError(response.status, code, message || "Invalid input", fieldErrors);
  }
  const fallback =
    response.status >= 500
      ? "The server had a problem. Please try again."
      : `Request failed (${response.status})`;
  return new ApiError(response.status, code, typeof body.detail === "string" ? body.detail : fallback);
}

function authHeaders(auth: boolean): Record<string, string> {
  const token = auth ? getToken() : null;
  return token ? { Authorization: `Bearer ${token}` } : {};
}

function handleUnauthorized(error: ApiError, auth: boolean) {
  // A 401 on an authenticated call means the session is gone (expired, deleted, purged guest).
  if (auth && error.status === 401) onUnauthorized();
}

export async function request<T>(
  method: string,
  path: string,
  options: { query?: Query; body?: unknown; auth?: boolean } = {},
): Promise<T> {
  const auth = options.auth ?? true;
  let response: Response;
  try {
    response = await fetch(buildUrl(path, options.query), {
      method,
      headers: {
        Accept: "application/json",
        ...(options.body !== undefined ? { "Content-Type": "application/json" } : {}),
        ...authHeaders(auth),
      },
      body: options.body !== undefined ? JSON.stringify(options.body) : undefined,
      signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "TimeoutError") {
      throw new ApiError(0, "timeout", "The server took too long to answer. Please try again.");
    }
    throw new ApiError(0, "network_error", "Can't reach the CareerMatch API. Is the backend running?");
  }
  if (!response.ok) {
    const error = await toApiError(response);
    handleUnauthorized(error, auth);
    throw error;
  }
  if (response.status === 204) return undefined as T;
  return (await response.json()) as T;
}

/** Multipart upload with progress (fetch can't report upload progress, XHR can). */
export function upload<T>(
  method: string,
  path: string,
  form: FormData,
  onProgress?: (fraction: number) => void,
): Promise<T> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open(method, buildUrl(path));
    for (const [key, value] of Object.entries(authHeaders(true))) xhr.setRequestHeader(key, value);
    xhr.setRequestHeader("Accept", "application/json");
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) onProgress?.(event.loaded / event.total);
    };
    xhr.timeout = UPLOAD_TIMEOUT_MS;
    xhr.ontimeout = () =>
      reject(new ApiError(0, "timeout", "The upload took too long. Please try again."));
    xhr.onerror = () =>
      reject(new ApiError(0, "network_error", "Upload failed: can't reach the CareerMatch API."));
    xhr.onload = async () => {
      const response = new Response(xhr.responseText || null, {
        status: xhr.status,
        headers: { "Content-Type": xhr.getResponseHeader("Content-Type") ?? "application/json" },
      });
      if (xhr.status >= 200 && xhr.status < 300) {
        resolve((await response.json()) as T);
        return;
      }
      const error = await toApiError(response);
      handleUnauthorized(error, true);
      reject(error);
    };
    xhr.send(form);
  });
}

/** Authenticated file download, saved under a fixed name. */
export async function download(path: string, filename: string): Promise<void> {
  const response = await fetch(buildUrl(path), {
    headers: authHeaders(true),
    signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS),
  });
  if (!response.ok) {
    const error = await toApiError(response);
    handleUnauthorized(error, true);
    throw error;
  }
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error) return error.message;
  return "Something went wrong.";
}
