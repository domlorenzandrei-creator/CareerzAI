import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it } from "vitest";
import { RequireAuth } from "../auth/RequireAuth";
import { loadSession } from "../auth/storage";
import { LoginPage, RegisterPage } from "../pages/Auth";
import { mockApi, renderApp, signIn, USER } from "../test/utils";

const inFuture = () => new Date(Date.now() + 3600_000).toISOString();

describe("authentication", () => {
  it("redirects to login when there is no session", () => {
    renderApp(
      <RequireAuth>
        <p>secret</p>
      </RequireAuth>,
      { path: "/app/profile", route: "/app/profile" },
    );
    expect(screen.getByText("login page")).toBeInTheDocument();
    expect(screen.queryByText("secret")).not.toBeInTheDocument();
  });

  it("renders protected content for a valid stored session", async () => {
    signIn();
    mockApi([{ path: "/me", body: USER }]);
    renderApp(
      <RequireAuth>
        <p>secret</p>
      </RequireAuth>,
      { path: "/app/profile", route: "/app/profile" },
    );
    expect(await screen.findByText("secret")).toBeInTheDocument();
  });

  it("signs out when the API rejects the stored token", async () => {
    signIn();
    mockApi([{ path: "/me", status: 401, body: { detail: "Gone", code: "not_authenticated" } }]);
    renderApp(
      <RequireAuth>
        <p>secret</p>
      </RequireAuth>,
      { path: "/app/profile", route: "/app/profile" },
    );
    expect(await screen.findByText("login page")).toBeInTheDocument();
    expect(loadSession()).toBeNull();
  });

  it("logs in, stores the session and leaves the login page", async () => {
    const calls = mockApi([
      {
        method: "POST",
        path: "/auth/login",
        body: { access_token: "tok", token_type: "bearer", expires_at: inFuture() },
      },
      { path: "/me", body: USER },
    ]);
    renderApp(<LoginPage />, { path: "/signin", route: "/signin" });
    await userEvent.type(screen.getByLabelText("Email"), "ada@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "correct-horse-battery");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByText("app home")).toBeInTheDocument();
    expect(calls[0]!.body).toEqual({ email: "ada@example.com", password: "correct-horse-battery" });
    expect(calls[1]!.headers.Authorization).toBe("Bearer tok");
    expect(loadSession()?.user?.email).toBe("ada@example.com");
  });

  it("shows a clear message for wrong credentials", async () => {
    mockApi([
      {
        method: "POST",
        path: "/auth/login",
        status: 401,
        body: { detail: "Invalid email or password", code: "invalid_credentials" },
      },
    ]);
    renderApp(<LoginPage />, { path: "/signin", route: "/signin" });
    await userEvent.type(screen.getByLabelText("Email"), "ada@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "nope");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));
    expect(await screen.findByText("That email and password don't match an account.")).toBeInTheDocument();
    expect(loadSession()).toBeNull();
  });

  it("validates the registration form before calling the API", async () => {
    const calls = mockApi([]);
    renderApp(<RegisterPage />, { path: "/signup", route: "/signup" });
    await userEvent.type(screen.getByLabelText("Email"), "not-an-email");
    await userEvent.type(screen.getByLabelText("Password"), "short");
    await userEvent.type(screen.getByLabelText("Confirm password"), "different");
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));
    expect(screen.getByText("Enter a valid email address.")).toBeInTheDocument();
    expect(screen.getByText("Use 8–128 characters.")).toBeInTheDocument();
    expect(screen.getByText("The passwords don't match.")).toBeInTheDocument();
    expect(calls).toHaveLength(0);
  });

  it("explains an already-registered email", async () => {
    mockApi([
      {
        method: "POST",
        path: "/auth/register",
        status: 409,
        body: { detail: "Email already registered", code: "email_taken" },
      },
    ]);
    renderApp(<RegisterPage />, { path: "/signup", route: "/signup" });
    await userEvent.type(screen.getByLabelText("Email"), "ada@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "correct-horse-battery");
    await userEvent.type(screen.getByLabelText("Confirm password"), "correct-horse-battery");
    await userEvent.click(screen.getByRole("button", { name: "Create account" }));
    expect(await screen.findByText(/already exists/)).toBeInTheDocument();
  });
});
