import { render } from "@testing-library/react";
import type { ReactElement } from "react";
import { MemoryRouter, Route, Routes } from "react-router";
import { vi } from "vitest";
import { AuthProvider } from "../auth/AuthContext";
import { saveSession } from "../auth/storage";
import type { User } from "../api/types";

export interface MockRoute {
  method?: string;
  path: string | RegExp;
  status?: number;
  body?: unknown;
}

export interface Call {
  method: string;
  url: string;
  body: unknown;
  headers: Record<string, string>;
}

/** Replaces fetch with a tiny router over canned responses and records every call. */
export function mockApi(routes: MockRoute[]) {
  const calls: Call[] = [];
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const method = (init?.method ?? "GET").toUpperCase();
    calls.push({
      method,
      url,
      body: typeof init?.body === "string" ? JSON.parse(init.body) : init?.body,
      headers: (init?.headers ?? {}) as Record<string, string>,
    });
    const path = new URL(url, "http://localhost").pathname.replace(/^\/api\/v1/, "");
    const route = routes.find(
      (r) => (r.method ?? "GET") === method && (typeof r.path === "string" ? r.path === path : r.path.test(path)),
    );
    if (!route) return new Response(JSON.stringify({ detail: "Not mocked", code: "not_found" }), { status: 404 });
    const status = route.status ?? 200;
    return new Response(status === 204 ? null : JSON.stringify(route.body ?? {}), {
      status,
      headers: { "Content-Type": "application/json" },
    });
  });
  vi.stubGlobal("fetch", fetchMock);
  return calls;
}

export const USER: User = {
  id: "11111111-1111-1111-1111-111111111111",
  email: "ada@example.com",
  is_guest: false,
  expires_at: null,
  created_at: "2026-12-01T00:00:00Z",
};

export function signIn(user: User = USER) {
  saveSession({ token: "test-token", expiresAt: new Date(Date.now() + 3600_000).toISOString(), user });
}

export function renderApp(ui: ReactElement, { path = "/", route = "/" } = {}) {
  return render(
    <MemoryRouter initialEntries={[route]}>
      <AuthProvider>
        <Routes>
          <Route path={path} element={ui} />
          <Route path="/login" element={<p>login page</p>} />
          <Route path="/app/*" element={<p>app home</p>} />
        </Routes>
      </AuthProvider>
    </MemoryRouter>,
  );
}
