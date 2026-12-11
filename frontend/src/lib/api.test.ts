import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import {
  apiFetch,
  getAccessToken,
  refreshAccessToken,
  setAccessToken,
  setActiveSchoolId,
} from "./api";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
  setAccessToken(null);
});

beforeEach(() => {
  const storage = new Map<string, string>();
  vi.stubGlobal("localStorage", {
    getItem: (key: string) => storage.get(key) || null,
    setItem: (key: string, value: string) => storage.set(key, value),
    removeItem: (key: string) => storage.delete(key),
  });
});

describe("in-memory access-token client", () => {
  it("does not persist access tokens in local storage", () => {
    setAccessToken("short-lived-access-token");
    expect(getAccessToken()).toBe("short-lived-access-token");
    expect(localStorage.getItem("sfms_access_token")).toBeNull();
  });

  it("uses the HttpOnly-cookie refresh flow after an expired access token", async () => {
    setActiveSchoolId("authorized-school-id");
    setAccessToken("expired-access-token");
    const requests: Array<{ url: string; init?: RequestInit }> = [];
    let protectedCalls = 0;
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
        const url = String(input);
        requests.push({ url, init });
        if (url.endsWith("/auth/csrf/")) {
          return new Response(JSON.stringify({ csrfToken: "csrf-value" }), { status: 200 });
        }
        if (url.endsWith("/auth/token/refresh/")) {
          return new Response(JSON.stringify({ access: "renewed-access-token" }), {
            status: 200,
          });
        }
        protectedCalls += 1;
        if (protectedCalls === 1) return new Response(null, { status: 401 });
        return new Response(JSON.stringify({ ok: true }), { status: 200 });
      }),
    );

    const result = await apiFetch<{ ok: boolean }>("/accounts/me/");

    expect(result).toEqual({ ok: true });
    expect(getAccessToken()).toBe("renewed-access-token");
    const refreshRequest = requests.find(({ url }) => url.endsWith("/auth/token/refresh/"));
    expect(refreshRequest?.init?.credentials).toBe("include");
    expect(refreshRequest?.init?.headers).toMatchObject({ "X-CSRFToken": "csrf-value" });
    const retried = requests[requests.length - 1]?.init?.headers as Headers;
    expect(retried.get("Authorization")).toBe("Bearer renewed-access-token");
    expect(retried.get("X-School-ID")).toBe("authorized-school-id");
  });

  it("clears the access token when the refresh cookie is revoked", async () => {
    setAccessToken("expired-access-token");
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.endsWith("/auth/csrf/")) {
          return new Response(JSON.stringify({ csrfToken: "csrf-value" }), { status: 200 });
        }
        return new Response(null, { status: 401 });
      }),
    );

    await expect(refreshAccessToken()).resolves.toBeNull();
    expect(getAccessToken()).toBeNull();
  });
});
