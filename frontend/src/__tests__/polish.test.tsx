import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router";
import { describe, expect, it, vi } from "vitest";
import { request } from "../api/client";
import type { CareerRecommendationSummary } from "../api/types";
import { AuthProvider } from "../auth/AuthContext";
import { loadSession } from "../auth/storage";
import { ErrorBoundary } from "../components/ErrorBoundary";
import { AppLayout } from "../components/Layout";
import { CareerRecommendationCard } from "../pages/Careers";
import { RegisterPage } from "../pages/Auth";
import { mockApi, signIn, USER } from "../test/utils";

const GUEST = { ...USER, email: null, is_guest: true, expires_at: new Date(Date.now() + 86_400_000).toISOString() };
const inFuture = () => new Date(Date.now() + 3600_000).toISOString();

describe("guest conversion", () => {
  it("registers a guest in place instead of creating an empty account", async () => {
    signIn(GUEST);
    const calls = mockApi([
      { path: "/me", body: GUEST },
      {
        method: "POST",
        path: "/auth/guest/convert",
        body: { access_token: "registered-token", token_type: "bearer", expires_at: inFuture(), user: { ...USER, email: "ada@example.com" } },
      },
    ]);
    render(
      <MemoryRouter initialEntries={["/register"]}>
        <AuthProvider>
          <Routes>
            <Route path="/register" element={<RegisterPage />} />
            <Route path="/app" element={<p>dashboard</p>} />
          </Routes>
        </AuthProvider>
      </MemoryRouter>,
    );
    expect(await screen.findByText("Keep your guest data")).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Email"), "ada@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "correct-horse-battery");
    await userEvent.type(screen.getByLabelText("Confirm password"), "correct-horse-battery");
    await userEvent.click(screen.getByRole("button", { name: "Create account and keep my data" }));

    expect(await screen.findByText("dashboard")).toBeInTheDocument();
    expect(calls.some((c) => c.url.endsWith("/auth/register"))).toBe(false);
    const convert = calls.find((c) => c.url.endsWith("/auth/guest/convert"))!;
    expect(convert.headers.Authorization).toBe("Bearer test-token");
    expect(loadSession()?.token).toBe("registered-token");
    expect(loadSession()?.user?.is_guest).toBe(false);
  });
});

describe("reliability", () => {
  it("reports a timed-out request as a timeout, not a network failure", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new DOMException("timed out", "TimeoutError")));
    await expect(request("GET", "/jobs")).rejects.toMatchObject({ code: "timeout" });
  });

  it("shows a recovery message when a page crashes", () => {
    vi.spyOn(console, "error").mockImplementation(() => {});
    function Broken(): never {
      throw new Error("boom");
    }
    render(
      <ErrorBoundary>
        <Broken />
      </ErrorBoundary>,
    );
    expect(screen.getByRole("alert")).toHaveTextContent("This page ran into a problem");
    expect(screen.queryByText("boom")).not.toBeInTheDocument();
  });
});

describe("accessibility", () => {
  it("offers a skip link to the main content and closes the mobile menu with Escape", async () => {
    signIn();
    mockApi([{ path: "/me", body: USER }]);
    render(
      <MemoryRouter initialEntries={["/app"]}>
        <AuthProvider>
          <Routes>
            <Route path="/app" element={<AppLayout />}>
              <Route index element={<p>home</p>} />
            </Route>
          </Routes>
        </AuthProvider>
      </MemoryRouter>,
    );
    expect(screen.getByRole("link", { name: "Skip to content" })).toHaveAttribute("href", "#main");
    expect(document.getElementById("main")).toHaveAttribute("tabindex", "-1");
    await userEvent.click(screen.getByRole("button", { name: "Open menu" }));
    expect(screen.getByRole("button", { name: "Close menu" })).toBeInTheDocument();
    await userEvent.keyboard("{Escape}");
    expect(screen.getByRole("button", { name: "Open menu" })).toBeInTheDocument();
  });
});

describe("career skill alternatives", () => {
  it("lists acceptable alternatives for a missing core skill", () => {
    const item: CareerRecommendationSummary = {
      role: { slug: "cloud-engineer", name: "Cloud Engineer", category: "cloud_devops", summary: "", entry_friendly: false, core_skills: [] },
      fit_score: 40,
      potential_score: 75,
      fit_level: "moderate",
      readiness: "early",
      core_skills_met: 1,
      core_skills_total: 5,
      summary: "Moderate fit.",
      strengths: [],
      matched_skills: [],
      skill_gaps: [
        {
          skill: "aws",
          name: "AWS",
          core: true,
          entry: true,
          kind: "missing",
          your_level: null,
          expected_level: 2,
          alternatives: [
            { slug: "azure", name: "Microsoft Azure" },
            { slug: "gcp", name: "Google Cloud" },
          ],
        },
      ],
      stepping_stone: null,
    };
    render(
      <MemoryRouter>
        <CareerRecommendationCard item={item} />
      </MemoryRouter>,
    );
    expect(screen.getByText("To learn: AWS (or Microsoft Azure, Google Cloud)")).toBeInTheDocument();
  });
});
