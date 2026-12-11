export interface ApiError {
  status: number;
  detail: string;
  code?: string;
}

const SCHOOL_KEY = "sfms_active_school_id";
const SESSION_EVENT = "sfms:access-token-changed";

let accessToken: string | null = null;
let csrfToken: string | null = null;
let csrfRequest: Promise<string> | null = null;
let refreshRequest: Promise<string | null> | null = null;

export function getAccessToken(): string | null {
  return accessToken;
}

export function setAccessToken(token: string | null): void {
  accessToken = token;
  if (typeof window !== "undefined") {
    window.dispatchEvent(new Event(SESSION_EVENT));
  }
}

export function getAccessTokenChangeEvent(): string {
  return SESSION_EVENT;
}

export function getActiveSchoolId(): string | null {
  return localStorage.getItem(SCHOOL_KEY);
}

export function setActiveSchoolId(schoolId: string | null): void {
  if (schoolId) {
    localStorage.setItem(SCHOOL_KEY, schoolId);
  } else {
    localStorage.removeItem(SCHOOL_KEY);
  }
}

async function getCsrfToken(): Promise<string> {
  if (csrfToken) return csrfToken;
  if (!csrfRequest) {
    csrfRequest = fetch("/api/v1/auth/csrf/", { credentials: "include" })
      .then(async (response) => {
        if (!response.ok) throw new Error("Unable to initialize request protection.");
        const body = (await response.json()) as { csrfToken: string };
        csrfToken = body.csrfToken;
        return csrfToken;
      })
      .finally(() => {
        csrfRequest = null;
      });
  }
  return csrfRequest;
}

export async function refreshAccessToken(): Promise<string | null> {
  if (refreshRequest) return refreshRequest;
  refreshRequest = (async () => {
    const csrf = await getCsrfToken();
    const response = await fetch("/api/v1/auth/token/refresh/", {
      method: "POST",
      credentials: "include",
      headers: { "X-CSRFToken": csrf, "Content-Type": "application/json" },
      body: "{}",
    });
    if (response.status === 401) {
      setAccessToken(null);
      return null;
    }
    if (!response.ok) throw new Error("Unable to refresh your session. Try again.");
    const body = (await response.json()) as { access: string };
    setAccessToken(body.access);
    return body.access;
  })().finally(() => {
    refreshRequest = null;
  });
  return refreshRequest;
}

async function responseError(response: Response): Promise<ApiError> {
  let detail = `Request failed with status ${response.status}`;
  let code: string | undefined;
  try {
    const body = await response.json();
    detail = body.detail || JSON.stringify(body);
    code = body.code;
  } catch {
    // Non-JSON error responses use the status-based detail.
  }
  return { status: response.status, detail, code };
}

const SAFE_METHODS = new Set(["GET", "HEAD", "OPTIONS", "TRACE"]);

async function send<T>(path: string, options: RequestInit, token: string | null) {
  const headers = new Headers(options.headers || {});
  const method = (options.method || "GET").toUpperCase();
  if (!headers.has("Content-Type") && !(options.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  if (token) headers.set("Authorization", `Bearer ${token}`);
  if (!SAFE_METHODS.has(method)) headers.set("X-CSRFToken", await getCsrfToken());
  const schoolId = getActiveSchoolId();
  if (schoolId) headers.set("X-School-ID", schoolId);

  return fetch(`/api/v1${path}`, {
    ...options,
    headers,
    credentials: "include",
  });
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit = {},
): Promise<T> {
  let token = getAccessToken();
  let response = await send(path, options, token);
  const authEndpoint = path.startsWith("/auth/");
  if (response.status === 401 && token && !authEndpoint) {
    token = await refreshAccessToken();
    if (token) response = await send(path, options, token);
  }

  if (!response.ok) throw await responseError(response);
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}
