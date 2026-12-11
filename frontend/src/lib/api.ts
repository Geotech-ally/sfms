export interface ApiError {
  status: number;
  detail: string;
}

const ACCESS_KEY = "sfms_access_token";
const SCHOOL_KEY = "sfms_active_school_id";

export function getAccessToken(): string | null {
  return localStorage.getItem(ACCESS_KEY);
}

export function setAccessToken(token: string | null): void {
  if (token) {
    localStorage.setItem(ACCESS_KEY, token);
  } else {
    localStorage.removeItem(ACCESS_KEY);
  }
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

export async function apiFetch<T>(path: string, options: RequestInit = {}): Promise<T> {
  const token = getAccessToken();
  const schoolId = getActiveSchoolId();

  const headers = new Headers(options.headers || {});
  if (!headers.has("Content-Type") && !(options.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  if (token) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (schoolId) {
    headers.set("X-School-ID", schoolId);
  }

  const response = await fetch(`/api/v1${path}`, {
    ...options,
    headers,
  });

  if (!response.ok) {
    let detail = `Request failed with status ${response.status}`;
    try {
      const body = await response.json();
      detail = body.detail || JSON.stringify(body);
    } catch {
      // ignore non-JSON error bodies
    }
    throw { status: response.status, detail } as ApiError;
  }

  if (response.status === 204) {
    return undefined as T;
  }
  return response.json() as Promise<T>;
}
