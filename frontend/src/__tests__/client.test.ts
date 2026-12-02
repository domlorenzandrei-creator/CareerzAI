import { describe, expect, it, vi } from "vitest";
import { ApiError, buildUrl, configureAuth, request, toApiError } from "../api/client";
import { mockApi } from "../test/utils";

describe("API client", () => {
  it("builds URLs with repeated list params and skips empty values", () => {
    const url = buildUrl("/jobs", { category: ["data", "ai_ml"], q: "", location: undefined, limit: 10 });
    expect(url).toBe("/api/v1/jobs?category=data&category=ai_ml&limit=10");
  });

  it("turns validation errors into readable field messages without echoing input", async () => {
    const error = await toApiError(
      new Response(
        JSON.stringify({
          code: "validation_error",
          detail: [
            {
              loc: ["body", "password"],
              msg: "Value error, Password must be 8-128 characters long",
              type: "value_error",
            },
          ],
        }),
        { status: 422 },
      ),
    );
    expect(error.code).toBe("validation_error");
    expect(error.fieldErrors).toEqual([
      { field: "password", message: "Password must be 8-128 characters long" },
    ]);
    expect(error.message).toBe("password: Password must be 8-128 characters long");
  });

  it("sends the bearer token and reports 401s on authenticated calls", async () => {
    const onUnauthorized = vi.fn();
    configureAuth({ getToken: () => "abc", onUnauthorized });
    const calls = mockApi([
      { path: "/me", status: 401, body: { detail: "Token expired", code: "token_expired" } },
    ]);
    await expect(request("GET", "/me")).rejects.toMatchObject({ status: 401, code: "token_expired" });
    expect(calls[0]!.headers.Authorization).toBe("Bearer abc");
    expect(onUnauthorized).toHaveBeenCalledOnce();
  });

  it("does not send a token or end the session on public calls", async () => {
    const onUnauthorized = vi.fn();
    configureAuth({ getToken: () => "abc", onUnauthorized });
    const calls = mockApi([
      {
        method: "POST",
        path: "/auth/login",
        status: 401,
        body: { detail: "Invalid", code: "invalid_credentials" },
      },
    ]);
    await expect(request("POST", "/auth/login", { body: {}, auth: false })).rejects.toBeInstanceOf(ApiError);
    expect(calls[0]!.headers.Authorization).toBeUndefined();
    expect(onUnauthorized).not.toHaveBeenCalled();
  });

  it("reports an unreachable backend clearly", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    await expect(request("GET", "/jobs")).rejects.toMatchObject({ code: "network_error" });
  });
});
